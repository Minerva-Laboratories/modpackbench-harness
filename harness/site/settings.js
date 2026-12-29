// The settings of the page: what is drawn over the picture, the small map, the parts of the page and the video. Each one works at once.
const make = (tag, props = {}, ...inside) => { const e = Object.assign(document.createElement(tag), props); e.append(...inside); return e; };

// What a visitor finds who has changed nothing.
export const STANDARD = {
  cam: "third", fov: 80, volume: 0.7, sound: false, span: 3600,
  drawn: true, overlay: true, hotbar: true, offhand: true, hearts: true, moreHearts: true, armor: true, food: true, saturation: true, saturationNumber: false, air: true, experience: true,
  heldName: true, effects: true, bosses: true, chat: true, size: 100, effectsSize: 100, chatSize: 100,
  map: {on: true, corner: "tr", round: false, size: 32, zoom: 2, opacity: 100, type: "auto", showDimension: true, showTime: true, showCoordinates: true, showBiome: true, waypoints: true,
        deaths: true, grid: true},  // for map.js, which has the same names
  inventory: true, worn: true, baubles: true, emptyBaubles: false, backpack: true, ender: true, stats: true, viewers: true, log: true, quests: true, notes: true, notesToast: true,
  brightness: 125,
};
const YOURS = ["cam", "fov", "volume", "sound", "span"];  // from the buttons under the picture: no matter of the panel
const OF_FULL_MAP = ["fullGrid", "fullWaypoints", "fullDeaths", "fullClaims"];  // its own switches: until somebody uses one, it does what the small map does
const part = (key, label, of = "") => ({key, label, of});
const slider = (key, label, min, max, step, of = "", unit = " %") => ({key, label, min, max, step, of, unit});
const choice = (key, label, options, of = "") => ({key, label, options, of});
// A key with a point is in an object: map.size. OF is the switch without which this one does nothing.
const GROUPS = [["Overlay", [
  part("drawn", "Everything over the picture"), part("overlay", "Overlay of the game", "drawn"), part("hotbar", "Hotbar", "overlay"), part("offhand", "Off hand", "overlay"), part("hearts", "Hearts", "overlay"),
  part("moreHearts", "Extra hearts and absorption", "hearts"), part("armor", "Armor", "overlay"), part("food", "Food", "overlay"), part("saturation", "Saturation", "food"),
  part("saturationNumber", "Saturation as a number", "food"), part("air", "Air under water", "overlay"), part("experience", "Experience", "overlay"),
  part("heldName", "Name of the held item", "overlay"), part("effects", "Effects", "overlay"), part("bosses", "Boss bars", "overlay"), part("chat", "Chat", "overlay"),
  slider("size", "Size", 50, 200, 5, "overlay"), slider("effectsSize", "Size of the effects", 50, 200, 5, "effects"), slider("chatSize", "Size of the chat", 50, 200, 5, "chat"),
]], ["Minimap", [
  part("map.on", "Minimap", "drawn"), choice("map.corner", "Corner", [["tl", "Top left"], ["tr", "Top right"], ["bl", "Bottom left"], ["br", "Bottom right"]], "map.on"),
  choice("map.round", "Shape", [[false, "Square"], [true, "Round"]], "map.on"),
  choice("map.type", "Type", [["auto", "Automatic"], ["day", "Day"], ["night", "Night"], ["topo", "Topographic"], ["biome", "Biome"], ["cave", "Cave"]], "map.on"),
  choice("map.zoom", "Zoom", [[0.5, "0.5x"], [1, "1x"], [2, "2x"], [4, "4x"], [8, "8x"]], "map.on"), slider("map.size", "Size", 20, 60, 2, "map.on"), slider("map.opacity", "Opacity", 20, 100, 5, "map.on"),
  part("map.showDimension", "Dimension", "map.on"), part("map.showTime", "Time in the game", "map.on"), part("map.showCoordinates", "Coordinates", "map.on"), part("map.showBiome", "Biome", "map.on"),
  part("map.waypoints", "Waypoints", "map.on"), part("map.deaths", "Deaths", "map.on"), part("map.grid", "Chunk grid", "map.on"),
]], ["Page", [
  part("inventory", "Inventory and hotbar"), part("worn", "Armor and off hand"), part("baubles", "Baubles"), part("emptyBaubles", "Baubles also when it wears none", "baubles"),
  part("backpack", "Backpacks"), part("ender", "Ender chest"), part("stats", "Statistics"), part("viewers", "Number of viewers"), part("log", "Thoughts and code"), part("quests", "Quests"),
  part("notes", "Its notes"), part("notesToast", "Message when it changes its notes", "notes"),
]], ["Video", [slider("brightness", "Brightness", 60, 200, 5)]]];
const ALL = GROUPS.flatMap(g => g[1]);
const read = (from, key) => key.split(".").reduce((o, k) => o[k], from);
function write(to, key, value) { const [first, second] = key.split("."); if (second) to[first][second] = value; else to[first] = value; }
const copy = settings => ({...settings, map: {...settings.map}});

