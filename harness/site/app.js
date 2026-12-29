import {createBag, createTip} from "./bag.js";
import {createHud, last, ticks} from "./hud.js";
import {createNotes, toast} from "./notes.js";
import {createSettings, readSettings} from "./settings.js";
import {createStats} from "./stats.js";

const el = id => document.getElementById(id), videos = [...document.querySelectorAll("video")];
const make = (tag, props = {}, ...inside) => { const e = Object.assign(document.createElement(tag), props); e.append(...inside); return e; };
const minutes = s => s < 90 ? "a minute" : s < 5400 ? Math.round(s / 60) + " minutes" : Math.round(s / 3600) + " hours";
const clock = s => Math.floor(s / 60) + ":" + String(Math.floor(s % 60)).padStart(2, "0");

// What the viewer has chosen, kept for the next visit.
const want = readSettings();
const keep = () => { try { localStorage.setItem("view", JSON.stringify(want)); } catch (e) { /* a private window */ } };
// A phone that is held upright gets one part of the page at a time and nothing to scroll past; one that lies on its side gets the picture alone.
// A low window of a computer is neither. The style sheets ask the same questions.
const upright = matchMedia("(max-width: 759px) and (orientation: portrait)"), lying = matchMedia("(orientation: landscape) and (max-height: 520px) and (pointer: coarse)");
const ME = Array.from(crypto.getRandomValues(new Uint8Array(9)), n => n.toString(36)).join("");  // of this page as long as it is open: the server counts the viewers with it

const SHAPES = {
  play: '<path d="M7 4.5v15l12-7.5z"/>', pause: '<path d="M8 5v14M16 5v14"/>',
  loud: '<path d="M4 9.5v5h3.5l4.500 4v-13l-4.500 4zM15.500 9a4 4 0 0 1 0 6M18 6.500a8 8 0 0 1 0 11"/>',
  quiet: '<path d="M4 9.500v5h3.500l4.500 4v-13l-4.500 4zM16 9.500l5 5M21 9.500l-5 5"/>',
  full: '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
  gear: '<path d="M10.300 3h3.400l.5 2.600 1.700.7 2.200-1.500 2.400 2.400-1.500 2.200.7 1.700 2.600.5v3.400l-2.600.5-.7 1.700 1.500 2.200-2.400 2.400-2.200-1.500-1.700.7-.5 2.600h-3.400l-.5-2.600-1.700-.7-2.200 1.500-2.400-2.400 1.500-2.200-.7-1.700L1.700 13.700v-3.400l2.600-.5.7-1.700-1.500-2.200 2.400-2.400 2.200 1.500 1.700-.7z" transform="translate(1.200 1.200) scale(.9)"/><circle cx="12" cy="12" r="3"/>',
  map: '<path d="M9 4.500 3.500 6.500v13L9 17.500l6 2 5.500-2v-13L15 6.500zM9 4.500v13M15 6.500v13"/>',
  drawn: '<path d="M2.500 12C6 5.500 18 5.500 21.500 12 18 18.500 6 18.500 2.500 12z"/><circle cx="12" cy="12" r="3"/>',
  bare: '<path d="M2.500 12C6 5.500 18 5.500 21.500 12 18 18.500 6 18.500 2.500 12zM4.500 20l15-16"/><circle cx="12" cy="12" r="3"/>',
};
const shape = name => '<svg viewBox="0 0 24 24" aria-hidden="true">' + SHAPES[name] + "</svg>";
const notice = text => { el("notice").textContent = text; el("notice").hidden = !text; };
const fetchJson = async path => { const answer = await fetch(path, {cache: "no-store"}); if (!answer.ok) throw new Error(path + " " + answer.status); return answer.json(); };

// ---- The films ----
// Two players: the next clip, or the same one from the other camera, loads behind the one on the screen and takes its place.
let state = null, front = 0, shown = null, data = null, turn = 0, busy = false;
const told = new Map(), extras = new Map(), NONE = {};
async function facts(id) {
  if (!told.has(id)) {
    const answer = await fetch("scene-" + id);
    if (!answer.ok) throw new Error("scene " + answer.status);
    told.set(id, await answer.json());
    if (told.size > 12) told.delete(told.keys().next().value);
  }
  return told.get(id);
}
/** What the recording tells about a clip and the film does not. The picture never waits for it. */
function more(id) {
  const known = extras.get(id), facts = known && known.facts;
  if (known && (facts && facts.whole !== false || known.loads || performance.now() < known.again)) return facts || NONE;  // one that is not whole gets better soon
  const entry = {facts, loads: true, again: 0, tries: known ? known.tries + 1 : 1};
  extras.set(id, entry);
  if (extras.size > 12) extras.delete(extras.keys().next().value);
  fetch("extra-" + id).then(async answer => { if (answer.ok) entry.facts = await answer.json(); }).catch(() => {}).finally(() => { entry.loads = false; entry.again = performance.now() + 5000 * entry.tries; });
  return facts || NONE;
}
function put(video, key) {
  if (video.dataset.key !== key || video.error) { video.dataset.key = key; video.src = key; video.load(); }
}
const happens = (target, name, ms) => new Promise((ok, fail) => {
  target.addEventListener(name, ok, {once: true});
  target.addEventListener("error", () => fail(new Error("video")), {once: true});
  setTimeout(() => fail(new Error("slow")), ms);
});
function loudness(video) { video.muted = !want.sound; video.volume = want.volume; }
async function start(video) {
  loudness(video);
  try { await video.play(); return true; } catch (e) { /* a browser may refuse sound before the first touch */ }
  if (video.muted) return false;
  video.muted = true; want.sound = false; buttons();
  try { await video.play(); return true; } catch (e) { return false; }
}
for (const v of videos) v.onplay = v.onpause = () => { if (v === videos[front]) buttons(); };

