"use strict";
// Plays a recording that harness/make_viewer.py prepared. No libraries, and it asks the network for nothing.
//
// Events are [ms, letter, ...]:
//   c chunk (cx, cz, full, sections)   b block   u unload chunk   f facing of a machine   k cracks   X everything is gone
//   e new entity   m moved   r turned   h head   s swings an arm   d gone   q equipment   i stack of a dropped item
//   v inventory slot   x held slot   H health and food   w window   t chat

const $ = id => document.getElementById(id);
const DIRS = [[0, -1, 0], [0, 1, 0], [0, 0, -1], [0, 0, 1], [-1, 0, 0], [1, 0, 0]];
const LIGHT = [0.62, 1, 0.84, 0.84, 0.74, 0.74];
const SPEEDS = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000];

async function unpack(text) {
  const raw = atob(text.trim()), bytes = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("deflate-raw"));
  return new Uint8Array(await new Response(stream).arrayBuffer());
}
const parse = bytes => JSON.parse(new TextDecoder().decode(bytes));

let common, blocks, solid, misty;  // tables for the whole run
let gl, blockProgram, freeProgram, quadIndex, freeBuffer, freeArray;

// --- The world -------------------------------------------------------------------------------------------------------

const NOTHING = new Uint16Array(4096);
const columnKey = (cx, cz) => (cx + 1048576) * 2097152 + cz + 1048576;
const padIds = new Uint16Array(5832), padIn = new Uint8Array(5832);
const PAD = [-324, 324, -18, 18, -1, 1];  // steps to the neighbours in the arrays with a border

class World {
  constructor() {
    this.sections = new Map();
    this.columns = new Set();
    this.top = 0;
    this.waiting = [];  // sections whose queue is not empty
    this.entities = new Map();
    this.cracks = null;
    this.visited = "";
    this.sky = false;  // is he outdoors?
  }

  section(cx, cy, cz, create) {
    if (cy < 0 || cy > 15) return null;
    const column = columnKey(cx, cz), key = column * 16 + cy;
    let s = this.sections.get(key);
    if (!s && create && this.columns.has(column)) {
      s = {cx, cy, cz, ids: NOTHING, inside: new Uint8Array(4096), queue: [], dirty: false, count: 0, mistyCount: 0, faces: null};
      this.sections.set(key, s);
    }
    return s || null;
  }

  chunk(cx, cz, full, parts, blob) {
    const column = columnKey(cx, cz);
    if (full) this.unload(cx, cz);
    this.columns.add(column);
    for (const [cy, bits, palette, at] of parts) {
      const s = this.section(cx, cy, cz, true), ids = new Uint16Array(4096), mask = (1 << bits) - 1;
      for (let i = 0; i < 4096; i++) {
        const bit = i * bits, b = at + (bit >> 3);
        ids[i] = palette[(blob[b] | blob[b + 1] << 8 | blob[b + 2] << 16) >> (bit & 7) & mask];
      }
      s.ids = ids;
      this.top = Math.max(this.top, Math.min(15, cy + 1));
    }
    // Open space may reach in from the chunks next to it.
    for (let cy = 0; cy <= this.top; cy++) {
      for (let d = 2; d < 6; d++) {
        const [dx, , dz] = DIRS[d], from = this.section(cx + dx, cy, cz + dz);
        if (!from) continue;
        for (let k = 0; k < 256; k++) {
          const a = k & 15, y = k >> 4;
          const x = dx ? (dx > 0 ? 15 : 0) : a, z = dz ? (dz > 0 ? 15 : 0) : a;
          if (from.inside[y << 8 | (dz ? 15 - z : z) << 4 | (dx ? 15 - x : x)]) this.push(this.section(cx, cy, cz, true), y << 8 | z << 4 | x);
        }
      }
    }
  }

  unload(cx, cz) {
    for (let cy = 0; cy < 16; cy++) {
      const key = columnKey(cx, cz) * 16 + cy, s = this.sections.get(key);
      if (s) { release(s); this.sections.delete(key); }
    }
    this.columns.delete(columnKey(cx, cz));
  }

  id(x, y, z) {
    const s = this.section(x >> 4, y >> 4, z >> 4);
    return s ? s.ids[(y & 15) << 8 | (z & 15) << 4 | x & 15] : 0;
  }

  open(x, y, z) {
    const s = this.section(x >> 4, y >> 4, z >> 4);
    return s ? s.inside[(y & 15) << 8 | (z & 15) << 4 | x & 15] : 0;
  }

  set(x, y, z, id) {
    const s = this.section(x >> 4, y >> 4, z >> 4, true);
    if (!s) return;
    if (s.ids === NOTHING) s.ids = new Uint16Array(4096);
    const i = (y & 15) << 8 | (z & 15) << 4 | x & 15;
    s.ids[i] = id;
    this.top = Math.max(this.top, Math.min(15, s.cy + 1));
    if (solid[id]) s.inside[i] = 0;
    else if (DIRS.some(([dx, dy, dz]) => this.open(x + dx, y + dy, z + dz))) this.push(s, i);
    for (let cx = x - 1 >> 4; cx <= x + 1 >> 4; cx++)
      for (let cy = y - 1 >> 4; cy <= y + 1 >> 4; cy++)
        for (let cz = z - 1 >> 4; cz <= z + 1 >> 4; cz++) { const n = this.section(cx, cy, cz); if (n) n.dirty = true; }
  }

  push(s, i) {
    if (s.inside[i]) return;
    if (!s.queue.length) this.waiting.push(s);
    s.queue.push(i);
  }

  // The space that the player can see into. Only faces towards it are drawn, so the outside of a room never hides its inside.
  visit(x, y, z) {
    const key = x + " " + y + " " + z;
    if (key === this.visited || !this.columns.has(columnKey(x >> 4, z >> 4))) return;
    this.visited = key;
    for (const h of [y, y + 1]) {
      const s = this.section(x >> 4, h >> 4, z >> 4, true);
      if (s) this.push(s, (h & 15) << 8 | (z & 15) << 4 | x & 15);
    }
  }

  flood() {
    while (this.waiting.length) {
      const s = this.waiting.pop(), {queue, inside, ids, cx, cy, cz} = s;
      const near = DIRS.map(([dx, dy, dz]) => cy + dy > this.top ? null : this.section(cx + dx, cy + dy, cz + dz, true));
      while (queue.length) {
        const i = queue.pop();
        if (inside[i] || solid[ids[i]]) continue;
        inside[i] = 1;
        s.dirty = true;
        const x = i & 15, z = i >> 4 & 15, y = i >> 8;
        if (y > 0) { if (!inside[i - 256]) queue.push(i - 256); } else this.cross(near[0], i + 3840);
        if (y === 15 && cy >= this.top) this.sky = true;
        if (y < 15) { if (!inside[i + 256]) queue.push(i + 256); } else this.cross(near[1], i - 3840);
        if (z > 0) { if (!inside[i - 16]) queue.push(i - 16); } else this.cross(near[2], i + 240);
        if (z < 15) { if (!inside[i + 16]) queue.push(i + 16); } else this.cross(near[3], i - 240);
        if (x > 0) { if (!inside[i - 1]) queue.push(i - 1); } else this.cross(near[4], i + 15);
        if (x < 15) { if (!inside[i + 1]) queue.push(i + 1); } else this.cross(near[5], i - 15);
      }
    }
  }

