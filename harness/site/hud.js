// What the game itself draws over the picture: hotbar, hearts, armor, food, air, experience, effects, boss bars and chat. The positions and the
// textures are those of GuiIngameForge of Minecraft 1.12.2, in units of the GUI scale, counted from the lower edge as there. All is drawn on
// canvases with whole pixels of the screen for each unit, so that it stays sharp. Whatever the recording does not tell is left out.
const make = (tag, props = {}, ...inside) => { const e = Object.assign(document.createElement(tag), props); e.append(...inside); return e; };
export const last = (rows, t) => { let i = rows.length - 1; while (i > 0 && rows[i][0] > t + 0.001) i--; return i; };
const now = (rows, t) => { const i = rows ? last(rows, t) : -1; return i >= 0 && rows[i][0] <= t + 0.001 ? rows[i] : null; };  // the row of this moment
export const FONT = '"Minecraft Game", Ubuntu, sans-serif';
const WIDE = 400;  // units of the GUI scale in the width of the picture at 100 %
const MIDDLE = 123, TOTAL = 2 * MIDDLE;  // units: half of the hotbar, the slot of the other hand and a gap
const LONGEST = 450;  // pixels of the page that the sign of a pause needs in one line
const NAMED = 2, SPOKEN = 10, SAID = 3;  // seconds for which the name of the held item and a line of the chat stay, and what the game says above the hotbar
const COLORS = ["pink", "blue", "red", "green", "yellow", "purple", "white"];  // of the boss bars, in the order of bars.png
const PLAIN = {pink: "#ec00b8", blue: "#00b7ec", red: "#ec3500", green: "#1dec00", yellow: "#e9ec00", purple: "#7b00ec", white: "#ececec"};
const ROMAN = ["", "", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"];
const half = (value, i) => value > 2 * i + 1 ? 2 : value === 2 * i + 1 ? 1 : 0;  // the icon number I of a row: whole, half or empty
export const span = s => s >= 3600 ? Math.floor(s / 3600) + "h" : s >= 600 ? Math.floor(s / 60) + "m" : Math.floor(s / 60) + ":" + String(Math.floor(s % 60)).padStart(2, "0");

let em = 10;  // font size for each unit: a capital letter of the game is 7 units high, whatever the measures of the font file are
export async function readFont() {
  try { await document.fonts.load("80px " + FONT, "Hello"); } catch (e) { /* the page's own font takes its place */ }
  const g = make("canvas").getContext("2d");
  g.font = "700px " + FONT;
  em = 7 * 700 / (g.measureText("H").actualBoundingBoxAscent || 500);
  document.documentElement.style.setProperty("--em", em);
}

const pictures = new Map();
/** A texture of the game, null until it is here and for ever when the server has none. */
export function texture(name, then) {
  if (!pictures.has(name)) {
    const img = new Image(), entry = {img, good: false, waits: []};
    pictures.set(name, entry);
    img.onload = () => { entry.good = true; for (const f of entry.waits.splice(0)) f(); };
    img.onerror = () => { entry.waits = []; };
    img.src = "icon-" + name;
    if (pictures.size > 600) pictures.delete(pictures.keys().next().value);
  }
  const entry = pictures.get(name);
  if (!entry.good && then) entry.waits.push(then);
  return entry.good ? entry.img : null;
}

/** AppleSkin's outline of the food that is saturated: the white edge that icons.png has for a blinking icon, in yellow. */
let gold = null;
function outline(icons) {
  if (gold) return gold;
  gold = make("canvas", {width: 9, height: 9});
  const g = gold.getContext("2d");
  g.drawImage(icons, 25, 27, 9, 9, 0, 0, 9, 9);
  const all = g.getImageData(0, 0, 9, 9), d = all.data;
  for (let i = 0; i < d.length; i += 4) { const edge = d[i + 3] > 0 && d[i] > 200; d.set(edge ? [255, 204, 26, 255] : [0, 0, 0, 0], i); }
  g.putImageData(all, 0, 0);
  return gold;
}

/** ROOT lies over the picture. WANT are the settings, MINI is the small map, which has its corner for itself, and PAUSE the sign at the top. */
export function createHud({root, want, mini, pause}) {
  let news = 0, places = [], shown = null, old = null, said = [], known = null;
  const again = () => { news++; };

  // ---- Drawing ----
  function layer(name) {
    const canvas = make("canvas", {className: name}), g = canvas.getContext("2d");
    let key = "", spot = "";
    root.append(canvas);
    /** WIDTH and HEIGHT in units, SCALE in pixels of the screen for a unit, X and Y in pixels of the screen. DRAWS only when KEY has changed. */
    return {pen: g, hide() { canvas.hidden = true; }, put(what, width, height, scale, x, y, draws) {
      const fine = Math.max(1, Math.ceil(scale - 0.04)), ratio = devicePixelRatio || 1, at = [x, y, width, height, scale, ratio].join();
      if (at !== spot) {
        spot = at;
        Object.assign(canvas.style, {left: x / ratio + "px", top: y / ratio + "px", width: width * scale / ratio + "px", height: height * scale / ratio + "px"});
      }
      canvas.hidden = false;
      const next = [what, width, height, fine, news].join("|");
      if (next === key) return;
      key = next;
      if (canvas.width !== width * fine || canvas.height !== height * fine) { canvas.width = width * fine; canvas.height = height * fine; }
      g.setTransform(fine, 0, 0, fine, 0, 0); g.clearRect(0, 0, width, height); g.globalAlpha = 1;
      draws(g);
    }};
  }
  const layers = {bar: layer("bar"), effects: layer("effects"), bosses: layer("bosses"), chat: layer("chat"), over: layer("over")};
  function sprite(g, name, u, v, w, h, x, y) {
    const img = typeof name === "string" ? texture(name, again) : name;
    if (!img || w <= 0) return Boolean(img);
    g.imageSmoothingEnabled = false; g.drawImage(img, u, v, w, h, x, y, w, h);
    return true;
  }
  const width = (g, text) => { g.font = em + "px " + FONT; return g.measureText(text).width; };
  function write(g, text, x, y, color = "#ffffff", dark = "#3f3f3f") {
    g.font = em + "px " + FONT; g.textBaseline = "alphabetic";
    if (dark) { g.fillStyle = dark; g.fillText(text, x + 1, y + 8); }
    g.fillStyle = color; g.fillText(text, x, y + 7);
  }
  function item(g, scene, entry, x, y) {
    if (!entry) return;
    const img = texture(scene.items[entry[0]].icon, again);
    g.imageSmoothingEnabled = true; g.imageSmoothingQuality = "high";
    if (img) g.drawImage(img, x, y, 16, 16);
    if (entry[2] !== undefined) {
      g.fillStyle = "#000"; g.fillRect(x + 2, y + 13, 13, 2);
      g.fillStyle = "hsl(" + 120 * entry[2] + " 100% 50%)"; g.fillRect(x + 2, y + 13, Math.round(13 * entry[2]), 1);
    }
    if (entry[1] > 1) { const n = String(entry[1]); write(g, n, Math.round(x + 17 - width(g, n)), y + 9); }
  }

  // ---- What is known of this moment ----
  /** When the held item changed, and its name. */
  function changes(scene) {
    if (scene.changes) return scene.changes;
    const times = [...new Set([...scene.states, ...scene.inventory].map(r => r[0]))].sort((a, b) => a - b), out = [];
    let before;
    for (const t of times) {
      const s = now(scene.states, t), i = now(scene.inventory, t);
      if (!s || !i) continue;
      const entry = i[1][s[6]], key = s[6] + "/" + (entry ? scene.items[entry[0]].name : "");
      if (before !== undefined && key !== before) out.push([t, entry ? scene.items[entry[0]].name : ""]);
      before = key;
    }
    return scene.changes = out;
  }
  function vitals(scene, extra, t) {
    const [, health, most, food, level, xp, held] = now(scene.states, t) || [0, null, null, null, 0, 0, 0], hud = now(extra.hud, t) || [];
    const first = (a, b) => a === null || a === undefined ? b : a;
    // The heart blinks white after a hit and shows what was lost, a second long; after healing, half a second.
    let blink = false, lost = 0;
    const i = last(scene.states, t);
    for (let k = i; k > 0 && t - scene.states[k][0] < 1; k--) {
      const change = scene.states[k][1] - scene.states[k - 1][1], ago = t - scene.states[k][0];
      if (Math.abs(change) < 0.05 || change > 0 && ago > 0.5) continue;
      blink = Math.floor(((change < 0 ? 1 : 0.5) - ago) * 20 / 3) % 2 === 1; lost = Math.max(scene.states[k][1], scene.states[k - 1][1]);
      break;
    }
    return {health: first(hud[1], health), most: first(hud[2], most), more: hud[3] || 0, food: first(hud[4], food), saturation: first(hud[5], null), armor: first(hud[6], null),
            air: first(hud[7], null), level, xp, held, blink, lost};
  }
  /** Seconds of the game since the moment FROM of the film: the film can be faster. */
  function passed(extra, from, t) {
    const a = ticks(extra, from), b = ticks(extra, t);
    return a === null || b === null || b < a ? t - from : (b - a) / 20;
  }
  function effects(extra, t) {
    const row = now(extra.effects, t);
    if (!row) return [];
    const gone = passed(extra, row[0], t);
    return row[1].map(e => ({...e, left: e.left === null || e.left === undefined ? null : Math.max(0, e.left - gone)}));
  }

  // ---- The bar at the lower edge ----
  function bar(g, high, scene, v, active, t, name) {
    const x = u => MIDDLE + u, y = up => high - up, slots = now(scene.inventory, t)?.[1] || [];
    const floor = want.hotbar ? 22 : 0, base = floor + (want.experience ? 17 : 11);
    const tell = (left, up, w, h, what) => places.push({box: [x(left), y(up), w, h], what});
    let left = base, right = base;
    if (want.hotbar) {
      sprite(g, "gui-widgets", 0, 0, 182, 22, x(-91), y(22));
      sprite(g, "gui-widgets", 0, 22, 24, 22, x(-92 + 20 * v.held), y(23));
      for (let i = 0; i < 9; i++) { item(g, scene, slots[i], x(-88 + 20 * i), y(19)); if (slots[i]) tell(-90 + 20 * i, 22, 20, 22, () => scene.items[slots[i][0]]); }
    }
    if (want.offhand && slots[40]) {
      sprite(g, "gui-widgets", 24, 22, 29, 24, x(-120), y(23)); item(g, scene, slots[40], x(-117), y(19));
      tell(-120, 23, 24, 23, () => scene.items[slots[40][0]]);
    }
    if (want.experience) {
      sprite(g, "gui-icons", 0, 64, 182, 5, x(-91), y(floor + 7)); sprite(g, "gui-icons", 0, 69, v.xp, 5, x(-91), y(floor + 7));
      if (v.level) {
        const text = String(v.level), at = Math.round(x(0) - width(g, text) / 2), up = y(floor + 13);
        for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) write(g, text, at + dx, up + dy, "#000000", null);
        write(g, text, at, up, "#80ff20", null);
      }
    }
    const health = Math.ceil(v.health), shake = Math.floor(t * 20), jump = i => ((shake * 7919 + i * 104729) >>> 3) % 2;  // the same for the same moment
    if (want.hearts && v.most) {
      const extra = want.moreHearts ? Math.ceil(v.more) : 0, most = want.moreHearts ? v.most : Math.min(20, v.most), count = Math.ceil((most + extra) / 2);
      const rows = Math.ceil(count / 10), step = Math.max(10 - (rows - 2), 3), kind = active.has("minecraft:poison") ? 36 : active.has("minecraft:wither") ? 72 : 0;
      let gold = extra;
      for (let i = count - 1; i >= 0; i--) {
        const row = Math.floor(i / 10), at = x(-91 + 8 * (i % 10)), up = y(left + row * step) + (health <= 4 ? jump(i) : 0);
        sprite(g, "gui-icons", v.blink ? 25 : 16, 0, 9, 9, at, up);
        if (i >= Math.ceil(most / 2)) {
          const odd = gold === extra && extra % 2 === 1;
          sprite(g, "gui-icons", odd ? 169 : 160, 0, 9, 9, at, up); gold -= odd ? 1 : 2;
          continue;
        }
        if (v.blink && half(Math.ceil(v.lost), i)) sprite(g, "gui-icons", half(Math.ceil(v.lost), i) === 2 ? 70 + kind : 79 + kind, 0, 9, 9, at, up);
        if (half(health, i)) sprite(g, "gui-icons", half(health, i) === 2 ? 52 + kind : 61 + kind, 0, 9, 9, at, up);
      }
      const tall = (rows - 1) * step + 9;
      tell(-91, left + tall - 9, 81, tall, () => ({name: "Health", tip: [points(v.health) + " of " + points(v.most), ...(v.more ? [points(v.more) + " more as absorption"] : [])]}));
      left += rows * step + (step === 10 ? 0 : 10 - step);
    }
    if (want.armor && v.armor > 0) {
      for (let i = 0; i < 10; i++) sprite(g, "gui-icons", [16, 25, 34][half(v.armor, i)], 9, 9, 9, x(-91 + 8 * i), y(left));
      tell(-91, left, 81, 9, () => ({name: "Armor", tip: [v.armor + (v.armor > 20 ? " points" : " of 20 points")]}));
      left += 10;
    }
    if (want.food && v.food !== null) {
      const bad = active.has("minecraft:hunger"), full = v.saturation || 0;
      for (let i = 0; i < 10; i++) {
        const at = x(82 - 8 * i), up = y(right) + (v.saturation !== null && full <= 0 && shake % (3 * v.food + 1) === 0 ? jump(i) * 2 - 1 : 0);
        sprite(g, "gui-icons", bad ? 133 : 16, 27, 9, 9, at, up);
        if (half(v.food, i)) sprite(g, "gui-icons", (half(v.food, i) === 2 ? 52 : 61) + (bad ? 36 : 0), 27, 9, 9, at, up);
        const part = Math.min(1, full / 2 - i), icons = texture("gui-icons", again);
        if (want.saturation && part > 0 && icons) { const w = Math.ceil(part * 4) * 9 / 4 | 0; sprite(g, outline(icons), 9 - w, 0, w, 9, at + 9 - w, up); }
      }
      if (want.saturationNumber && v.saturation !== null) write(g, full.toFixed(1), x(94), y(right) + 1, "#ffcc1a", "#3f3306");
      tell(10, right, 81, 9, () => ({name: "Food", tip: [v.food + " of 20", ...(v.saturation !== null ? ["Saturation " + full.toFixed(1)] : [])]}));
      right += 10;
    }
    if (want.air && v.air !== null && v.air < 300) {
      const whole = Math.max(0, Math.ceil((v.air - 2) / 30)), all = Math.max(0, Math.ceil(v.air / 30));
      for (let i = 0; i < all; i++) sprite(g, "gui-icons", i < whole ? 16 : 25, 18, 9, 9, x(82 - 8 * i), y(right));
      right += 10;
    }
    if (name) {
      g.globalAlpha = name.alpha;
      write(g, name.text, Math.round(x(0) - width(g, name.text) / 2), y(Math.max(base + 20, left, right)));
      g.globalAlpha = 1;
    }
  }
  const points = n => String(Math.round(n * 10) / 10);
  /** How high the bar is, without drawing it. */
  function height(v) {
    const base = (want.hotbar ? 22 : 0) + (want.experience ? 17 : 11);
    let left = base, right = base;
    if (want.hearts && v.most) {
      const count = Math.ceil(((want.moreHearts ? v.most : Math.min(20, v.most)) + (want.moreHearts ? Math.ceil(v.more) : 0)) / 2), rows = Math.ceil(count / 10), step = Math.max(10 - (rows - 2), 3);
      left += rows * step + (step === 10 ? 0 : 10 - step);
    }
    if (want.armor && v.armor > 0) left += 10;
    if (want.food && v.food !== null) right += 10;
    if (want.air && v.air !== null && v.air < 300) right += 10;
    const something = want.hotbar || want.experience || left > base || right > base;
    return want.heldName ? Math.max(base + 20, left, right) + 1 : something ? Math.max(left, right) : 0;
  }

  // ---- The parts above it ----
  function rows(g, text, wide) {  // the lines of a text in this width
    const out = [];
    let line = "";
    for (let word of text.split(" ")) {
      if (line && width(g, line + " " + word) > wide) { out.push(line); line = ""; }
      while (width(g, word) > wide) { let n = word.length - 1; while (n > 1 && width(g, word.slice(0, n)) > wide) n--; out.push(word.slice(0, n)); word = word.slice(n); }
      line = line ? line + " " + word : word;
    }
    return [...out, line];
  }
  function named(g, e, x, y) {  // the name of an effect that has no picture, as large as it fits into the box around X, Y
    const fits = s => e.name.split(" ").every(word => width(g, word) <= 21 / s) && rows(g, e.name, 21 / s).length * 9 * s <= 22;
    const s = [1, 0.75].find(fits) || 0.5, lines = rows(g, e.name, 21 / s).slice(0, Math.floor(22 / 9 / s));
    g.save(); g.translate(x, y); g.scale(s, s);
    lines.forEach((line, i) => write(g, line, -width(g, line) / 2, 9 * (i - lines.length / 2) + 1, e.good ? "#a8a8ff" : "#ff5555"));
    g.restore();
  }
  function box(g, e, x, y) {
    if (!sprite(g, "gui-inventory", 141, 166, 24, 24, x, y)) { g.fillStyle = "#212121"; g.fillRect(x + 1, y + 1, 22, 22); }
    const left = e.left, low = left !== null && left < 10;
    g.globalAlpha = low ? Math.min(0.5, left / 10) + Math.cos(left * 4 * Math.PI) * Math.min(0.25, (10 - left) / 40) : 1;
    // The place in the picture: in pixels, or else counted in icons from the first one.
    const [u, v] = !e.icon ? [] : e.icon[1] >= 198 ? e.icon : [18 * e.icon[0], 198 + 18 * e.icon[1]];
    if (!e.icon || !sprite(g, e.picture || "gui-inventory", u, v, 18, 18, x + 3, y + 3)) named(g, e, x + 12, y + 12);
    g.globalAlpha = 1;
    const level = ROMAN[e.level] ?? String(e.level || "");
    if (level) write(g, level, Math.round(x + 23 - width(g, level)), y + 15);
    if (left !== null) { const text = span(left); write(g, text, Math.round(x + 12 - width(g, text) / 2), y + 25, low ? "#ff5555" : "#ffffff"); }
  }

  /** Draws the moment T of the film SCENE. EXTRA are the facts of extra-<id>, or {}. */
  function draw({scene, extra, t, hidden}) {
    const picture = root.getBoundingClientRect(), ratio = devicePixelRatio || 1, wide = Math.round(picture.width * ratio), high = Math.round(picture.height * ratio);
    // Another place on the page may begin between two pixels of the screen: that is taken back here, or all would be blurred.
    const dx = Math.round(picture.left * ratio) - picture.left * ratio, dy = Math.round(picture.top * ratio) - picture.top * ratio;
    if (scene !== known) {  // the chat goes on from the clip before this one
      said = old && known && scene.from >= known.from && scene.from - known.to < 90 ? [...said, ...(old.extra.chat || [])].map(([at, text]) => [at - known.seconds, text]).filter(r => r[0] > -SPOKEN) : [];
      known = scene; again();
    }
    old = {extra};
    if (hidden || !want.overlay || !wide) { for (const l of Object.values(layers)) l.hide(); places = []; shown = null; sign(chart(high, ratio, 0, 0, wide), 0, wide, ratio); return; }
    const whole = s => { const near = Math.round(s); return Math.abs(s - near) < 0.05 ? near : s; };
    const unit = Math.max(1, Math.round(wide / WIDE)), v = vitals(scene, extra, t), list = effects(extra, t), active = new Set(list.map(e => e.id));
    const change = want.heldName && changes(scene).filter(c => c[0] <= t && t - c[0] < NAMED).pop(), name = change && change[1] ? {text: change[1], alpha: Math.min(1, (NAMED - (t - change[0])) * 2)} : null;

    // Each part gets its place in this order, and none may lie on one before it: the small map, the bar, the boss bars, the sign of a pause, the
    // effects, the chat. A part that does not fit is drawn smaller than the viewer has chosen.
    const up = height(v), half = 91 + (want.offhand && now(scene.inventory, t)?.[1][40] ? 29 : 0), gap = Math.round(0.01 * high), taken = [];
    const mapped = mini.hidden ? [0, 0] : [Math.max(...broad().wide) * ratio + 2 * gap, (mini.offsetHeight - (want.map.corner[0] === "t" ? broad().blank : 0)) * ratio + 2 * gap];
    const size = whole(Math.max(1, Math.min(unit * want.size / 100, high / 2 / (up || 1), mapped[0] ? Math.max((high - mapped[1]) / (up || 1), (wide / 2 - mapped[0]) / half) : 1e9)));
    taken.push(...chart(high, ratio, half * size, up * size, wide), up ? {l: wide / 2 - half * size, r: wide / 2 + 91 * size, t: high - (up + 1) * size, b: high} : null);
    if (up) {
      const shakes = v.health <= 4 || v.saturation !== null && v.saturation <= 0;
      const key = [last(scene.inventory, t), Object.values(v).join(), [...active].join(), shakes ? Math.floor(t * 20) : 0, name ? name.text + Math.round(name.alpha * 12) : ""].join("/");
      layers.bar.put(key, TOTAL, up + 2, size, Math.round(wide / 2 - MIDDLE * size) + dx, high - (up + 2) * size + dy, g => { places = []; bar(g, up + 2, scene, v, active, t, name); });
    } else { layers.bar.hide(); places = []; }
    places.at = {x: Math.round(wide / 2 - MIDDLE * size) / ratio, y: (high - (up + 2) * size) / ratio, unit: size / ratio};

    // What the game says for a moment above the hotbar.
    const saying = want.chat && (extra.over || []).filter(r => r[0] <= t && t - r[0] < SAID).pop();
    if (saying) {
      const w = Math.ceil(width(layers.over.pen, saying[1])) + 2, foot = high - (up + 3) * size, [middle, room] = beside(taken, foot - 10 * size, foot, wide, w * size), s = whole(Math.min(size, room / w)), alpha = Math.min(1, SAID - (t - saying[0]));
      layers.over.put(saying[1] + Math.round(12 * alpha), w, 10, s, Math.round(middle - w * s / 2) + dx, Math.round(foot - 10 * s) + dy, g => { g.globalAlpha = alpha; write(g, saying[1], 1, 1); g.globalAlpha = 1; });
      taken.push({l: middle - w * s / 2, r: middle + w * s / 2, t: foot - 10 * s, b: foot});
    } else layers.over.hide();

    // Boss bars: at the top in the middle, or in the middle of what the map leaves free when it is so wide.
    const bosses = want.bosses && now(extra.bosses, t)?.[1] || [], deep = 19 * bosses.length + 1, most = Math.min(size, high / 4 / deep), [middle, room] = beside(taken, 0, deep * most, wide, 186 * most), bs = whole(Math.min(most, room / 186));
    if (bosses.length) taken.push({l: middle - 92 * bs, r: middle + 92 * bs, t: 0, b: deep * bs});
    if (bosses.length) layers.bosses.put(JSON.stringify(bosses), 184, deep, bs, Math.round(middle - 92 * bs) + dx, dy, g => bosses.forEach((b, i) => {
      const y = 12 + 19 * i, color = Math.max(0, COLORS.indexOf(b.color)), part = Math.round(182 * Math.max(0, Math.min(1, b.part)));
      if (!sprite(g, "gui-bars", 0, 10 * color, 182, 5, 1, y)) { g.fillStyle = "#0008"; g.fillRect(1, y, 182, 5); g.fillStyle = PLAIN[COLORS[color]]; g.fillRect(1, y, part, 5); }
      else sprite(g, "gui-bars", 0, 10 * color + 5, part, 5, 1, y);
      write(g, b.name, Math.round(92 - width(g, b.name) / 2), y - 9);
    })); else layers.bosses.hide();
    sign(taken, bosses.length ? deep * bs : 0, wide, ratio);

    // Effects: from the right edge to the left, the good ones first, below the map if that has this corner, or at the left edge.
    const sorted = list.filter(e => !e.hidden).sort((a, b) => b.good - a.good || (b.left ?? 1e9) - (a.left ?? 1e9)), kinds = [sorted.filter(e => e.good), sorted.filter(e => !e.good)];
    const spot = want.effects && sorted.length ? free(kinds, unit * want.effectsSize / 100, taken, wide, high) : null;
    if (spot) {
      const {lines, scale: eu, x, y, right} = spot, w = 25 * Math.max(...lines.map(l => l.length)) + 1;
      const key = JSON.stringify(lines.map(l => l.map(e => [e.id, e.level, e.icon, e.left === null ? "" : e.left < 10 ? Math.round(e.left * 10) : Math.floor(e.left)])));
      layers.effects.put(key, w, 34 * lines.length + 1, eu, x + dx, y + dy, g => lines.forEach((l, k) => l.forEach((e, i) => box(g, e, right ? w - 25 * (i + 1) : 1 + 25 * i, 1 + 34 * k))));
      shown = {lines, w, right, unit: eu / ratio, x: x / ratio, y: y / ratio}; taken.push({l: x, r: x + w * eu, t: y, b: y + (34 * lines.length + 1) * eu});
    } else { layers.effects.hide(); shown = null; }

    // Chat: at the left edge, as low as there is room for it.
    const cu = whole(Math.max(1, Math.round(unit * 0.75) * want.chatSize / 100)), lying = [...said, ...(extra.chat || [])].filter(r => r[0] <= t && t - r[0] < SPOKEN);
    const wish = Math.min(326, wide * 0.46 / cu), place = want.chat && lying.length ? [wish, 0.75 * wish, wish / 2].map(w => [Math.floor(w), gaps(taken, 0, (2 + w) * cu, high).filter(([a, b]) => b - a > 24 * cu).pop()]).find(p => p[1]) : null;
    if (place) {
      const [w, [top, end]] = place, bottom = end - 4 * size, g = layers.chat.pen;
      const all = lying.flatMap(([at, text]) => rows(g, text, w - 6).map(line => [line, Math.min(1, 10 * (1 - (t - at) / SPOKEN)) ** 2])).slice(-Math.max(1, Math.min(10, Math.floor(0.35 * high / cu / 9), Math.floor((bottom - top) / cu / 9))));
      const tall = 9 * all.length;
      layers.chat.put(all.map(([line, a]) => line + Math.round(16 * a)).join("\n"), w, tall, cu, 2 * cu + dx, Math.round(bottom - tall * cu) + dy, g => all.forEach(([line, a], i) => {
        g.globalAlpha = a / 2; g.fillStyle = "#000"; g.fillRect(0, 9 * i, w, 9); g.globalAlpha = a; write(g, line, 2, 9 * i + 1); g.globalAlpha = 1;
      }));
    } else layers.chat.hide();
  }
  const cross = (list, l, t, r, b) => list.filter(o => o && o.l < r && o.r > l && o.t < b && o.b > t);
  /** The free pieces [from, to] between L and R, from the top to the bottom. */
  function gaps(taken, l, r, high) {
    const out = [];
    let at = 0;
    for (const o of cross(taken, l, 0, r, high).sort((a, b) => a.t - b.t)) { if (o.t > at) out.push([at, o.t]); at = Math.max(at, o.b); }
    return high > at ? [...out, [at, high]] : out;
  }
  /** The place of the effects: rows of as many as fit, and smaller ones when there is no room at all. */
  function free(kinds, wanted, taken, wide, high) {
    let best = null;
    for (const scale of [wanted, 0.75 * wanted, wanted / 2].map(s => Math.max(1, Math.abs(s - Math.round(s)) < 0.05 ? Math.round(s) : s))) {
      for (const right of [true, false]) for (let n = Math.min(Math.max(...kinds.map(k => k.length)), Math.max(1, Math.floor(wide / 2 / 25 / scale))); n > 0; n--) {
        const lines = kinds.flatMap(k => Array.from({length: Math.ceil(k.length / n)}, (_, i) => k.slice(n * i, n * i + n))), w = Math.round((25 * n + 1) * scale), x = right ? wide - w : 0;
        for (const [a, b] of gaps(taken, x, x + w, high)) {
          const fits = Math.min(lines.length, Math.floor((b - a - scale) / 34 / scale));
          if (fits > 0 && (!best || fits * n > best.count)) best = {lines: lines.slice(0, fits), scale, right, x, y: a, count: fits * n};
          if (fits === lines.length) return {lines, scale, right, x, y: a};
        }
      }
      if (best) return best;
    }
    return null;
  }
  /** [the middle, the width] of what is free between the heights T and B, for something so WIDE that lies in the middle of the picture if it can. */
  function beside(taken, t, b, wide, need) {
    let l = 0, r = wide;
    for (const o of cross(taken, 0, t, wide, b)) if ((o.l + o.r) / 2 > wide / 2) r = Math.min(r, o.l); else l = Math.max(l, o.r);
    return Math.min(wide / 2 - l, r - wide / 2) >= need / 2 ? [wide / 2, 2 * Math.min(wide / 2 - l, r - wide / 2)] : [(l + r) / 2, r - l];
  }
  /** Tells the sign of a pause its place, UNDER pixels from the top. */
  function sign(taken, under, wide, ratio) {
    const top = under + 8 * ratio, w = pause.offsetWidth * ratio, h = pause.offsetHeight * ratio, [middle, room] = beside(taken, top, top + Math.max(h, 70 * ratio), wide, LONGEST * ratio);
    const text = [under, middle, room].map(n => Math.round(n / ratio)).join();
    if (pause.dataset.room !== text) {
      pause.dataset.room = text;
      for (const [name, n] of [["--under", under], ["--middle", middle], ["--room", room]]) pause.style.setProperty(name, n / ratio + "px");
    }
    if (!pause.hidden) taken.push({l: middle - w / 2, r: middle + w / 2, t: top, b: top + h + 4 * ratio});
  }
  /** How wide the small map is above its lower lines of text, and how wide these are: they can be wider than the map. Its canvas has room for the
      longest ones, so what is drawn there has to be looked at, once in a second. */
  const probe = make("canvas").getContext("2d", {willReadFrequently: true});
  let seen = {at: -1e9, key: "", wide: [0, 0], foot: 0, blank: 0};
  function broad() {
    const canvas = mini.querySelector("canvas"), map = mini.querySelector(".jm-open"), own = mini.offsetWidth, key = [own, mini.offsetHeight, want.map.corner].join();
    if (!canvas || !map || !canvas.width) return {wide: [own, own], foot: 0, blank: 0};
    if (key === seen.key && performance.now() - seen.at < 1000) return seen;
    const k = canvas.offsetWidth / canvas.width, foot = Math.max(0, mini.offsetHeight - map.offsetTop - map.offsetHeight - (own - map.offsetWidth) / 2), split = canvas.height - foot / k, right = want.map.corner[1] === "r";
    let low = 0;
    const reach = (from, to) => {
      const w = Math.ceil(canvas.width / 4), h = Math.ceil((to - from) / 4);
      if (h < 1) return 0;
      Object.assign(probe.canvas, {width: w, height: h}); probe.drawImage(canvas, 0, from, canvas.width, to - from, 0, 0, w, h);
      const d = probe.getImageData(0, 0, w, h).data;
      let far = 0;
      for (let i = 3; i < d.length; i += 4) if (d[i]) { const x = (i >> 2) % w; far = Math.max(far, right ? w - x : x + 1); low = from + 4 * Math.floor((i >> 2) / w) + 4; }
      return Math.min(canvas.offsetWidth, 4 * far * k);
    };
    const wide = [Math.max(own, reach(0, split)), reach(split, canvas.height)];
    return seen = {at: performance.now(), key, wide, foot, blank: Math.max(0, (canvas.height - low) * k)};  // blank: lines at the end that it has nothing for
  }
  /** The two places that the small map takes. At the lower edge it is lifted above the bar, HALF as wide and so HIGH, when it would touch that. */
  function chart(high, ratio, half, up, wide) {
    if (mini.hidden || !mini.offsetWidth) return [];
    const right = want.map.corner[1] === "r", top = want.map.corner[0] === "t", gap = Math.round(0.01 * high), {wide: lines, foot, blank} = broad(), [w, below] = lines.map(n => n * ratio + 2 * gap), h = mini.offsetHeight * ratio + gap;
    const lift = gap + (!top && Math.max(w, below) > wide / 2 - half ? up : 0), text = lift / ratio + "px";
    if (mini.style.getPropertyValue("--map-y") !== text) mini.style.setProperty("--map-y", text);
    const part = (w, t, b) => ({l: right ? wide - w : 0, r: right ? wide : w, t, b}), end = top ? h + gap : high - lift + gap, middle = end - gap - foot * ratio;
    return [part(w, top ? 0 : high - lift - h, middle), part(below, middle, top ? end - blank * ratio : end)];
  }

  /** What is under the pointer: {name, tip} or null. X and Y are pixels of the page from the corner of the picture. */
  function under(x, y) {
    if (places.at) for (const p of places) {
      const [a, b, w, h] = p.box, u = places.at.unit, px = (x - places.at.x) / u - a, py = (y - places.at.y) / u - b;
      if (px >= 0 && px < w && py >= 0 && py < h) return p.what();
    }
    const e = shown && shown.lines[Math.floor((y - shown.y) / shown.unit / 34)]?.[Math.floor((shown.right ? shown.w - (x - shown.x) / shown.unit : (x - shown.x) / shown.unit) / 25)];
    return e ? {name: e.name + (e.level > 1 ? " " + (ROMAN[e.level] || e.level) : ""), tip: e.left === null ? [] : [span(e.left) + " left"]} : null;
  }
  readFont().then(again);
  document.fonts.addEventListener?.("loadingdone", () => readFont().then(again));
  return {draw, under, again};
}

/** The time of the game in ticks since its first day at the moment T of a film, null when it is not known. */
export function ticks(extra, t) {
  const rows = extra.world || [], i = last(rows, t);
  if (i < 0) return null;
  const whole = r => 24000 * r[4] + r[3], a = rows[i], b = rows[i + 1];
  if (!b || b[1] !== a[1] || b[0] <= a[0] || t < a[0]) return whole(a);
  const more = whole(b) - whole(a);  // somebody may have slept in between
  return whole(a) + (more > 0 && more < 24000 / 2 ? more * Math.min(1, (t - a[0]) / (b[0] - a[0])) : 0);
}