// ---- The picture and what is on it, by the time of the film ----
let marks = {}, beat = 0, map = null;
const tip = createTip(el("tip")), bag = createBag({root: el("bag"), want, tip}), hud = createHud({root: el("hud"), want, mini: el("mini"), pause: el("pause")});
function frame() {
  requestAnimationFrame(frame);
  step();
  if (performance.now() - beat > 150) { beat = performance.now(); if (thoughts) thoughts.draw(); notes.draw(); news.draw(); }
  if (!el("settings").hidden) placeSettings();
  if (map) map.draw();
  if (!data) return;
  const video = videos[front], t = video.currentTime;
  const menu = data.menus.find(m => m[1] <= t + 0.02 && t < m[2] - 0.02);
  // The picture from the player's eyes is wider than anybody wants, so a part of it is shown. A menu is drawn for the whole of it.
  const first = (video.dataset.key || "").startsWith("first");
  const zoom = first && !menu ? Math.tan(data.fov * Math.PI / 360) / Math.tan(want.fov * Math.PI / 360) : 1;
  if (marks.zoom !== zoom) { marks.zoom = zoom; el("lens").style.transform = zoom === 1 ? "" : "scale(" + zoom + ")"; }
  el("mini").classList.toggle("away", Boolean(menu) || !want.drawn);
  hud.draw({scene: data, extra: more(shown), t, hidden: Boolean(menu) || !want.drawn});
  const i = last(data.inventory, t), s = last(data.states, t), armor = more(shown).hud?.[last(more(shown).hud, t)]?.[6];
  if (i >= 0 && marks.inventory !== i) { marks.inventory = i; bag.inventory(data.inventory[i][1], data.items); }
  bag.state(s >= 0 ? data.states[s][6] : -1, armor || 0);
  bag.opened(menu && menu[0] !== "Inventory" ? menu[0] : "");
}
/** What the picture shows, for the map. */
function moment() {
  if (!data || !map) return null;
  const extra = more(shown), t = videos[front].currentTime, place = map.at(extra.track, t), world = extra.world && extra.world[last(extra.world, t)], time = ticks(extra, t);
  const biome = extra.biome && extra.biome[last(extra.biome, t)];
  return place && world ? {t, clip: shown, dimension: world[1], dimensionName: world[2], biome: biome ? biome[1] : "", ...place, time: time % 24000, day: Math.floor(time / 24000), clock: rt.seen} : null;
}

