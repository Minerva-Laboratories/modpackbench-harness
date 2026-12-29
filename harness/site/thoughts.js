// What the model writes, beside the picture, like the words of a song: the thought or program that belongs to the moment on the screen is the last
// one, bright, and stays in view until the viewer scrolls. Nothing that comes after that moment is shown: the words of a thought appear over the time
// in which it was written. A touch on one shows its moment.
const make = (tag, props = {}, ...inside) => { const e = Object.assign(document.createElement(tag), props); e.append(...inside); return e; };
const WORDS = "and|as|assert|async|await|break|class|continue|def|del|elif|else|except|finally|for|from|global|if|import|in|is|lambda|nonlocal|not|or|pass|raise|return|try|while|with|yield";
const KNOWN = "print|len|range|int|str|float|list|dict|set|tuple|sorted|min|max|sum|any|all|abs|round|zip|map|filter|enumerate|isinstance|open|type|repr|getattr|setattr|next|iter|exec";
const PYTHON = new RegExp([
  String.raw`(#[^\n]*)`,
  String.raw`((?:\b[rbfuRBFU]{1,2})?(?:"""[\s\S]*?(?:"""|$)|'''[\s\S]*?(?:'''|$)|"(?:\\[\s\S]|[^"\\\n])*"?|'(?:\\[\s\S]|[^'\\\n])*'?))`,
  String.raw`\b(${WORDS})\b`, String.raw`\b(True|False|None|self)\b`,
  String.raw`\b(0x[\da-fA-F]+|\d[\d_]*(?:\.\d+)?(?:e[+-]?\d+)?)\b`,
  String.raw`\b(${KNOWN})(?=\s*\()`, String.raw`([A-Za-z_]\w*)(?=\s*\()`].join("|"), "g");
