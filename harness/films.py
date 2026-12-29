"""The live page with the picture of the real game: runs the camera for the clips of stream.py and answers everything that the page asks for.

What the overlay shows comes from extras.py, the map from worldmap.py, the statistics and bags from belongings.py, and the history of the
model's notes from notebook.py. Clips are only filmed while somebody looks, or day and night with ALWAYS. They stay on disk, so the page has
something to show from its start. The page itself is in harness/site/.
"""
import json
import pathlib
import re
import threading
import time
import urllib.parse
import zipfile

import mcfont
import quest_dump
from belongings import Belongings
from cost import cost, hour_share
from extras import Facts
from feed import Feed, camera
from notebook import Notebook
from pack import DEFAULT, ROOT, Pack
from questbook import Book
from realtime import part
from stream import Stream
from watch import rows
from worldmap import WorldMap

PAGE = pathlib.Path(__file__).with_name("site")
FONTS = pathlib.Path("/usr/share/fonts/truetype/ubuntu")
KINDS = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mp4": "video/mp4",
         ".jpg": "image/jpeg", ".json": "application/json", ".png": "image/png", ".ttf": "font/ttf"}
NO_CAMERA = "The computer of this run has no camera. Look around in 3D shows the game. The quests, the programs and the notes are live."
REST = 180  # seconds without a viewer after which the client is closed
ITEMS, OFTEN, HOURLY = 40, 120, 6  # so many pictures of items at once, seconds between two such groups, and groups in an hour: each closes the recording
AFTER = 600  # seconds between two looks for segments that ended while nobody watched
STAYS = 12  # seconds for which a page counts as a viewer after its last question
CROWD = 500  # viewers that are counted at most: whoever has the link can send any number of names
BLOCK = 120  # seconds of the clock; the page asks for what the model wrote in pieces of this length
LONGEST = 2400  # seconds after which a program without an answer has none: the limit is 1800
LONG = 6000  # letters of one program or reply
# Of a run whose results name none: what Claude Code uses for Opus 5.5, Sonnet 5.5 and later without --effort (its docs, model configuration,
# 25 December 2026), and the default of --context.
EFFORT, CONTEXT = "medium", 200_000
PLAYERS = {"dj2-sonnet-2": "Lazarus"}  # what the page calls the player of a run. The player itself is not told. This one had died 251 times by then.
FOREVER = {"Cache-Control": "private, max-age=31536000, immutable"}
SITE = {path.name for path in PAGE.iterdir() if path.suffix in (".css", ".js")}
# Pictures of the game's own interface that the camera does not make. They stay in results/, like all that is not ours.
INTERFACE = {"gui-inventory": "minecraft/textures/gui/container/inventory", "gui-bars": "minecraft/textures/gui/bars",
             "gui-immersive": "immersiveengineering/textures/gui/potioneffects",
             **{f"gui-{n}": f"minecraft/textures/items/empty_armor_slot_{n}" for n in ("helmet", "chestplate", "leggings", "boots", "shield")}}


def part_of(size, asked):
    """(first, last) byte that a Range header asks for, None for the whole file, False when there is no such part."""
    found = re.fullmatch(r"bytes=(\d*)-(\d*)", asked or "")
    if not found or found[0] == "bytes=-":
        return None
    first, last = found.groups()
    if not first:
        first, last = max(0, size - int(last)), size - 1
    else:
        first, last = int(first), min(int(last or size - 1), size - 1)
    return (first, last) if first <= last else False


