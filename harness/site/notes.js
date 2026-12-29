// The notes that the model keeps for itself: when it changed them, what it deleted and what it added. The data is that of notebook and
// notebook-<id> (harness/notebook.py). It is ahead of the picture by about a minute, so only what is not after the picture is ever shown.
const make = (tag, props = {}, ...inside) => { const e = Object.assign(document.createElement(tag), props); e.append(...inside); return e; };
const lines = n => n.toLocaleString("en") + (n === 1 ? " line" : " lines");
const NEAR = 180;  // seconds that the picture can go on between two looks and still have played (it skips a part of a long pause), and not been moved
const LATE = 1800;  // seconds; a program tells of its write only when it ends, so an update can come when the picture is past it already
const STAYS = 6000;  // ms of the message over the picture
const FOLD = 4;  // so many lines without a change are folded, beside one that stays in sight next to a change
const MANY = 60;  // updates in the list at once
const SOON = 0.5;  // seconds; a click on a time ends a little before or after it

/** What an update did, in words. */
export function words(u) {
  if (!u.removed && u.added && u.first) return "The first notes, " + lines(u.added);
  if (u.added && u.removed) return lines(u.added) + " added, " + u.removed.toLocaleString("en") + " deleted";
  return u.added ? lines(u.added) + " added" : u.removed ? lines(u.removed) + " deleted" : u.order ? "Only the order changed" : "Only empty lines changed";
}

// ---- The data, once for the panel and the message ----
let source = null, panel = null;
function open(fetchJson) {
  if (source) return source;
  const known = new Map(), listeners = [];
  let key = null, busy = false, again = 0;
  source = {
    updates: [], good: false, listeners,
    /** STATE is the answer of live-...: its "notebook" is the version of the list. Without that every step of the run can have changed it. */
    async news(state) {
      const now = state ? String(state.notebook ?? state.log) : "";
      if (busy || now === key || performance.now() < again) return;
      busy = true;
      try {
        const told = await fetchJson("notebook");
        key = now; again = state && state.notebook !== undefined ? 0 : performance.now() + 5000;
        source.updates = told.updates.map((u, i) => ({...u, first: !i})); source.good = true;
      } catch (e) { again = performance.now() + 10000; }
      busy = false;
      for (const f of listeners) f();
    },
    /** The rows of one update: a promise, or null when they could not be had a moment ago. */
    rows(id) {
      const had = known.get(id);
      if (had && (!had.failed || performance.now() < had.failed + 5000)) return had.failed ? null : had.promise;
      const entry = {failed: 0};
      entry.promise = fetchJson("notebook-" + id).catch(e => { entry.failed = performance.now(); throw e; });
      known.delete(id); known.set(id, entry);
      if (known.size > 30) known.delete(known.keys().next().value);
      return entry.promise;
    },
  };
  return source;
}
const until = (updates, at) => { let n = updates.length; while (n && updates[n - 1].at > at + SOON) n--; return n; };