const COLORS = ["c", "s", "k", "v", "n", "b", "f"];
// Programs have long lines without spaces, so a line may also end after a comma or a bracket.
const plain = text => (text.match(/[^,(]*[,(]|[^,(]+$/g) || []).flatMap(part => /[,(]$/.test(part) ? [part, make("wbr")] : [part]);
function colored(code) {
  const out = make("pre");
  let end = 0;
  for (const m of code.matchAll(PYTHON)) {
    out.append(...plain(code.slice(end, m.index)), make("span", {className: COLORS[m.slice(1).findIndex(x => x !== undefined)], textContent: m[0]}));
    end = m.index + m[0].length;
  }
  out.append(...plain(code.slice(end)));
  return out;
}

const BLOCK = 120, DEEP = 60;  // seconds in one answer of the server (films.py), and how many of them it looks back: a program can run for half an hour
const BEFORE = 24;  // how many are shown before the moment
const SHOWN = 8;  // lines of a program that are open
const still = matchMedia("(prefers-reduced-motion: reduce)");

// PANEL gets the list and BUTTON brings it back to the video. MOMENT tells the time by the clock of what the picture shows, 0 for none, TODAY the time
// now, NEWS a value that changes when the model has written something. HOUR and LONG write a time and a duration. SHOW goes to a moment.
export function createThoughts({panel, button, moment, today, news, hour, long, show}) {
  const blocks = new Map(), written = new Map();
  let follows = true, more = 0, held = "", current = "", asks = false, changes = 0, all = [], made = "";
  const name = x => x.at + x.kind + x.text.length;

  // ---- The words ----
  async function gather(at) {
    if (asks) return;
    const here = Math.floor(at / BLOCK), log = news(), missing = [], old = n => { const b = blocks.get(n); return !b || !b.whole && b.log !== log; };
    if ((here + 1) * BLOCK < today() && old(here + 1)) missing.push(here + 1);
    for (let n = here, have = 0; n > here - DEEP - more && have <= BEFORE + more && missing.length < 6; n--) {
      if (old(n)) missing.push(n);
      have += blocks.has(n) ? blocks.get(n).items.filter(x => x.at <= at).length : 0;
    }
    if (!missing.length) return;
    asks = true;
    const good = await Promise.all(missing.map(async n => {
      try {
        const answer = await fetch("said-" + n, {cache: "no-store"});
        if (answer.ok) blocks.set(n, {...await answer.json(), log});
        return answer.ok;
      } catch (e) { return false; }
    }));
    for (const n of [...blocks.keys()]) if (Math.abs(n - here) > 2 * DEEP + more) blocks.delete(n);
    changes++;
    if (good.includes(false)) await new Promise(ok => setTimeout(ok, 3000));
    asks = false;
  }
  function around(at) {  // all that is known without a gap up to this moment, and a little after it: a thought begins before it is written
    const here = Math.floor(at / BLOCK);
    if (made === here + "/" + changes) return all;
    made = here + "/" + changes; all = [];
    let first = here, free = Infinity, before = null;
    while (blocks.has(first - 1)) first--;
    if (blocks.has(here)) for (let n = first; blocks.has(n) && n <= here + 1; n++) all.push(...blocks.get(n).items);
    // A thought is written while the game stands still, from the end of the program before it. It arrives when it is complete, and often with a
    // sentence for the reader, which belongs to the same moment. When that end is not known, it is only shown from when it was complete.
    for (const x of all) {
      const joins = x.kind !== "program" && before && before.kind === "says" && x.at - before.at < 1;
      x.from = x.kind === "program" ? x.at : joins ? before.from : Math.max(Math.min(free, x.at), x.at - 600);
      x.begins = joins ? before.at : x.from;
      free = x.kind === "program" ? x.end || Infinity : x.at;
      before = x;
    }
    return all;
  }

  // ---- The list ----
  const when = x => make("button", {type: "button", className: "when", title: "Show this moment", textContent: hour(x.at)});
  function program(x) {
    const lines = x.text.split("\n").length, code = colored(x.text);
    const copy = make("button", {type: "button", textContent: "Copy", onclick: async () => {
      try { await navigator.clipboard.writeText(x.text); copy.textContent = "Copied"; } catch (e) { copy.textContent = "Not allowed"; }
      setTimeout(() => { copy.textContent = "Copy"; }, 1500);
    }});
    const box = make("div", {className: "program"}, make("div", {}, when(x), make("span"), copy), code);
    if (lines > SHOWN || x.text.length > 600) {
      const whole = lines > SHOWN ? "All " + lines + " lines" : "All of it";
      code.className = "short";
      foot(box, make("button", {type: "button", className: "more", textContent: whole, onclick: e => {
        leave(); e.target.textContent = code.classList.toggle("short") ? whole : "Show less";
      }}));
    }
    return box;
  }
  function foot(box, open) {
    if (!box.querySelector(".mores")) box.append(make("div", {className: "mores"}));
    box.querySelector(".mores").append(open);
  }
  function reply(box, text, ended) {  // the answer comes when the program has ended, also for the picture
    let pre = box.querySelector(".reply");
    if (!pre && ended) {
      pre = make("pre", {className: "reply", textContent: text, hidden: true});
      foot(box, make("button", {type: "button", className: "more answer", textContent: "The game's answer", onclick: e => {
        leave(); pre.hidden = !pre.hidden; e.target.textContent = pre.hidden ? "The game's answer" : "Hide the answer";
      }}));
      box.append(pre);
    } else if (pre && !ended) {
      pre.remove(); box.querySelector(".answer").remove();
      if (!box.querySelector(".mores").children.length) box.querySelector(".mores").remove();
    }
  }
  function box(x) {
    if (!written.has(name(x))) {
      const made = x.kind === "says" ? make("div", {className: "said"}, when(x), make("p", {className: "says", textContent: x.text})) : program(x);
      made.dataset.at = x.kind === "says" ? Math.max(x.from, x.at - 1.5) + 0.05 : x.at;
      written.set(name(x), made);
    }
    return written.get(name(x));
  }
  /** The words that are written at this moment. The recording has only the end of a thought, so they come evenly. The rest has its place already, or
      the lines would jump. */
  function write(p, x, at) {
    const part = at >= x.at ? 1 : Math.max(0, (at - x.begins) / (x.at - x.begins)), n = part === 1 ? x.text.length : x.text.lastIndexOf(" ", Math.floor(part * x.text.length)) + 1;
    if (p.dataset.n === String(n)) return;
    p.dataset.n = n;
    p.replaceChildren(x.text.slice(0, n), ...(n < x.text.length ? [make("span", {className: "later", textContent: x.text.slice(n)})] : []));
  }
  const empty = make("p", {className: "soft"}), silent = make("p", {className: "soft silent"});
  const earlier = make("button", {type: "button", textContent: "Show earlier", onclick: () => { more += 20; draw(); }});
  function put(boxes, hold) {  // HOLD is one that stays: it must not move on the screen
    const have = panel.children;
    if (boxes.length === have.length && boxes.every((b, n) => have[n] === b)) return false;
    const keep = new Set(boxes), before = hold && hold.offsetTop, top = panel.scrollTop;
    for (const b of [...have]) if (!keep.has(b)) b.remove();
    let spot = panel.firstChild;
    for (const b of boxes) if (b === spot) spot = spot.nextSibling; else panel.insertBefore(b, spot);
    if (hold) panel.scrollTop = top + hold.offsetTop - before;
    if (written.size > 400) for (const [key, b] of written) if (!b.isConnected) written.delete(key);
    return true;
  }
  function center(smooth) {  // the newest is at the end of the list: all of it, or its beginning when it is longer than the panel
    const now = written.get(current);
    if (!now || !now.isConnected || !panel.clientHeight) return;
    const top = Math.max(0, Math.min(now.offsetTop - 12, panel.scrollHeight - panel.clientHeight));
    panel.scrollTo({top, behavior: smooth && !still.matches && Math.abs(top - panel.scrollTop) < 2 * panel.clientHeight ? "smooth" : "auto"});
  }
  function draw() {  // called some times in a second
    const at = moment();
    if (!at || panel.hidden) return;
    panel.dataset.moment = at;
    gather(at);
    const items = around(at);
    let i = items.length - 1;
    while (i >= 0 && items[i].from > at) i--;
    let first = i;
    while (first > 0 && items[first - 1].from === items[i].from) first--;
    let start = Math.max(0, first - BEFORE);
    if (follows) held = items[start] ? name(items[start]) : "";
    else {  // nothing moves away from somebody who reads
      const place = items.findIndex(x => name(x) === held);
      if (place >= 0) start = Math.max(0, place - more);
    }
    const shown = items.slice(start, i + 1), boxes = shown.map(box), now = i < 0 ? "" : name(items[first]);
    const list = follows || !shown.length ? [...boxes] : [earlier, ...boxes];
    shown.forEach((x, n) => { if (x.reply) reply(boxes[n], x.reply, x.end <= at); });
    if (!shown.length) { empty.textContent = asks ? "Loading what it wrote at this moment" : "It wrote nothing near this moment."; list.push(empty); }
    // A thought that is not complete yet is in no file, so there is only this to say.
    const last = items[i], waits = i >= 0 && at - (last.kind === "program" ? last.end || at : last.at) > 2;
    if (waits) { silent.textContent = "It is thinking. The words come here when they are written."; list.push(silent); }
    const changed = put(list, boxes.find(b => b.isConnected));
    shown.forEach((x, n) => {
      const k = start + n;
      boxes[n].classList.toggle("now", k >= first);
      if (x.kind !== "program") {
        const text = x.at > at ? "Thinking now" : hour(x.at), label = boxes[n].firstChild;
        if (label.textContent !== text) label.textContent = text;
        write(boxes[n].children[1], x, at);
        return;
      }
      const text = x.end <= at ? "Ran for " + long(x.end - x.at) : k === i ? "Running for " + long(Math.max(0, at - x.at)) : "";
      const label = boxes[n].firstChild.children[1];
      if (label.textContent !== text) label.textContent = text;
    });
    const moved = now !== current;
    current = now;
    if (follows && (moved || changed)) center(true);
  }
  function leave() { follows = false; button.hidden = false; panel.classList.add("free"); }
  function follow() { follows = true; more = 0; button.hidden = true; panel.classList.remove("free"); draw(); center(false); }

  for (const kind of ["wheel", "touchmove"]) panel.addEventListener(kind, leave, {passive: true});
  panel.addEventListener("pointerdown", e => { if (e.target === panel && e.offsetX > panel.clientWidth) leave(); });  // the scroll bar
  panel.addEventListener("keydown", e => { if (/^(Arrow(Up|Down)|Page|Home|End)/.test(e.key)) leave(); });
  panel.addEventListener("click", e => {
    const at = e.target.closest("[data-at]"), marked = getSelection();
    if (!at || e.target.closest("button:not(.when)") || marked.type === "Range" && at.contains(marked.anchorNode)) return;
    show(Number(at.dataset.at)); follow();
  });
  button.onclick = follow;
  // The panel is on the screen or not: another one can be in its place.
  return {draw, open: () => { button.hidden = follows; if (follows) follow(); }, close: () => { button.hidden = true; }};
}