def said(events, start=0, end=float("inf")):
    """(what the model wrote from START to END, whether nothing of it can change any more). Each is {"at", "kind", "text"}, and "end" and "reply"
    of a program that has ended. A program can end after END, so EVENTS go on after it."""
    out, waiting, at, later = [], {}, 0, False
    for event in events:
        at, message = event.get("received", 0), event.get("message")
        later = at >= end
        if later and not waiting:
            break
        content = message.get("content") if isinstance(message, dict) else None
        for part in content if isinstance(content, list) else []:
            kind, given = part.get("type"), part.get("input") or {}
            text = ""
            if kind == "tool_result" and part.get("tool_use_id") in waiting:
                told = part.get("content") or ""
                told = told if isinstance(told, str) else "\n".join(x.get("text") or "" for x in told)
                waiting.pop(part["tool_use_id"]).update(reply=told.strip()[:LONG], end=at)
            elif event.get("type") != "assistant" or not start <= at < end:
                continue
            elif kind in ("text", "thinking"):
                text = part.get(kind)
            elif kind == "tool_use":
                text = given.get("code") or given.get("content") or json.dumps(given)
            if text and text.strip():
                out.append({"at": at, "kind": "program" if kind == "tool_use" else "says", "text": text.strip()[:LONG]})
                if kind == "tool_use":
                    waiting[part.get("id")] = out[-1]
    return out, later and (not waiting or at >= end + LONGEST)


def before(quests, number):
    """The quest and all that it needs, the first ones first."""
    depth, found, todo = quest_dump.depth_of(quests), set(), [number]
    while todo:
        if (n := todo.pop()) in quests and n not in found:
            found.add(n)
            todo += quest_dump.values(quests[n].get("preRequisites"))
    return sorted(found, key=lambda n: (depth[n], n))


class Viewers:
    """How many pages look at this moment. Each sends a random name with its question for news."""

    def __init__(self):
        self.seen, self.lock = {}, threading.Lock()

    def count(self, query):
        name, now = urllib.parse.parse_qs(query[:200]).get("me", [""])[0], time.time()
        with self.lock:
            self.seen = {n: at for n, at in self.seen.items() if now - at < STAYS}
            if re.fullmatch(r"[A-Za-z0-9_-]{4,40}", name) and (name in self.seen or len(self.seen) < CROWD):
                self.seen[name] = now
            return len(self.seen)