  cross(s, i) {
    if (!s) return;
    if (solid[s.ids[i]]) s.dirty = true;
    else this.push(s, i);
  }

  clear() {
    for (const s of this.sections.values()) release(s);
    this.sections.clear();
    this.columns.clear();
    this.entities.clear();
  }
}

function release(s) {
  if (s.buffer) { gl.deleteBuffer(s.buffer); gl.deleteVertexArray(s.array); }
  s.buffer = s.array = null;
}

// --- From blocks to triangles ----------------------------------------------------------------------------------------

let store = new ArrayBuffer(1 << 20), i16 = new Int16Array(store), u16 = new Uint16Array(store), u8 = new Uint8Array(store);
function reserve(vertices) {
  if (vertices * 12 <= store.byteLength) return;
  const old = u8;
  store = new ArrayBuffer(store.byteLength * 2);
  i16 = new Int16Array(store); u16 = new Uint16Array(store); u8 = new Uint8Array(store);
  u8.set(old);
}

function fillPad(world, s) {
  padIds.fill(0); padIn.fill(0);
  for (let dy = -1; dy < 2; dy++) for (let dz = -1; dz < 2; dz++) for (let dx = -1; dx < 2; dx++) {
    const n = world.section(s.cx + dx, s.cy + dy, s.cz + dz);
    if (!n) continue;
    const [x0, x1] = dx < 0 ? [15, 15] : dx ? [0, 0] : [0, 15], [z0, z1] = dz < 0 ? [15, 15] : dz ? [0, 0] : [0, 15];
    const [y0, y1] = dy < 0 ? [15, 15] : dy ? [0, 0] : [0, 15];
    for (let y = y0; y <= y1; y++) for (let z = z0; z <= z1; z++) for (let x = x0; x <= x1; x++) {
      const i = y << 8 | z << 4 | x, p = (y + 1 + dy * 16) * 324 + (z + 1 + dz * 16) * 18 + x + 1 + dx * 16;
      padIds[p] = n.ids[i]; padIn[p] = n.inside[i];
    }
  }
}

function mesh(world, s) {
  s.dirty = false;
  fillPad(world, s);
  let n = 0;
  const clear = [];
  const put = (q, x, y, z, layer, shades, turn) => {
    reserve(n + 4);
    for (let k = 0; k < 4; k++) {
      const v = k + turn & 3, at = n * 6, b = n * 12;
      i16[at] = (x + q[v * 3] / 16) * 1024; i16[at + 1] = (y + q[v * 3 + 1] / 16) * 1024; i16[at + 2] = (z + q[v * 3 + 2] / 16) * 1024;
      u16[at + 3] = layer;
      u8[b + 8] = q[12 + v * 2] * 15; u8[b + 9] = q[13 + v * 2] * 15; u8[b + 10] = shades[v] * 255;
      n++;
    }
  };
  const flat = [0, 0, 0, 0], corner = [0, 0, 0, 0];
  for (let y = 0; y < 16; y++) for (let z = 0; z < 16; z++) for (let x = 0; x < 16; x++) {
    const p = (y + 1) * 324 + (z + 1) * 18 + x + 1, id = padIds[p];
    if (!id) continue;
    const block = blocks[id], full = solid[id];
    if (full ? !(padIn[p - 324] | padIn[p + 324] | padIn[p - 18] | padIn[p + 18] | padIn[p - 1] | padIn[p + 1]) : !padIn[p]) continue;
    const front = block.front !== undefined && s.faces ? s.faces.get(y << 8 | z << 4 | x) : undefined;
    for (const q of block.q) {
      const cull = q[21];
      let shades = flat, turn = 0;
      if (cull >= 0) {
        const o = p + PAD[cull];
        if (full ? !padIn[o] : solid[padIds[o]] || block.misty && padIds[o] === id) continue;
        if (full) {
          const axis = cull >> 1, a = axis === 0 ? 0 : axis === 1 ? 0 : 1, c = axis === 1 ? 1 : 2;
          const stepA = a ? 324 : 1, stepC = c === 1 ? 324 : 18;
          for (let v = 0; v < 4; v++) {
            const da = q[v * 3 + a] > 8 ? stepA : -stepA, dc = q[v * 3 + c] > 8 ? stepC : -stepC;
            const e = solid[padIds[o + da]], f = solid[padIds[o + dc]], g = solid[padIds[o + da + dc]];
            corner[v] = LIGHT[cull] * (e && f ? 0.62 : 1 - 0.13 * (e + f + g));
          }
          shades = corner;
          if (corner[0] + corner[2] < corner[1] + corner[3]) turn = 1;
        } else flat.fill(LIGHT[cull]);
      } else {
        // The side it faces most gives the light.
        const ax = q[3] - q[0], ay = q[4] - q[1], az = q[5] - q[2], bx = q[6] - q[3], by = q[7] - q[4], bz = q[8] - q[5];
        const nx = ay * bz - az * by, ny = az * bx - ax * bz, nz = ax * by - ay * bx, l = Math.hypot(nx, ny, nz) || 1;
        flat.fill((0.74 * nx * nx + (ny > 0 ? 1 : 0.62) * ny * ny + 0.84 * nz * nz) / l / l);
      }
      const layer = cull === front ? block.front : q[20];
      if (block.misty) clear.push([q, x, y, z, layer, [...shades]]);
      else put(q, x, y, z, layer, shades, turn);
    }
  }
  s.count = n / 4 * 6;
  for (const c of clear) put(...c, 0);
  s.mistyCount = clear.length * 6;
  if (!n) { release(s); return; }
  if (!s.buffer) {
    s.buffer = gl.createBuffer();
    s.array = gl.createVertexArray();
    gl.bindVertexArray(s.array);
    gl.bindBuffer(gl.ARRAY_BUFFER, s.buffer);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, quadIndex.buffer);
    for (let i = 0; i < 4; i++) gl.enableVertexAttribArray(i);
    gl.vertexAttribPointer(0, 3, gl.SHORT, false, 12, 0);
    gl.vertexAttribPointer(1, 1, gl.UNSIGNED_SHORT, false, 12, 6);
    gl.vertexAttribPointer(2, 2, gl.UNSIGNED_BYTE, false, 12, 8);
    gl.vertexAttribPointer(3, 1, gl.UNSIGNED_BYTE, true, 12, 10);
  }
  gl.bindVertexArray(null);
  gl.bindBuffer(gl.ARRAY_BUFFER, s.buffer);
  gl.bufferData(gl.ARRAY_BUFFER, new Uint8Array(store, 0, n * 12), gl.DYNAMIC_DRAW);
  quadIndex.need(n / 4);
}

// --- WebGL -----------------------------------------------------------------------------------------------------------

const FRAGMENT = `#version 300 es
precision mediump float; precision mediump sampler2DArray;
uniform sampler2DArray tiles; uniform float cut;
in vec2 uv; in vec4 tint; flat in float layer; out vec4 color;
// The power lifts dark walls, so that a room can be read without lamps.
void main() { vec4 c = texture(tiles, vec3(uv, layer)); c.rgb = pow(c.rgb, vec3(0.72)); c *= tint; if (c.a < cut) discard; color = c; }`;