// ---- Real time ----
// The moment on the screen (at) goes on by the clock of the laptop. A clip has only the film of the time in which the game moved, and a
// plan with the pauses between: [from, to, film from, film to, why it stands still], in seconds after the beginning of the clip.
// SEEN is the moment of the picture itself: it stays behind while another film loads or is being made. When the run does not go on, all ends with
// the last moment that is filmed (END).
const rt = {at: 0, seen: 0, end: 0, drawn: 0, told: 0, moves: true, follows: true, clips: [], version: 0, begin: 0, delay: 60, ahead: 0, coming: "", marks: [], camera: false};
const stopped = () => Boolean(state) && state.status !== "running";
const today = () => Date.now() / 1000 + rt.ahead, edge = () => stopped() ? rt.end : today() - rt.delay, newest = () => stopped() && rt.end ? rt.end : today();
const hour = at => {  // with the day when that is not today
  const day = new Date((at - rt.ahead) * 1000);
  return day.toLocaleTimeString("en", {hour: "numeric", minute: "2-digit", ...(day.toDateString() === new Date().toDateString() ? {} : {weekday: "short"})});
};
const long = s => s < 90 ? Math.floor(s) + (Math.floor(s) === 1 ? " second" : " seconds") : s < 5400 ? clock(s) + " minutes" : minutes(s);
const near = (a, b) => Math.abs(a - b) < 0.7;
const piece = (clip, at) => clip.plan.find(p => at - clip.from < p[1]) || clip.plan[clip.plan.length - 1];
const film = (clip, at) => { const p = piece(clip, at); return p[4] ? p[2] : p[2] + at - clip.from - p[0]; };
const SAFE = 20;  // seconds of film that should be ready ahead of the moment on the screen
const BRIEF = 5;  // seconds; a shorter pause is not worth a sign on the picture, and one below 0.7 no word at all
function ready() {  // how far the film goes on from the moment on the screen without a hole
  let end = 0;
  for (const c of rt.clips) {
    if (c.to <= rt.at) continue;
    if (end ? !near(c.from, end) : c.from > rt.at + 0.7) break;
    end = c.to;
  }
  return end;
}
function entry() {  // where real time begins: at a moment that is filmed already, with some more film after it
  let i = rt.clips.length - 1;
  const last = rt.clips[i];
  if (stopped()) {
    const film = rt.clips.filter(c => c.film).pop();
    if (film) return Math.max(film.from, rt.end - SAFE);
    rt.follows = false;  // nothing is filmed: the last things that it did are next
    return state.log / 1000 - 2 * SAFE;
  }
  if (!last || edge() - last.to > 120) return edge();
  while (i > 0 && near(rt.clips[i - 1].to, rt.clips[i].from)) i--;
  return Math.max(rt.clips[i].from, Math.min(edge(), last.to - SAFE - 10));
}
// How fast the moment on the screen goes on. Sometimes the camera needs longer for a clip. Then the page takes its time, most of all in the
// pauses, and does not stop at the end of the film.
function pace(p) {
  if (!rt.follows || stopped()) return 1;
  const left = ready() - rt.at;
  if (left < SAFE) return p[4] ? (left < SAFE / 2 ? 0 : 0.4) : 0.92;
  return !p[4] && left > 2 * SAFE && edge() - rt.at > 10 ? 1.06 : 1;
}
function pause(clip, p, same = false) {  // [from, to] of the whole pause, which may go through several clips, or of the part with the SAME reason
  let i = rt.clips.indexOf(clip), k = i, from = clip.from + p[0], to = clip.from + p[1];
  for (let n = clip.plan.indexOf(p) - 1; ; n--) {
    if (n < 0) { const before = rt.clips[--i]; if (!before || !near(before.to, from)) break; n = before.plan.length - 1; }
    if (!rt.clips[i].plan[n][4] || same && rt.clips[i].plan[n][4] !== p[4]) break;
    from = rt.clips[i].from + rt.clips[i].plan[n][0];
  }
  for (let n = clip.plan.indexOf(p) + 1; ; n++) {
    if (n >= rt.clips[k].plan.length) { const next = rt.clips[++k]; if (!next || !near(next.from, to)) break; n = 0; }
    if (!rt.clips[k].plan[n][4] || same && rt.clips[k].plan[n][4] !== p[4]) break;
    to = rt.clips[k].from + rt.clips[k].plan[n][1];
  }
  return [from, to];
}
function learn(s) {
  if (s.version < rt.version) { rt.clips = []; rt.version = 0; return; }  // the server was started again
  Object.assign(rt, {ahead: s.time - Date.now() / 1000, version: s.version, begin: s.begin, camera: s.camera, missing: s.missing, delay: s.delay});
  const known = new Map(rt.clips.map(c => [c.id, c]));
  for (const c of s.clips) known.set(c.id, c);
  for (const id of s.gone) known.delete(id);
  rt.clips = [...known.values()].sort((a, b) => a.from - b.from);
  const film = rt.clips.filter(c => c.film).pop();
  rt.end = film ? film.from + film.plan.filter(p => !p[4]).reduce((end, p) => Math.max(end, p[1]), 0) - 0.05 : 0;
  rt.marks = [...new Map([...rt.marks, ...s.marks].map(m => [m[1], m])).values()].sort((a, b) => a[0] - b[0]);
}
async function bring(clip, key) {
  const mine = ++turn, next = videos[1 - front], old = videos[front];
  busy = true; rt.coming = key;
  try {
    const got = facts(clip.id);
    got.catch(() => {});
    put(next, key);
    if (next.readyState < 2) await happens(next, "loadeddata", 45000);
    const scene = await got;
    if (mine !== turn) return;
    const t = Math.min(film(clip, Math.min(Math.max(rt.at, clip.from), clip.to)), next.duration - 0.05);
    more(clip.id);
    if (Math.abs(next.currentTime - t) > 0.05) { const there = happens(next, "seeked", 20000); next.currentTime = t; await there; }
    if (mine !== turn) return;
    next.className = "on"; old.className = ""; old.pause(); front = 1 - front;
    shown = clip.id; data = scene; marks = {};
  } catch (e) {
    if (mine !== turn) return;
    console.error(e);
    next.removeAttribute("src"); delete next.dataset.key;
    if (/404/.test(e.message)) rt.clips = rt.clips.filter(c => c !== clip);  // it gave its place to another one
    else await new Promise(ok => setTimeout(ok, 2000));
  } finally { if (mine === turn) { busy = false; rt.coming = ""; } }
}
function sign(text, more = "", skip = false) {
  const box = el("pause");
  box.hidden = !text;
  if (box.children[0].textContent !== text) box.children[0].textContent = text;
  box.children[1].textContent = more; box.children[2].hidden = !skip;
}
function finish(on) { if (rt.ended !== on) { rt.ended = on; buttons(); } }  // the last film of a run that has stopped is over
async function run(video) {
  if (rt.starting) return;
  rt.starting = true;
  if (!await start(video) && rt.moves && !document.hidden && video === videos[front] && !busy) {
    rt.moves = false; notice("Tap to play"); buttons();
  }
  rt.starting = false;
}
function step() {
  const drawn = performance.now(), passed = Math.min(1, (drawn - rt.drawn) / 1000), video = videos[front], slow = drawn - rt.told > 160;  // what is written needs no more
  const name = state && (state.player || called(state.model));
  rt.drawn = drawn;
  if (slow) rt.told = drawn;
  if (!state) return;
  if (stopped() && rt.end && rt.follows && rt.at > rt.end) rt.at = rt.end;
  if (rt.follows && (!rt.at || edge() - rt.at > 90)) rt.at = Math.max(rt.at, entry());
  let clip = rt.clips.find(c => c.from <= rt.at && rt.at < c.to);
  if (!clip) {
    const later = rt.clips.find(c => c.from > rt.at);
    if (later && (rt.follows || near(later.from, rt.at))) { rt.at = later.from; clip = later; }
  }
  if (!clip) {
    finish(false);
    if (!video.paused) video.pause();
    if (!slow) return;
    notice("");
    if (rt.missing) sign("No camera on this computer", "Look around in 3D shows the game. The quests, the programs and the notes are live.");
    else if (rt.follows && !rt.camera) sign("Starting the camera", "It takes about two minutes. You can go back on the line meanwhile.");
    else if (rt.follows) sign("Filming the next moment", "It will be here in some seconds.");
    else sign("Filming this moment", rt.camera ? "Nobody has watched it yet. It takes about half a minute." : "The camera is starting. It takes about two minutes.");
    return line(null);
  }
  // A pause without a film shows the end of the film before it, or else the beginning of the next one.
  const i = rt.clips.indexOf(clip), p = piece(clip, rt.at);
  const from = clip.film ? clip : rt.clips.slice(0, i).reverse().find(c => c.film) || rt.clips.slice(i).find(c => c.film), key = from && want.cam + "-" + from.id;
  if (from && video.dataset.key !== key) {
    if (rt.coming !== key) bring(from, key);
    if (shown !== from.id) {
      if (!video.paused) video.pause();
      if (slow) { sign("Loading"); line(p); }
      return;
    }
  }
  const ended = stopped() && rt.end && rt.at >= rt.end - 0.1 && rt.at < rt.end + 1, rate = pace(p);
  if (rt.moves && !ended) rt.at += passed * rate;
  rt.seen = rt.at;
  if (from && !video.seeking && video.duration) {
    const end = video.duration - 0.05, t = from === clip ? Math.min(film(clip, rt.at), end) : from.from < clip.from ? end : 0, lag = t - video.currentTime;
    if (rt.moves && !p[4] && !ended) {
      if (Math.abs(lag) > 1.2) video.currentTime = t;
      if (video.playbackRate !== rate) video.playbackRate = rate;
      if (video.paused) run(video);
    } else if (video.paused || !rt.moves || lag < 0.06 || lag > 1.5) {  // or else it still has to play the end of the movement
      if (!video.paused) video.pause();
      if (Math.abs(lag) > 0.1) video.currentTime = t;
    }
  }
  const next = !busy && rt.clips.slice(i + 1).find(c => c.film);
  if (next && next.from - rt.at < 20 && from !== next) { put(videos[1 - front], want.cam + "-" + next.id); if (slow) { facts(next.id).catch(() => {}); more(next.id); } }
  finish(Boolean(ended));
  if (!slow) return;
  const [a, b] = p[4] ? pause(clip, p) : [0, 0], brief = b - a < BRIEF;
  // The stream may have fallen behind. It gets the time back where nothing is lost: in a pause.
  if (p[4] && rt.follows && !stopped() && edge() - rt.at > 5) rt.at = Math.max(rt.at, Math.min(edge(), b - 1, ready() - SAFE));
  const time = p[4] ? "for " + long(Math.max(0, rt.at - pause(clip, p, true)[0])) : "", skip = !rt.follows && b - rt.at > 2 && b < edge();
  if (!want.drawn) sign("");  // the line above the picture says it too
  else if (ended) sign(state.escaped ? name + " has escaped" : "The run has stopped", "This is the last moment on film, " + hour(rt.at) + ". Go back with the line below the picture.");
  else if (!p[4] || brief) sign("");
  else if (b - a > 900) sign("The run stood still for " + minutes(b - a), "It waited for its plan's limit, or was stopped.", skip);
  else if (p[4] === "thinking") sign("Paused, " + name + " is thinking", time, skip);
  else if (p[4] === "program") sign("Paused, its program is calculating", time, skip);
  else if (p[4] === "way") sign("Its program looks for a way to walk", "It tries one place after another, " + time + " so far", skip);
  else sign("The player goes through other rooms", time, skip);
  line(b - a < 0.7 ? [0, 0, 0, 0, ""] : p, brief ? "" : time, ended);
  if (rt.moves) notice("");
}
function line(p, time, ended) {  // what the page tells around the picture
  const first = Math.max(rt.begin, want.span ? newest() - want.span : 0), seek = el("seek"), box = el("doing"), ago = today() - rt.at;
  const [kind, what, more] = ended ? ["wait", state.escaped ? "Escaped" : "The run has stopped", ""] : !p ? ["wait", "Filming", ""] : !rt.moves ? ["wait", "You stopped the video", ""] : p[4] === "thinking" ? ["think", "Thinking", time ? time + ", the game stands still" : ""]
    : p[4] === "program" ? ["think", "Calculating", time ? time + ", the game stands still" : ""] : p[4] === "way" ? ["think", "Looking for a way", time ? time + ", the game stands still" : ""] : ["play", "Playing", "up to nine times faster than normal"];
  box.className = kind; box.firstElementChild.textContent = what; box.lastElementChild.textContent = more;
  el("when").textContent = rt.follows && !stopped() ? clock(ago) + " behind the game" : minutes(ago) + " ago";
  el("time").textContent = hour(rt.at);
  const there = rt.follows || Boolean(ended), words = stopped() ? there ? "Newest film" : "Go to the end" : there ? "Real time" : "Go to real time";
  if (el("tolive").textContent !== words) el("tolive").textContent = words;
  el("tolive").classList.toggle("on", there);
  if (seeking) return;
  if (rt.at < first && want.span) { want.span = 0; el("span").value = "0"; return; }  // the line has to reach the moment on the screen
  Object.assign(seek, {min: first, max: newest(), step: 1, value: rt.at});
  chart(first, newest());
}
function chart(first, end) {
  const box = el("chart"), w = box.clientWidth, h = box.clientHeight, ratio = devicePixelRatio || 1, g = box.getContext("2d");
  if (box.width !== Math.round(w * ratio)) { box.width = Math.round(w * ratio); box.height = Math.round(h * ratio); }
  const style = getComputedStyle(document.documentElement), x = at => (at - first) / (end - first) * w, y = h / 2;
  const bar = (color, a, b, up, high) => { g.fillStyle = color; g.fillRect(x(a), up, Math.max(0.6, x(b) - x(a)), high); };
  g.setTransform(ratio, 0, 0, ratio, 0, 0); g.clearRect(0, 0, w, h);
  bar(style.getPropertyValue("--line"), first, edge(), y - 2, 4);
  for (const c of rt.clips) {
    if (c.to < first) continue;
    bar("#6f7f8f", Math.max(first, c.from), c.to, y - 2, 4);
    for (const p of c.plan) if (!p[4] && c.from + p[0] > first) bar(style.getPropertyValue("--teal"), c.from + p[0], c.from + p[1], y - 4, 8);
  }
  g.fillStyle = style.getPropertyValue("--amber");
  for (const [when] of rt.marks) if (when > first) g.fillRect(x(when) - 1, 0, 2, 5);
}
function under(event) {  // [the time under the pointer, the quest that was done there, pixels from the left]
  const box = el("seek").getBoundingClientRect(), first = Number(el("seek").min), whole = Number(el("seek").max) - first;
  const at = first + Math.min(1, Math.max(0, (event.clientX - box.left) / box.width)) * whole;
  const quest = rt.marks.reduce((best, m) => Math.abs(m[0] - at) < Math.abs(best[0] - at) ? m : best, [-1e12]);
  return [at, Math.abs(quest[0] - at) / whole * box.width < 6 ? quest : null, event.clientX - box.left];
}
el("line").addEventListener("pointermove", e => {
  if (!rt.begin) return;
  const [at, quest, x] = under(e), box = el("hover");
  box.textContent = hour(at) + (at > edge() + 1 ? ", not filmed yet" : "") + (quest ? ", quest done: " + quest[2] : ""); box.hidden = false;
  box.style.left = Math.max(0, Math.min(x - box.offsetWidth / 2, el("line").clientWidth - box.offsetWidth)) + "px";
});
el("line").addEventListener("pointerleave", () => { el("hover").hidden = true; });
function go(at) {
  rt.follows = at >= edge() - 3; rt.at = rt.follows ? entry() : Math.max(rt.begin + 1, at); rt.moves = true;
  sign(""); buttons(); soon();
}
el("tolive").onclick = () => go(1e12);
el("skip").onclick = () => { const clip = rt.clips.find(c => c.from <= rt.at && rt.at < c.to); if (clip) go(pause(clip, piece(clip, rt.at))[1] - 0.3); };
el("span").onchange = e => {
  want.span = Number(e.target.value); keep();
  if (want.span && rt.at < newest() - want.span) go(newest() - want.span + 5);
};

