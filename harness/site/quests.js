// The quest book, as the screen of Better Questing: chapters, a map to drag and zoom, and the details of a quest.
const make = (tag, props = {}, ...inside) => { const e = Object.assign(document.createElement(tag), props); e.append(...inside); return e; };
const SVG = "http://www.w3.org/2000/svg";
const WORDS = {done: "Done", open: "Open", locked: "Locked"};
const COLORS = {0: "#8b96a2", 1: "#7f97f0", 2: "#55c26a", 3: "#4fc3c3", 4: "#ef7a72", 5: "#cf86e8", 6: "#f3b04a", 7: "#c3ccd5", 8: "#99a4af", 9: "#8ea2ff",
                a: "#7be88a", b: "#7ce6ea", c: "#ff8f88", d: "#f3a0ee", e: "#f4e57c", f: "#ffffff"};
const STYLES = {l: "qb-bold", m: "qb-strike", n: "qb-under", o: "qb-italic", k: "qb-secret"};
const NEAR = 0.15, FAR = 6;  // the limits of the zoom, in pixels for a unit of the book
const bare = text => (text || "").replace(/§./g, "").trim();
const number = n => n.toLocaleString("en");
const short = n => n < 10000 ? String(n) : n < 1e6 ? Math.floor(n / 1000) + "k" : Math.floor(n / 1e5) / 10 + "M";
const clamp = (v, low, high) => Math.max(low, Math.min(high, v));

/** The text of the book with its § codes as colours and styles. */
function styled(text, props = {}) {
  const out = make("p", props);
  let color = "", styles = new Set();
  for (const part of text.trim().split(/(§.)/s)) {
    const code = /^§.$/s.test(part) ? part[1].toLowerCase() : null;
    if (code === null) {
      if (!part) continue;
      const span = make("span", {className: [...styles].join(" "), textContent: part});
      span.style.color = color; out.append(span);
    } else if (STYLES[code]) styles.add(STYLES[code]);
    else if (COLORS[code] || code === "r") { color = COLORS[code] || ""; styles = new Set(); }
  }
  return out;
}
function time(ticks) {
  const s = ticks / 20;
  return s < 1 ? "at any time" : "every " + (s < 90 ? Math.round(s) + " seconds" : s < 5400 ? Math.round(s / 60) + " minutes" : Math.round(s / 360) / 10 + " hours");
}

