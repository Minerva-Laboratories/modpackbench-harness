// What the player carries at the moment on the screen: the inventory of the film, and baubles, backpacks and the ender chest from bag-<clock>.
import {texture} from "./hud.js";
const make = (tag, props = {}, ...inside) => { const e = Object.assign(document.createElement(tag), props); e.append(...inside); return e; };
const bare = text => String(text || "").replace(/§./g, "");
const short = n => n < 10000 ? String(n) : n < 1e6 ? Math.floor(n / 1000) + "k" : Math.floor(n / 1e5) / 10 + "M";
const WORN = [[39, "Helmet"], [38, "Chestplate"], [37, "Leggings"], [36, "Boots"]];
const BAUBLES = ["Amulet", "Ring", "Ring", "Belt", "Head", "Body", "Charm"];  // the slots of the mod Baubles, in its order
// The outlines of the empty slots, for when the server has none of the game's: they are drawn on 16 x 16 pixels as there.
const OUTLINES = {helmet: "M3.500 4.500h9v7h-2v-3h-5v3h-2z", chestplate: "M3.500 3.500h3v1h3v-1h3l1 4h-2v6h-7v-6h-2z", leggings: "M4.500 2.500h7v11h-3v-6h-1v6h-3z", boots: "M3.500 4.500h3v8h-4v-3h1zM9.500 4.500h3v5h1v3h-4z", shield: "M3.500 3.500h9v5l-4.500 5-4.500-5z"};

/** The tooltip of the game. BOX is one element for the whole page. */
export function createTip(box) {
  let owner = null;  // the slot, null for a point of the picture
  const hide = () => { box.hidden = true; };
  /** ITEM is {name, tip}, and AT the element or the point of the window [x, y] that it belongs to. */
  function show(item, at) {
    if (!item) return hide();
    const lines = [item.name, ...(item.tip || [])].map(bare), key = lines.join("\n");
    if (box.dataset.key !== key) { box.dataset.key = key; box.replaceChildren(...lines.map((text, i) => make(i ? "span" : "b", {textContent: text}))); }
    box.hidden = false; owner = Array.isArray(at) ? null : at;
    const r = Array.isArray(at) ? {left: at[0], right: at[0], top: at[1], bottom: at[1]} : at.getBoundingClientRect(), w = box.offsetWidth, h = box.offsetHeight, wide = document.documentElement.clientWidth;
    const left = r.right + 10 + w < wide ? r.right + 10 : r.left - 10 - w;
    // Beside the slot, or below it on a narrow screen, where it must not lie under the finger.
    if (left > 4) Object.assign(box.style, {left: left + "px", top: Math.max(4, Math.min(r.top - 4, innerHeight - h - 4)) + "px"});
    else Object.assign(box.style, {left: Math.max(4, Math.min(r.left, wide - w - 4)) + "px", top: (r.bottom + 8 + h < innerHeight ? r.bottom + 8 : Math.max(4, r.top - 8 - h)) + "px"});
  }
  // Only when its slot moves: the thoughts scroll by themselves all the time.
  addEventListener("scroll", e => { if (e.target === document || owner && e.target.contains(owner)) hide(); }, {passive: true, capture: true});
  addEventListener("pointerdown", e => { if (!e.target.closest(".slot")) hide(); });
  addEventListener("keydown", e => { if (e.key === "Escape") hide(); });
  return {show, hide};
}