// ---- Controls ----
let seeking = false;
function buttons() {
  const paused = !rt.moves || rt.ended;
  el("play").innerHTML = shape(paused ? "play" : "pause"); el("play").setAttribute("aria-label", rt.ended ? "Play the last minutes again" : paused ? "Play" : "Pause");
  el("mute").innerHTML = shape(want.sound ? "loud" : "quiet") + "<span>" + (want.sound ? "Sound" : "Sound<span> is off</span>") + "</span>";
  el("mute").className = want.sound ? "" : "off";
  el("volume").value = want.volume; el("volume").style.setProperty("--done", 100 * want.volume + "%"); el("volume").hidden = !want.sound;
  el("full").innerHTML = shape("full"); el("full").setAttribute("aria-label", "Full screen");
  el("full").hidden = lying.matches && el("stage").classList.contains("full") && !el("stage").requestFullscreen;  // an iPhone on its side shows nothing but the picture already
  el("showhud").innerHTML = shape(want.drawn ? "drawn" : "bare"); el("showhud").setAttribute("aria-label", "Only the video"); el("showhud").setAttribute("aria-pressed", !want.drawn);
  el("showhud").classList.toggle("off", !want.drawn);
  el("toset").innerHTML = shape("gear"); el("toset").setAttribute("aria-label", "Settings"); el("tomap").innerHTML = shape("map") + "<span>Map</span>";
  for (const b of el("camera").children) b.setAttribute("aria-pressed", b.dataset.cam === want.cam);
  el("view").hidden = want.cam !== "first"; el("fov").value = want.fov; el("degrees").textContent = want.fov + "°";
  el("fov").style.setProperty("--done", 2 * (want.fov - 50) + "%");
}
function toggle() {
  if (rt.ended) return go(Math.max(rt.begin + 1, rt.end - 120));
  rt.moves = !rt.moves;
  if (!rt.moves) rt.follows = false; else notice("");
  buttons();
}
function camera(name) {
  if (name === want.cam) return;
  want.cam = name; keep(); buttons();
}
function sound(on) {
  want.sound = on; keep();
  videos.forEach(loudness);
  // A phone only lets a player make sound that a touch has started, and the two take turns.
  const other = videos[1 - front];
  if (on && !busy && other.dataset.key) other.play().then(() => { if (other !== videos[front]) other.pause(); }, () => {});
  buttons();
}
function fullscreen() {
  if (document.fullscreenElement) document.exitFullscreen();
  else if (el("stage").requestFullscreen) el("stage").requestFullscreen().catch(() => {});  // the browser may refuse it
  else { el("stage").classList.toggle("full"); buttons(); rouse(); }  // an iPhone has no full screen for a page
}
const skip = s => go(rt.at + 2 * s);
el("play").onclick = el("notice").onclick = toggle;
// The hotbar, the hearts and the effects tell what they are, as the slots beside the picture do.
const pointed = e => { const box = el("picture").getBoundingClientRect(); return !want.drawn || e.target.closest("#mini, #pause, #toast") ? null : hud.under(e.clientX - box.left, e.clientY - box.top); };
el("picture").addEventListener("pointermove", e => { if (e.pointerType === "mouse") tip.show(pointed(e), [e.clientX, e.clientY]); });
el("picture").addEventListener("pointerleave", () => tip.hide());
el("lens").onclick = e => {
  const touch = e.pointerType !== "mouse", what = touch && pointed(e);
  if (what) tip.show(what, [e.clientX, e.clientY]);
  else if (touch && leaves()) rouse(el("stage").classList.contains("idle"));  // the first touch only brings the buttons
  else toggle();
};
/** The buttons lie on the picture when a phone on its side shows nothing else. They leave after some seconds, and at once when somebody touches the picture again. */
const leaves = () => lying.matches && el("stage").matches(".full, :fullscreen");
let idle = 0;
function rouse(on = true) {
  clearTimeout(idle); el("stage").classList.toggle("idle", !on && leaves());
  if (on && leaves()) idle = setTimeout(() => { if (el("settings").hidden && !seeking) rouse(false); else rouse(); }, 4000);
}
for (const kind of ["pointerdown", "focusin"]) el("controls").addEventListener(kind, () => rouse());
document.addEventListener("fullscreenchange", () => rouse());
el("mute").onclick = () => sound(!want.sound);
el("full").onclick = el("lens").ondblclick = fullscreen;
el("showhud").onclick = overlay;
el("camera").onclick = e => { if (e.target.dataset.cam) camera(e.target.dataset.cam); };
el("fov").oninput = e => { want.fov = Number(e.target.value); keep(); buttons(); };
el("volume").oninput = e => { want.volume = Number(e.target.value); keep(); videos.forEach(loudness); buttons(); };
el("span").value = want.span;
let snap = null;  // the quest whose mark was clicked
el("seek").addEventListener("pointerdown", e => { snap = rt.begin ? under(e)[1] : null; });
el("seek").oninput = () => { seeking = true; };
el("seek").onchange = e => {
  seeking = false;
  if (!rt.begin) return;
  const at = Number(e.target.value), whole = e.target.max - e.target.min;
  go(snap && Math.abs(snap[0] - at) < whole / 80 ? snap[0] - 15 : at); snap = null;
};
addEventListener("keydown", e => {
  if (e.ctrlKey || e.metaKey || e.altKey || document.querySelector("dialog[open]")) return;
  if (e.key === "Escape" && !el("settings").hidden) return showSettings(false);
  if (e.target.matches("select, textarea, input:not([type=range])")) return;
  const act = {" ": toggle, k: toggle, v: () => camera(want.cam === "first" ? "third" : "first"), m: () => sound(!want.sound), f: fullscreen, h: overlay, l: () => go(1e12),
               o: () => showSettings(el("settings").hidden), j: () => { if (map) map.open(); }, ArrowLeft: () => skip(-5), ArrowRight: () => skip(5)}[e.key.length === 1 ? e.key.toLowerCase() : e.key];
  if (!act || e.target.closest("button, a") && e.key === " " || e.target.type === "range" && e.key.startsWith("Arrow")) return;
  e.preventDefault(); act();
});