function program(vertex) {
  const p = gl.createProgram();
  for (const [kind, text] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, FRAGMENT]]) {
    const s = gl.createShader(kind);
    gl.shaderSource(s, text); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
    gl.attachShader(p, s);
  }
  gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
  return {p, view: gl.getUniformLocation(p, "view"), at: gl.getUniformLocation(p, "at"), cut: gl.getUniformLocation(p, "cut")};
}

function setUp(pictures) {
  gl = $("view").getContext("webgl2", {antialias: true, alpha: false});
  if (!gl) throw new Error("This browser has no WebGL 2.");
  blockProgram = program(`#version 300 es
layout(location=0) in vec3 p; layout(location=1) in float n; layout(location=2) in vec2 t; layout(location=3) in float s;
uniform mat4 view; uniform vec3 at; out vec2 uv; out vec4 tint; flat out float layer;
void main() { gl_Position = view * vec4(p / 1024.0 + at, 1.0); uv = t / 240.0; tint = vec4(s, s, s, 1.0); layer = n; }`);
  freeProgram = program(`#version 300 es
layout(location=0) in vec3 p; layout(location=1) in float n; layout(location=2) in vec2 t; layout(location=3) in vec4 c;
uniform mat4 view; out vec2 uv; out vec4 tint; flat out float layer;
void main() { gl_Position = view * vec4(p, 1.0); uv = t; tint = c; layer = n; }`);
  quadIndex = {
    buffer: gl.createBuffer(), size: 0,
    need(n) {
      if (n <= this.size) return;
      this.size = Math.max(n, 16384, this.size * 2);
      const list = new Uint32Array(this.size * 6);
      for (let i = 0, v = 0; i < list.length; v += 4) { list[i++] = v; list[i++] = v + 1; list[i++] = v + 2; list[i++] = v; list[i++] = v + 2; list[i++] = v + 3; }
      gl.bindVertexArray(null);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, this.buffer);
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, list, gl.STATIC_DRAW);
    }};
  quadIndex.need(1);
  freeBuffer = gl.createBuffer();
  freeArray = gl.createVertexArray();
  gl.bindVertexArray(freeArray);
  gl.bindBuffer(gl.ARRAY_BUFFER, freeBuffer);
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, quadIndex.buffer);
  for (let i = 0; i < 4; i++) gl.enableVertexAttribArray(i);
  gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 28, 0);
  gl.vertexAttribPointer(1, 1, gl.FLOAT, false, 28, 12);
  gl.vertexAttribPointer(2, 2, gl.FLOAT, false, 28, 16);
  gl.vertexAttribPointer(3, 4, gl.UNSIGNED_BYTE, true, 28, 24);
  gl.bindVertexArray(null);
  const layers = Math.min(common.tiles, gl.getParameter(gl.MAX_ARRAY_TEXTURE_LAYERS));
  gl.bindTexture(gl.TEXTURE_2D_ARRAY, gl.createTexture());
  gl.texImage3D(gl.TEXTURE_2D_ARRAY, 0, gl.RGBA8, 16, 16, layers, 0, gl.RGBA, gl.UNSIGNED_BYTE, pictures.subarray(0, layers * 1024));
  gl.generateMipmap(gl.TEXTURE_2D_ARRAY);
  for (const [k, v] of [[gl.TEXTURE_MAG_FILTER, gl.NEAREST], [gl.TEXTURE_MIN_FILTER, gl.NEAREST_MIPMAP_LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE],
    [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE], [gl.TEXTURE_MAX_LEVEL, 3]]) gl.texParameteri(gl.TEXTURE_2D_ARRAY, k, v);
  gl.enable(gl.DEPTH_TEST); gl.enable(gl.CULL_FACE);
  gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
}

// --- Things that move: boxes and pictures, made new for every frame --------------------------------------------------

let free32 = new Float32Array(28 * 4096), free8 = new Uint8Array(free32.buffer), freeCount = 0;
function vertex(x, y, z, layer, u, v, color, light, alpha) {
  if ((freeCount + 1) * 7 > free32.length) {
    const old = free32;
    free32 = new Float32Array(old.length * 2); free32.set(old); free8 = new Uint8Array(free32.buffer);
  }
  const i = freeCount * 7, b = freeCount++ * 28 + 24;
  free32[i] = x; free32[i + 1] = y; free32[i + 2] = z; free32[i + 3] = layer; free32[i + 4] = u; free32[i + 5] = v;
  free8[b] = color[0] * light; free8[b + 1] = color[1] * light; free8[b + 2] = color[2] * light; free8[b + 3] = alpha;
}

// A frame of reference: where a point lands after turning and moving. turn(yaw, pitch) are in radians.
function frame(x, y, z, yaw, pitch = 0, scale = 1, parent = null) {
  const sy = Math.sin(yaw), cy = Math.cos(yaw), sp = Math.sin(pitch), cp = Math.cos(pitch);
  return (a, b, c) => {
    a *= scale; b *= scale; c *= scale;
    const b2 = b * cp - c * sp, c2 = b * sp + c * cp;
    const r = [a * cy - c2 * sy + x, b2 + y, a * sy + c2 * cy + z];
    return parent ? parent(...r) : r;
  };
}

const WHITE = [255, 255, 255];
const FACES = [[0, 1, 0, 1, 1, 1], [0, 0, 1, 1, 0, 1]];
function box(put, x0, y0, z0, x1, y1, z1, color, tiles = null, alpha = 255) {
  const c = [[x0, y0, z1, x0, y0, z0, x1, y0, z0, x1, y0, z1], [x0, y1, z0, x0, y1, z1, x1, y1, z1, x1, y1, z0], [x1, y1, z0, x1, y0, z0, x0, y0, z0, x0, y1, z0],
    [x0, y1, z1, x0, y0, z1, x1, y0, z1, x1, y1, z1], [x0, y1, z0, x0, y0, z0, x0, y0, z1, x0, y1, z1], [x1, y1, z1, x1, y0, z1, x1, y0, z0, x1, y1, z0]];
  for (let d = 0; d < 6; d++) for (let v = 0; v < 4; v++) {
    const p = put(c[d][v * 3], c[d][v * 3 + 1], c[d][v * 3 + 2]);
    vertex(...p, tiles ? tiles[d] : 0, v > 1 ? 1 : 0, v % 3 ? 1 : 0, color, LIGHT[d], alpha);
  }
}

function picture(put, size, tile) {
  const h = size / 2, c = [[-h, h], [-h, -h], [h, -h], [h, h]];
  for (const back of [0, 1]) for (let k = 0; k < 4; k++) {
    const v = back ? 3 - k : k;
    vertex(...put(c[v][0], c[v][1], 0), tile, v > 1 ? 1 : 0, v % 3 ? 1 : 0, WHITE, 1, 255);
  }
}

const faceTiles = new Map();
function tilesOf(id) {
  if (!faceTiles.has(id)) {
    const list = [0, 0, 0, 0, 0, 0], q = blocks[id].q;
    for (let d = 0; d < 6; d++) list[d] = (q.find(e => e[21] === d) || q[0])[20];
    faceTiles.set(id, list);
  }
  return faceTiles.get(id);
}