/** What the visitor has chosen before, also on a page from before this panel. */
export function readSettings() {
  let old = {};
  try { old = JSON.parse(localStorage.getItem("view") || "{}") || {}; } catch (e) { /* a private window */ }
  if ("hud" in old && !("overlay" in old)) old.overlay = Boolean(old.hud);
  if ("overlay" in old && !("drawn" in old)) { old.drawn = old.overlay; old.overlay = true; }  // the button below the picture was for the overlay alone
  const out = copy(STANDARD), take = (to, from) => { for (const key in to) if (key !== "map" && from && typeof from[key] === typeof to[key]) to[key] = from[key]; };
  take(out, old); take(out.map, old.map);
  for (const key of OF_FULL_MAP) if (old.map && typeof old.map[key] === "boolean") out.map[key] = old.map[key];
  for (const r of ALL) {  // a value that no control has any more
    const value = read(out, r.key);
    if (r.options && !r.options.some(o => o[0] === value)) write(out, r.key, read(STANDARD, r.key));
    if (r.step) write(out, r.key, Math.min(r.max, Math.max(r.min, value)));
  }
  return out;
}

/** ROOT is the panel, WANT the settings. CHANGED(key) is called after each change, with null after one of many, and CLOSE when somebody closes the panel. */
export function createSettings({root, want, changed, close}) {
  const controls = [];
  let shown = 0, before = null;
  const works = r => !r.of || read(want, r.of) && works(ALL.find(o => o.key === r.of));
  function set(key, value) { write(want, key, value); before = null; show(); changed(key); }
  function control(r) {
    const id = "set-" + r.key.replace(".", "-"), value = () => read(want, r.key);
    if (r.options) {
      const box = make("select", {id, onchange: () => set(r.key, r.options[box.selectedIndex][0])}, ...r.options.map(([, textContent]) => make("option", {textContent})));
      controls.push(() => { box.selectedIndex = r.options.findIndex(o => o[0] === value()); box.disabled = !works(r); });
      return make("div", {className: "row"}, make("label", {htmlFor: id, textContent: r.label}), box);
    }
    if (r.step) {
      const out = make("output"), box = make("input", {type: "range", id, min: r.min, max: r.max, step: r.step, oninput: () => set(r.key, Number(box.value))});
      controls.push(() => {
        box.value = value(); box.disabled = !works(r); out.textContent = value() + r.unit;
        box.style.setProperty("--done", 100 * (value() - r.min) / (r.max - r.min) + "%");
      });
      return make("div", {className: "row"}, make("label", {htmlFor: id, textContent: r.label}), box, out);
    }
    const box = make("button", {type: "button", id, className: "row switch", onclick: () => set(r.key, !value())}, make("span", {textContent: r.label}), make("i"));
    box.setAttribute("role", "switch");
    controls.push(() => { box.setAttribute("aria-checked", value()); box.disabled = !works(r); });
    return box;
  }
  const tabs = make("div", {className: "choice"}, ...GROUPS.map(([name], i) => {
    const b = make("button", {type: "button", textContent: name, onclick: () => { shown = i; show(); body.scrollTop = 0; }});
    b.setAttribute("role", "tab");
    return b;
  }));
  tabs.setAttribute("role", "tablist"); tabs.setAttribute("aria-label", "Groups of settings");
  const pages = GROUPS.map(([, rows]) => make("div", {}, ...rows.map(control))), body = make("div", {className: "body"}, ...pages);
  const reset = make("button", {type: "button", onclick: () => {
    if (before) { Object.assign(want, before); before = null; } else {
      before = copy(want);
      const fresh = copy(STANDARD);
      for (const key in STANDARD) if (!YOURS.includes(key)) want[key] = fresh[key];
    }
    show(); changed(null);
  }});
  root.replaceChildren(make("div", {className: "top"}, make("h2", {textContent: "Settings"}), make("button", {type: "button", textContent: "Close", onclick: close})), tabs, body, make("div", {className: "foot"}, reset));
  function show() {
    for (const f of controls) f();
    pages.forEach((p, i) => { p.hidden = i !== shown; });
    [...tabs.children].forEach((b, i) => { b.setAttribute("aria-selected", i === shown); b.tabIndex = i === shown ? 0 : -1; });
    reset.textContent = before ? "Take the reset back" : "Reset to standard";
  }
  tabs.onkeydown = e => {
    const step = {ArrowLeft: -1, ArrowRight: 1}[e.key];
    if (!step) return;
    e.preventDefault(); e.stopPropagation();
    shown = Math.max(0, Math.min(GROUPS.length - 1, shown + step)); show(); tabs.children[shown].focus();
  };
  show();
  return {show, video: pages[3]};  // a small screen has the buttons of the camera here too
}