// ---- Settings ----
/** Every setting works at once. KEY is the one that has changed, null when it can be any of them. */
function changed(key) {
  keep();
  document.documentElement.style.setProperty("--bright", want.brightness / 100);
  hud.again(); bag.settings();
  el("viewers").hidden = !want.viewers || !el("viewers").textContent;
  el("stats").hidden = !want.stats || !asks.stats.good;
  const open = TABS.filter(name => want[name]);
  for (const b of el("tabs").children) b.hidden = !want[b.dataset.tab];
  el("side").hidden = !open.length;
  if (open.length && !want[tab]) choose(open[0]);
  document.querySelector("main").classList.toggle("alone", !open.length && el("bag").hidden);
  for (const b of el("dock").children) b.hidden = !there(b.dataset.part);
  if (upright.matches && !there(document.querySelector("main").dataset.part)) part(chosen());
  if (key === null || key === "drawn") buttons();
}
const settings = createSettings({root: el("settings"), want, changed, close: () => showSettings(false)});
function showSettings(on) {
  el("settings").hidden = !on; el("toset").setAttribute("aria-expanded", on); el("stage").classList.toggle("setting", on);
  if (!on) return el("toset").focus({preventScroll: true});
  // On a small screen the picture stays in sight above the panel.
  if (innerWidth < 1100 && !upright.matches && !document.fullscreenElement) el("picture").scrollIntoView({block: "start"});
  settings.show(); placeSettings(); el("settings").focus({preventScroll: true});
}
function placeSettings() {
  const whole = document.fullscreenElement || el("stage").classList.contains("full"), wide = innerWidth >= 1100, column = el("column").getBoundingClientRect();
  const top = whole ? 0 : wide ? Math.max(18, column.top) : Math.min(innerHeight * 0.55, Math.max(0, el("picture").getBoundingClientRect().bottom));
  if (marks.settings !== top) { marks.settings = top; el("settings").style.top = top + "px"; }
}
function overlay() { want.drawn = !want.drawn; tip.hide(); settings.show(); changed("drawn"); }  // everything over the picture, or only the video
el("toset").onclick = () => showSettings(el("settings").hidden);