function thing(put, item, size) {
  const it = common.items[item];
  if (!it) return;
  if (it.block && solid[it.block]) { const h = size / 2; box(put, -h, -h, -h, h, h, h, WHITE, tilesOf(it.block)); } else picture(put, size * 1.5, it.tile);
}

function drawEntity(e) {
  const kind = common.kinds[e.kind], turn = e.yaw * Math.PI / 180, x = e.x - eye[0], y = e.y - eye[1], z = e.z - eye[2];
  if (x * x + y * y + z * z > 90 * 90) return;
  // Animals outside the closed room he is in would float in the void.
  const [bx, by, bz] = [e.x, e.y + 0.3, e.z].map(Math.floor);
  if (e.id !== data.me && !world.open(bx, by, bz) && !world.open(bx, by + 1, bz)) return;
  const c = kind.color, dark = c.map(v => v * 0.8);
  const walk = Math.sin(e.walked * 4) * Math.min(1, e.pace * 8) * 0.7;
  if (kind.shape === "item") {
    if (e.item >= 0) thing(frame(x, y + 0.22 + Math.sin(clock / 400 + e.id) * 0.04, z, clock / 900 + e.id), e.item, 0.26);
  } else if (kind.shape === "block") {
    if (e.extra > 0) box(frame(x, y, z, 0), -0.49, 0, -0.49, 0.49, 0.98, 0.49, WHITE, tilesOf(e.extra));
  } else if (kind.shape === "two" || kind.shape === "player") {
    const player = kind.shape === "player", skin = player ? [214, 164, 128] : c, shirt = player ? [38, 142, 150] : dark, legs = player ? [58, 66, 132] : dark;
    const body = frame(x, y, z, turn, 0, kind.h / 1.95 * (player ? 1.06 : 1)), swing = e.swing > 0 ? Math.sin(e.swing * Math.PI) * 1.5 : 0;
    const limb = (px, py, pitch) => frame(px, py, 0, 0, pitch, 1, body);
    box(limb(-0.13, 0.75, walk), -0.12, -0.75, -0.12, 0.12, 0, 0.12, legs);
    box(limb(0.13, 0.75, -walk), -0.12, -0.75, -0.12, 0.12, 0, 0.12, legs);
    box(body, -0.25, 0.75, -0.125, 0.25, 1.45, 0.125, shirt);
    const right = limb(-0.37, 1.4, -walk - swing - (e.hand[0] >= 0 ? 0.35 : 0)), left = limb(0.37, 1.4, walk);
    for (const arm of [right, left]) { box(arm, -0.12, -0.25, -0.12, 0.12, 0.05, 0.12, shirt); box(arm, -0.11, -0.7, -0.11, 0.11, -0.25, 0.11, skin); }
    if (e.hand[0] >= 0) thing(frame(0, -0.72, 0.2, Math.PI / 2, 0, 1, right), e.hand[0], 0.3);
    if (e.hand[1] >= 0) thing(frame(0, -0.72, 0.2, Math.PI / 2, 0, 1, left), e.hand[1], 0.3);
    const head = frame(0, 1.45, 0, (e.head - e.yaw) * Math.PI / 180, e.pitch * Math.PI / 180, 1, body);
    box(head, -0.24, 0, -0.24, 0.24, 0.48, 0.24, skin);
    if (player) box(head, -0.25, 0.34, -0.25, 0.25, 0.5, 0.25, [74, 46, 28]);
    for (const s of [-1, 1]) box(head, s * 0.11 - 0.04, 0.2, 0.235, s * 0.11 + 0.04, 0.27, 0.25, player ? [40, 48, 120] : [20, 20, 20]);
  } else if (kind.shape === "four") {
    const w = kind.w, h = kind.h, body = frame(x, y, z, turn), tall = h > w * 2, leg = tall ? h * 0.22 : h * 0.42, l = tall ? w * 0.3 : w * 0.62;
    box(body, -w * 0.33, leg, -l, w * 0.33, tall ? h * 0.72 : h * 0.86, l, c);
    for (const [a, b, s] of [[-1, 1, 1], [1, 1, -1], [-1, -1, -1], [1, -1, 1]])
      box(frame(a * w * 0.24, leg, b * l * 0.75, 0, walk * s, 1, body), -w * 0.1, -leg, -w * 0.1, w * 0.1, 0, w * 0.1, dark);
    const k = w * (tall ? 0.32 : 0.23), pale = c.map(v => v + (255 - v) * 0.45), head = frame(0, tall ? h * 0.72 : h * 0.66, tall ? 0 : l, (e.head - e.yaw) * Math.PI / 180, 0, 1, body);
    box(head, -k, 0, -k, k, k * 2, k, c);
    if (!tall) { box(head, -k * 0.7, 0, k, k * 0.7, k * 0.8, k * 1.25, pale); box(body, -w * 0.335, leg - 0.01, -l * 0.5, w * 0.335, h * 0.62, l * 0.2, pale); }
    for (const s of [-1, 1]) box(head, s * k * 0.5 - k * 0.16, k * 1.1, k * 0.98, s * k * 0.5 + k * 0.16, k * 1.45, k * 1.05, [20, 20, 20]);
  } else if (kind.name === "Chicken") {
    const k = kind.h / 0.7, body = frame(x, y, z, turn, 0, k), head = frame(0, 0.42, 0.16, (e.head - e.yaw) * Math.PI / 180, 0, 1, body);
    box(body, -0.13, 0.2, -0.2, 0.13, 0.48, 0.18, c);
    for (const s of [-1, 1]) { box(body, s * 0.15 - 0.03, 0.24, -0.14, s * 0.15 + 0.03, 0.44, 0.12, dark); box(body, s * 0.07 - 0.02, 0, -0.02, s * 0.07 + 0.02, 0.2, 0.02, [230, 160, 50]); }
    box(head, -0.09, 0, -0.07, 0.09, 0.28, 0.09, c); box(head, -0.08, 0.1, 0.09, 0.08, 0.17, 0.18, [230, 160, 50]); box(head, -0.03, 0.02, 0.09, 0.03, 0.1, 0.13, [190, 40, 30]);
    for (const s of [-1, 1]) box(head, s * 0.06 - 0.02, 0.18, 0.085, s * 0.06 + 0.02, 0.22, 0.1, [20, 20, 20]);
  } else {
    const w = Math.max(0.08, kind.w / 2), h = Math.max(0.1, kind.h);
    box(frame(x, y, z, turn), -w, 0, -w, w, h, w, c);
    if (kind.h > 0.4) for (const s of [-1, 1]) box(frame(x, y, z, turn), s * w * 0.45 - w * 0.12, h * 0.65, w * 0.98, s * w * 0.45 + w * 0.12, h * 0.78, w * 1.04, [20, 20, 20]);
  }
}

function outline(x, y, z, color) {
  const put = frame(x - eye[0], y - eye[1], z - eye[2], 0), a = -0.012, b = 1.012, t = 0.03;
  for (const u of [a, b - t]) for (const v of [a, b - t]) {
    box(put, a, u, v, b, u + t, v + t, color); box(put, u, a, v, u + t, b, v + t, color); box(put, u, v, a, u + t, v + t, b, color);
  }
}

// --- Playing ---------------------------------------------------------------------------------------------------------