// ---- One line ----
/** The text of a line with its Markdown made light: a title is bold, a list has its points, ** and ` are gone. */
function written(parts) {
  const text = parts.map(p => p[0]).join(""), title = text.match(/^#{1,6}\s+/), point = text.match(/^(\s*)[-*]\s+/), space = text.match(/^\s*/)[0];
  const style = Array(text.length).fill(""), skip = (title || point || [space])[0].length;
  const box = make(title ? "b" : "span", {className: title ? "title" : point ? "text point" : "text"});
  const deep = Math.min(6, (point ? point[1] : title ? "" : space).replace(/\t/g, "    ").length / 2);
  if (deep) box.style.setProperty("--deep", deep);
  for (const m of text.matchAll(/\*\*(\S(?:.*?\S)?)\*\*|`([^`]+)`/g)) {
    const mark = m[1] ? 2 : 1;
    style.fill(m[1] ? "b" : "code", m.index, m.index + m[0].length);
    style.fill("none", m.index, m.index + mark); style.fill("none", m.index + m[0].length - mark, m.index + m[0].length);
  }
  let i = 0;
  for (const [piece, changed] of parts) {
    const into = changed ? make("mark") : box, end = i + piece.length;
    for (i = Math.max(i, Math.min(skip, end)); i < end;) {
      let k = i;
      while (k < end && style[k] === style[i]) k++;
      if (style[i] !== "none") into.append(style[i] ? make(style[i], {textContent: text.slice(i, k)}) : text.slice(i, k));
      i = k;
    }
    if (changed && into.childNodes.length) box.append(into);
  }
  return box;
}
const bare = row => !row[3].some(p => p[0].trim());
function line(row, plain) {
  const kind = plain ? "same" : row[0];
  if (bare(row)) return make("div", {className: "line empty"});
  const sign = make("i", {textContent: {gone: "−", new: "+", same: ""}[kind]});
  sign.setAttribute("aria-hidden", "true");
  const heard = kind === "same" ? [] : [make("span", {className: "heard", textContent: kind === "new" ? "Added: " : "Deleted: "})];
  return make("div", {className: "line " + kind}, sign, ...heard, written(plain ? row[3].map(p => [p[0], false]) : row[3]));
}
function changes(rows) {
  const out = [];
  for (let i = 0; i < rows.length;) {
    if (rows[i][0] !== "same") { if (!(bare(rows[i]) && rows[i][0] === "gone")) out.push(line(rows[i])); i++; continue; }
    let end = i;
    while (end < rows.length && rows[end][0] === "same") end++;
    const from = i ? i + 1 : i, to = end < rows.length ? end - 1 : end;  // the lines next to a change stay
    if (to - from < FOLD) out.push(...rows.slice(i, end).map(r => line(r)));
    else {
      const fold = make("details", {}, make("summary", {textContent: lines(to - from) + " without change"}), ...rows.slice(from, to).map(r => line(r)));
      out.push(...rows.slice(i, from).map(r => line(r)), fold, ...rows.slice(to, end).map(r => line(r)));
    }
    i = end;
  }
  return out;
}

// ---- The panel ----
/** ROOT is an empty element. MOMENT() is the clock of the picture or null, SEEK(clock) moves the page there, and LEAVE(), which may be missing, is called
    before the panel comes into sight from the message, for a page that has to leave its full screen by itself. HOUR(clock) writes a time, if the page
    has a way of its own. */
export function createNotes({root, moment, seek, fetchJson, settings, leave, hour}) {
  const data = open(fetchJson), items = new Map();
  let at = null, seen = -1, list = null, chosen = null, follows = true, whole = true, many = MANY, drawn = "", held = null, asked = 0;
  root.classList.add("notes"); root.hidden = true;
  const day = clock => new Date(clock * 1000).toDateString();
  hour ??= clock => new Date(clock * 1000).toLocaleTimeString("en", {hour: "numeric", minute: "2-digit", ...(day(clock) !== day(at ?? clock) ? {weekday: "short"} : {})});
  const kinds = make("div", {className: "choice", role: "tablist", ariaLabel: "What to show"}, ...[[false, "Changes"], [true, "Whole notes"]].map(([value, textContent]) =>
    make("button", {type: "button", role: "tab", textContent, onclick: () => { whole = value; page(); }})));
  const times = make("ol", {className: "times"}), older = make("button", {type: "button", className: "older", textContent: "Show older ones", onclick: () => { many += MANY; seen = -1; draw(); }});
  const about = make("p", {className: "about", tabIndex: -1}), text = make("div", {className: "paper", tabIndex: 0, role: "tabpanel", ariaLabel: "The notes"});
  root.replaceChildren(make("div", {className: "top"}, make("h2", {textContent: "Its notes"}), kinds),
    make("p", {className: "soft", textContent: "What the model wants to remember for later, it writes into this file."}),
    make("div", {className: "book"}, make("div", {className: "all"}, times, older), make("div", {className: "one"}, about, text)));

  const visible = () => data.updates.slice(0, Math.max(0, seen));
  function item(u) {
    const time = make("button", {type: "button", className: "time", title: "Show this moment in the video", onclick: () => { follows = true; seek(entry.at); }});
    const what = make("button", {type: "button", className: "what", textContent: words(u), onclick: () => choose(u.id)});
    const entry = Object.assign(make("li", {}, time, what), {time, what, at: u.at});
    return entry;
  }
  function choose(id) {
    const all = visible();
    chosen = id; follows = Boolean(all.length) && all[all.length - 1].id === id;
    page();
  }
  function draw() {
    at = moment() ?? at;
    root.hidden = settings.notes === false || !data.good || at === null;
    if (root.hidden) return;
    const now = until(data.updates, at);
    if (now === seen && list === data.updates) { if (asked && performance.now() > asked) page(); return; }
    seen = now; list = data.updates;
    const all = visible(), shown = all.slice(-many).reverse(), last = all[all.length - 1];
    const wanted = new Set(shown.map(u => u.id));
    for (const [id, e] of items) if (!wanted.has(id)) { e.remove(); items.delete(id); }
    let place = times.firstChild;
    for (const u of shown) {
      let e = items.get(u.id);
      if (e) place = e.nextSibling; else { items.set(u.id, e = item(u)); times.insertBefore(e, place); }
      const name = hour(e.at = u.at);  // the server can learn the exact time later
      if (e.time.textContent !== name) { e.time.textContent = name; e.time.setAttribute("aria-label", name + ", show this moment in the video"); }
    }
    older.hidden = all.length <= many;
    if (last && (follows || !all.some(u => u.id === chosen))) { if (chosen !== last.id) times.parentNode.scrollTo(0, 0); chosen = last.id; follows = true; }
    if (!last) chosen = null;
    page();
  }
  async function page() {
    [...kinds.children].forEach((b, i) => { b.setAttribute("aria-selected", Boolean(i) === whole); b.tabIndex = Boolean(i) === whole ? 0 : -1; });
    for (const [id, e] of items) { e.classList.toggle("now", id === chosen); e.what.setAttribute("aria-pressed", id === chosen); }
    const key = chosen + "/" + whole, u = data.updates.find(x => x.id === chosen);
    if (key === drawn) return;
    // The picture was moved to a time before the open one: it goes at once, and not when the other one is loaded.
    if (held !== null && !visible().some(x => x.id === held)) { about.replaceChildren(); text.replaceChildren(); text.hidden = true; held = null; }
    if (!u) {
      drawn = key; asked = 0; about.textContent = data.updates.length ? "It has written no notes before this moment." : "It has written no notes yet."; text.replaceChildren(); text.hidden = true;
      return;
    }
    const promise = data.rows(u.id);
    let got = null;
    try { got = promise && await promise; } catch (e) { /* tried again below */ }
    if (chosen + "/" + whole !== key || drawn === key) return;  // somebody has opened another one meanwhile
    text.hidden = false;
    if (!got) {
      about.textContent = "These notes could not be loaded. Trying again."; text.replaceChildren(); drawn = ""; asked = performance.now() + 5000;
      return;
    }
    asked = 0; drawn = key; held = u.id;
    const more = whole ? "The notes at this moment: " + lines(u.lines) + ", " + u.letters.toLocaleString("en") + " letters."
      : [!u.first && u.how === "written again" ? "It wrote the whole file again." : "",
        got.moved.length ? lines(got.moved.length) + (got.moved.length === 1 ? " has" : " have") + " only moved." : ""].filter(Boolean).join(" ");
    const cut = got.cut ? " They are very long, so only the beginning is here." : "";
    about.replaceChildren(make("b", {textContent: whole ? hour(u.at) : words(u) + "."}), " ", make("span", {className: "soft", textContent: more + cut}),
      ...(u.sure ? [] : [make("span", {className: "unsure", textContent: " This change could not be followed in its program. It was found afterwards, so the time is not exact."})]));
    text.replaceChildren(...(whole ? got.rows.filter(r => r[0] !== "gone").map(r => line(r, true)) : changes(got.rows)));
    text.classList.toggle("whole", whole); text.scrollTop = 0;
    const box = times.parentNode, row = items.get(u.id);  // the open one is in sight in the list, and the page itself does not move for it
    if (row) box.scrollTo(Math.max(row.offsetLeft + row.offsetWidth - box.clientWidth, Math.min(box.scrollLeft, row.offsetLeft)), Math.max(row.offsetTop + row.offsetHeight - box.clientHeight, Math.min(box.scrollTop, row.offsetTop)));
  }
  kinds.onkeydown = e => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault(); e.stopPropagation();
    whole = e.key === "ArrowRight"; page(); kinds.children[Number(whole)].focus();
  };
  data.listeners.push(draw);
  panel = {
    /** Open this update and bring it into sight. */
    async show(id) {
      const there = leave && leave();  // true when the page has brought the notes into sight itself
      if (document.fullscreenElement && !document.fullscreenElement.contains(root)) await document.exitFullscreen().catch(() => {});
      draw(); whole = false; choose(id);
      if (!there) root.scrollIntoView({block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth"});
      about.focus({preventScroll: true});
    },
  };
  draw();
  return {draw, show: panel.show, update(state) { data.news(state); draw(); }};
}

// ---- The message over the picture ----
/** ELEMENT is an empty element in the picture. The message comes when the picture plays through an update, not when somebody moves past it. AVOID, which
    may be missing, is another sign at the top of the picture, such as that of a pause: the message goes below it. */
export function toast({element, moment, fetchJson, settings, avoid}) {
  const data = open(fetchJson);
  let before = null, passed = null, told = null, ends = 0;
  element.classList.add("notes-toast"); element.setAttribute("role", "status");
  const button = make("button", {type: "button", hidden: true, onclick: () => { hide(); if (panel && told) panel.show(told.id); }});
  element.replaceChildren(button);
  const off = () => settings.notes === false || settings.notesToast === false || settings.drawn === false;
  function hide() { button.hidden = true; clearTimeout(ends); }
  function wait() { clearTimeout(ends); ends = setTimeout(() => { if (button.matches(":hover, :focus-visible")) wait(); else hide(); }, STAYS); }
  function draw() {
    const now = moment();
    if (now === null || !data.good) return;
    const last = before, u = data.updates[until(data.updates, now) - 1], old = passed;
    before = now; passed = u ? u.id : 0;
    if (told && now < told.at - 2 * SOON || off()) hide();  // the picture was moved to a time before it
    if (!button.hidden) place();
    if (last === null || old === null || now <= last || now - last > NEAR || passed <= old || now - u.at > LATE || off()) return;
    told = u;
    // The small map can have this corner.
    element.classList.toggle("other", Boolean(settings.map && settings.map.on && settings.map.corner === "tl"));
    button.replaceChildren(make("b", {textContent: u.first ? "First notes: " : "Notes updated: "}), u.first ? lines(u.added) : words(u).replace(/^O/, "o"));
    button.hidden = false; place(); wait();
  }
  function place() {
    element.style.top = "";
    if (!avoid || avoid.hidden || element.classList.contains("other")) return;
    const a = element.getBoundingClientRect(), b = avoid.getBoundingClientRect();
    if (a.right > b.left && a.left < b.right && a.bottom > b.top && a.top < b.bottom) element.style.top = b.bottom - element.offsetParent.getBoundingClientRect().top + 8 + "px";
  }
  return {draw, update(state) { data.news(state); draw(); }};
}