// ---- The map ----
import("./map.js").then(m => {
  map = m.createMap({mini: el("mini"), full: el("map"), moment, settings: want, onChange: () => { keep(); settings.show(); hud.again(); }, fetchJson});
  map.at = m.placeAt || ((track, t) => { const r = track && track[last(track, t)]; return r ? {x: r[1], y: r[2], z: r[3], yaw: r[4]} : null; });
  el("tomap").hidden = false; el("tomap").onclick = () => map.open();
}).catch(console.error);

// ---- Statistics, and what is in bags ----
// Both are asked for again when the picture has moved on by some seconds, and both may be missing.
const asks = {stats: {every: 20, give: (news, at) => stats.update(news, at)}, bag: {every: 8, give: news => bag.rest(news)}};
const stats = createStats({root: el("stats"), hour: at => hour(at)});
async function ask(name) {
  const a = asks[name], at = Math.floor(rt.seen), done = state && state.done + "/" + state.status;
  if (!at || a.busy || document.hidden || performance.now() < (a.again || 0) || a.done === done && Math.abs(at - a.at) <= a.every) return;
  Object.assign(a, {busy: true, at, done});
  try {
    const answer = await fetch(name + "-" + at, {cache: "no-store"});
    if (answer.ok) { const news = await answer.json(); a.good = true; a.give(news, at); if (name === "stats") el("stats").hidden = !want.stats; }
    else { a.done = null; a.again = performance.now() + 20000; }
  } catch (e) { a.done = null; a.again = performance.now() + 5000; }
  a.busy = false;
}
setInterval(() => { if (want.stats) ask("stats"); if (want.baubles || want.backpack || want.ender) ask("bag"); }, 500);