/** ROOT is an empty dialog, LOAD gets the book (questbook.py), WATCH(id) shows the moment in which a quest was done. */
export function createBook({root, load, watch}) {
  let book = null, loading = null, chapter = null, chosen = null, news = {state: {}, doneAt: {}, way: [], score: null}, showWay = false;
  let view = {x: 0, y: 0, k: 1}, moved = false, back = null, ticket = 0;
  const views = new Map(), homes = new Map(), after = new Map(), texts = new Map(), spots = new Map(), missing = new Set();

  // ---- The frame of the screen ----
  const button = (text, label, onclick, className = "") => make("button", {type: "button", textContent: text, title: label, ariaLabel: label, onclick, className});
  const count = make("span", {className: "qb-count"});
  const search = make("input", {type: "search", className: "qb-search", placeholder: "Search quests and items", ariaLabel: "Search quests and items", autocomplete: "off"});
  const hits = make("div", {className: "qb-hits", hidden: true});
  const path = make("button", {type: "button", title: "Mark the quests that lead to the end of the pack", className: "qb-path", textContent: "Way to the end", ariaPressed: "false"});
  const chapters = make("nav", {className: "qb-chapters", ariaLabel: "Chapters"});
  const title = make("h3"), about = make("p", {className: "qb-about"});
  const world = make("div", {className: "qb-world"}), tip = make("div", {className: "qb-tip", hidden: true});
  const map = make("div", {className: "qb-map", tabIndex: -1, autofocus: true}, world, tip);
  const legend = make("div", {className: "qb-legend"}, ...[["locked", "Locked"], ["open", "Open"], ["done", "Done"], ["main", "Main quest"]]
    .map(([name, text]) => make("span", {}, make("i", {className: "qb-frame qb-" + (name === "main" ? "locked qb-main" : name)}), text)));
  const zoom = make("div", {className: "qb-zoom"}, button("+", "Zoom in", () => scale(1.3)), button("−", "Zoom out", () => scale(1 / 1.3)),
    button("Fit", "Show the whole chapter", () => { fit(true); glide(); }));
  const sheet = make("aside", {className: "qb-sheet", hidden: true, ariaLabel: "Quest"});
  const notice = make("div", {className: "qb-notice", role: "status"});
  const area = make("div", {className: "qb-area"}, map, legend, zoom);
  root.classList.add("qb"); root.setAttribute("aria-label", "Quest book");
  root.replaceChildren(
    make("header", {className: "qb-head"}, make("h2", {textContent: "Quest book"}), count, make("div", {className: "qb-find"}, search, hits), path,
      make("button", {type: "button", className: "qb-close", textContent: "Close", onclick: () => close()})),
    make("div", {className: "qb-body"}, chapters, make("section", {className: "qb-middle"}, make("div", {className: "qb-title"}, title, about), area), sheet, notice));

  // ---- Small parts ----
  const stateOf = id => news.state[id] || "locked";
  const quest = id => book.quests[id];
  const nameOf = id => quest(id) ? bare(quest(id).name) : "Quest " + id + ", which is not in the book";
  const itemOf = ref => (ref && book.items[ref.key]) || {name: "", tip: []};
  function icon(ref) {
    const box = make("span", {className: "qb-icon"});
    if (!ref || missing.has(ref.key)) { box.classList.add("qb-none"); return box; }
    const img = make("img", {src: "icon-" + ref.key, alt: "", decoding: "async", draggable: false});
    img.onerror = () => { missing.add(ref.key); img.remove(); box.classList.add("qb-none"); };
    box.append(img);
    return box;
  }
  const frame = (id, ...more) => make("span", {className: "qb-frame qb-" + stateOf(id) + (quest(id)?.main ? " qb-main" : "")}, icon(quest(id)?.icon), ...more);
  const home = id => { const all = homes.get(Number(id)) || []; return all.includes(chapter) ? chapter : all[0]; };

  // ---- Chapters ----
  function list() {
    chapters.replaceChildren(...book.chapters.map(c => {
      const b = make("button", {type: "button", title: bare(c.desc), onclick: () => { hide(); enter(c); }}, icon(c.icon),
        make("span", {className: "qb-name", textContent: bare(c.name)}), make("span", {className: "qb-soft"}), make("i", {className: "qb-part"}, make("i")));
      return b;
    }));
    counts();
  }
  function counts() {
    const all = Object.keys(book.quests), [done, whole] = news.score || [all.filter(id => stateOf(id) === "done").length, all.length];
    count.textContent = done + " of " + whole + " done";
    book.chapters.forEach((c, i) => {
      const n = c.quests.filter(q => stateOf(q.id) === "done").length, b = chapters.children[i];
      b.children[2].textContent = n + " of " + c.quests.length;
      b.lastChild.firstChild.style.width = 100 * n / (c.quests.length || 1) + "%";
      b.classList.toggle("qb-full", n === c.quests.length);
      if (c === chapter) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current");
    });
  }

  // ---- The map ----
  const lines = {};
  function enter(c, first = true) {
    if (chapter) views.set(chapter, {...view, moved});
    chapter = c; spots.clear(); tip.hidden = true;
    title.textContent = c ? bare(c.name) : ""; about.textContent = c ? bare(c.desc) : ""; about.title = about.textContent;
    const svg = document.createElementNS(SVG, "svg");
    svg.setAttribute("aria-hidden", "true");
    for (const name of ["way", "locked", "open", "done", "near"]) {
      lines[name] = document.createElementNS(SVG, "path"); lines[name].setAttribute("class", "qb-line qb-line-" + name); svg.append(lines[name]);
    }
    const buttons = [...(c ? c.quests : [])].sort((a, b) => a.y - b.y || a.x - b.x).map(q => {
      const b = make("button", {type: "button"}, icon(quest(q.id).icon));
      b.style.cssText = `left:${q.x}px;top:${q.y}px;width:${q.w}px;height:${q.h}px`;
      b.dataset.id = q.id; spots.set(q.id, {...q, button: b});
      return b;
    });
    world.replaceChildren(svg, ...buttons);
    paint(); counts();
    const old = views.get(c);
    if (old?.moved) { view = {x: old.x, y: old.y, k: old.k}; moved = true; bound(); place(); } else if (first) start(); else fit(true);
    const mark = chapters.querySelector("[aria-current]");
    if (mark) chapters.scrollTo({left: mark.offsetLeft - (chapters.clientWidth - mark.offsetWidth) / 2, top: mark.offsetTop - chapters.clientHeight / 2});
  }
  /** The line from a quest to one that needs it, with a small arrow in the middle. */
  function line(from, to) {
    const ax = from.x + from.w / 2, ay = from.y + from.h / 2, bx = to.x + to.w / 2, by = to.y + to.h / 2, long = Math.hypot(bx - ax, by - ay);
    if (!long) return "";
    const ux = (bx - ax) / long, uy = (by - ay) / long;
    // In the middle of the part that the two frames do not cover.
    const edge = q => Math.min(q.w / 2 / Math.abs(ux || 1e-9), q.h / 2 / Math.abs(uy || 1e-9)), at = (edge(from) + long - edge(to)) / 2;
    const p = (along, side) => (ax + ux * along - uy * side).toFixed(1) + " " + (ay + uy * along + ux * side).toFixed(1);
    return `M${p(0, 0)}L${p(long, 0)}` + (long > edge(from) + edge(to) + 6 ? `M${p(at - 2, -2.6)}L${p(at + 1.6, 0)}L${p(at - 2, 2.6)}` : "");
  }
  function paint() {
    const way = new Set(showWay ? news.way.map(Number) : []), drawn = {way: "", locked: "", open: "", done: "", near: ""};
    for (const [id, spot] of spots) {
      const state = stateOf(id), b = spot.button;
      b.className = "qb-frame qb-" + state + (quest(id).main ? " qb-main" : "") + (way.has(id) ? " qb-on-way" : "") + (id === chosen ? " qb-chosen" : "");
      b.setAttribute("aria-label", nameOf(id) + ", " + WORDS[state].toLowerCase());
      for (const n of quest(id).needs) {
        const from = spots.get(n);
        if (!from) continue;
        const d = line(from, spot);
        drawn[state] += d;
        if (way.has(id) && way.has(n)) drawn.way += d;
        if (id === chosen || n === chosen) drawn.near += d;
      }
    }
    for (const name in drawn) lines[name]?.setAttribute("d", drawn[name]);
  }
  function place() { world.style.transform = `translate(${view.x}px,${view.y}px) scale(${view.k})`; }
  let still = 0;
  function glide() { map.classList.add("qb-glide"); clearTimeout(still); still = setTimeout(() => map.classList.remove("qb-glide"), 260); }
  const stop = () => { clearTimeout(still); map.classList.remove("qb-glide"); };
  /** The part of the map that no sheet covers. */
  function room() {
    const box = map.getBoundingClientRect(), over = sheet.hidden ? null : sheet.getBoundingClientRect();
    const covered = over && over.left < box.right - 1 && over.top < box.bottom ? box.bottom - over.top : 0;
    return {w: box.width, h: Math.max(80, box.height - covered)};
  }
  function edges() {
    const all = [...spots.values()];
    if (!all.length) return {x: 0, y: 0, w: 100, h: 100};
    const x = Math.min(...all.map(q => q.x)), y = Math.min(...all.map(q => q.y));
    return {x, y, w: Math.max(...all.map(q => q.x + q.w)) - x, h: Math.max(...all.map(q => q.y + q.h)) - y};
  }
  function centre(x, y) { const r = room(); view.x = r.w / 2 - x * view.k; view.y = r.h / 2 - y * view.k; place(); }
  function fit(always) {
    const e = edges(), r = room();
    if (!r.w || !r.h) return;
    view.k = clamp(Math.min((r.w - 48) / e.w, (r.h - 96) / e.h), NEAR, 2.4);
    moved = false;
    if (!always && view.k < 1.3) {  // too small to touch: begin at the quests that can be done now
      view.k = 1.3; moved = true;
      const open = [...spots.values()].filter(q => stateOf(q.id) === "open"), q = open[0] || [...spots.values()][0];
      const cx = clamp(q.x + q.w / 2, e.x + r.w / 2 / 1.3 - 20, e.x + e.w - r.w / 2 / 1.3 + 20), cy = clamp(q.y + q.h / 2, e.y + r.h / 2 / 1.3 - 20, e.y + e.h - r.h / 2 / 1.3 + 20);
      return centre(e.w * 1.3 < r.w ? e.x + e.w / 2 : cx, e.h * 1.3 < r.h ? e.y + e.h / 2 : cy);
    }
    centre(e.x + e.w / 2, e.y + e.h / 2);
  }
  const start = () => fit(false);
  /** Moves the map no further than needed to have the quest in sight. */
  function reveal(id) {
    const q = spots.get(Number(id));
    if (!q) return;
    if (view.k < 1) { view.k = 1.3; centre(q.x + q.w / 2, q.y + q.h / 2); moved = true; return; }
    const r = room(), edge = 40, left = view.x + q.x * view.k, top = view.y + q.y * view.k, w = q.w * view.k, h = q.h * view.k;
    const dx = left < edge ? edge - left : Math.min(0, r.w - edge - left - w), dy = top < edge ? edge - top : Math.min(0, r.h - edge - top - h);
    if (dx || dy) { view.x += dx; view.y += dy; moved = true; glide(); place(); }
  }
  function scale(by, x, y) {
    const r = room(), k = clamp(view.k * by, NEAR, FAR);
    if (x === undefined) { x = r.w / 2; y = r.h / 2; glide(); }
    view.x = x - (x - view.x) * k / view.k; view.y = y - (y - view.y) * k / view.k; view.k = k; moved = true; tip.hidden = true;
    bound(); place();
  }
  function pan(dx, dy) { view.x += dx; view.y += dy; moved = true; tip.hidden = true; bound(); place(); }
  /** Some of the chapter always stays in sight. */
  function bound() {
    const e = edges(), r = room(), k = view.k, keep = 60;
    view.x = clamp(view.x, keep - (e.x + e.w) * k, r.w - keep - e.x * k); view.y = clamp(view.y, keep - (e.y + e.h) * k, r.h - keep - e.y * k);
  }

  // One finger or the mouse drags, two fingers zoom. A click on a quest is a click only when nothing moved.
  const fingers = new Map();
  let dragged = false, began = null;
  const grip = () => {
    const [a, b = a] = [...fingers.values()], box = map.getBoundingClientRect();
    return {x: (a.x + b.x) / 2 - box.left, y: (a.y + b.y) / 2 - box.top, far: Math.hypot(a.x - b.x, a.y - b.y)};
  };
  map.addEventListener("pointerdown", e => {
    if (e.button) return;
    stop();
    if (!fingers.size) dragged = false;
    fingers.set(e.pointerId, {x: e.clientX, y: e.clientY}); began = grip();
    if (fingers.size > 1) dragged = true;
  });
  map.addEventListener("pointermove", e => {
    if (!fingers.has(e.pointerId)) return;
    const old = grip();
    if (!dragged && Math.hypot(e.clientX - began.x - map.getBoundingClientRect().left, e.clientY - began.y - map.getBoundingClientRect().top) < 6) return;
    if (!dragged || !map.hasPointerCapture(e.pointerId)) { dragged = true; map.setPointerCapture(e.pointerId); map.classList.add("qb-dragging"); }
    fingers.set(e.pointerId, {x: e.clientX, y: e.clientY});
    const now = grip();
    if (old.far && now.far) scale(now.far / old.far, old.x, old.y);
    pan(now.x - old.x, now.y - old.y);
  });
  const up = e => { fingers.delete(e.pointerId); if (!fingers.size) map.classList.remove("qb-dragging"); else began = grip(); };
  // A finger that never moved is not captured, so its end may come from outside the map.
  root.addEventListener("pointerup", up); root.addEventListener("pointercancel", up);
  map.addEventListener("click", e => {
    if (dragged && e.detail) { dragged = false; return; }
    const b = e.target.closest("button");
    if (b) select(Number(b.dataset.id), {focus: !e.detail}); else hide();
  });
  map.addEventListener("wheel", e => {
    e.preventDefault(); stop();
    const box = map.getBoundingClientRect(), step = e.deltaY * (e.deltaMode === 1 ? 24 : e.deltaMode ? 300 : 1);
    scale(Math.exp(-clamp(step, -240, 240) * (e.ctrlKey ? 0.01 : 0.0018)), e.clientX - box.left, e.clientY - box.top);
  }, {passive: false});
  map.addEventListener("scroll", () => { map.scrollTop = map.scrollLeft = 0; });  // the browser scrolls to a focused button by itself

  function hint(b) {
    tip.hidden = !b;
    if (!b) return;
    const id = Number(b.dataset.id), state = stateOf(id), away = lacking(id), hour = news.doneAt[id];
    tip.replaceChildren(make("b", {textContent: nameOf(id)}), make("div", {className: "qb-is-" + state, textContent: WORDS[state]
      + (state === "done" && hour !== undefined && hour !== null ? " after " + hour + " hours" : "")}),
      ...(state === "locked" && away.length ? [make("div", {textContent: "Needs " + away.slice(0, 3).map(nameOf).join(", ") + (away.length > 3 ? " and more" : "")})] : []));
    const box = map.getBoundingClientRect(), at = b.getBoundingClientRect();
    const below = at.bottom - box.top + 8, x = at.left - box.left + at.width / 2 - tip.offsetWidth / 2;
    tip.style.left = clamp(x, 6, Math.max(6, box.width - tip.offsetWidth - 6)) + "px";
    tip.style.top = (below + tip.offsetHeight > box.height ? Math.max(6, at.top - box.top - tip.offsetHeight - 8) : below) + "px";
  }
  map.addEventListener("pointerover", e => { if (e.pointerType === "mouse" && !fingers.size) hint(e.target.closest("button")); });
  map.addEventListener("pointerleave", () => hint(null));
  map.addEventListener("focusin", e => {
    if (!e.target.matches("button:focus-visible")) return;
    reveal(e.target.dataset.id); hint(e.target);
  });
  map.addEventListener("focusout", () => hint(null));

  // ---- The details of a quest ----
  const lacking = id => quest(id).needs.filter(n => stateOf(n) !== "done");
  const HOW = {OR: "One of these is enough.", XOR: "Exactly one of these must be done, not more.", NOR: "None of these may be done.",
               NAND: "Not all of these may be done.", XNOR: "All but one of these must be done."};
  const how = q => q.needs.length === 1 && /^X?OR$/.test(q.logic) ? undefined : HOW[q.logic];
  function link(id) {
    if (!quest(id)) return make("p", {className: "qb-soft", textContent: nameOf(id)});
    const where = home(id), other = where !== chapter, state = stateOf(id);
    return make("button", {type: "button", className: "qb-link", onclick: () => select(id, {go: true, focus: true})}, frame(id),
      make("span", {}, make("span", {className: "qb-name", textContent: nameOf(id)}),
        make("span", {className: "qb-soft"}, make("span", {className: "qb-is-" + state, textContent: WORDS[state]}),
          other ? where ? ", in the chapter " + bare(where.name) : ", in no chapter" : "")));
  }
  const slot = (ref, name, lines) => {
    const n = ref.count || 1, item = itemOf(ref), box = make("div", {className: "qb-item", title: [name, ...(item.tip || []).map(bare)].join("\n")},
      make("span", {className: "qb-slot"}, icon(ref), ...(n > 1 && !ref.fluid ? [make("b", {textContent: short(n)})] : [])), make("span", {}, make("span", {className: "qb-name", textContent: name})));
    for (const text of lines) box.lastChild.append(make("span", {className: "qb-soft", textContent: text}));
    return box;
  };
  function item(ref) {
    return slot(ref, bare(itemOf(ref).name), [...(ref.count >= 10000 ? [number(ref.count) + " of them"] : []), ...(ref.ore ? ["or any other " + ref.ore] : [])]);
  }
  /** A task or a reward, whatever its type: Book.static() gives them all the same shape. */
  function part(t) {
    const box = make("div", {className: "qb-task"}, make("h4", {textContent: bare(t.title)}));
    box.append(...(t.items || []).map(item), ...(t.fluids || []).map(f => slot(f, bare(f.name), [number(f.amount) + " mB"])));
    for (const e of t.entities || []) box.append(make("p", {textContent: number(e.count) + " × " + e.name}));
    if (t.energy) box.append(make("p", {textContent: number(t.energy) + " RF"}));
    if (t.xp) box.append(make("p", {textContent: t.xp}));
    for (const f of t.facts || []) box.append(make("p", {className: "qb-soft", textContent: bare(f)}));
    if (t.command) box.append(make("details", {}, make("summary", {textContent: "Show the command"}), make("pre", {textContent: t.command})));
    return box;
  }
  const block = (name, note, ...inside) => make("section", {}, make("h3", {textContent: name}), ...(note ? [make("p", {className: "qb-soft", textContent: note})] : []), ...inside);
  function details() {
    const q = quest(chosen), state = stateOf(chosen), hour = news.doneAt[chosen], away = lacking(chosen), next = after.get(chosen) || [];
    const word = state === "done" && hour !== undefined && hour !== null ? "Done after " + hour + " hours of the game" : WORDS[state];
    const where = home(chosen), out = [make("div", {className: "qb-top"}, frame(chosen), make("div", {}, make("h2", {textContent: bare(q.name), tabIndex: -1}),
      make("p", {className: "qb-is-" + state, textContent: word}), ...(where ? [] : [make("p", {className: "qb-soft", textContent: "In no chapter"})])),
      button("×", "Close this quest", () => hide(true), "qb-shut"))];
    if (state === "done" && watch) out.push(make("button", {type: "button", className: "qb-watch", textContent: "Watch how it was done", onclick: () => { close(); watch(chosen); }}));
    if (state === "locked") {
      const plain = !how(q);
      out.push(make("section", {className: "qb-lack"},
        make("p", {textContent: plain ? away.length === 1 ? "This quest must be done first:" : "These quests must be done first:" : how(q)}), ...(plain ? away : q.needs).map(link)));
    }
    if (bare(q.desc) && q.desc !== "No Description") out.push(styled(q.desc, {className: "qb-desc"}));
    if (q.tasks.length) out.push(block(q.tasks.length > 1 ? "Tasks" : "Task", q.tasks.length > 1 ? {OR: "One of them is enough.", XOR: "Exactly one of them.",
      NOR: "None of them may be done.", NAND: "Not all of them may be done.", XNOR: "All but one of them."}[q.task_logic] || (q.in_order ? "All of them, one after the other." : "All of them.") : "", ...q.tasks.map(part)));
    if (q.rewards.length) out.push(block(q.rewards.length > 1 ? "Rewards" : "Reward", "", ...q.rewards.map(part)));
    const known = state === "locked" && (how(q) || away.length === q.needs.length);  // the box at the top has them all
    if (q.needs.length && !known) out.push(block("Needs", state === "locked" ? "" : how(q), ...q.needs.map(link)));
    if (next.length) out.push(block("Unlocks", "", ...next.map(link)));
    const more = [q.main && "This is a main quest.", q.repeat !== null && q.repeat !== undefined && "It can be done again " + time(q.repeat) + ".",
                  q.auto_claim && "The reward comes by itself.", q.hidden].filter(Boolean);
    if (more.length) out.push(make("p", {className: "qb-soft", textContent: more.join(" ")}));
    return out;
  }
  function select(id, {go = false, focus = false} = {}) {
    id = Number(id);
    if (!quest(id)) return;
    const c = home(id);
    if (sheet.hidden) back = document.activeElement;
    chosen = id;
    sheet.hidden = false;
    if (go && c && c !== chapter) enter(c, false);
    sheet.replaceChildren(...details()); sheet.scrollTop = 0;
    paint(); tip.hidden = true;
    reveal(id);
    if (focus) sheet.querySelector("h2").focus({preventScroll: true});
  }
  function hide(focus) {
    if (sheet.hidden) return;
    const b = spots.get(chosen)?.button;
    sheet.hidden = true; chosen = null; paint();
    if (focus) (b || (back?.isConnected ? back : search)).focus({preventScroll: true});
  }

  // ---- Search ----
  function index() {
    for (const [id, q] of Object.entries(book.quests)) {
      const parts = [...q.tasks, ...q.rewards], words = parts.flatMap(t => [...(t.items || []).map(i => itemOf(i).name + " " + (i.ore || "")), ...(t.fluids || []).map(f => f.name),
        ...(t.entities || []).map(e => e.name), t.title, ...(t.facts || [])]);
      texts.set(Number(id), [bare(q.name).toLowerCase(), bare([itemOf(q.icon).name, ...words].join("\n")).toLowerCase(), bare(q.desc).toLowerCase()]);
      for (const n of q.needs) { if (!after.has(n)) after.set(n, []); after.get(n).push(Number(id)); }
    }
    for (const c of book.chapters) for (const q of c.quests) homes.set(q.id, [...(homes.get(q.id) || []), c]);
  }
  function find() {
    const words = search.value.toLowerCase().split(/\s+/).filter(Boolean);
    hits.hidden = !words.length;
    if (!words.length || !book) return;
    const found = [];
    for (const [id, text] of texts) {
      // Where the words are: all in the name is best, then the items, then the description.
      const rank = [1, 2, 3].find(n => words.every(w => text.slice(0, n).some(t => t.includes(w))));
      if (rank) found.push([rank, id]);
    }
    found.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    hits.replaceChildren(make("p", {className: "qb-soft", textContent: found.length ? found.length + (found.length === 1 ? " quest" : " quests") + (found.length > 50 ? ", the first 50:" : "") : "No quest has these words"}),
      ...found.slice(0, 50).map(([, id]) => {
        const c = home(id);
        return make("button", {type: "button", className: "qb-link", onclick: () => { search.value = ""; find(); select(id, {go: true, focus: true}); }}, frame(id),
          make("span", {}, make("span", {className: "qb-name", textContent: nameOf(id)}), make("span", {className: "qb-soft", textContent: c ? bare(c.name) : "In no chapter"})));
      }));
    hits.scrollTop = 0;
  }
  search.oninput = find;
  root.addEventListener("pointerdown", e => { if (!e.target.closest(".qb-find")) hits.hidden = true; });
  search.onfocus = () => { if (search.value) hits.hidden = false; };

  // ---- Keys and the window ----
  path.onclick = () => { showWay = !showWay; path.setAttribute("aria-pressed", showWay); paint(); };
  root.addEventListener("keydown", e => {
    e.stopPropagation();  // the page behind has keys of its own
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.target === search) {
      if (e.key === "Escape" && search.value) { e.preventDefault(); search.value = ""; find(); }
      if (e.key === "Enter" && !hits.hidden) hits.querySelector("button")?.click();
      if (e.key === "ArrowDown" && !hits.hidden) { e.preventDefault(); hits.querySelector("button")?.focus(); }
      return;
    }
    if (hits.contains(e.target) && /^Arrow(Up|Down)$/.test(e.key)) {
      e.preventDefault();
      const next = e.key === "ArrowDown" ? e.target.nextElementSibling : e.target.previousElementSibling;
      (next?.matches("button") ? next : e.key === "ArrowUp" ? search : e.target).focus();
      return;
    }
    const reading = sheet.contains(e.target) || chapters.contains(e.target);
    const step = {ArrowLeft: [80, 0], ArrowRight: [-80, 0], ArrowUp: [0, 80], ArrowDown: [0, -80]}[e.key];
    if (step && !reading) { e.preventDefault(); glide(); pan(...step); }
    else if (e.key === "+" || e.key === "=") scale(1.3); else if (e.key === "-") scale(1 / 1.3); else if (e.key === "0") { fit(true); glide(); }
  });
  let size = "";
  new ResizeObserver(() => {
    if (!chapter || !root.open) return;
    const now = innerWidth + " " + innerHeight, other = now !== size;  // not when only the sheet has opened or closed
    size = now;
    if (!moved && other && chosen === null) start(); else { bound(); place(); }
    if (chosen !== null) reveal(chosen);
  }).observe(map);

  // ---- What the page uses ----
  async function open(id) {
    const mine = ++ticket;
    if (!root.open) root.showModal();
    if (!book) {
      notice.hidden = false; notice.textContent = "Opening the quest book";
      loading = loading || Promise.resolve().then(load);
      try {
        const got = await loading;
        if (!book) { book = got; index(); list(); }
      } catch (e) {
        console.error(e); loading = null;
        notice.replaceChildren(make("p", {textContent: "The quest book did not load."}), make("button", {type: "button", textContent: "Try again", onclick: () => open(id)}));
        return;
      }
      if (mine !== ticket || !root.open) return;
    }
    notice.hidden = true; path.hidden = !news.way.length;
    if (id !== undefined && id !== null && quest(id)) { if (!chapter && !home(id) && book.chapters.length) enter(book.chapters[0], false); select(id, {go: true}); }
    else if (!chapter && book.chapters.length) {
      // The first look is at a chapter where something can be done.
      enter(book.chapters.find(c => c.quests.some(q => stateOf(q.id) === "open") && c.quests.some(q => stateOf(q.id) === "done")) || book.chapters[0]);
    }
  }
  function close() { if (root.open) root.close(); }
  function update({state = news.state, doneAt = news.doneAt, way = news.way, score = news.score} = {}) {
    const same = JSON.stringify(news) === JSON.stringify({state, doneAt, way, score});
    news = {state, doneAt, way, score};
    path.hidden = !way.length;
    if (!book || same) return;
    counts(); paint();
    if (chosen === null) return;
    const top = sheet.scrollTop, inside = sheet.contains(document.activeElement);
    sheet.replaceChildren(...details()); sheet.scrollTop = top;
    if (inside) sheet.querySelector("h2").focus({preventScroll: true});
  }
  return {open, close, update};
}