class Films:
    def __init__(self, run, clean=lambda value: value, always=False, folder=None, clips=None, drawing=()):
        """FOLDER is for all that is kept of the run, CLIPS for the films, by default in the same one. DRAWING are more words for the command of the map."""
        self.run, self.clean, self.feed, self.always = run, clean, Feed(run, needed=False), always
        self.folder = folder or ROOT / "results" / "live-films" / run.name
        self.asked, self.trouble, self.ended, self.painted, self.groups = 0, "", False, time.time(), []
        # Without a camera here the pictures of the items can be brought from a computer that has one.
        self.icons = self.folder / "icons" if self.feed.missing else camera.GAME / "film" / "icons"
        self.share, self.told, self.told_at, self.when, self.making = None, None, 0, {}, threading.Lock()
        try:
            self.pack = Pack(self.results().get("pack", DEFAULT))
        except FileNotFoundError:  # the run has only just begun
            self.pack = Pack()
        self.quests, self.lines = quest_dump.load_quests(self.pack.name)
        self.way = before(self.quests, int(self.pack.milestone)) if self.pack.milestone else []
        self.book, self.names = Book(self.pack.quest_book, self.pack.texts()), {}
        for source in dict.fromkeys((clips or self.folder, self.folder)):
            try:
                self.names.update(json.loads((source / "names.json").read_text(encoding="utf-8")))
            except (OSError, ValueError):
                pass
        self.stream = Stream(run, self.feed.client, clips or self.folder, self.number)
        self.stream.always = always
        self.stream.facts = self.facts = Facts(run, self.folder / "extras", self.folder)
        self.last = max([int(time.time()), *self.stream.clips])
        self.belongings = Belongings(run, self.pack, icons=self.icons, names=self.names, clips=self.stream.clips, folder=self.folder / "belongings")
        self.map, self.viewers = WorldMap(run, self.folder / "map", self.pack.name, drawing), Viewers()
        self.notebook = Notebook(run, self.folder / "notebook", clean)

    def number(self):
        self.last += 1
        return self.last

    def start(self, film=True):
        """Begin all work behind the page. Without FILM the camera stays closed, and only the clips that are there can be seen."""
        for work in (self.prepare, self.belongings.work, self.notebook.work, *([self.work] if film else [])):
            threading.Thread(target=work, daemon=True).start()

    def prepare(self):
        """What takes long, one after the other: the names of all items, what the overlay needs of older segments, and the map, which then goes on.
        The segments that end later are looked through from time to time."""
        for work in (self.belongings.load, self.facts.warm, self.map.start):
            if self.ended:
                return
            try:
                work()
            except Exception as e:  # the page only lacks this part
                print("not ready:", type(e).__name__, str(e)[:300], flush=True)
        while not self.ended:
            time.sleep(AFTER)
            self.catch_up()

    def catch_up(self):
        """Segments also end while nobody watches. The clips that come after them need them too."""
        try:
            if not self.ended and self.facts.lacks():
                self.facts.warm()
        except OSError as e:
            print("not ready:", type(e).__name__, str(e)[:300], flush=True)

    def work(self):
        """The camera. Runs in a thread of its own."""
        if self.feed.missing:
            self.trouble = NO_CAMERA
            return
        while not self.ended:
            idle = time.time() - self.asked
            if idle > 30 and not self.always:
                if not self.feed.client.running() or idle > REST:
                    self.rest()
                time.sleep(1)
                continue
            try:
                if not self.feed.client.running():
                    self.name()  # this opens it, so that the first clip does not have to wait for that
                more = self.stream.step()
                self.trouble = ""
                if not more and time.time() - self.painted > OFTEN:
                    self.paint()
                time.sleep(0.2 if more else 1)
            except Exception as e:  # the next round tries again
                print("no film:", type(e).__name__, str(e)[:800], getattr(e, "stderr", None) or "", flush=True)
                self.trouble = "The camera has a problem and tries again."
                time.sleep(20)

    def name(self):
        """Open the client and ask it for the names and pictures that are not known yet: of the quest book, the statistics and the bags."""
        missing = [i for i in self.book.items() if i["key"] not in self.names or not (self.icons / f"{i['key']}.png").exists()]
        self.learn(missing + self.lacking())

    def lacking(self, most=400):
        """Items of the statistics and bags without a picture. No fault in them keeps the camera from opening."""
        try:
            return self.belongings.wanted(most)
        except Exception as e:
            print("no list of items:", type(e).__name__, str(e)[:300], flush=True)
            return []

    def paint(self):
        """The same for the few items that came later, when there is nothing to film."""
        self.painted = time.time()
        self.groups = [at for at in self.groups if self.painted - at < 3600]
        if len(self.groups) < HOURLY and (missing := self.lacking(ITEMS)):
            self.groups.append(self.painted)
            self.learn(missing)

    def learn(self, items):
        client, open_before, started = self.feed.client, self.feed.client.running(), self.feed.client.started
        try:
            found = client.items(items)
        except Exception:
            if open_before or client.started != started:  # it was open and ended at this job: one of the items may be the reason
                self.belongings.tried(items)
            raise
        self.belongings.tried(items)
        self.painted = time.time()
        if found:
            self.names.update(found)
            self.folder.mkdir(parents=True, exist_ok=True)
            (self.folder / "names.new").write_text(json.dumps(self.names), encoding="utf-8")
            (self.folder / "names.new").replace(self.folder / "names.json")

    def rest(self):
        """Close the client, or give its turn back after it has closed itself: another program may film now."""
        try:
            self.feed.client.close()
        except RuntimeError as e:
            print(e, flush=True)

    def end(self):
        """Close the client with the page, or the next page finds it open and cannot film until it closes itself."""
        self.ended = self.notebook.ended = True
        self.facts.stop()
        self.map.stop()
        self.rest()

    def answer(self, name, asked=None, query=""):
        """(status, body, kind, other headers) for a path below the page, None if it is not ours. ASKED is the Range header, QUERY what follows the "?"."""
        if name == "" or name in SITE:
            return self.file(PAGE / (name or "index.html"))
        if name in ("quests", "book"):
            return self.tell(self.progress() if name == "quests" else self.book.static(self.names))
        if (told := self.notebook.answer(name)) is not None:  # when the model changed its notes, and what
            return 200, told, KINDS[".json"], {}
        if name == "font":
            return self.file(FONTS / "Ubuntu[wdth,wght].ttf", more=FOREVER)
        if name == "code-font":
            return self.file(FONTS / "UbuntuSansMono[wght].ttf", more=FOREVER)
        if name == "mc-font":
            return self.file(self.own("mc-font.ttf", lambda path: mcfont.ready(camera.GAME, path)), more=FOREVER)
        if found := re.fullmatch(r"said-(\d{1,9})", name):  # what it wrote in this piece of time, wherever in the run
            start = BLOCK * int(found[1])
            items, whole = said(part(self.run / "transcript.jsonl", "received", start, start + BLOCK + LONGEST), start, start + BLOCK)
            return self.tell({"items": self.clean(items), "whole": whole})
        if found := re.fullmatch(r"icon-([a-z0-9]{1,40}(?:-[a-z]{1,20})?)", name):
            if found[1] in INTERFACE:
                return self.file(self.own(f"{found[1]}.png", self.interface), more=FOREVER)
            return self.file(self.icons / f"{found[1]}.png", more=FOREVER)
        if found := re.fullmatch(r"(third|first|scene|extra)-(\d{1,15})", name):
            clip = self.stream.clips.get(int(found[2]))
            if not clip or "place" not in clip:
                return None
            clip["seen"] = time.time()
            if found[1] == "scene":
                return self.tell(self.clean({k: v for k, v in clip.items() if k not in ("place", "size", "seen", "version")}))
            if found[1] == "extra":
                facts = self.facts.answer(clip)
                return self.tell(self.clean(facts)) if facts else (503, b"Too many at once", "text/plain", {"Retry-After": "10"})
            return self.file(self.stream.folder / clip["place"] / f"{found[1]}.mp4", asked, FOREVER)
        if found := re.fullmatch(r"live-(\d{1,9})(?:-(\d{1,12}))?", name):  # what the page knows, and the moment that it shows
            self.asked = time.time()
            return self.tell({**self.now(), "time": time.time(), "camera": self.feed.client.opened, "missing": self.feed.missing,
                              "viewers": self.viewers.count(query), "notebook": self.notebook.version, "marks": self.marks(0 if found[1] == "0" else 5),
                              **self.clean(self.stream.told(int(found[1]), int(found[2] or 0)))})
        if (told := self.belongings.answer(name)) is not None:
            return self.tell(self.clean(told))
        if name == "map":
            return self.tell(self.clean(json.loads(self.map.answer(name)[1])))
        return self.map.answer(name)

    @staticmethod
    def tell(told):
        return 200, json.dumps(told).encode(), KINDS[".json"], {}

    def own(self, name, make):
        """The path of a file that MAKE makes from the installed game when somebody asks for it first. It is not there without a game."""
        path = self.folder / name
        with self.making:
            if not path.exists() and not self.feed.missing:
                try:
                    self.folder.mkdir(parents=True, exist_ok=True)
                    make(path)
                except Exception as e:  # the page has something of its own instead
                    print(f"no {name}:", type(e).__name__, str(e)[:300], flush=True)
        return path

    @staticmethod
    def interface(path):
        mod = INTERFACE[path.stem].partition("/")[0]
        jar = mcfont.jar(camera.GAME) if mod == "minecraft" else next(j for j in sorted((camera.GAME / "mods").glob("*.jar")) if j.name.lower().startswith(mod))
        with zipfile.ZipFile(jar) as z:
            path.with_suffix(".new").write_bytes(z.read(f"assets/{INTERFACE[path.stem]}.png"))
        path.with_suffix(".new").replace(path)

    @staticmethod
    def file(path, asked=None, more=None):
        try:
            whole = path.read_bytes()
        except OSError:
            return None
        kind, more = KINDS[path.suffix], dict(more or {})
        if path.suffix != ".mp4":
            return 200, whole, kind, more
        part = part_of(len(whole), asked)
        if part is None:
            return 200, whole, kind, {**more, "Accept-Ranges": "bytes"}
        if not part:
            return 416, b"", kind, {"Content-Range": f"bytes */{len(whole)}"}
        return 206, whole[part[0]:part[1] + 1], kind, {**more, "Accept-Ranges": "bytes",
                                                     "Content-Range": f"bytes {part[0]}-{part[1]}/{len(whole)}"}

    def results(self):
        return json.loads((self.run / "results.json").read_text())

    def title(self, number):
        return quest_dump.clean(self.quests[number]["properties"]["betterquesting"].get("name"))

    def now(self):
        """The state of the run, for the head of the page."""
        now = time.time()
        if now - self.told_at > 4:
            self.told_at = now
            if self.share is None:
                self.share = hour_share(rows(self.run / "transcript.jsonl"))
            r = self.results()
            spent, done = cost(r["model"], r["tokens"], self.share), {q["id"] for q in r["quests"]}
            self.told = self.clean({
                "model": r["model"], "player": PLAYERS.get(self.run.name), "effort": r.get("effort") or EFFORT, "context": r.get("context") or CONTEXT,
                "done": r["quests_done"], "total": r["quests_total"], "escaped": r.get("escaped"), "status": r["status"],
                "pack": re.sub(r",?( version)? [0-9.]+[.][0-9]+$", "", self.pack.title), "chapters": [r["chapters_done"], r["chapters_total"]] if "chapters_total" in r else None,
                "cost": spent and round(spent, 2), "hours": round(r["ticks"] / 72000, 1), "thinking": round(r["model_seconds"] / 3600, 1),
                "left": [self.title(n) for n in self.way if str(n) not in done],
                "log": int(1000 * (self.run / "transcript.jsonl").stat().st_mtime)})
        return {**self.told, "trouble": self.trouble}

    def moments(self):
        """{quest: when it was done, by the clock}"""
        for q in self.results()["quests"]:
            if q["id"] not in self.when:
                lines = [r for r in part(self.stream.index, "tick", q["tick"], q["tick"]) if "tick" in r]
                self.when[q["id"]] = min(lines, key=lambda r: abs(r["tick"] - q["tick"]))["time"] / 1000
        return self.when

    def marks(self, last):
        """[[when, quest, name]] of the quests that were done, only the LAST ones if that is not 0."""
        done = sorted((at, n) for n, at in self.moments().copy().items() if int(n) in self.quests)
        return [[round(at), n, self.clean(self.title(int(n)))] for at, n in done[-last:]]

    def progress(self):
        """What is done in the quest book (questbook.py): the way out and every chapter, with the game hour in which a quest was done, and
        which quests are open or locked."""
        r = self.results()
        done = {int(q["id"]): round(q["tick"] / 72000, 1) for q in r["quests"]}

        def tell(number):
            return {"id": number, "name": self.title(number), "done": done.get(number)}
        chapters = [{"name": name, "quests": [tell(n) for n in numbers if n in self.quests]} for name, _, numbers in self.lines]
        return {"way": [tell(n) for n in self.way], "chapters": chapters, "state": self.book.state(set(done)), "doneAt": done,
                "when": {n: round(at) for n, at in self.moments().items()}, "score": [r["quests_done"], r["quests_total"]]}