// ---- Thoughts and code ----
let thoughts = null;
import("./thoughts.js").then(m => {
  const exact = at => new Date((at - rt.ahead) * 1000).toLocaleTimeString("en", {hour: "numeric", minute: "2-digit", second: "2-digit"});
  thoughts = m.createThoughts({panel: el("log"), button: el("follow"), moment: () => rt.seen, today, news: () => state && state.log, hour: exact, long, show: go});
}).catch(console.error);

// ---- Its notes: what it deleted and added each time, and a message over the picture when that happens ----
const seen = () => rt.seen || null;
const notes = createNotes({root: el("notebook"), moment: seen, seek: go, fetchJson, settings: want, hour, leave: () => {
  el("stage").classList.remove("full"); buttons();  // on its side too: the full screen button is there again and leads back
  if (upright.matches) part("notebook");
  return upright.matches;
}});
const news = toast({element: el("toast"), moment: seen, fetchJson, settings: want, avoid: el("pause")});

// ---- Quests ----
let book = null, progress = null;
import("./quests.js").then(m => {
  book = m.createBook({root: el("book"), load: async () => (await fetch("book")).json(), watch: id => {
    go(progress.when[id] - 15); scrollTo({top: 0, behavior: "smooth"});
  }});
  if (progress) quests(progress);
}).catch(console.error);
function quests(p) {
  progress = p;
  if (!book) return;
  book.update({state: p.state, doneAt: p.doneAt, way: p.way.map(q => q.id), score: p.score});
  const open = p.way.filter(q => q.done === null), all = p.chapters.flatMap(c => c.quests).filter(q => q.done !== null).sort((a, b) => b.done - a.done);
  const link = q => make("button", {type: "button", textContent: q.name, onclick: () => book.open(q.id)});
  const way = make("div", {className: "chapter"}, make("h2", {textContent: open.length ? "The way out" : "It is out"}),
    make("p", {textContent: p.way.length - open.length + " of the " + p.way.length + " quests that lead out are done." + (open.length ? " These are left:" : "")}),
    make("ol", {id: "left"}, ...open.map((q, i) => make("li", {}, link(q), ...(i ? [] : [make("span", {textContent: "Next"})])))));
  const recent = make("div", {className: "chapter"}, make("h2", {textContent: "Done last"}),
    ...all.slice(0, 5).map(q => make("p", {textContent: q.name + ", after " + q.done + " hours of the game"})));
  const maps = p.chapters.map(c => make("div", {className: "chapter"}, make("div", {}, make("h3", {textContent: c.name}),
    make("span", {className: "soft", textContent: c.quests.filter(q => q.done !== null).length + " of " + c.quests.length})),
    make("div", {className: "map"}, ...c.quests.map(q => make("button", {type: "button", className: p.state[q.id], title: q.name, ariaLabel: q.name, onclick: () => book.open(q.id)})))));
  el("quests").replaceChildren(make("button", {type: "button", id: "open-book", textContent: "Open the quest book", onclick: () => book.open()}), ...(p.way.length ? [way] : []), recent, ...maps);
}
const TABS = ["log", "quests"];
let tab = "log", stamp = null;
async function fill() {
  if (!state || tab !== "quests" || stamp === state.done) return;
  stamp = state.done;
  try { quests(await fetchJson("quests")); } catch (e) { stamp = null; console.error(e); }
}
function choose(name) {
  tab = name;
  for (const b of el("tabs").children) b.setAttribute("aria-selected", b.dataset.tab === name);
  for (const id of TABS) el(id).hidden = id !== name;
  if (thoughts) thoughts[name === "log" ? "open" : "close"]();
  fill();
}
el("tabs").onclick = e => { if (e.target.dataset.tab) choose(e.target.dataset.tab); };

