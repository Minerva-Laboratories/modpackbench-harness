// The map of the run, drawn as JourneyMap draws it: a minimap over the picture, and a full-screen map that the viewer explores.
const make = (tag, props = {}, ...inside) => { const e = Object.assign(document.createElement(tag), props); e.append(...inside); return e; };
const clamp = (v, low, high) => Math.max(low, Math.min(high, v));
const SIDE = 512, NEAR = 8, FAR = 1 / 8;  // blocks of a tile, and the limits of the zoom in pixels of the page for a block
const EVERY = 5000;  // ms between two questions for news of the map
const AT_ONCE = 6, AGAIN = 4000;  // tiles that load together, ms until a tile that failed is asked for again
const KEEP = 96 << 20;  // bytes of tiles in memory. Those on the screen stay in any case.
const TYPES = {day: "Day", night: "Night", topo: "Topographic", biome: "Biome", cave: "Caves"};
const NAMES = {"0": "Overworld", "-1": "The Nether", "1": "The End"};
const FONT = '"Minecraft Game", "Ubuntu Sans Mono", monospace';
// The colours of JourneyMap's standard theme, OceanMonument, and of its settings.
const INK = {frame: "#212a87", back: "#0e1239b3", text: "#dfebec", soft: "#9fb0d8", reticle: "#303dc166", ground: "#222222", self: "#0000ff", death: "#ff3b30", home: "#55ff55"};

/** What settings.map has when it says nothing. "zoom" is pixels of the page for a block, "size" and "opacity" are percent. */
export const MAP_DEFAULTS = {on: true, corner: "tr", round: false, size: 32, zoom: 2, opacity: 100, type: "auto", showDimension: true, showTime: true, showCoordinates: true,
                             showBiome: true, waypoints: true, deaths: true, grid: true};

/** Where the player is at T seconds of the film: {x, y, z, yaw} between the rows [t, x, y, z, yaw] of the track. The track has only rows
    where something changed, so a long gap is a player who stood still until the end of it. A jump through a portal is not walked through. */
export function placeAt(track, t) {
  if (!track || !track.length) return null;
  let low = 0, high = track.length - 1;
  while (low < high) { const i = (low + high + 1) >> 1; if (track[i][0] <= t) low = i; else high = i - 1; }
  const a = track[low], b = track[low + 1], from = b && Math.max(a[0], b[0] - 0.25);
  const k = b && t > from && Math.hypot(b[1] - a[1], b[2] - a[2], b[3] - a[3]) < 12 ? (t - from) / (b[0] - from) : 0;
  const mix = i => k ? a[i] + k * (b[i] - a[i]) : a[i];
  return {x: mix(1), y: mix(2), z: mix(3), yaw: k ? a[4] + k * turn(a[4], b[4]) : a[4]};
}
const turn = (from, to) => ((to - from) % 360 + 540) % 360 - 180;  // the short way round
const spot = v => Number.isInteger(v) ? v + 0.5 : v;  // the middle of a block, or the point itself
const two = n => String(n).padStart(2, "0");
/** The time as a clock (the day of the game begins at 6:00), and the word of JourneyMap for it. Its own time counts from the morning, and beside a clock
    that looks like another time. */
export function clocks(time, day) {
  const t = ((time % 24000) + 24000) % 24000, minutes = Math.floor(t * 0.06) + 360;
  return [(day === undefined || day === null ? "" : "Day " + day + ", ") + two(Math.floor(minutes / 60) % 24) + ":" + two(minutes % 60),
          t < 12000 ? "daytime" : t < 13800 ? "sunset" : t < 22200 ? "night" : "sunrise"];
}

// ---- JourneyMap's own pictures, or drawings of the same shape where the server has none ----
const PIN = "M16 27.5 9.6 18.6a7.6 7.6 0 1 1 12.800 0z";
const DRAWN = {  // [path, whether it is a line], in a square of 32
  "player-back": [PIN], "player": ["M16 25.500 10.600 18a6.200 6.200 0 1 1 10.800 0zM16 11.300a3.300 3.300 0 1 0 .01 0z"],
  "waypoint": ["M16 2 30 16 16 30 2 16z"], "waypoint-death": ["M6 6 26 26M26 6 6 26", 6], "waypoint-offscreen": ["M16 5a11 11 0 1 0 .01 0z"],
  "day": ["M16 10a6 6 0 1 0 .01 0zM16 3v4M16 25v4M3 16h4M25 16h4M7 7l2.500 2.500M22.500 22.500 25 25M25 7l-2.500 2.500M9.500 22.500 7 25", 2.5],
  "night": ["M20.500 4.500a12 12 0 1 0 7 16A10 10 0 0 1 20.500 4.500z"],
    "topo": ["M16 5c8 0 12 5 12 11s-5 11-12 11S4 22 4 16 8 5 16 5zM16 10c5 0 7 3 7 6s-3 6-7 6-7-3-7-6 2-6 7-6zM16 15v.5", 2.5],
  "biome": ["M27 5C12 5 6 11 6 19c0 2 .5 3.500 1 4.500L4.500 27l2 1.500L9 25c9 2 17-3 18-20z"], "caves": ["M3 27 11 7l5 10 3-6 10 16h-8l-3-7-3 7z"],
  "grid": ["M5 5h22v22H5zM12.300 5v22M19.600 5v22M5 12.300h22M5 19.600h22", 2.2], "waypoints": ["M16 4 28 16 16 28 4 16zM16 10v12M10 16h12", 2.4],
  "follow": ["M16 7a9 9 0 1 0 .01 0zM16 2v8M16 22v8M2 16h8M22 16h8", 2.4], "zoomin": ["M16 6v20M6 16h20", 4], "zoomout": ["M6 16h20", 4], "close": ["M7 7l18 18M25 7 7 25", 4],
  "death": ["M16 3a11.500 11.500 0 0 0-7.500 20.200V28h15v-4.800A11.500 11.500 0 0 0 16 3zM11.500 12.500a3 3 0 1 0 .01 0zM20.500 12.500a3 3 0 1 0 .01 0z"], "claims": ["M8 29V4M8 5.500h17l-5 5.500 5 5.500H8", 2.8],
    "layers": ["M16 4 29 11 16 18 3 11zM3 16.500 16 23.500 29 16.500M3 21.500 16 28.500 29 21.500", 2.2],
  "minus": ["M7 16h18", 4], "plus": ["M16 7v18M7 16h18", 4],
};
const OWN = new Set(["zoomin", "zoomout"]);  // plain signs are easier to see than JourneyMap's magnifying glasses

/** A mask for a button. The page's background colour then gives it its colour, as the theme does in the game. */
function icon(name) {
  const [path, line] = DRAWN[name];
  const svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><path d="' + path + '" fill="' + (line ? "none" : "#fff") + '" fill-rule="evenodd" stroke="#fff" stroke-width="' + (line || 0)
    + '" stroke-linejoin="round" stroke-linecap="round"/></svg>';
  const i = make("i", {className: "jm-icon"});
  i.dataset.icon = name; i.style.setProperty("--icon", 'url("data:image/svg+xml,' + encodeURIComponent(svg) + '")');
  return i;
}

/** MINI is an empty element over the picture, FULL an empty dialog. MOMENT() tells what the picture shows, SETTINGS.map how the minimap looks.
    draw() is called for each picture of the browser. */