let before = [];  // the end of the log of the segment before this one
let world, now = 0, place = -1, data = null, pointer = 0, playing = false, busy = false, wanted = null;
let speed = 1, clock = 0, eye = [0, 0, 0];
let slots = [], held = 0, health = 20, food = 20, windowName = "", changed = {};
const loaded = new Map();
let starts = [], total = 0;

function load(i) {
  if (!loaded.has(i)) {
    const n = common.segments[i].n;
    loaded.set(i, (async () => {
      let text = $("segment" + n)?.textContent;
      if (!text) {
        await new Promise((ok, fail) => {
          const s = document.createElement("script");
          s.src = window.segmentFolder + "/" + n + ".js"; s.onload = ok;
          s.onerror = () => fail(new Error("The data folder " + window.segmentFolder + " is not next to this page."));
          document.head.append(s);
        });
        text = window.segmentData[n]; delete window.segmentData[n];
      }
      const bytes = await unpack(text), size = new DataView(bytes.buffer).getUint32(0, true);
      return {...parse(bytes.subarray(8, 8 + size)), blob: bytes.subarray(8 + size)};
    })());
    for (const k of loaded.keys()) if (loaded.size > 5 && k !== i && k !== place) { loaded.delete(k); break; }
  }
  return loaded.get(i);
}

function apply(e) {
  const w = world;
  switch (e[1]) {
    case "c": w.chunk(e[2], e[3], e[4], e[5], data.blob); break;
    case "b": w.set(e[2], e[3], e[4], e[5]); break;
    case "u": w.unload(e[2], e[3]); break;
    case "X": w.clear(); break;
    case "f": {
      const s = w.section(e[2] >> 4, e[3] >> 4, e[4] >> 4, true);
      if (s) { (s.faces ||= new Map()).set((e[3] & 15) << 8 | (e[4] & 15) << 4 | e[2] & 15, e[5]); s.dirty = true; }
      break;
    }
    case "k": w.cracks = e[5] >= 0 && e[5] < 10 ? [e[2], e[3], e[4], e[5]] : null; break;
    case "e": w.entities.set(e[2], {id: e[2], kind: e[3], tx: e[4], ty: e[5], tz: e[6], x: e[4], y: e[5], z: e[6], tyaw: e[7], yaw: e[7], thead: e[7], head: e[7],
      tpitch: 0, pitch: 0, extra: e[8], item: -1, hand: [-1, -1], swing: 0, walked: 0, pace: 0}); if (e[2] === data.me) stand(w.entities.get(e[2])); break;
    case "m": { const o = w.entities.get(e[2]); if (o) { o.tx = e[3]; o.ty = e[4]; o.tz = e[5]; if (e.length > 6) o.tyaw = e[6]; if (e[2] === data.me) stand(o); } break; }
    case "r": { const o = w.entities.get(e[2]); if (o) { o.tyaw = e[3]; o.tpitch = e[4] > 180 ? e[4] - 360 : e[4]; } break; }
    case "h": { const o = w.entities.get(e[2]); if (o) o.thead = e[3]; break; }
    case "s": { const o = w.entities.get(e[2]); if (o) o.swing = 1; break; }
    case "d": for (let i = 2; i < e.length; i++) w.entities.delete(e[i]); break;
    case "q": { const o = w.entities.get(e[2]); if (o && e[3] < 2) o.hand[e[3]] = e[4]; break; }
    case "i": { const o = w.entities.get(e[2]); if (o) o.item = e[3]; break; }
    case "v": slots[e[2]] = e[3] < 0 ? null : [e[3], e[4]]; changed.slots = true; break;
    case "x": held = e[2]; changed.slots = true; break;
    case "H": health = e[2]; food = e[3]; changed.body = true; break;
    case "w": windowName = e[2]; changed.body = true; break;
  }
}
const stand = o => world.visit(Math.floor(o.tx), Math.floor(o.ty + 0.01), Math.floor(o.tz));

function advance(ms) {
  const {events} = data;
  while (pointer < events.length && events[pointer][0] <= ms) apply(events[pointer++]);
  now = ms;
  // His body can be announced before the ground he stands on.
  const me = world.entities.get(data.me);
  if (me) stand(me);
  world.flood();
}

async function go(i, ms) {
  if (busy) { wanted = [i, ms]; return; }
  if (i === place && ms >= now && data) { advance(ms); changed.all = true; return; }
  busy = true;
  try {
    const next = await load(i);
    world?.clear();
    const moved = place < 0 || common.segments[i].dimension !== common.segments[place].dimension;
    world = new World(); data = next; place = i; pointer = 0; slots = []; windowName = "";
    advance(ms);
    for (const e of world.entities.values()) settle(e, 1e9);
    if (moved) aim = null;
    changed.all = true;
    before = [];
    if (i) load(i - 1).then(d => { if (place === i) { before = d.log.slice(-60); changed.all = true; } }).catch(() => {});
    if (i + 1 < common.segments.length) load(i + 1).catch(() => {});
    $("notice").textContent = "";
  } catch (e) {
    loaded.delete(i); playing = false; $("notice").textContent = String(e.message || e);
  }
  busy = false;
  if (wanted) { const w = wanted; wanted = null; go(...w); }
}

function seek(t) {
  if (toastEnd) toastEnd = 1;  // its quest belongs to the moment before
  t = Math.max(0, Math.min(total - 1, t));
  let i = common.segments.length - 1;
  while (i > 0 && starts[i] > t) i--;
  return go(i, t - starts[i]);
}

const around = (a, b, k) => a + ((b - a + 540) % 360 - 180) * k;
function settle(e, dt) {
  const far = Math.hypot(e.tx - e.x, e.ty - e.y, e.tz - e.z), k = far > 5 ? 1 : 1 - Math.exp(-dt / 70);
  const step = Math.hypot(e.tx - e.x, e.tz - e.z) * k;
  e.x += (e.tx - e.x) * k; e.y += (e.ty - e.y) * k; e.z += (e.tz - e.z) * k;
  e.walked += Math.min(step, 1);
  e.pace = e.pace * 0.8 + Math.min(step, 0.2) * 0.2;
  e.yaw = around(e.yaw, e.tyaw, k); e.head = around(e.head, e.thead, k); e.pitch += (e.tpitch - e.pitch) * k;
  if (e.swing > 0) e.swing = Math.max(0, e.swing - Math.min(dt, 100) / 300);
}

// --- Camera ----------------------------------------------------------------------------------------------------------

let mode = "follow", yaw = 35, pitch = 48, distance = 8, aim = null, freeEye = [0, 0, 0];
const view = new Float32Array(16), keys = new Set();
const ahead = (y, p) => { y *= Math.PI / 180; p *= Math.PI / 180; return [-Math.sin(y) * Math.cos(p), -Math.sin(p), Math.cos(y) * Math.cos(p)]; };