// ---- On a phone: one part of the page below the picture, and a bar to choose it ----
/** Whether the settings show this part, and the one that is chosen, or the first that is there when that one is switched off. */
const there = name => ({log: want.log, bag: !el("bag").hidden, quests: want.quests, notebook: want.notes, run: true})[name] || false;
const chosen = () => [document.querySelector("main").dataset.part, "log", "bag", "quests", "notebook", "run"].find(there);
function part(name) {
  document.querySelector("main").dataset.part = name;
  for (const b of el("dock").children) b.setAttribute("aria-current", b.dataset.part === name);
  if (TABS.includes(name)) choose(name);
}
el("dock").onclick = e => {
  const b = e.target.closest("button");
  if (!b) return;
  if (!el("settings").hidden) showSettings(false);
  part(b.dataset.part);
};
const homes = new Map();
function move(id, to, before = null) {  // to another place of the page, or back when TO is null
  const e = el(id);
  if (!homes.has(e)) { const mark = document.createComment(id); e.before(mark); homes.set(e, mark); }
  if (to) to.insertBefore(e, before); else homes.get(e).after(e);
}
const MOVED = {camera: "Camera", view: "Field of view", span: "The line goes back"}, places = Object.values(MOVED).map(textContent => make("div", {className: "row moved"}, make("label", {textContent})));
function arrange() {
  const on = upright.matches;
  move("live", on ? el("name") : null); move("tomap", on ? el("head") : null); move("toset", on ? el("head") : null); move("viewers", on ? el("also") : null);
  move("time", on ? el("controls") : null, el("line"));
  Object.keys(MOVED).forEach((id, i) => {
    if (on) { settings.video.append(places[i]); move(id, places[i]); } else { move(id, null); places[i].remove(); }
  });
  part(on ? chosen() : tab);
}
function turned() {  // on its side
  el("stage").classList.toggle("full", lying.matches);
  buttons(); rouse();
}
upright.addEventListener("change", arrange); lying.addEventListener("change", turned);

// The column beside the picture ends with the window, also while the head of the page is in sight: the newest thought is at its end.
const fit = () => document.documentElement.style.setProperty("--top", Math.max(18, Math.round(document.querySelector("main").getBoundingClientRect().top + 18)) + "px");
addEventListener("scroll", fit, {passive: true}); addEventListener("resize", fit); new ResizeObserver(fit).observe(document.querySelector("header"));

// ---- News from the laptop ----
const called = model => model.replace(/^claude-([a-z])([a-z]+)-(\d+)-(\d+)$/, (_, a, b, c, d) => a.toUpperCase() + b + " " + c + "." + d);
function head(s) {
  const name = called(s.model);
  const player = s.player ? s.player + " (" + name + ")" : name;  // it can have a name of its own
  // Why a run stands still is of no use to a viewer; harness/watch.py tells it.
  el("who").textContent = s.escaped ? player + " has escaped from " + s.pack : s.status === "finished" ? player + " has finished " + s.pack
    : s.status !== "running" ? player + " is taking a break" + (s.chapters ? ", with " + s.chapters[0] + " of " + s.chapters[1] + " chapters finished" : "")
    : upright.matches ? (s.player || name) + " plays " + s.pack : player + " plays " + s.pack + " and " + (s.chapters ? "has finished " + s.chapters[0] + " of " + s.chapters[1] + " chapters"
      : "is " + s.left.length + (s.left.length === 1 ? " quest" : " quests") + " away from getting out");
  const size = s.context >= 1e6 ? s.context / 1e6 + "M" : Math.round(s.context / 1000) + "k";
  const rows = [...(s.effort ? [[s.effort + " effort, " + size + " context", name, "model"]] : []), ["quests", s.done + " of " + s.total],
    ["in the game", s.hours + " h"], ["thinking", s.thinking + " h"], ...(s.cost ? [["at API prices", "$" + s.cost.toFixed(2)]] : [])];
  for (const box of [el("facts"), el("also").querySelector("dl")]) box.replaceChildren(...rows.map(([what, value, className = ""]) => make("div", {className},make("dt", {textContent: what}), make("dd", {textContent: value}))));
  el("progress").firstElementChild.style.width = 100 * s.done / s.total + "%";
  el("progress").setAttribute("aria-valuenow", s.done); el("progress").setAttribute("aria-valuemax", s.total);
}
let waits = 0;
const soon = () => { clearTimeout(waits); waits = setTimeout(poll, 100); };
async function poll() {
  try {
    if (!document.hidden) {  // nothing is filmed for a page that nobody sees
      const answer = await fetch("live-" + rt.version + (rt.follows ? "" : "-" + Math.floor(rt.at)) + "?me=" + ME, {cache: "no-store"});
      if (answer.status === 403) return location.reload();
      if (!answer.ok) throw new Error("live " + answer.status);
      state = await answer.json();
      learn(state); head(state); fill(); notes.update(state); news.update(state);
      if (state.viewers !== undefined) el("viewers").textContent = state.viewers.toLocaleString("en") + " watching";
      el("viewers").hidden = !want.viewers || state.viewers === undefined;
    }
  } catch (e) {
    console.error(e);
    if (!data) notice("No connection to the laptop. Trying again."); else el("when").textContent = "No connection to the laptop. Trying again.";
  }
  clearTimeout(waits); waits = setTimeout(poll, 2500);
}
document.addEventListener("visibilitychange", () => { if (document.hidden) videos[front].pause(); else soon(); });
choose("log"); arrange(); turned(); changed(null); buttons(); requestAnimationFrame(frame); poll();