export function createMap({mini, full, moment, settings, onChange = () => {}, fetchJson = async path => (await fetch(path, {cache: "no-store"})).json()}) {
  const ratio = () => window.devicePixelRatio || 1;
  const get = key => { const own = settings && settings.map; return own && own[key] !== undefined ? own[key] : MAP_DEFAULTS[key]; };
  const set = (key, value) => { if (settings) (settings.map = settings.map || {})[key] = value; onChange(key, value); };
  let fresh = 0;  // grows when something new can be drawn: a tile, a waypoint, a picture of the theme

  // ---- What the server knows ----
  let known = {version: null, dimensions: [], waypoints: [], claims: []}, places = new Map(), asked = -1e9, asking = false, trouble = "", learned = "", marked = "";
  async function ask() {
    asked = performance.now();
    if (asking) return;
    asking = true;
    try {
      const news = await fetchJson("map");
      trouble = "";
      const now = JSON.stringify([news.version, news.waypoints, news.claims, news.skins, news.progress]);
      if (now !== learned) { learned = now; learn(news); }
    } catch (e) { trouble = "No connection to the map. Trying again."; }
    asking = false;
  }
  function learn(news) {
    known = {waypoints: [], dimensions: [], ...news}; theme(news.theme || {});
    places = new Map(known.dimensions.map(d => {
      const tiles = new Map();
      for (const [type, list] of Object.entries(d.tiles || {})) {
        for (const [layer, rows] of type === "cave" ? Object.entries(list) : [[0, list]]) tiles.set(type + "-" + layer, new Map(rows.map(r => [r[0] + "-" + r[1], r[2]])));
      }
      const layers = [...(d.layers || [])].sort((a, b) => a - b), types = Object.keys(TYPES).filter(t => (d.types || []).includes(t) && (t !== "cave" || layers.length));
      return [d.id, {...d, name: d.name || NAMES[d.id] || "Dimension " + d.id, tiles, layers, types}];
    }));
    for (const w of known.waypoints) w.ink = w.kind === "death" ? INK.death : w.color ? w.color : w.kind === "home" ? INK.home : colour(w.name);
    marked = JSON.stringify(known.waypoints); skins(known.skins); fresh++; if (full.open) screen.news();
  }
  function theme(t) {  // the pack may use another one of JourneyMap's themes
    INK.frame = t.frame || INK.frame; INK.text = t.label || INK.text;
    if (t.labelBack) INK.back = t.labelBack + Math.round(255 * (t.labelBackAlpha ?? 0.7)).toString(16).padStart(2, "0");
  }
  function colour(name) {  // a waypoint keeps its colour. JourneyMap gives each a bright one by chance.
    let h = 7;
    for (const c of name || "") h = (h * 31 + c.codePointAt(0)) >>> 0;
    return "hsl(" + h * 137 % 360 + " 85% 66%)";
  }

  // ---- The pictures of the theme ----
  const images = new Map(), sprites = new Map(), labels = new Map();
  function skins(list) {
    for (const name of list || []) {
      if (images.has(name)) continue;
      images.set(name, null);
      const image = new Image();
      image.onload = () => { images.set(name, image); sprites.clear(); fresh++; stale = true; dress(full); dress(mini); };
      image.src = "skin-" + name;
    }
  }
  function dress(root) {
    for (const i of root.querySelectorAll(".jm-icon")) {
      const image = images.get("icon-" + i.dataset.icon);
      if (image && !OWN.has(i.dataset.icon)) { i.style.setProperty("--icon", 'url("' + image.src + '")'); i.classList.add("jm-theirs"); }
    }
  }
  function sprite(name, ink) {  // in one colour: the pictures of the game are white and take the colour of the theme or of the waypoint
    const key = name + ink;
    if (sprites.has(key)) return sprites.get(key);
    const image = images.get(name), size = image ? image.width : 64, canvas = make("canvas", {width: size, height: image ? image.height : 64}), g = canvas.getContext("2d");
    if (image) g.drawImage(image, 0, 0);
    else if (DRAWN[name]) {
      const [path, line] = DRAWN[name], shape = new Path2D(path);
      g.scale(2, 2); g.lineJoin = "round";
      if (line) { g.strokeStyle = "#111"; g.lineWidth = line + 4; g.stroke(shape); g.strokeStyle = "#fff"; g.lineWidth = line; g.stroke(shape); }
      else { if (!name.startsWith("player")) { g.strokeStyle = "#111"; g.lineWidth = 4; g.stroke(shape); } g.fillStyle = "#fff"; g.fill(shape, "evenodd"); }
      g.setTransform(1, 0, 0, 1, 0, 0);
    }
    const white = make("canvas", {width: canvas.width, height: canvas.height});
    white.getContext("2d").drawImage(canvas, 0, 0);
    g.globalCompositeOperation = "multiply"; g.fillStyle = ink; g.fillRect(0, 0, canvas.width, canvas.height);
    g.globalCompositeOperation = "destination-in"; g.drawImage(white, 0, 0);
    if (sprites.size > 200) sprites.clear();
    sprites.set(key, canvas);
    return canvas;
  }
  function label(text, ink, dot) {  // a text on JourneyMap's dark ground, as a picture that is made once. DOT is a pixel of the font.
    const key = dot + ink + text;
    let canvas = labels.get(key);
    if (canvas) return canvas;
    canvas = make("canvas");
    let g = canvas.getContext("2d");
    const font = em * dot + "px " + FONT;
    g.font = font;
    canvas.width = Math.ceil(g.measureText(text).width + 4 * dot); canvas.height = Math.round(11 * dot);
    g = canvas.getContext("2d");
    g.fillStyle = INK.back; g.fillRect(0, 0, canvas.width, canvas.height);
    g.font = font; g.textBaseline = "alphabetic"; g.fillStyle = ink; g.fillText(text, Math.round(2 * dot), Math.round(8.5 * dot));
    if (labels.size > 400) labels.delete(labels.keys().next().value);
    labels.set(key, canvas);
    return canvas;
  }
  // The font of the game is sharp only when a pixel of it is a whole number of dots. Its capital letters are 7 of them high, whatever the file says.
  const dots = css => Math.max(1, Math.round(css * ratio() / 8));
  let em = 10;
  function measure() {
    const g = make("canvas").getContext("2d");
    g.font = "700px " + FONT; em = 4900 / (g.measureText("H").actualBoundingBoxAscent || 490);
    labels.clear(); fresh++; stale = true;
  }
  const fonts = document.fonts;
  if (fonts) { Promise.allSettled([fonts.load('16px "Minecraft Game"'), fonts.load('16px "Ubuntu Sans Mono"')]).then(measure); fonts.addEventListener?.("loadingdone", measure); }

  // ---- Tiles ----
  // A tile is kept as pictures of 512, 256, 128 and 64 pixels. Each is the average of the one before, so a map from far away is smooth.
  const tiles = new Map();
  let loading = 0, bytes = 0, frame = 0, made = 0;
  const size = level => 4 * (SIDE >> level) ** 2;
  function half(picture, side) {
    const canvas = window.OffscreenCanvas ? new OffscreenCanvas(side, side) : make("canvas", {width: side, height: side}), g = canvas.getContext("2d");
    g.drawImage(picture, 0, 0, side, side);
    return canvas.transferToImageBitmap ? canvas.transferToImageBitmap() : canvas;
  }
  function drop(tile, below = 9) {
    tile.levels.forEach((picture, i) => { if (picture && i < below) { bytes -= size(i); picture.close?.(); tile.levels[i] = null; } });
  }
  const finest = tile => tile.levels.findIndex(Boolean);
  async function load(key, tile, version, level) {
    loading++; tile.loads = true;
    try {
      const answer = await fetch("tile-" + key + "?v=" + version);
      if (!answer.ok) throw new Error("tile " + answer.status);
      let picture = await createImageBitmap(await answer.blob());
      const levels = [picture, null, null, null];
      for (let i = 1; i <= level; i++) levels[i] = half(levels[i - 1], SIDE >> i);
      drop(tile);
      tile.levels = levels; tile.version = version;
      levels.forEach((p, i) => { if (p) bytes += size(i); });
      drop(tile, level);  // from far away the large pictures are not worth their memory
      fresh++;
    } catch (e) { tile.again = performance.now() + AGAIN; }
    loading--; tile.loads = false;
  }
  function picture(tile, level) {
    if (tile.levels[level]) return tile.levels[level];
    const best = finest(tile);
    if (best < 0 || best > level || made > 12) return best < 0 ? null : tile.levels[best];
    for (let i = best + 1; i <= level; i++) if (!tile.levels[i]) { tile.levels[i] = half(tile.levels[i - 1], SIDE >> i); bytes += size(i); made++; }
    return tile.levels[level];
  }
  function sweep() {
    if (bytes < KEEP) return;
    for (const [key, tile] of [...tiles].sort((a, b) => a[1].used - b[1].used)) {
      if (bytes < KEEP * 0.8 || tile.used >= frame - 2) return;
      if (!tile.loads) { drop(tile); tiles.delete(key); }
    }
  }
  /** Draw the ground of VIEW {dimension, type, layer, x, z, s: dots of the screen for a block}, whose middle is in the middle of W x H. */
  function ground(g, view, w, h) {
    const place = places.get(view.dimension), rows = place && place.tiles.get(view.type + "-" + (view.type === "cave" ? view.layer : 0));
    frame++; made = 0;
    if (!rows) return;
    const s = view.s, level = clamp(Math.floor(Math.log2(1 / s) + 0.001), 0, 3), ox = Math.round(w / 2 - view.x * s), oz = Math.round(h / 2 - view.z * s), wants = [];
    const x0 = Math.floor(-ox / s / SIDE), x1 = Math.floor((w - ox) / s / SIDE), z0 = Math.floor(-oz / s / SIDE), z1 = Math.floor((h - oz) / s / SIDE);
    const name = view.dimension + "-" + view.type + "-" + (view.type === "cave" ? view.layer : 0) + "-";
    g.imageSmoothingEnabled = s < 1;
    for (let rz = z0; rz <= z1; rz++) for (let rx = x0; rx <= x1; rx++) {
      const version = rows.get(rx + "-" + rz);
      if (version === undefined) continue;
      const key = name + rx + "-" + rz;
      let tile = tiles.get(key);
      if (!tile) tiles.set(key, tile = {levels: [null, null, null, null], version: null, again: 0, loads: false, used: 0});
      tile.used = frame;
      const best = finest(tile);
      if (!tile.loads && (tile.version !== version || best < 0 || best > level)) wants.push([Math.hypot((rx + 0.5) * SIDE - view.x,
        (rz + 0.5) * SIDE - view.z) + (best < 0 ? 0 : 1e6), key, tile, version]);
      const shown = picture(tile, level);
      if (!shown) continue;
      const left = Math.round(rx * SIDE * s) + ox, top = Math.round(rz * SIDE * s) + oz, right = Math.round((rx + 1) * SIDE * s) + ox,
        bottom = Math.round((rz + 1) * SIDE * s) + oz;
      g.drawImage(shown, left, top, right - left, bottom - top);
    }
    if (wants.length && loading < AT_ONCE) {
      const now = performance.now();
      wants.sort((a, b) => a[0] - b[0]);
      for (const [, key, tile, version] of wants) if (loading < AT_ONCE && tile.again < now) load(key, tile, version, level);
    }
    sweep();
    return wants.length;
  }
  function lines(g, view, w, h) {  // the chunks, and brighter the regions of 512 blocks
    const s = view.s, ox = Math.round(w / 2 - view.x * s), oz = Math.round(h / 2 - view.z * s), dot = Math.max(1, Math.round(ratio()));
    const strokes = (step, wide, ink) => {
      g.beginPath();
      for (let i = Math.ceil(-ox / s / step); i * step * s + ox < w; i++) g.rect(Math.round(i * step * s) + ox - (wide >> 1), 0, wide, h);
      for (let i = Math.ceil(-oz / s / step); i * step * s + oz < h; i++) g.rect(0, Math.round(i * step * s) + oz - (wide >> 1), w, wide);
      g.fillStyle = ink; g.fill();
    };
    if (16 * s >= 12 * ratio()) strokes(16, dot, view.type === "day" || view.type === "biome" || view.type === "topo" ? "#80808080" : "#8080804d");
    strokes(SIDE, dot, "#e8edff99");
  }
  function arrow(g, x, z, yaw, wide) {  // the pictures point to the south, as a player with the yaw 0 looks
    g.save(); g.translate(x, z); g.rotate(yaw * Math.PI / 180); g.imageSmoothingEnabled = true; g.imageSmoothingQuality = "high";
    g.drawImage(sprite("player-back", "#ffffff"), -wide / 2, -wide / 2, wide, wide);
    g.drawImage(sprite("player", INK.self), -wide / 2, -wide / 2, wide, wide);
    g.restore();
  }
  const free = (box, taken) => !taken.some(b => box[0] < b[2] && box[2] > b[0] && box[1] < b[3] && box[3] > b[1]);
  function name(g, text, ink, dot, x, y, taken, w, h, always) {  // a label over the point, unless it would lie on another one
    const picture = label(text, ink, dot), left = Math.round(clamp(x - picture.width / 2, 0, Math.max(0, w - picture.width))), top = Math.round(clamp(y, 0, h - picture.height));
    const box = [left, top, left + picture.width, top + picture.height];
    if (!always && !free(box, taken)) return;
    taken.push(box); g.drawImage(picture, left, top);
  }
  const short = text => text.length > 22 ? text.slice(0, 21) + "…" : text;

  // ---- The player, between the points of the track ----
  const me = {x: 0, y: 0, z: 0, yaw: 0, dimension: null, clip: null, at: 0, seen: -1e9, now: null, far: true};
  function follow() {  // true when there is a player to draw
    const now = performance.now(), m = moment(), passed = Math.min(200, now - me.at);
    me.at = now;
    if (!m || !Number.isFinite(m.x) || !Number.isFinite(m.z)) return me.now !== null && now - me.seen < 3000;  // the next film is loading
    const far = me.now === null || m.dimension !== me.dimension || Math.abs(m.x - me.x) + Math.abs(m.z - me.z) > 24, jump = far || m.clip !== me.clip;
    if (far) me.far = true;  // until the map has been chosen anew
    const k = jump ? 1 : 1 - Math.exp(-passed / 45), near = Math.abs(m.x - me.x) + Math.abs(m.z - me.z) < 0.01;
    me.x = near ? m.x : me.x + k * (m.x - me.x); me.z = near ? m.z : me.z + k * (m.z - me.z); me.y = Number.isFinite(m.y) ? m.y : me.y;
    me.yaw = Number.isFinite(m.yaw) ? me.yaw + k * turn(me.yaw, m.yaw) : me.yaw;
    Object.assign(me, {clip: m.clip, dimension: m.dimension, seen: now, now: m});
    return true;
  }

  // ---- Which map fits the moment ----
  const auto = {under: false, turns: 0, layer: 4};
  const covers = new Map();  // name of a tile -> how much of each 8 x 8 blocks there is land in that slice
  /** Which part of the ground around the player reaches into the slice N, 0 to 1, or null while that is not known. A slice is only transparent
      above the land, so this tells how high the land is without a list of heights. */
  function land(n) {
    const rows = places.get(me.dimension).tiles.get("cave-" + n), rx = Math.floor(me.x / SIDE), rz = Math.floor(me.z / SIDE), version = rows && rows.get(rx + "-" + rz);
    if (version === undefined) return 0;
    const key = me.dimension + "-cave-" + n + "-" + rx + "-" + rz;
    let cover = covers.get(key);
    if (!cover || cover.version !== version && !(cover.again > performance.now())) {
      if (!cover) covers.set(key, cover = {part: null});
      cover.version = version; if (covers.size > 40) covers.delete(covers.keys().next().value);
      fetch("tile-" + key + "?v=" + version).then(a => a.ok ? a.blob() : Promise.reject(new Error("tile " + a.status))).then(createImageBitmap).then(picture => {
        const c = make("canvas", {width: 64, height: 64}), g = c.getContext("2d", {willReadFrequently: true});
        g.drawImage(half(half(half(picture, 256), 128), 64), 0, 0); picture.close?.();
        const all = g.getImageData(0, 0, 64, 64).data; cover.part = Uint8Array.from({length: 4096}, (_, i) => all[4 * i + 3]);
      }).catch(() => { cover.version = -1; cover.again = performance.now() + AGAIN; });
    }
    if (!cover.part) return null;
    const x = Math.floor(me.x / 8) - 64 * rx, z = Math.floor(me.z / 8) - 64 * rz;
    let sum = 0, many = 0;
    for (let i = Math.max(0, x - 1); i <= Math.min(63, x + 1); i++) for (let k = Math.max(0, z - 1); k <= Math.min(63, z + 1); k++) { sum += cover.part[64 * k + i]; many++; }
    return sum / many / 255;
  }
  function below(m) {  // null when it cannot be told yet
    if (typeof m.under === "boolean") return m.under;
    if (Number.isFinite(m.surface)) return m.surface - me.y > (auto.under ? 3 : 8);
    if (me.dimension === 0 && me.y < (auto.under ? 57 : 52)) return true;  // the level of the sea is 63 there
    const part = land(Math.floor((me.y + 6) / 16) + 1);
    return part === null ? null : part > (auto.under ? 0.6 : 0.92);
  }
  /** The player is below ground when the server says so ("under", or "surface": the height of the land), or else when all the land around him
      reaches higher than the slice in which he is. Two limits and a short wait keep the map from changing at the mouth of a cave. */
  function automatic() {
    const place = places.get(me.dimension), m = me.now, now = performance.now();
    if (!place) return {type: "day", layer: 0};
    const moved = me.far;
    me.far = false;
    if (moved || me.y < 16 * auto.layer - 1.5 || me.y >= 16 * auto.layer + 17.5) auto.layer = clamp(Math.floor(me.y / 16), 0, 15);
    const cave = place.tiles.get("cave-" + auto.layer), there = cave && cave.has(Math.floor(me.x / SIDE) + "-" + Math.floor(me.z / SIDE));
    const roof = place.id === -1 || place.ceiling === true || !place.types.some(t => t !== "cave"), under = roof || Boolean(there) && (below(m) ?? (!moved && auto.under));
    if (under === auto.under) auto.turns = 0;
    else if (moved || auto.turns && now - auto.turns > 700) { auto.under = under; auto.turns = 0; }
    else auto.turns = auto.turns || now;
    if (auto.under && place.types.includes("cave")) return {type: "cave", layer: auto.layer};
    const night = ((m.time || 0) % 24000 + 24000) % 24000 >= 13800;
    return {type: night && place.types.includes("night") ? "night" : place.types.includes("day") ? "day" : place.types[0] || "day", layer: auto.layer};
  }
  function chosen() {
    const type = get("type"), place = places.get(me.dimension), fits = automatic();
    return type === "auto" || !TYPES[type] || place && !place.types.includes(type) ? fits : {type, layer: auto.layer};
  }

  // ---- The minimap ----
  const canvas = make("canvas"), g = canvas.getContext("2d");
  const touch = make("button", {type: "button", className: "jm-open", title: "Open the map (J)", ariaLabel: "Open the map", onclick: e => { e.stopPropagation(); open(); }});
  const nearer = make("div", {className: "jm-nearer"}, ...[["plus", "Zoom in", 2], ["minus", "Zoom out", 0.5]].map(([shape, title, by]) =>
    make("button", {type: "button", title, ariaLabel: title, onclick: e => { e.stopPropagation(); set("zoom",
      clamp(2 ** Math.round(Math.log2(get("zoom") * by)), 0.5, NEAR)); }}, icon(shape))));
  mini.classList.add("jm-mini"); mini.replaceChildren(canvas, touch, nearer);
  mini.addEventListener("keydown", e => { if (e.key === " " || e.key === "Enter") e.stopPropagation(); });
  const LOOK = ["on", "corner", "round", "size", "zoom", "opacity", "type", "showDimension", "showTime", "showCoordinates", "showBiome", "waypoints", "deaths", "grid"], look = {};
  let box = null, stale = true, painted = "", frameWorks = null;
  new ResizeObserver(() => { stale = true; }).observe(mini.parentElement || mini);
  addEventListener("resize", () => { stale = true; });

  function arrange() {  // sizes and places. Only when the picture or the settings have changed.
    const home = mini.parentElement || document.body, r = ratio(), wide = home.clientWidth, high = home.clientHeight, corner = get("corner");
    // On a phone the map is smaller and says less, so that the hotbar beside it keeps its size.
    const brief = high < 300, side = clamp(Math.round(get("size") / 100 * high), Math.min(brief ? 80 : 104, Math.round(high * 0.5)), Math.round(high * 0.8));
    const map = Math.round(side * r), text = dots(clamp(high * 0.024, 10.5, 22)), small = Math.max(1, text * 0.75), dot = Math.max(1, Math.round(map / 300)),
      edge = Math.max(9 * dot, Math.round(6 * small)), row = 11 * text;
    const above = get("showDimension") ? 1 : 0, below = (get("showTime") ? 1 : 0) + (get("showCoordinates") ? 1 : 0) + (get("showBiome") && !brief ? 1 : 0), extra = Math.min(map, Math.round(wide * r * 0.5) - map);
    const right = corner[1] !== "l", w = map + 2 * edge + Math.max(0, extra), h = map + 2 * edge + (above + below) * row;
    box = {map, text, small, dot, edge, row, w, h, right, x: right ? w - edge - map : edge, y: edge + above * row, r, brief}; said.key = "";
    canvas.width = w; canvas.height = h; canvas.style.width = w / r + "px"; canvas.style.height = h / r + "px";
    mini.style.width = (map + 2 * edge) / r + "px"; mini.style.height = h / r + "px"; mini.dataset.corner = corner; mini.dataset.round = get("round") ? "yes" : "";
    for (const e of [touch, nearer]) e.style.top = box.y / r + "px";
    touch.style.width = touch.style.height = map / r + "px"; touch.style.left = edge / r + "px";
    frameWorks = null; stale = false; painted = "";
  }
  function frames() {  // the frame with the four points of the compass, drawn once
    const {map, dot, edge} = box, all = map + 2 * edge, c = make("canvas", {width: all, height: all}), f = c.getContext("2d"), round = get("round");
    f.imageSmoothingEnabled = round;
    if (round) {
      f.strokeStyle = INK.frame; f.lineWidth = 4 * dot; f.beginPath(); f.arc(all / 2, all / 2, map / 2 + dot, 0, 7); f.stroke();
      if (images.get("frame-circle")) f.drawImage(images.get("frame-circle"), edge - 2 * dot, edge - 2 * dot, map + 4 * dot, map + 4 * dot);
    } else if (images.get("frame-square")) {  // corners of 8 pixels, and sides that are stretched
      const s = 8 * dot, a = edge - 4 * dot, at = [a, a + s, all - a - s], long = [s, all - 2 * a - 2 * s, s];
      for (let i = 0; i < 9; i++) if (i !== 4) f.drawImage(images.get("frame-square"), 8 * (i % 3), 8 * Math.floor(i / 3), 8, 8, at[i % 3], at[Math.floor(i / 3)],
        long[i % 3], long[Math.floor(i / 3)]);
    } else { f.strokeStyle = INK.frame; f.lineWidth = 4 * dot; f.strokeRect(edge - 2 * dot, edge - 2 * dot, map + 4 * dot, map + 4 * dot); }
    const half = Math.round(6 * box.small);
    f.font = em * box.small + "px " + FONT; f.textAlign = "center"; f.textBaseline = "alphabetic";
    for (const [n, x, y] of [["N", all / 2, edge], ["S", all / 2, all - edge], ["W", edge, all / 2], ["E", all - edge, all / 2]]) {
      const cx = Math.round(x), cy = Math.round(y);
      f.fillStyle = INK.frame; f.fillRect(cx - half, cy - half, 2 * half, 2 * half);
      f.fillStyle = INK.text; f.fillText(n, cx + (box.small >> 1), cy + Math.round(3.5 * box.small));
    }
    return c;
  }
  const naming = id => places.get(id)?.name || known.names?.[id] || NAMES[id] || "Dimension " + id;
  const marks = (dimension, clock = Infinity) => known.waypoints.filter(w => w.dimension === dimension && !(w.at > clock));
  function onFrame(x, y, map, round) {  // where the way from the middle to a place that is outside leaves the map
    const dx = x - map / 2, dy = y - map / 2, k = round ? map / 2 / Math.hypot(dx, dy) : map / 2 / Math.max(Math.abs(dx), Math.abs(dy));
    return [map / 2 + dx * k, map / 2 + dy * k];
  }
  function paint(view, words) {
    const {map, text, small, row, x, y, w, h, edge, dot} = box, round = get("round"), half = map / 2;
    g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, w, h);
    g.save(); g.translate(x, y); g.beginPath();
    if (round) g.arc(half, half, half, 0, 7); else g.rect(0, 0, map, map);
    g.clip();
    g.fillStyle = INK.ground; g.fillRect(0, 0, map, map);
    ground(g, view, map, map);
    if (get("grid")) lines(g, view, map, map);
    const alpha = get("opacity") > 1 ? get("opacity") / 100 : get("opacity");
    if (alpha < 1) { g.globalCompositeOperation = "destination-in"; g.fillStyle = "rgba(0,0,0," + alpha + ")"; g.fillRect(0, 0, map, map);
    g.globalCompositeOperation = "source-over"; }
    const ox = Math.round(half - view.x * view.s), oz = Math.round(half - view.z * view.s), wide = Math.round(clamp(map * 0.075, 14 * box.r, 26 * box.r)), taken = [], out = [];
    let death = null;
    for (const m of marks(view.dimension, me.now.clock)) {  // one that he set later is not shown yet
      const dead = m.kind === "death", px = spot(m.x) * view.s + ox, py = spot(m.z) * view.s + oz;
      if (!get(dead ? "deaths" : "waypoints")) continue;
      const inside = round ? Math.hypot(px - half, py - half) < half - wide / 3 : px > 0 && px < map && py > 0 && py < map;
      if (!inside) {  // of the deaths only the last one has a sign on the frame, or else the frame would be full of them
        if (dead) { if (!death || (m.at || 0) > (death[0].at || 0)) death = [m, px, py]; } else out.push([m, px, py]);
        continue;
      }
      g.imageSmoothingEnabled = true;
      g.drawImage(sprite(dead ? "waypoint-death" : "waypoint", m.ink), Math.round(px - wide / 2), Math.round(py - wide / 2), wide, wide);
      if (!dead) name(g, short(m.name), m.ink, small, px, py - wide / 2 - 11 * small - dot, taken, map, map);
    }
    g.fillStyle = INK.reticle;  // the cross of lines from the player to the frame
    const gap = Math.round(wide * 0.8), thick = Math.max(1, dot);
    g.fillRect(half - (thick >> 1), 0, thick, half - gap); g.fillRect(half - (thick >> 1), half + gap, thick, half - gap);
    g.fillRect(0, half - (thick >> 1), half - gap, thick); g.fillRect(half + gap, half - (thick >> 1), half - gap, thick);
    arrow(g, half, half, me.yaw, Math.round(wide * 1.9));
    g.restore();
    frameWorks = frameWorks || frames();
    g.drawImage(frameWorks, x - edge, y - edge);
    if (death) out.push(death);
    out.sort((a, b) => Math.hypot(a[1] - half, a[2] - half) - Math.hypot(b[1] - half, b[2] - half));
    g.save(); g.translate(x, y);
    out.forEach(([m, px, py], i) => {
      const [fx, fy] = onFrame(px, py, map, round), dots = Math.round(wide * 0.62);
      g.imageSmoothingEnabled = true; g.drawImage(sprite("waypoint-offscreen", m.ink), Math.round(fx - dots / 2), Math.round(fy - dots / 2), dots, dots);
      if (i > 3 || m.kind === "death") return;
      const picture = label(short(m.name), m.ink, small), down = fy > half;
      const lx = clamp(fx + (fx < half ? dots : -dots - picture.width) * (Math.abs(fx - half) > map * 0.4 ? 1 : 0) - (Math.abs(fx - half) > map * 0.4 ? 0 : picture.width / 2), 2, map - picture.width - 2);
      name(g, short(m.name), m.ink, small, lx + picture.width / 2, Math.abs(fy - half) > map * 0.4 ? (down ? fy - dots - picture.height : fy + dots) : fy - picture.height / 2, taken, map, map);
    });
    g.restore();
    let line = y - edge - row * (words.above.length ? 1 : 0);
    const write = (list, from) => list.forEach(([words, ink], i) => {
      const picture = label(words, ink, text);  // in the middle of the map, and away from the edge of the picture when it is longer
      const left = picture.width <= map + 2 * edge ? x + (map - picture.width) / 2 : box.right ? w - picture.width : 0;
      g.drawImage(picture, Math.round(left), from + i * row);
    });
    write(words.above, line); write(words.below, y + map + edge);
  }
  let wasOn = null;
  const none = {above: [], below: []};
  let said = {key: "", words: none};
  function words() {  // the lines over and under the map
    const m = me.now, x = Math.floor(m.x), y = Math.floor(m.y), z = Math.floor(m.z), biome = m.biome || "";
    const key = me.dimension + "/" + m.dimensionName + "/" + x + "/" + y + "/" + z + "/" + Math.floor((m.time || 0) / 20) + "/" + m.day + "/" + biome + "/" + fresh + "/" + get("showDimension") + get("showTime") + get("showCoordinates") + get("showBiome");
    if (said.key === key) return said;
    const [day, word] = clocks(m.time || 0, m.day);
    said = {key, words: {above: get("showDimension") ? [[m.dimensionName || naming(me.dimension), INK.text]] : [],
      below: [...(get("showTime") && Number.isFinite(m.time) ? [[box.brief ? day : day + ", " + word, INK.text]] : []),
        ...(get("showCoordinates") ? [[box.brief ? x + ", " + y + ", " + z : "x: " + x + ", z: " + z + " (y: " + y + ")", INK.text]] : []),
        ...(get("showBiome") && biome && !box.brief ? [[biome, INK.text]] : [])]}};
    return said;
  }
  function draw() {
    if (full.open) return;
    for (const key of LOOK) { const v = get(key); if (look[key] !== v) { look[key] = v; stale = true; } }
    if (performance.now() - asked > EVERY && look.on && !document.hidden) ask();
    const on = Boolean(look.on) && follow() && places.size > 0;
    if (on !== wasOn) { wasOn = on; mini.hidden = !on; stale = true; }
    if (!on) return;
    if (stale) arrange();
    const s = Math.max(1 / 8, clamp(look.zoom || 2, 0.25, NEAR) * box.r), {type, layer} = chosen(), view = {dimension: me.dimension, type, layer, x: me.x, z: me.z, s},
      texts = words();
    const key = Math.round(me.x * s) + "/" + Math.round(me.z * s) + "/" + Math.round(me.yaw / 1.5) + "/" + type + layer + "/" + fresh + texts.key;
    if (painted === key) return;
    painted = key; paint(view, texts.words);
    const kind = type === "cave" ? "cave " + layer : type;
    if (mini.dataset.kind !== kind) mini.dataset.kind = kind;
  }

  // ---- The full-screen map ----
  const screen = fullscreen();
  function open() { if (!full.open) screen.open(); }
  function close() { if (full.open) full.close(); }
  function refresh() { stale = true; fresh++; asked = -1e9; if (full.open) ask(); }
  return {draw, open, close, refresh};

  function fullscreen() {
    const view = {dimension: 0, type: "day", layer: 4, x: 0, z: 0, zoom: 2}, shows = {grid: null, waypoints: null, deaths: null, claims: null, list: false};
    let follows = true, level = true, back = null, last = 0, drawn = "", w = 0, h = 0, glide = null, speed = null, wheel = null, pick = null, point = null, over = null,
      told = "", listed = "";
    const calm = matchMedia("(prefers-reduced-motion: reduce)");
    const wants = key => shows[key] ?? get("full" + key[0].toUpperCase() + key.slice(1)) ?? (key === "claims" ? false : get(key));
    const button = (shape, text, title, onclick, className = "") => make("button", {type: "button", title, ariaLabel: title, onclick, className: "jm-button " + className},
      icon(shape), ...(text ? [make("span", {textContent: text})] : []));
    const ground2 = make("canvas"), c = ground2.getContext("2d", {alpha: false});
    const world = make("div", {className: "jm-world", tabIndex: 0, autofocus: true, ariaLabel: "Map. Drag it, or use the arrow keys, plus and minus."}, ground2);
    world.setAttribute("role", "application");
    const dimensions = make("select", {className: "jm-select", ariaLabel: "Dimension", onchange: () => visit(Number(dimensions.value))});
    const types = make("div", {className: "jm-bar jm-types", role: "group", ariaLabel: "Kind of map"},
      ...Object.entries({day: "day", night: "night", topo: "topo", biome: "biome", cave: "caves"}).map(([type, shape]) => {
      const b = button(shape, type === "topo" ? "Topo" : TYPES[type], TYPES[type], () => kind(type)); b.dataset.type = type; return b;
    }));
    const slice = make("input", {type: "range", min: 0, max: 15, step: 1, ariaLabel: "Slice of the caves",
      oninput: () => { level = false; view.layer = levels()[Number(slice.value)] ?? view.layer; sync(); }});
    const range = make("output"), same = make("button", {type: "button", className: "jm-word", textContent: "Player's level",
      title: "Show the slice in which the player is", onclick: () => { level = !level; sync(); }});
    const depth = make("div", {className: "jm-bar jm-depth", hidden: true}, range, slice, same);
    const toggles = make("div", {className: "jm-bar jm-side jm-toggles", role: "group", ariaLabel: "What the map shows"},
      ...[["grid", "grid", "Grid of chunks and regions (G)"], ["waypoints", "waypoints", "Waypoints"], ["death", "deaths", "Deaths"],
      ["claims", "claims", "Claimed and loaded chunks"]].map(([shape, key, title]) => { const b = button(shape, "", title,
        () => { shows[key] = !wants(key); set("full" + key[0].toUpperCase() + key.slice(1), shows[key]); sync(); }, "jm-toggle"); b.dataset.shows = key; return b; }));
    const chase = button("follow", "", "Follow the player (F)", () => { if (follows) { follows = false; sync(); } else chaseNow(); });
    const moves = make("div", {className: "jm-bar jm-side jm-moves", role: "group", ariaLabel: "Move the map"}, button("zoomin", "", "Zoom in (+)", () => step(2)),
      button("zoomout", "", "Zoom out (-)", () => step(0.5)), chase);
    const lists = button("layers", "Places", "List of the waypoints and deaths", () => { shows.list = !shows.list; sync(); }, "jm-lists");
    const status = make("p", {className: "jm-status"}), notice = make("p", {className: "jm-notice", role: "status", hidden: true}),
      grows = make("p", {className: "jm-legend", hidden: true}), legend = make("p", {className: "jm-legend", hidden: true}, make("i"), "Claimed",
      make("i", {className: "jm-loaded"}), "Claimed and loaded");
    const search = make("input", {type: "search", className: "jm-search", placeholder: "Search a place", ariaLabel: "Search a place", oninput: () => list(true)}),
      rows = make("div", {className: "jm-rows"});
    const foot = make("footer", {className: "jm-foot"}, grows, legend, status), aside = make("aside", {className: "jm-list", hidden: true, ariaLabel: "Places"}, search, rows);
    full.classList.add("jm"); full.setAttribute("aria-label", "Map");
    full.replaceChildren(world, make("header", {className: "jm-head"}, make("div", {className: "jm-bar jm-where"}, dimensions), types,
      make("div", {className: "jm-bar jm-right"}, lists, button("close", "", "Close (Esc)", () => close()))),
      depth, moves, toggles, aside, foot, notice);
    new ResizeObserver(() => full.style.setProperty("--foot", foot.offsetHeight + "px")).observe(foot);  // the buttons of a phone stand above it

    const levels = () => places.get(view.dimension)?.layers || [];
    const middle = () => { const b = places.get(view.dimension)?.bounds, m = known.waypoints.filter(m => m.dimension === view.dimension).pop(); return b ? [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2] : m ? [m.x, m.z] : [0, 0]; };
    const here = () => me.now !== null && me.dimension === view.dimension;
    const toBlock = (px, py) => [view.x + (px - w / 2) / view.zoom, view.z + (py - h / 2) / view.zoom];

    // ---- What the viewer does ----
    function kind(type) {
      const place = places.get(view.dimension);
      if (place && !place.types.includes(type)) return;
      view.type = type;
      if (type === "cave") settle();
      sync();
    }
    function settle() {  // a slice that exists
      const all = levels();
      if (level && here()) view.layer = auto.layer;
      if (all.length && !all.includes(view.layer)) view.layer = all.reduce((a, b) => Math.abs(b - view.layer) < Math.abs(a - view.layer) ? b : a);
    }
    function deeper(by) {
      const all = levels(), i = clamp(all.indexOf(view.layer) + by, 0, all.length - 1);
      if (view.type !== "cave" || !all.length) return;
      level = false; view.layer = all[i]; sync();
    }
    function visit(id) {
      view.dimension = id; dimensions.value = id; pick = point = over = null;
      const place = places.get(id);
      if (place && !place.types.includes(view.type)) view.type = place.types.includes("day") ? "day" : place.types[0] || "day";
      follows = me.dimension === id && me.now !== null;
      [view.x, view.z] = follows ? [me.x, me.z] : middle();
      settle(); glide = speed = wheel = null; sync();
    }
    function chaseNow() {
      if (!me.now) return;
      if (me.dimension !== view.dimension) return visit(me.dimension);
      const far = Math.hypot(me.x - view.x, me.z - view.z) * view.zoom;
      follows = true; speed = wheel = null; glide = far > 4 ? {from: [view.x, view.z], to: null, at: performance.now(), ms: calm.matches || far > 3 * w ? 0 : 350} : null;
      level = true; settle(); sync();
    }
    function goTo(m) {
      if (m.dimension !== view.dimension) { visit(m.dimension); view.x = m.x; view.z = m.z; }
      follows = false; speed = wheel = null; pick = m; point = over = null;
      if (m.kind !== "death") shows.waypoints = true; else shows.deaths = true;
      const far = Math.hypot(m.x - view.x, m.z - view.z) * view.zoom;
      glide = {from: [view.x, view.z], to: [spot(m.x), spot(m.z)], at: performance.now(), ms: calm.matches || far > 4 * w ? 0 : 450};
      if (view.zoom < 1) wheel = {zoom: 1, px: w / 2, py: h / 2};
      if (matchMedia("(max-width: 759px)").matches) shows.list = false;
      sync();
    }
    function zoomTo(zoom, px = w / 2, py = h / 2, now = false) {  // the block under the pointer stays there
      zoom = clamp(zoom, FAR, NEAR);
      if (follows) { px = w / 2; py = h / 2; }
      if (now) { const [x, z] = toBlock(px, py); view.zoom = zoom; view.x = x - (px - w / 2) / zoom; view.z = z - (py - h / 2) / zoom; wheel = null; } else wheel = {zoom, px, py};
    }
    const step = by => zoomTo(2 ** Math.round(Math.log2((wheel ? wheel.zoom : view.zoom) * by)));

    // ---- Pointer, wheel and keys ----
    const fingers = new Map();
    let moved = 0, pinch = null, tapped = {at: 0, x: 0, y: 0}, trail = [];
    const under = e => { const b = ground2.getBoundingClientRect(); return [e.clientX - b.left, e.clientY - b.top]; };
    world.addEventListener("pointerdown", e => {
      if (e.button) return;
      try { world.setPointerCapture(e.pointerId); } catch (x) { /* it is already gone */ }
      fingers.set(e.pointerId, under(e)); speed = glide = null; trail = [];
      if (fingers.size === 1) moved = 0;
      if (fingers.size === 2) { const [a, b] = [...fingers.values()]; pinch = {far: Math.hypot(a[0] - b[0], a[1] - b[1]) || 1, zoom: view.zoom,
        mid: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]}; moved = 99; }
    });
    world.addEventListener("pointermove", e => {
      const [x, y] = under(e), old = fingers.get(e.pointerId);
      if (!old) { if (e.pointerType === "mouse") { point = toBlock(x, y); over = near(x, y); world.classList.toggle("jm-over", Boolean(over)); } return; }
      fingers.set(e.pointerId, [x, y]);
      if (fingers.size === 1) {
        moved += Math.abs(x - old[0]) + Math.abs(y - old[1]);
        if (moved < (e.pointerType === "mouse" ? 4 : 9)) return;
        if (follows) { follows = false; sync(); }
        wheel = null; view.x -= (x - old[0]) / view.zoom; view.z -= (y - old[1]) / view.zoom; keepIn();
        trail.push([performance.now(), x, y]); if (trail.length > 6) trail.shift();
        world.classList.add("jm-drags");
      } else if (fingers.size === 2 && pinch) {
        const [a, b] = [...fingers.values()], far = Math.hypot(a[0] - b[0], a[1] - b[1]), mid = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
        if (!follows) { view.x -= (mid[0] - pinch.mid[0]) / view.zoom; view.z -= (mid[1] - pinch.mid[1]) / view.zoom; }
        pinch.mid = mid; zoomTo(pinch.zoom * far / pinch.far, mid[0], mid[1], true); keepIn();
      }
    });
    const lift = e => {
      if (!fingers.delete(e.pointerId)) return;
      world.classList.remove("jm-drags"); pinch = null;
      if (fingers.size) { trail = []; return; }
      const now = performance.now(), [x, y] = under(e);
      if (e.type === "pointercancel") return;
      if (moved < 9 && trail.length === 0) {
        if (now - tapped.at < 320 && Math.hypot(x - tapped.x, y - tapped.y) < 30) { tapped.at = 0; return zoomTo((wheel ? wheel.zoom : view.zoom) * 2, x, y); }
        tapped = {at: now, x, y}; pick = near(x, y); point = pick ? null : toBlock(x, y); if (shows.list) list(); return;
      }
      const first = trail[0], end = trail[trail.length - 1];
      if (first && now - end[0] < 60 && end[0] > first[0]) speed = [(end[1] - first[1]) / (end[0] - first[0]), (end[2] - first[2]) / (end[0] - first[0])];
    };
    world.addEventListener("pointerup", lift); world.addEventListener("pointercancel", lift);
    world.addEventListener("pointerleave", e => { if (e.pointerType === "mouse" && !fingers.size) point = over = null; });
    world.addEventListener("wheel", e => {
      e.preventDefault();
      const [x, y] = under(e), by = e.deltaY * (e.deltaMode === 1 ? 33 : e.deltaMode === 2 ? 300 : 1);
      zoomTo((wheel ? wheel.zoom : view.zoom) * 2 ** clamp(-by / (e.ctrlKey ? 90 : 200), -1, 1), x, y);
    }, {passive: false});
    for (const name of ["gesturestart", "gesturechange"]) full.addEventListener(name, e => e.preventDefault());
    const pan = (x, z) => { follows = false; speed = null; glide = {from: [view.x, view.z], to: [(glide && glide.to ? glide.to[0] : view.x) + x,
      (glide && glide.to ? glide.to[1] : view.z) + z], at: performance.now(), ms: 160}; sync(); };
    full.addEventListener("keydown", e => {
      e.stopPropagation();  // the keys of the video are not for the map
      if (e.ctrlKey || e.metaKey || e.altKey || e.target === search || e.target === dimensions || e.target === slice && e.key.startsWith("Arrow")) return;
      const far = Math.max(16, 110 / view.zoom), keys = {ArrowLeft: () => pan(-far, 0), ArrowRight: () => pan(far, 0), ArrowUp: () => pan(0, -far),
        ArrowDown: () => pan(0, far), a: () => pan(-far, 0), d: () => pan(far, 0), w: () => pan(0, -far), s: () => pan(0, far),
        "+": () => step(2), "=": () => step(2), "-": () => step(0.5), f: chaseNow, Home: chaseNow, g: () => toggles.children[0].click(), j: close, PageUp: () => deeper(1),
          PageDown: () => deeper(-1)};
      const act = keys[e.key.length === 1 ? e.key.toLowerCase() : e.key] || (/^[1-5]$/.test(e.key) && (() => kind(Object.keys(TYPES)[e.key - 1])));
      if (act) { e.preventDefault(); act(); }
    });
    full.addEventListener("close", () => { back?.isConnected && back.focus({preventScroll: true}); back = null; stale = true; fingers.clear(); });
    function keepIn() {  // the map does not get lost in the dark
      const b = places.get(view.dimension)?.bounds;
      if (b) { view.x = clamp(view.x, b[0] - 200, b[2] + 200); view.z = clamp(view.z, b[1] - 200, b[3] + 200); }
    }
    function near(px, py) {  // the waypoint under the pointer
      let best = null, least = 15;
      for (const m of shown()) { const d = Math.hypot((spot(m.x) - view.x) * view.zoom + w / 2 - px, (spot(m.z) - view.z) * view.zoom + h / 2 - py);
      if (d < least) { least = d; best = m; } }
      return best;
    }
    const shown = () => marks(view.dimension).filter(m => wants(m.kind === "death" ? "deaths" : "waypoints"));

    // ---- What the buttons show ----
    function sync() {
      const place = places.get(view.dimension);
      for (const b of types.children) { b.setAttribute("aria-pressed", b.dataset.type === view.type); b.disabled = Boolean(place) && !place.types.includes(b.dataset.type); }
      for (const b of toggles.children) { b.setAttribute("aria-pressed", Boolean(wants(b.dataset.shows)));
      if (b.dataset.shows === "claims") b.hidden = !(known.claims && known.claims.length); }
      chase.setAttribute("aria-pressed", follows); lists.setAttribute("aria-pressed", shows.list); same.setAttribute("aria-pressed", level);
      const all = levels(), i = Math.max(0, all.indexOf(view.layer));
      depth.hidden = view.type !== "cave"; slice.max = Math.max(0, all.length - 1); slice.value = i; slice.disabled = all.length < 2;
      slice.style.setProperty("--done", all.length > 1 ? 100 * i / (all.length - 1) + "%" : "100%"); range.textContent = "y " + 16 * view.layer + " to " + (16 * view.layer + 15);
      slice.setAttribute("aria-valuetext", range.textContent);
      legend.hidden = !wants("claims") || !(known.claims || []).some(k => k.dimension === view.dimension);
      full.classList.toggle("jm-listed", shows.list); aside.hidden = !shows.list;
      if (shows.list) list();
      drawn = "";
    }
    function news() {
      if (pick) pick = known.waypoints.find(m => m.name === pick.name && m.at === pick.at && m.x === pick.x && m.z === pick.z) || null;
      over = null;
      const all = [...new Set([...places.keys(), ...known.waypoints.map(m => m.dimension)])], names = all.map(id => id + naming(id)).join("/");  // a death can be where no map is yet
      if (dimensions.dataset.names !== names) { dimensions.dataset.names = names;
      dimensions.replaceChildren(...all.map(id => make("option", {value: id, textContent: naming(id)}))); }
      if (places.size && !all.includes(view.dimension)) visit(places.has(me.dimension) ? me.dimension : [...places.keys()][0]);
      dimensions.value = view.dimension; sync();
      const [read, whole] = known.progress || [1, 1];  // the server reads the recording from its end to its beginning
      grows.hidden = !places.size || read >= whole; grows.textContent = "The map is still being drawn, " + Math.floor(100 * read / whole) + " % so far";
    }
    const day = at => new Date(at * 1000).toLocaleString("en", {month: "short", day: "numeric", hour: "numeric", minute: "2-digit"});
    function list(typed) {
      const word = search.value.trim().toLowerCase(), key = [word, me.dimension, view.dimension, pick ? pick.name + pick.at : "", marked].join("/");
      // not where the player is: the rows must not run away
      if (key === listed && !typed) return;
      listed = key;
      const away = m => me.now && m.dimension === me.dimension ? Math.hypot(m.x - me.x, m.z - me.z) : null, order = m => away(m) ?? 1e9;
      const row = m => {
        const mark = make("canvas", {width: 32, height: 32}), far = away(m);
        mark.getContext("2d").drawImage(sprite(m.kind === "death" ? "waypoint-death" : "waypoint", m.ink), 0, 0, 32, 32);
        const b = make("button", {type: "button", onclick: () => goTo(m)}, mark, make("b", {textContent: m.name || (m.kind === "death" ? "Death" : "Waypoint")}),
          make("span", {textContent: Math.floor(m.x) + ", " + Math.floor(m.z) + (Number.isFinite(m.y) ? " (y: " + Math.floor(m.y) + ")" : "") + (m.dimension === view.dimension ? "" : ", " + naming(m.dimension))}),
          ...(m.cause ? [make("em", {textContent: m.cause})] : []), make("small",
            {textContent: m.kind === "death" && m.at ? day(m.at) : far === null ? "" : far < 1000 ? Math.round(far) + " m" : (far / 1000).toFixed(1) + " km"}));
        b.setAttribute("aria-current", m === pick);
        return b;
      };
      const fits = known.waypoints.filter(m => !word || ((m.name || "") + " " + (m.cause || "")).toLowerCase().includes(word));
      const homes = fits.filter(m => m.kind === "home"), spots = fits.filter(m => m.kind !== "home" && m.kind !== "death").sort((a, b) => order(a) - order(b)),
        dead = fits.filter(m => m.kind === "death").sort((a, b) => (b.at || 0) - (a.at || 0));
      const at = rows.scrollTop;
      rows.replaceChildren(...[["Waypoints", [...homes, ...spots]], ["Deaths", dead]].flatMap(([title, all]) => all.length ? [make("h3",
        {textContent: title + " (" + all.length + ")"}), ...all.map(row)] : []),
        ...(fits.length ? [] : [make("p", {textContent: word ? "No place has this name." : "There are no waypoints yet."})]));
      rows.scrollTop = at;
    }
    function tell() {  // the place under the pointer, or else the chosen one, or else the player
      const w = over || (point ? null : pick), [x, z] = (w ? [w.x, w.z] : point || [me.x, me.z]).map(Math.floor), r = n => Math.floor(n / SIDE), k = n => Math.floor(n / 16);
      const who = w ? (w.name || "Death") + (w.kind === "death" && w.at ? ", " + day(w.at) : "") + (w.cause ? ", " + w.cause : "") : point ? "" : here() ? "Player" : "",
        y = w ? Math.floor(w.y) : point ? null : Math.floor(me.y);
      const text = !who && !point ? "" : (who ? who + "  " : "") + "x: " + x + ", z: " + z + (Number.isFinite(y) ? " (y: " + y + ")" : "") + "\nChunk " + k(x) + ", " + k(z) + "  Region " + r(x) + ", " + r(z)
        + (!w && !point && me.now.biome ? "  " + me.now.biome : "");
      if (text !== told) { told = text; const [a, b = ""] = text.split("\n"); status.replaceChildren(make("span", {textContent: a}), make("span", {textContent: b}));
      status.hidden = !text; }
      const problem = !places.size ? trouble || "The map is being drawn. It will be here in a moment." : !places.get(view.dimension)?.types.length ? "Nothing of this dimension is known yet" : "";
      if (notice.textContent !== problem) { notice.textContent = problem; notice.hidden = !problem; }
    }

    // ---- Each picture ----
    function claims(s, ox, oz) {
      const mine = (known.claims || []).filter(k => k.dimension === view.dimension), all = new Map(mine.map(k => [k.cx + "/" + k.cz, k])),
        dot = Math.max(1, Math.round(1.5 * ratio()));
      for (const k of mine) {
        const l = Math.round(k.cx * 16 * s) + ox, t = Math.round(k.cz * 16 * s) + oz, r = Math.round((k.cx + 1) * 16 * s) + ox, b = Math.round((k.cz + 1) * 16 * s) + oz;
        if (r < 0 || b < 0 || l > ground2.width || t > ground2.height) continue;
        c.fillStyle = k.loaded ? "#ffb03a57" : "#3fb4ff47"; c.fillRect(l, t, r - l, b - t);
        c.fillStyle = k.loaded ? "#ffc15e" : "#69c6ff";  // a line only where the area ends
        const other = (x, z) => { const n = all.get(x + "/" + z); return !n || Boolean(n.loaded) !== Boolean(k.loaded); };
        if (other(k.cx, k.cz - 1)) c.fillRect(l, t, r - l, dot);
        if (other(k.cx, k.cz + 1)) c.fillRect(l, b - dot, r - l, dot);
        if (other(k.cx - 1, k.cz)) c.fillRect(l, t, dot, b - t);
        if (other(k.cx + 1, k.cz)) c.fillRect(r - dot, t, dot, b - t);
      }
    }
    function move(now, passed) {
      if (follows && here()) {
        if (glide) {
          const k = glide.ms ? clamp((now - glide.at) / glide.ms, 0, 1) : 1, e = 1 - (1 - k) ** 3;
          view.x = glide.from[0] + e * (me.x - glide.from[0]); view.z = glide.from[1] + e * (me.z - glide.from[1]);
          if (k === 1) glide = null;
        } else { view.x = me.x; view.z = me.z; }
      } else if (glide && glide.to) {
        const k = glide.ms ? clamp((now - glide.at) / glide.ms, 0, 1) : 1, e = 1 - (1 - k) ** 3;
        view.x = glide.from[0] + e * (glide.to[0] - glide.from[0]); view.z = glide.from[1] + e * (glide.to[1] - glide.from[1]); keepIn();
        if (k === 1) glide = null;
      } else if (speed) {
        view.x -= speed[0] * passed / view.zoom; view.z -= speed[1] * passed / view.zoom; keepIn();
        const k = Math.exp(-passed / 220); speed = Math.hypot(...speed) * k < 0.02 ? null : speed.map(v => v * k);
      }
      if (wheel) {
        const {zoom, px, py} = wheel, apart = Math.log2(zoom / view.zoom), next = Math.abs(apart) < 0.01 ? zoom : view.zoom * 2 ** (apart * (1 - Math.exp(-passed / 55)));
        zoomTo(next, px, py, true);
        if (next !== zoom) wheel = {zoom, px, py};
        if (!follows && !glide) keepIn();
      }
    }
    function tick() {
      if (!full.open) return;
      requestAnimationFrame(tick);
      const now = performance.now(), passed = Math.min(100, now - last), before = me.dimension;
      last = now;
      if (now - asked > EVERY && !document.hidden) ask();
      follow();
      if (follows && me.now && before !== me.dimension && places.has(me.dimension)) { visit(me.dimension); dimensions.value = me.dimension; }
      if (here()) { const was = auto.layer; automatic(); if (level && view.type === "cave" && (was !== auto.layer || view.layer !== auto.layer)) { const old = view.layer; settle(); if (old !== view.layer) sync(); } }
      move(now, passed);
      const r = ratio();
      if (ground2.width !== Math.round(w * r) || ground2.height !== Math.round(h * r)) { ground2.width = Math.round(w * r); ground2.height = Math.round(h * r); drawn = ""; }
      const s = view.zoom * r, key = [Math.round(view.x * s), Math.round(view.z * s), view.zoom, view.dimension, view.type, view.layer, fresh,
        here() ? Math.round(me.x * s) + "/" + Math.round(me.z * s) + "/" + Math.round(me.yaw) : "", pick ? pick.x + "/" + pick.z : "", over ? over.x + "/" + over.z : "",
        point ? Math.floor(point[0]) + "/" + Math.floor(point[1]) : ""].join(",");
      if (key === drawn) return;
      drawn = key; paintAll(s, r); tell();
      if (shows.list) list();
    }
    function paintAll(s, r) {
      const W = ground2.width, H = ground2.height, sight = {dimension: view.dimension, type: view.type, layer: view.layer, x: view.x, z: view.z, s};
      const ox = Math.round(W / 2 - view.x * s), oz = Math.round(H / 2 - view.z * s);
      c.fillStyle = INK.ground; c.fillRect(0, 0, W, H);
      ground(c, sight, W, H);
      if (wants("grid")) lines(c, sight, W, H);
      if (wants("claims")) claims(s, ox, oz);
      const block = over ? null : point;
      if (block && s >= 2) {  // the block under the pointer has a frame, as in the game
        const l = Math.round(Math.floor(block[0]) * s) + ox, t = Math.round(Math.floor(block[1]) * s) + oz, side = Math.round(s), dot = Math.max(1, Math.round(r));
        c.strokeStyle = "#fff"; c.lineWidth = dot; c.strokeRect(l - dot / 2, t - dot / 2, side + dot, side + dot);
      }
      const wide = Math.round(20 * r), size = dots(16), taken = [], all = shown().map(m => [m, spot(m.x) * s + ox,
        spot(m.z) * s + oz]).filter(([, x, y]) => x > -99 && y > -50 && x < W + 99 && y < H + 50);
      const rank = m => m === over ? -1 : m === pick ? 0 : m.kind === "home" ? 1 : m.kind === "death" ? 3 : 2;
      all.sort((a, b) => rank(b[0]) - rank(a[0]));  // the important ones lie on top
      c.imageSmoothingEnabled = true;
      for (const [m, x, y] of all) c.drawImage(sprite(m.kind === "death" ? "waypoint-death" : "waypoint", m.ink), Math.round(x - wide / 2), Math.round(y - wide / 2), wide, wide);
      if (here()) arrow(c, me.x * s + ox, me.z * s + oz, me.yaw, Math.round(34 * r));
      for (const [m, x, y] of all.reverse()) {
        if (m === pick) { c.strokeStyle = "#fff"; c.lineWidth = 2 * r; c.beginPath(); c.arc(x, y, wide * 0.85, 0, 7); c.stroke(); }
        if (m.kind !== "death" || m === pick || m === over) name(c, m === over || m === pick ? m.name || "Death" : short(m.name), m.ink, size, x,
          y - wide / 2 - 11 * size - 2 * r, taken, W, H, m === pick || m === over);
      }
    }
    new ResizeObserver(() => { w = world.clientWidth; h = world.clientHeight; drawn = ""; }).observe(world);
    return {news, open() {
      back = document.activeElement; follow();
      const fits = me.now ? chosen() : {type: "day", layer: 4};
      Object.assign(view, {dimension: me.now ? me.dimension : places.keys().next().value ?? 0, type: fits.type, layer: fits.layer, x: me.x, z: me.z,
        zoom: clamp(get("zoom") || 2, 0.5, 4)});
      follows = me.now !== null; level = true; glide = speed = wheel = pick = point = over = null; shows.list = false; told = "-"; listed = ""; search.value = "";
      if (!follows) [view.x, view.z] = middle();
      full.showModal(); w = world.clientWidth; h = world.clientHeight; last = performance.now(); dress(full); news(); settle(); sync(); world.focus({preventScroll: true});
      ask(); requestAnimationFrame(tick);
    }};
  }
}