function placeCamera(dt) {
  const me = world.entities.get(data.me);
  if (me) {
    const to = [me.x, me.y + 0.9, me.z], k = aim && Math.hypot(to[0] - aim[0], to[1] - aim[1], to[2] - aim[2]) < 12 ? 1 - Math.exp(-dt / 180) : 1;
    aim = aim ? aim.map((v, i) => v + (to[i] - v) * k) : to;
  }
  aim ||= [0, 64, 0];
  let y = yaw, p = pitch, field = 55;
  if (mode === "eyes" && me) { eye = [me.x, me.y + 1.62, me.z]; y = me.head; p = me.pitch; field = 75; } else if (mode === "free") {
    const f = ahead(yaw, pitch), s = dt / 1000 * (keys.has("Shift") ? 20 : 6), side = ahead(yaw + 90, 0);
    const push = (d, k) => { freeEye = freeEye.map((v, i) => v + d[i] * k * s); };
    if (keys.has("w")) push(f, 1); if (keys.has("s")) push(f, -1); if (keys.has("d")) push(side, 1); if (keys.has("a")) push(side, -1);
    if (keys.has("e")) push([0, 1, 0], 1); if (keys.has("q")) push([0, 1, 0], -1);
    eye = freeEye;
  } else eye = aim.map((v, i) => v - ahead(yaw, pitch)[i] * distance);
  // Projection times rotation; positions are given relative to the eye.
  const canvas = $("view"), ratio = canvas.width / canvas.height, f = ahead(y, p), r = ahead(y + 90, 0);
  const u = [r[1] * f[2] - r[2] * f[1], r[2] * f[0] - r[0] * f[2], r[0] * f[1] - r[1] * f[0]];
  const t = 1 / Math.tan(field * Math.PI / 360) * Math.min(1, Math.max(ratio, 0.75)), near = 0.05, far = 400;
  for (let i = 0; i < 3; i++) {
    view[i * 4] = r[i] * t / ratio; view[i * 4 + 1] = u[i] * t;
    view[i * 4 + 2] = f[i] * (far + near) / (far - near); view[i * 4 + 3] = f[i];
  }
  view[12] = view[13] = view[15] = 0; view[14] = -2 * far * near / (far - near);
}

function visible(x, y, z) {
  // Is the ball around a section (centre relative to the eye) in front of the four sides?
  const r = 14, w = view[3] * x + view[7] * y + view[11] * z;
  if (w < -r) return false;
  for (const o of [0, 1]) {
    const a = view[o], b = view[o + 4], c = view[o + 8], v = a * x + b * y + c * z;
    for (const s of [1, -1]) if (w + s * v < -r * Math.hypot(view[3] + s * a, view[7] + s * b, view[11] + s * c)) return false;
  }
  return true;
}

function draw() {
  const canvas = $("view"), scale = Math.min(devicePixelRatio || 1, 2), w = Math.round(canvas.clientWidth * scale), h = Math.round(canvas.clientHeight * scale);
  if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
  // Build what changed, the nearest first, and leave the rest for the next frames.
  const dirty = [];
  for (const s of world.sections.values()) if (s.dirty) {
    s.far = Math.hypot(s.cx * 16 + 8 - aim[0], s.cy * 16 + 8 - aim[1], s.cz * 16 + 8 - aim[2]);
    dirty.push(s);
  }
  dirty.sort((a, b) => a.far - b.far);
  const until = performance.now() + 14;
  let left = dirty.length;
  for (const s of dirty) { if (s.far > 24 && performance.now() > until) break; mesh(world, s); left--; }

  gl.viewport(0, 0, w, h);
  const day = world.sky && common.segments[place].dimension === 0;
  gl.clearColor(...(day ? [0.55, 0.66, 0.75] : [0.13, 0.145, 0.165]), 1);
  gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  const seen = [];
  for (const s of world.sections.values()) {
    if (!s.buffer) continue;
    const at = [s.cx * 16 - eye[0], s.cy * 16 - eye[1], s.cz * 16 - eye[2]];
    if (visible(at[0] + 8, at[1] + 8, at[2] + 8)) seen.push([s, at]);
  }
  gl.useProgram(blockProgram.p);
  gl.uniformMatrix4fv(blockProgram.view, false, view);
  gl.uniform1f(blockProgram.cut, 0.5);
  gl.disable(gl.BLEND);
  for (const [s, at] of seen) if (s.count) {
    gl.uniform3fv(blockProgram.at, at); gl.bindVertexArray(s.array); gl.drawElements(gl.TRIANGLES, s.count, gl.UNSIGNED_INT, 0);
  }
  freeCount = 0;
  for (const e of world.entities.values()) if (mode !== "eyes" || e.id !== data.me) drawEntity(e);
  const spot = action?.[4];
  if (spot && world.open(...spot) + DIRS.reduce((n, d) => n + world.open(spot[0] + d[0], spot[1] + d[1], spot[2] + d[2]), 0)) outline(...spot, [255, 190, 90]);
  const opaque = freeCount;
  if (world.cracks) {
    const [x, y, z, stage] = world.cracks;
    box(frame(x - eye[0], y - eye[1], z - eye[2], 0), -0.004, -0.004, -0.004, 1.004, 1.004, 1.004, [0, 0, 0], null, 40 + stage * 14);
  }
  if (freeCount) {
    quadIndex.need(freeCount / 4);
    gl.useProgram(freeProgram.p);
    gl.uniformMatrix4fv(freeProgram.view, false, view);
    gl.bindVertexArray(null);
    gl.bindBuffer(gl.ARRAY_BUFFER, freeBuffer);
    gl.bufferData(gl.ARRAY_BUFFER, free8.subarray(0, freeCount * 28), gl.STREAM_DRAW);
    gl.bindVertexArray(freeArray);
    gl.uniform1f(freeProgram.cut, 0.5);
    gl.drawElements(gl.TRIANGLES, opaque / 4 * 6, gl.UNSIGNED_INT, 0);
    if (freeCount > opaque) {
      gl.enable(gl.BLEND); gl.uniform1f(freeProgram.cut, 0.01);
      gl.drawElements(gl.TRIANGLES, (freeCount - opaque) / 4 * 6, gl.UNSIGNED_INT, opaque / 4 * 24);
    }
  }
  const clear = seen.filter(([s]) => s.mistyCount).sort((a, b) => Math.hypot(...b[1]) - Math.hypot(...a[1]));
  if (clear.length) {
    gl.useProgram(blockProgram.p); gl.enable(gl.BLEND); gl.depthMask(false); gl.uniform1f(blockProgram.cut, 0.05);
    for (const [s, at] of clear) {
      gl.uniform3fv(blockProgram.at, at); gl.bindVertexArray(s.array); gl.drawElements(gl.TRIANGLES, s.mistyCount, gl.UNSIGNED_INT, s.count * 4);
    }
    gl.depthMask(true);
  }
  gl.bindVertexArray(null);
  return left > 0;
}

// The block under a point of the picture, by the same rule that decides what is drawn.
function touch(px, py) {
  const canvas = $("view"), a = px / canvas.clientWidth * 2 - 1, b = 1 - py / canvas.clientHeight * 2;
  const y = mode === "eyes" ? world.entities.get(data.me).head : yaw, p = mode === "eyes" ? world.entities.get(data.me).pitch : pitch;
  const f = ahead(y, p), r = ahead(y + 90, 0), u = [r[1] * f[2] - r[2] * f[1], r[2] * f[0] - r[0] * f[2], r[0] * f[1] - r[1] * f[0]];
  const kx = a / Math.hypot(view[0], view[4], view[8]), ky = b / Math.hypot(view[1], view[5], view[9]);
  const d = f.map((v, i) => v + r[i] * kx + u[i] * ky);
  let before = null;
  for (let t = 0; t < 120; t += 0.02) {
    const c = d.map((v, i) => Math.floor(eye[i] + v * t));
    if (before && c.every((v, i) => v === before[i])) continue;
    const id = world.id(...c);
    if (id && (solid[id] ? before && world.open(...before) : world.open(...c))) return `${blocks[id].name} (${c.join(" ")})`;
    before = c;
  }
  return "";
}