/** ROOT is the panel, WANT are the settings, TIP is of createTip. */
export function createBag({root, want, tip}) {
  const holds = new WeakMap();  // slot -> {name, tip} of what is in it
  function fill(slot, entry, items) {
    const item = entry ? items[entry[0]] : null, key = item ? [item.icon, entry[1], entry[2]].join() : "";
    holds.set(slot, item || (slot.dataset.name ? {name: slot.dataset.name, tip: ["Empty"]} : null));
    if (slot.dataset.key === key) return false;
    slot.dataset.key = key; slot.classList.toggle("empty", !item);
    slot.querySelectorAll(".item, .count, .wear").forEach(e => e.remove());
    slot.setAttribute("aria-label", (slot.dataset.name ? slot.dataset.name + ": " : "") + (item ? bare(item.name) + (entry[1] > 1 ? ", " + entry[1] : "") : "empty"));
    if (!item) return true;
    const icon = make("span", {className: "item"});
    icon.style.backgroundImage = "url(icon-" + item.icon + ")"; slot.append(icon);
    if (entry[1] > 1) slot.append(make("i", {className: "count", textContent: short(entry[1])}));
    if (entry[2] !== undefined) {
      const wear = make("span", {className: "wear"}, make("i"));
      wear.firstChild.style.cssText = "width:" + 100 * entry[2] + "%;background:hsl(" + 120 * entry[2] + " 100% 50%)"; slot.append(wear);
    }
    return true;
  }
  const cell = (name = "", outline = "") => {
    const slot = make("div", {className: "slot empty", tabIndex: -1, role: "img", ariaLabel: name ? name + ": empty" : "empty"});
    if (name) slot.dataset.name = name;
    if (outline) {
      const back = make("span", {className: "outline"});
      const drawn = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><path fill="none" stroke="#555" d="' + OUTLINES[outline] + '"/></svg>';
      back.style.backgroundImage = "url('data:image/svg+xml," + encodeURIComponent(drawn) + "')";
      const set = () => { back.style.backgroundImage = "url(icon-gui-" + outline + ")"; };
      if (texture("gui-" + outline, set)) set();
      slot.append(back);
    }
    return slot;
  };
  /** Slots with a heading. The arrow keys go from one to the next. */
  function group(name, kind, slots, columns = 9) {
    const grid = make("div", {className: "slots"}, ...slots), title = make("h3", {textContent: name}), more = make("span", {className: "soft"});
    grid.style.setProperty("--columns", columns);
    if (slots.length) slots[0].tabIndex = 0;
    grid.onkeydown = e => {
      const step = {ArrowLeft: -1, ArrowRight: 1, ArrowUp: -columns, ArrowDown: columns}[e.key], all = [...grid.querySelectorAll(".slot")], next = step && all[all.indexOf(document.activeElement) + step];
      if (!step) return;
      e.preventDefault(); e.stopPropagation();
      if (next) { all.forEach(s => { s.tabIndex = s === next ? 0 : -1; }); next.focus(); }
    };
    const box = make("div", {className: "group " + kind}, make("div", {className: "title"}, title, more), grid);
    return {box, grid, slots, title, more};
  }

  const cells = Array.from({length: 41}, (_, i) => i === 40 ? cell("Off hand", "shield") : WORN.some(w => w[0] === i) ? cell(WORN.find(w => w[0] === i)[1], WORN.find(w => w[0] === i)[1].toLowerCase()) : cell());
  const open = make("p", {className: "open"});
  const main = group("Inventory", "main", cells.slice(9, 36)), hotbar = group("Hotbar", "hotbar", cells.slice(0, 9));
  const armor = group("Armor", "armor", [...WORN.map(w => cells[w[0]]), cells[40]]);
  armor.grid.append(make("span", {className: "soft", textContent: "Off hand"}));
  const baubles = group("Baubles", "baubles", []), ender = group("Ender chest", "ender", Array.from({length: 27}, () => cell()));
  const packs = make("div", {className: "packs"});
  const pair = make("div", {className: "pair"}, armor.box, baubles.box);
  main.title.replaceWith(make("h2", {textContent: "Inventory"})); main.more.replaceWith(open);
  root.replaceChildren(main.box, hotbar.box, pair, packs, ender.box);
  packs.hidden = ender.box.hidden = baubles.box.hidden = true;

  let row = null, items = null, bag = null, held = -1, shape = "", worn = "";
  /** The 41 slots of the film. */
  function inventory(slots, kinds) {
    const before = kinds === items ? row : null;  // the numbers of the items are different in every scene
    slots.forEach((entry, i) => {
      const grew = before && entry && (!before[i] || before[i][0] !== entry[0] || before[i][1] < entry[1]);
      fill(cells[i], entry, kinds); cells[i].classList.remove("new");
      if (grew) { void cells[i].offsetWidth; cells[i].classList.add("new"); }
    });
    row = slots; items = kinds;
  }
  function state(slot, points) {
    if (slot !== held) { held = slot; cells.forEach((c, i) => c.classList.toggle("held", i === slot)); }
    const text = points ? points + (points === 1 ? " point" : " points") : "";
    if (armor.more.textContent !== text) armor.more.textContent = text;
  }
  const opened = name => { const text = name ? "Open now: " + name : ""; if (open.textContent !== text) open.textContent = text; };
  /** The answer of bag-<clock>, or null when there is none. */
  function rest(answer) {
    bag = answer;
    settings();
    if (!bag) return;
    const kinds = bag.items || [], slots = bag.baubles && bag.baubles.length ? bag.baubles : BAUBLES.map(slot => ({slot, item: 0})), names = slots.map(b => b.slot).join();
    if (names !== worn) {
      worn = names;
      baubles.grid.replaceChildren(...slots.map(b => cell(b.slot)));
      if (slots.length) baubles.grid.firstChild.tabIndex = 0;
      // The name stands in the empty slot, as the mod has a picture there that the recording does not.
      [...baubles.grid.children].forEach((c, i) => c.append(make("span", {className: "word", textContent: slots[i].slot})));
    }
    slots.forEach((b, i) => fill(baubles.grid.children[i], b.item, kinds));
    const all = bag.backpacks || [], form = JSON.stringify(all.map(b => [b.name, b.where, b.columns, b.slots.length]));
    if (form !== shape) {
      shape = form;
      packs.replaceChildren(...all.map(b => { const g = group(bare(b.name), "pack", b.slots.map(() => cell()), b.columns || 9); g.more.textContent = b.where || ""; return g.box; }));
    }
    all.forEach((b, i) => { const grid = packs.children[i].querySelector(".slots"); b.slots.forEach((entry, k) => fill(grid.children[k], entry, kinds)); });
    if (bag.ender) ender.slots.forEach((c, i) => fill(c, bag.ender[i], kinds));
  }
  function settings() {
    const some = bag && (bag.baubles || []).some(b => b.item);
    if (want.emptyBaubles && !bag && !worn) { rest({items: [], baubles: []}); bag = null; }
    main.box.hidden = hotbar.box.hidden = !want.inventory;
    armor.box.hidden = !want.worn; baubles.box.hidden = !(want.baubles && (some || want.emptyBaubles));
    pair.classList.toggle("two", !armor.box.hidden && !baubles.box.hidden);
    packs.hidden = !(want.backpack && bag && (bag.backpacks || []).length); ender.box.hidden = !(want.ender && bag && bag.ender && bag.ender.some(Boolean));  // 27 empty slots would only push the thoughts away
    root.hidden = ![...root.querySelectorAll(".group")].some(g => !g.hidden && !g.parentNode.hidden);
  }

  // The tooltip: with the mouse, with a finger until the next touch, and with the arrow keys.
  const told = slot => tip.show(slot && holds.get(slot), slot);
  root.addEventListener("pointerover", e => { if (e.pointerType === "mouse") told(e.target.closest(".slot")); });
  root.addEventListener("pointerleave", e => { if (e.pointerType === "mouse") tip.hide(); });
  root.addEventListener("click", e => told(e.target.closest(".slot")));
  root.addEventListener("focusin", e => { if (e.target.matches(".slot:focus-visible")) told(e.target); });
  root.addEventListener("focusout", tip.hide);
  settings();
  return {inventory, state, opened, rest, settings};
}