// --- Text ------------------------------------------------------------------------------------------------------------

let action = null, icons, tab = "log", shown = -1, toastEnd = 0, lastQuest = null, lastText = 0, pinned = true;

function time(ms) {
  const s = Math.floor(ms / 1000), pad = n => String(n).padStart(2, "0");
  return (s >= 3600 ? Math.floor(s / 3600) + ":" + pad(Math.floor(s / 60) % 60) : Math.floor(s / 60)) + ":" + pad(s % 60);
}

function make(tag, name, text) {
  const e = document.createElement(tag);
  if (name) e.className = name;
  if (text !== undefined) e.textContent = text;
  return e;
}

function icon(slot, isHeld) {
  const b = make("div", "slot" + (isHeld ? " held" : ""));
  if (!slot) return b;
  const it = common.items[slot[0]], c = make("canvas");
  c.width = c.height = 16;
  c.getContext("2d").putImageData(new ImageData(new Uint8ClampedArray(icons.slice(it.tile * 1024, it.tile * 1024 + 1024)), 16, 16), 0, 0);
  b.append(c);
  if (slot[1] > 1) b.append(make("b", "", slot[1]));
  b.title = it.name;
  return b;
}

// The last entry of the log that has begun.
function reached() {
  const log = data.log;
  let a = 0, b = log.length;
  while (a < b) { const m = a + b >> 1; if (log[m][0] <= now) a = m + 1; else b = m; }
  return a - 1;
}

function entry(e, at) {
  const row = make("div", "entry " + e[1]), jump = make("button", "", time(at + e[0]));
  jump.onclick = () => seek(at + e[0]);
  let body;
  if (e[1] === "code" || e[1] === "reply" || e[1] === "fault") { body = make("pre", "", e[2]); body.onclick = () => body.classList.toggle("open"); } else {
    body = make("p", "", e[2]);
    if (e[5]) body.append(make("span", "no", "  " + e[5]));
  }
  row.append(jump, body);
  return row;
}

function write(force) {
  const at = starts[place], i = reached(), log = data.log;
  action = null;
  for (let k = i; k >= 0 && k > i - 40; k--) if (log[k][1] === "verb") { if (now <= log[k][0] + Math.max(log[k][3], 1500)) action = log[k]; break; }
  $("clock").textContent = `${time(at + now)} of ${time(total)}`;
  if (document.activeElement !== $("seek") || playing) $("seek").value = at + now;
  $("doing").textContent = action ? action[2] + (action[5] ? " (refused)" : "") : "";
  const s = common.segments[place];
  $("where").textContent = s.dimension === 0 ? "Overworld" : s.dimension === 144 ? "Compact machine" : "Dimension " + s.dimension;
  if (force || changed.body) $("body").textContent = `Health ${health} of 20, food ${food} of 20${windowName ? ", window open: " + windowName : ""}`;
  if (force || changed.slots) {
    $("bar").replaceChildren(...Array.from({length: 9}, (_, k) => icon(slots[36 + k], k === held)));
    if (tab === "items") inventory();
  }
  if (tab === "log" && (force || i !== shown)) {
    const list = $("log"), stay = !force && !pinned;
    if (!stay) {
      shown = i;
      const first = Math.max(0, i - 79);
      list.replaceChildren(...(first ? [] : before.map(e => entry(e, starts[place - 1]))), ...log.slice(first, i + 1).map(e => entry(e, at)));
      if (i < 0 && !before.length) list.append(make("p", "", "Nothing has happened yet in this part."));
      list.scrollTop = list.scrollHeight;
    }
  }
  changed = {};
}

function inventory() {
  const part = (title, list) => {
    const grid = make("div", "grid"), name = make("p", "", title);
    grid.append(...list.map(k => { const b = icon(slots[k], k === 36 + held); b.onclick = () => { if (b.title) name.textContent = `${title}: ${b.title}`; }; return b; }));
    return [name, grid];
  };
  const range = (a, n) => Array.from({length: n}, (_, k) => a + k);
  $("items").replaceChildren(...part("Hotbar", range(36, 9)), ...part("Bag", range(9, 27)), ...part("Armour and left hand", [5, 6, 7, 8, 45]));
}

function toast(from, to) {
  let last = null;
  for (const m of common.quests) if (m.t > from && m.t <= to) last = m;
  if (last && last !== lastQuest) { $("toast").textContent = last.text; $("toast").classList.add("on"); toastEnd = performance.now() + 3000; }
  lastQuest = last || lastQuest;
}

function marks() {
  const c = $("marks"), scale = devicePixelRatio || 1, w = c.clientWidth, g = c.getContext("2d"), css = getComputedStyle(document.documentElement);
  c.width = w * scale; c.height = c.clientHeight * scale; g.scale(scale, scale);
  const x = t => 8 + t / total * (w - 16);
  g.fillStyle = css.getPropertyValue("--line");
  for (const s of starts.slice(1)) g.fillRect(x(s), 26, 1, 6);
  for (const m of common.quests) { g.fillStyle = css.getPropertyValue(m.kind === "death" ? "--bad" : "--quest"); g.fillRect(x(m.t) - 1.5, 0, 3, 10); }
}

// --- The page --------------------------------------------------------------------------------------------------------

let last = 0, restless = 0, lastAdvance = 0;
function tick(t) {
  requestAnimationFrame(tick);
  const real = Math.min(100, t - last);
  last = t;
  if (!data || busy || !world) return;
  if (toastEnd && t > toastEnd) { toastEnd = 0; $("toast").classList.remove("on"); }
  const gone = playing ? real * speed : 0;
  if (playing) {
    let to = now + gone;
    if ($("skip").checked) {
      const i = reached();
      for (let k = i; k >= 0 && k > i - 40; k--) {
        const e = data.log[k];
        if (e[1] === "verb") { if (e[3] >= 5000 && to < e[0] + e[3] - 500 && now > e[0] + 700) to = e[0] + e[3] - 500; break; }
      }
    }
    const from = starts[place] + now, size = common.segments[place].ms;
    if (to >= size) {
      if (place + 1 < starts.length) go(place + 1, Math.min(to - size, common.segments[place + 1].ms));
      else { advance(size); play(false); }
      toast(from, starts[place] + to);
      if (busy) return;
    } else { advance(to); toast(from, starts[place] + to); }
  }
  const all = changed.all;
  if (playing || all || keys.size || t < restless) {
    clock += real;
    for (const e of world.entities.values()) settle(e, playing ? gone : real);
    placeCamera(real);
    if (all || t - lastText > 120) { write(all); lastText = t; }
    if (draw()) restless = t + 300;
    if (all) restless = t + 500;
  }
}
const stir = () => { restless = performance.now() + 400; };

function play(on) {
  if (on && place === starts.length - 1 && now >= common.segments[place].ms) { seek(0).then(() => play(true)); return; }
  playing = on; $("play").textContent = on ? "Pause" : "Play"; stir();
}

function questJump(way) {
  const t = starts[place] + now, list = common.quests.filter(m => m.kind === "quest");
  const to = way > 0 ? list.find(m => m.t - 3000 > t + 100) : list.filter(m => m.t < t - 1000).pop();
  if (to) { lastQuest = null; seek(to.t - 3000); }
}

function listen() {
  $("play").onclick = () => play(!playing);
  $("next").onclick = () => questJump(1);
  $("previous").onclick = () => questJump(-1);
  $("speed").append(...SPEEDS.map(s => { const o = make("option", "", s + "x"); o.value = s; return o; }));
  $("speed").onchange = e => { speed = +e.target.value; };
  $("camera").onchange = e => { if (e.target.value === "free") freeEye = [...eye]; mode = e.target.value; stir(); };
  $("seek").max = total; $("seek").oninput = e => seek(+e.target.value);
  $("log").onscroll = () => { const l = $("log"); pinned = l.scrollTop + l.clientHeight > l.scrollHeight - 30; };
  for (const b of document.querySelectorAll("nav button")) b.onclick = () => {
    tab = b.dataset.tab;
    for (const o of document.querySelectorAll("nav button")) { o.classList.toggle("on", o === b); $(o.dataset.tab).hidden = o !== b; }
    if (tab === "items") inventory();
    pinned = true; changed.all = true;
  };
  const canvas = $("view"), touches = new Map();
  let travelled = 0, forget = 0;
  const zoom = k => { if (mode === "free") { const f = ahead(yaw, pitch); freeEye = freeEye.map((v, i) => v - f[i] * (k - 1) * 8); } else distance = Math.max(1.5, Math.min(60, distance * k)); stir(); };
  canvas.onpointerdown = e => { canvas.setPointerCapture(e.pointerId); touches.set(e.pointerId, [e.clientX, e.clientY]); if (touches.size === 1) travelled = 0; canvas.focus(); };
  canvas.onpointermove = e => {
    const from = touches.get(e.pointerId);
    if (!from) return;
    const dx = e.clientX - from[0], dy = e.clientY - from[1];
    travelled += Math.abs(dx) + Math.abs(dy);
    if (touches.size === 1) { yaw += dx * (mode === "free" ? -0.25 : 0.4); pitch = Math.max(-89, Math.min(89, pitch + dy * (mode === "free" ? -0.25 : 0.4))); } else {
      const other = [...touches.entries()].find(([k]) => k !== e.pointerId)[1];
      zoom(Math.hypot(from[0] - other[0], from[1] - other[1]) / Math.max(20, Math.hypot(e.clientX - other[0], e.clientY - other[1])));
      if (mode === "free") { const s = ahead(yaw + 90, 0); freeEye = freeEye.map((v, i) => v - s[i] * dx * 0.01 + (i === 1 ? dy * 0.01 : 0)); }
    }
    touches.set(e.pointerId, [e.clientX, e.clientY]);
    stir();
  };
  canvas.onpointerup = canvas.onpointercancel = e => {
    touches.delete(e.pointerId);
    if (travelled < 6 && e.type === "pointerup" && data) { const r = canvas.getBoundingClientRect(); $("touched").textContent = touch(e.clientX - r.left, e.clientY - r.top); clearTimeout(forget); forget = setTimeout(() => { $("touched").textContent = ""; }, 4000); }
  };
  canvas.addEventListener("wheel", e => { e.preventDefault(); zoom(Math.exp(e.deltaY * 0.001)); }, {passive: false});
  canvas.addEventListener("webglcontextlost", e => { e.preventDefault(); play(false); $("notice").textContent = "The browser took the graphics away. Load the page again."; });
  addEventListener("keydown", e => {
    if (/INPUT|SELECT|TEXTAREA/.test(e.target.tagName) && e.target.type !== "range" && e.target.type !== "checkbox") return;
    if (e.key === " " && e.target.tagName !== "BUTTON" && e.target.type !== "checkbox") { e.preventDefault(); play(!playing); }
    if (e.key === "ArrowRight" || e.key === "ArrowLeft") { e.preventDefault(); seek(starts[place] + now + (e.key === "ArrowRight" ? 5000 : -5000)); }
    if (/^[wasdqe]$/i.test(e.key) && !e.ctrlKey && !e.metaKey) keys.add(e.key.toLowerCase());
    if (e.key === "Shift") keys.add(e.key);
  });
  addEventListener("keyup", e => keys.delete(e.key.length === 1 ? e.key.toLowerCase() : e.key));
  addEventListener("blur", () => keys.clear());
  addEventListener("resize", () => { marks(); stir(); });
}

// For harness/make_timelapse.py: show one moment completely, without the clock of the page.
window.viewer = {
  get total() { return total; },
  async still(t, step = 1000) {
    play(false);
    await seek(t);
    for (const e of world.entities.values()) settle(e, step);
    placeCamera(step);
    write(true);
    while (draw());
    gl.finish();
    return common.segments[place].n;
  },
  look(y, p, d) { yaw = y; pitch = p; distance = d; },
  // For harness/live.py: a newer page goes on where the older one was, and reaches the end of its data after some seconds.
  get state() { return data && {n: common.segments[place].n, ms: now, yaw, pitch, distance, mode, freeEye, tab}; },
  async resume(old, seconds, behind) {
    if (old) {
      ({yaw, pitch, distance, mode, freeEye} = old);
      $("camera").value = mode;
      document.querySelector(`nav button[data-tab="${old.tab}"]`).click();
    }
    const i = old ? common.segments.findIndex(s => s.n === old.n) : -1;
    await seek(i < 0 ? total - behind : starts[i] + Math.min(old.ms, common.segments[i].ms));
    const left = total - starts[place] - now;
    speed = Math.max(1, left / seconds / 1000);
    if (left > 100) play(true);
  },
};

async function main() {
  common = parse(await unpack($("common").textContent));
  icons = await unpack($("tiles").textContent);
  blocks = common.blocks;
  blocks[0].q = [];
  solid = new Uint8Array(blocks.length); misty = new Uint8Array(blocks.length);
  blocks.forEach((b, i) => { solid[i] = b.solid || 0; misty[i] = b.misty || 0; });
  for (const s of common.segments) { starts.push(total); total += Math.max(50, s.ms); }
  const place = new Map(common.segments.map((s, i) => [s.n, starts[i]]));
  common.quests = common.marks.map(([n, ms, kind, text]) => ({t: place.get(n) + ms, kind, text}));
  document.title = common.title + " gameplay";
  $("made").textContent = `Run ${common.title}, made ${common.made}.`;
  setUp(icons);
  listen();
  $("quests").append(...common.quests.map(m => { const e = entry([m.t, m.kind, m.text], 0); e.firstChild.onclick = () => { lastQuest = null; seek(m.t - 3000); }; return e; }));
  if (!common.quests.length) $("quests").append(make("p", "", "No quest was completed in this recording."));
  marks();
  const [, start] = /t=(\d+)/.exec(location.hash) || [];
  await seek(start ? +start * 1000 : 0);
  requestAnimationFrame(tick);
}
window.viewer.ready = main().catch(e => { $("notice").textContent = "This page cannot be shown: " + (e.message || e); console.error(e); });
