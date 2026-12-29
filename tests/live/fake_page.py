"""A small server for the live page (harness/site/) without a run: made-up facts for real films.

    python3 tests/live/fake_page.py FILMS [--scenario rich|plain|stopped|empty] [--port 8791] [--seconds 600]
    python3 tests/live/fake_page.py FILMS --check [--shots FOLDER]      # opens the page in Chrome, tries it out and ends

FILMS is a folder of clips that stream.py made (results/live-films/RUN), which is only read. The words, the statistics, the bags, the map and all
that the overlay shows beyond scene.json are invented here, in the shapes that the page expects. The clock begins at one of the last clips
and goes on from there, and each clip appears some seconds after its end, as if a camera was filming.
rich has everything, plain is a server that knows nothing new (every new address gives 404), stopped a run that does not go on, and empty a
page on which nothing is filmed yet. The server ends by itself after SECONDS.
"""
import argparse
import http.server
import io
import json
import math
import pathlib
import re
import sys
import threading
import time
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
SITE = ROOT / "harness" / "site"
sys.path[:0] = [str(HERE), str(ROOT / "harness"), str(ROOT / "harness" / "viewer"), str(ROOT / "client")]
FONTS = {"font": "Ubuntu[wdth,wght].ttf", "code-font": "UbuntuSansMono[wght].ttf"}
KINDS = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mp4": "video/mp4", ".png": "image/png", ".ttf": "font/ttf"}
CLIPS = 40  # of the newest ones
READY = 14  # so many of them are there at the start
DELAY = 60
GUI = {"gui-inventory": "gui/container/inventory", "gui-bars": "gui/bars", **{f"gui-{n}": f"items/empty_armor_slot_{n}" for n in ("helmet", "chestplate", "leggings", "boots", "shield")}}
CODE = 'ore = world.find("iron_ore", radius=32)\nif not ore:\n    print("nothing near")\nfor block in ore[:8]:  # the nearest first\n    player.move_to(block.pos, reach=4)\n    player.mine(block)\n' \
       'print(player.inventory.count("raw iron"))\nfor slot in range(9):\n    print(slot, player.inventory[slot])\nplayer.eat()'


class World:
    def __init__(self, films, scenario):
        self.films, self.scenario, self.started, self.seen, self.asked = films, scenario, time.time(), {}, []
        clips = []
        for path in films.glob("live-*/scene.json"):
            try:
                clips.append({**json.loads(path.read_text(encoding="utf-8")), "place": path.parent.name})
            except ValueError:  # it is being written
                pass
        clips.sort(key=lambda c: c["from"])
        thinks = lambda some: sum(why == "thinking" and b - a > 2 for c in some for a, b, _, _, why in c["plan"]) + sum(b["from"] - a["to"] > 2 for a, b in zip(some, some[1:]))
        # The newest clips with some pauses in the part that is there from the start: the model writes in them. The camera goes on filming, so these are others each time.
        starts = range(max(0, len(clips) - CLIPS), -1, -1)
        first = next((n for n in starts if thinks(clips[n:n + READY - 2]) >= 5), starts[0])
        self.clips = clips[first:first + CLIPS]
        first = self.clips[0]["from"]
        self.scenes = {c["id"]: c for c in self.clips}
        self.line, at = [], first
        for c in self.clips:
            if c["from"] > at + 0.01:
                self.line.append({"id": 1000 + len(self.line), "from": at, "to": c["from"], "plan": [[0, c["from"] - at, 0, 0, "thinking"]], "film": False, "words": ""})
            self.line.append(c)
            at = c["to"]
        self.base = self.clips[READY]["to"] + DELAY if scenario != "stopped" else at + 3 * 3600
        self.begin = first - 30
        self.items = [i for c in self.clips for i in c["items"]]
        self.items = list({i["icon"]: i for i in self.items}.values())
        self.words = self.write()

    def there(self):
        """What is filmed by now."""
        return [] if self.scenario == "empty" else [c for c in self.line if c["to"] + 25 < self.now()]

    def now(self):
        return self.base + time.time() - self.started

    def write(self):
        """What a model would have written: a thought at the end of each long pause, and then a program until the next one."""
        out, ran = [], None
        for clip in self.line:
            for a, b, _, _, why in clip["plan"]:
                if why == "thinking" and b - a > 2:
                    begin, end = clip["from"] + a, clip["from"] + b
                    if ran:
                        ran.update(end=begin, reply="nothing near\n0 iron pickaxe\n1 torch x 24")
                    out.append({"at": end - 0.5, "kind": "says", "text": f"The next plan. There is iron below, and {len(out)} things to do before the night comes. I go down the stairs and take torches with me.",
                                "test": [begin, end]})
                    ran = {"at": end, "kind": "program", "text": f"# plan {len(out)}\n" + CODE, "test": [end, end]}
                    out.append(ran)
        return out

    # ---- What the page asks for ----
    def answer(self, name, query):
        """The JSON for a path, or None."""
        if found := re.fullmatch(r"live-(\d+)(?:-(\d+))?", name):
            return self.live(int(found[1]), query)
        if found := re.fullmatch(r"scene-(\d+)", name):
            return self.scenes.get(int(found[1]))
        if found := re.fullmatch(r"said-(\d+)", name):
            start = 120 * int(found[1])
            now = self.now()
            some = [{k: v for k, v in w.items() if k != "test" and not (k in ("reply", "end") and w.get("end", 0) > now)} for w in self.words if start <= w["at"] < start + 120 and w["at"] <= now]
            return {"items": some, "whole": start + 120 < now - 900}
        if name in ("quests", "book", "notes"):
            return getattr(self, name)()
        if self.scenario == "plain":
            return None
        if found := re.fullmatch(r"extra-(\d+)", name):
            clip = self.scenes.get(int(found[1]))
            return clip and self.extra(clip)
        if found := re.fullmatch(r"stats-(\d+)", name):
            return self.stats(int(found[1]))
        if found := re.fullmatch(r"bag-(\d+)", name):
            return self.bag(int(found[1]))
        if name == "map":
            import fake_map
            return fake_map.own_map()
        return None

    def live(self, since, query):
        now = self.now()
        for me in query.get("me", []):
            self.seen[me] = time.time()
        there = self.there()
        new = [{k: c[k] for k in ("id", "from", "to", "plan", "film", "words")} for c in there[since:]]
        return {"model": "claude-sonnet-5-6", "effort": "high", "context": 200000, "done": 102, "total": 1733, "escaped": None, "status": "stopped" if self.scenario == "stopped" else "running",
                "pack": "Divine Journey 2", "chapters": [2, 30], "cost": 41.2, "hours": 64.5, "thinking": 15.6, "left": [], "log": int(1000 * (now if self.scenario != "stopped" else self.line[-1]["to"])),
                "trouble": "", "live": True, "time": now, "camera": True, "missing": False, "marks": [[round(self.clips[4]["to"]), "7", "A bed of your own"]], "version": len(there), "clips": new,
                "gone": [], "begin": self.begin, "delay": DELAY, "viewers": 2 + sum(time.time() - at < 10 for at in self.seen.values())}

    def extra(self, clip):
        kind, end = self.clips.index(clip) % 4, clip["seconds"]
        times = [i * 0.5 for i in range(int(end * 2) + 1)]
        good = {"id": "minecraft:speed", "name": "Speed", "level": 2, "left": 154, "good": True, "icon": [0, 198]}
        shown = {"minecraft:haste": ("Haste", 1, 1240, True, [36, 198]), "minecraft:regeneration": ("Regeneration", 1, 8, True, [126, 198]), "minecraft:poison": ("Poison", 1, 31, False, [108, 198]),
                 "minecraft:hunger": ("Hunger", 3, 27, False, [18, 216]), "minecraft:wither": ("Wither", 2, 12, False, [18, 234]), "mod:flux": ("Flux Taint", 4, None, False, None)}
        effect = lambda name: {"id": name, **dict(zip(("name", "level", "left", "good", "icon"), shown[name]))}
        hud = {0: lambda t: [None, None, 0, None, max(0, 8.4 - t / 4), 15, 300],
               1: lambda t: [47, 60, 8, 17, 12.5, 20, 300],
               2: lambda t: [7, 20, 0, 13, 3.2, 7, max(0, round(300 - 40 * t))],
               3: lambda t: [3, 20, 5, 5, 0, 0, 300]}[kind]
        effects = {0: [good], 1: [good, effect("minecraft:haste"), effect("minecraft:regeneration"), effect("mod:flux")], 2: [effect("minecraft:poison")],
                   3: [effect("minecraft:wither"), effect("minecraft:hunger"), {**good, "hidden": True}]}[kind]
        bosses = {2: [{"name": "Ender Dragon", "part": 0.62, "color": "pink"}], 3: [{"name": "Wither", "part": 0.3, "color": "purple"}, {"name": "Chaos Guardian", "part": 0.9, "color": "red"}]}.get(kind, [])
        chat = [[0.3, "Andy has made the advancement [Suit Up]"], [1.2, "<Andy> The long line of a chat goes on in the next row when it does not fit, as it does in the game."]] if kind != 2 else [[0.5, "Andy drowned"]]
        begin = 1000 * self.clips.index(clip) + 11000
        rows = [[t, *hud(t)] for t in times]
        return {"hud": [r for i, r in enumerate(rows) if not i or r[1:] != rows[i - 1][1:]], "effects": [[0, effects]], "bosses": [[0, bosses]] if bosses else [], "chat": chat, "over": [[0.4, "You can only sleep at night"]] if kind in (0, 3) else [],
                "track": [[t, 40 + 60 * math.sin((begin + 20 * t) / 900), 64 - kind, 30 + 60 * math.cos((begin + 20 * t) / 900), (begin + 20 * t) / 15.7 % 360] for t in times],
                "world": [[t, 0, "Overworld", int(begin + 40 * t) % 24000, 12] for t in times]}

    def stats(self, at):
        part = max(0.1, (at - self.begin) / (self.now() - self.begin))
        n = lambda k: int(k * part)
        general = [("Minutes Played", n(232000), f"{n(6450) / 100} h"), ("Distance Walked", n(9e6), f"{n(9012) / 100} km"), ("Distance Fallen", n(4e5), f"{n(412) / 100} km"), ("Jumps", n(18211), None),
                   ("Damage Dealt", n(9000), f"{n(9000) / 10} hearts"), ("Damage Taken", n(14000), f"{n(14000) / 10} hearts"), ("Number of Deaths", n(202), None), ("Mob Kills", n(311), None), ("Items Dropped", n(804), None),
                   ("Animals Bred", n(12), None), ("Fish Caught", n(41), None), ("Chests Opened", n(1602), None), ("Crafting Tables Used", n(980), None), ("Time Since Last Death", 5000, "4.17 m")]
        blocks = [{"id": f"mod:item{i}", "name": x["name"], "icon": x["icon"], "mined": n((i * 7919) % 3000) if i % 3 else 0, "crafted": n((i * 104729) % 400) if i % 2 else 0, "used": n(i * i), "broken": i % 7 == 0,
                   "picked": n((i * 31) % 900), "dropped": n(i % 5)} for i, x in enumerate(self.items * 2)]
        mobs = [{"id": f"minecraft:{x.lower()}", "name": x, "killed": n(a), "killedBy": n(b)} for x, a, b in
                [("Zombie", 121, 60), ("Skeleton", 80, 71), ("Creeper", 22, 44), ("Spider", 41, 9), ("Enderman", 3, 12), ("Pig", 30, 0), ("Witch", 2, 6)]]
        return {"at": at - at % 45, "general": [{"key": k.lower(), "name": k, "value": v, "text": text or f"{v:,}"} for k, v, text in general], "blocks": blocks, "mobs": mobs}

    def bag(self, at):
        k = len(self.items)
        some = lambda i: [i * 5 % k, 1 + i * 13 % 64] if i % 3 else 0
        worn = lambda i: [i % k, 1, 0.6]
        return {"at": at - at % 45, "items": self.items, "baubles": [{"slot": s, "item": worn(i) if i in (0, 1, 6) else 0} for i, s in enumerate(("Amulet", "Ring", "Ring", "Belt", "Head", "Body", "Charm"))],
                "backpacks": [{"name": "Common Backpack", "where": "Body slot", "columns": 9, "slots": [some(i) for i in range(18)]}], "ender": [some(i + 4) if i < 12 else 0 for i in range(27)]}

    # ---- The other panels ----
    def quests(self):
        way = [{"id": 2, "name": "A bed of your own", "done": 3.2}]
        return {"way": [], "chapters": [{"name": "The beginning", "quests": [{"id": 1, "name": "Wood", "done": 0.4}, *way, {"id": 3, "name": "Iron", "done": None}]}], "state": {"1": "done", "2": "done", "3": "open"},
                "doneAt": {"1": 0.4, "2": 3.2}, "when": {"1": round(self.begin + 40), "2": round(self.clips[4]["to"])}, "score": [2, 3]}

    def book(self):
        quest = lambda name, needs: {"name": name, "desc": "A quest for this test.", "icon": None, "needs": needs, "logic": "AND", "task_logic": "AND", "tasks": [], "rewards": [], "main": False, "repeat": None}
        return {"items": {}, "quests": {"1": quest("Wood", []), "2": quest("A bed of your own", [1]), "3": quest("Iron", [1])},
                "chapters": [{"name": "The beginning", "desc": "", "icon": None, "quests": [{"id": i, "x": 40 * i, "y": 20 * (i % 2), "w": 24, "h": 24} for i in (1, 2, 3)]}]}

    def notes(self):
        return {"text": "Base at x=40, z=30.\nThe chest by the door has the iron.", "length": 58}


class Files:
    """The pictures and letters of the installed game, read when they are asked for."""
    def __init__(self):
        import client as camera
        camera.use("divine-journey-2")
        self.icons = camera.GAME / "film" / "icons"
        self.jar = next(camera.GAME.parents[2].glob("libraries/com/mojang/minecraft/1.12.2/*client.jar"))
        self.letters = None

    def icon(self, name):
        if name in GUI:
            with zipfile.ZipFile(self.jar) as z:
                return z.read(f"assets/minecraft/textures/{GUI[name]}.png")
        path = self.icons / f"{name}.png"
        return path.read_bytes() if path.exists() else None

    def font(self):
        if not self.letters:
            import mcfont
            self.letters = mcfont.build(mcfont.picture(self.jar))
        return self.letters


def handler(world, files):
    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = 30

        def do_GET(self):
            path, _, query = self.path.partition("?")
            name = path.removeprefix("/test/")
            world.asked.append(self.path)
            if name == "" or re.fullmatch(r"[a-z]+\.(js|css)", name):
                file = SITE / (name or "index.html")
                return self.give(file.read_bytes() if file.exists() else None, KINDS[file.suffix])
            if name in FONTS:
                return self.give(pathlib.Path("/usr/share/fonts/truetype/ubuntu", FONTS[name]).read_bytes(), KINDS[".ttf"])
            if name == "mc-font":
                return self.give(files.font() if world.scenario != "plain" else None, KINDS[".ttf"])
            if found := re.fullmatch(r"icon-([a-z0-9]+(?:-[a-z]+)?)", name):
                return self.give(None if world.scenario == "plain" and found[1] in GUI else files.icon(found[1]), KINDS[".png"])
            if (found := re.fullmatch(r"(third|first)-(\d+)", name)) and int(found[2]) in world.scenes:
                return self.film(world.films / world.scenes[int(found[2])]["place"] / f"{found[1]}.mp4")
            if (found := re.fullmatch(r"tile-(-?\d+)-([a-z]+)-(\d+)-(-?\d+)-(-?\d+)", name)) and world.scenario != "plain":
                import fake_map
                image = fake_map.tile(int(found[1]), found[2], *map(int, found.groups()[2:]))
                return self.give(fake_map.png(image) if image else None, KINDS[".png"])
            pairs = [p.split("=", 1) for p in query.split("&") if "=" in p]
            told = world.answer(name, {k: [v] for k, v in pairs})
            self.give(None if told is None else json.dumps(told).encode(), "application/json")

        def film(self, path):
            data, asked = path.read_bytes(), re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range") or "")
            if not asked:
                return self.give(data, KINDS[".mp4"], more={"Accept-Ranges": "bytes"})
            first, last = int(asked[1]), min(int(asked[2] or len(data) - 1), len(data) - 1)
            self.give(data[first:last + 1], KINDS[".mp4"], 206, {"Accept-Ranges": "bytes", "Content-Range": f"bytes {first}-{last}/{len(data)}"})

        def give(self, data, kind, code=200, more=None):
            if data is None:
                data, kind, code = b"Not found", "text/plain", 404
            self.send_response(code)
            for key, value in {"Content-Type": kind, "Content-Length": str(len(data)), "Cache-Control": "no-store", **(more or {})}.items():
                self.send_header(key, value)
            self.end_headers()
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, *_):
            pass
    return Handler


def serve(films, scenario="rich", port=0, seconds=600):
    """The server, already running in threads that end with this program or after SECONDS."""
    world = World(films, scenario)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler(world, Files()))
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    timer = threading.Timer(seconds, server.shutdown)
    timer.daemon = True
    timer.start()
    server.world, server.address = world, f"http://127.0.0.1:{server.server_address[1]}/test/"
    return server


# ---- The page tried out in a browser ----
# Parts of the overlay that lie on each other: of the bar and the map only what is drawn counts, because their canvases have empty corners.
OVERLAP = """(() => {
  const box = (name, e) => { const r = e.getBoundingClientRect(); return {name, e, l: r.left, t: r.top, r: r.right, b: r.bottom}; }, out = [];
  const all = [...document.querySelectorAll("#hud canvas")].filter(c => !c.hidden).map(c => box(c.className, c));
  const mini = document.getElementById("mini");
  if (!mini.hidden) all.push(box("map", mini.querySelector("canvas")));
  if (!document.getElementById("pause").hidden) all.push(box("sign", document.getElementById("pause")));
  for (const a of all) for (const b of all) {
    if (a.name >= b.name) continue;
    const l = Math.max(a.l, b.l) + 1, t = Math.max(a.t, b.t) + 1, r = Math.min(a.r, b.r) - 1, w = Math.min(a.b, b.b) - 1;
    if (r <= l || w <= t) continue;
    const width = Math.ceil(r - l), height = Math.ceil(w - t), drawn = [a, b].filter(x => ["bar", "map"].includes(x.name)).map(x => {
      const c = document.createElement("canvas"), g = c.getContext("2d"), k = x.e.width / (x.r - x.l);
      c.width = width; c.height = height; g.drawImage(x.e, (l - x.l) * k, (t - x.t) * k, width * k, height * k, 0, 0, width, height);
      return g.getImageData(0, 0, width, height).data;
    });
    if (drawn.length && !drawn[0].some((v, i) => i % 4 === 3 && drawn.every(d => d[i]))) continue;
    out.push(a.name + " on " + b.name);
  }
  return out;
})()"""


class Trial:
    def __init__(self, films, scenario, size, shots, view=None):
        from chrome import Chrome
        self.server, self.shots, self.name = serve(films, scenario, seconds=90), shots, f"{scenario}-{size[0]}"
        self.chrome = Chrome("/dev/null", *size, phone=min(size) < 500, folder=shots)
        if min(size) < 500:
            self.chrome.call("Emulation.setTouchEmulationEnabled", enabled=True, maxTouchPoints=5)
        if view is not None:
            self.chrome.call("Page.addScriptToEvaluateOnNewDocument", source=f"if (!sessionStorage.old) {{ sessionStorage.old = 1; localStorage.setItem('view', {json.dumps(json.dumps(view))}); }}")
        self.chrome.call("Page.navigate", url=self.server.address)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.chrome.close()
        self.server.shutdown()

    def run(self, script):
        return self.chrome.run(script)

    def until(self, script, seconds=20):
        end = time.time() + seconds
        while not (value := self.run(f"Boolean({script})")):
            if time.time() > end:
                raise AssertionError(f"{self.name}: not in {seconds} s: {script}\n{self.run('document.body.innerText')[:600]}\n{self.errors()}")
            time.sleep(0.2)
        return value

    def set(self, key, value):
        """Use the control of the settings panel, as a viewer does."""
        self.run(f"(() => {{ const e = document.getElementById('set-{key}'), v = {json.dumps(value)}; if (e.type === 'range') {{ e.value = v; e.dispatchEvent(new Event('input')); }}"
                 f" else if (e.tagName === 'SELECT') {{ e.selectedIndex = v; e.dispatchEvent(new Event('change')); }} else if ((e.getAttribute('aria-checked') === 'true') !== v) e.click(); }})()")

    def picture(self, name):
        if self.shots:
            (self.shots / f"{self.name}-{name}.png").write_bytes(self.chrome.picture())

    def errors(self):
        self.run("1")
        return [json.dumps(e)[:400] for e in self.chrome.events if "exceptionDetails" in e or e.get("type") == "error"]

    def words(self):
        """Nothing in Thoughts and code is later than the moment of the picture, and the last one there is what belongs to it."""
        at, seen, answers = self.run("[Number(document.getElementById('log').dataset.moment), [...document.querySelectorAll('#log > [data-at]')].map(e => (e.textContent.match(/# plan (\\d+)|and (\\d+) things/) || []).slice(1).find(Boolean)),"
                                     "[...document.querySelectorAll('#log > .program')].filter(e => e.querySelector('.answer')).map(e => e.textContent.match(/# plan (\\d+)/)[1])]")
        assert seen, "no words"
        words = self.server.world.words
        late = [n for n in seen if words[int(n)]["test"][0] > at + 0.1]
        assert not late, (at, late)
        assert not [n for n in answers if words[int(n)].get("end", 1e12) > at + 0.1], (at, answers)
        assert not self.run("[...document.querySelectorAll('#log > .said')].filter(e => (e.firstChild.textContent === 'Thinking now') !== Boolean(e.querySelector('.later'))).length"), at
        begun = [i for i, w in enumerate(words) if w["test"][0] <= at - 0.1]
        assert int(seen[-1]) >= begun[-1], (at, seen[-1], begun[-1])
        return at


def check_words(films, shots=None):
    with Trial(films, "rich", (1440, 900), shots) as page:
        page.until("document.querySelector('video.on') && document.querySelectorAll('#log > [data-at]').length > 3 && document.getElementById('seek').value > 1")
        for _ in range(12):
            page.words()
            time.sleep(0.5)
        back = page.server.world.clips[6]["from"] + 0.5
        page.run(f"(() => {{ const e = document.getElementById('seek'); e.value = {back}; e.dispatchEvent(new Event('input')); e.dispatchEvent(new Event('change')); }})()")
        time.sleep(3)
        for _ in range(6):
            assert abs(page.words() - back) < 12 and abs(page.run("Number(document.getElementById('seek').value)") - back) < 12
            time.sleep(0.3)
        assert re.fullmatch(r"\d+ watching", page.run("document.getElementById('viewers').textContent"))
        assert any("?me=" in p for p in page.server.world.asked)
        assert page.run("['stats', 'bag'].every(id => !document.getElementById(id).hidden)")
        page.run("document.body.dispatchEvent(new KeyboardEvent('keydown', {key: 'o', bubbles: true}))")
        assert not page.run("document.getElementById('settings').hidden")
        for key, there in (("inventory", "#bag .hotbar"), ("worn", "#bag .armor"), ("baubles", "#bag .baubles"), ("ender", "#bag .ender"), ("backpack", "#bag .pack"), ("stats", "#stats"), ("log", "#log"), ("viewers", "#viewers"),
                           ("bosses", "canvas.bosses"), ("effects", "canvas.effects"), ("overlay", "canvas.bar"), ("map-on", "#mini")):
            page.set(key, False)
            time.sleep(0.3)
            assert page.run(f"!document.querySelector({json.dumps(there)}).offsetParent"), key
            page.set(key, True)
        page.run("document.getElementById('showhud').click()")
        time.sleep(0.5)
        assert page.run("[...document.querySelectorAll('#hud canvas')].every(c => c.hidden) && document.getElementById('pause').hidden && getComputedStyle(document.getElementById('mini')).visibility === 'hidden'"), "only the video"
        page.run("document.getElementById('showhud').click()")
        time.sleep(0.5)
        assert page.run("!document.querySelector('canvas.bar').hidden && getComputedStyle(document.getElementById('mini')).visibility === 'visible'")
        page.set("size", 150)
        assert page.run("JSON.parse(localStorage.getItem('view')).size") == 150
        page.run("document.querySelector('#settings .foot button').click()")
        assert page.run("JSON.parse(localStorage.getItem('view')).size") == 100
        assert not page.errors(), page.errors()
    print("words, settings: good", flush=True)


def check_overlaps(films, shots=None):
    for size in ((1440, 900), (390, 844)):
        with Trial(films, "rich", size, shots) as page:
            page.until("document.querySelector('video.on') && !document.getElementById('mini').hidden && document.querySelectorAll('#hud canvas').length > 3")
            time.sleep(1)
            clips, bad = page.server.world.clips, []
            for kind in range(4):  # what the overlay shows is different in every fourth clip
                clip = clips[4 + kind]
                page.run(f"(() => {{ const e = document.getElementById('seek'); e.value = {clip['from'] + 0.6}; e.dispatchEvent(new Event('change')); }})()")
                time.sleep(1.5)
                page.run("document.getElementById('play').click()")
                for corner in range(4):
                    for scale in (50, 100, 150, 200):
                        page.set("map-corner", corner)
                        for key in ("size", "effectsSize", "chatSize"):
                            page.set(key, scale)
                        time.sleep(0.15)
                        found = page.run(OVERLAP)
                        if found:
                            bad.append((kind, corner, scale, found))
                        if scale in (100, 200) and corner in (1, 2):
                            page.picture(f"overlay-{kind}-{corner}-{scale}")
            print(size, "overlaps:", bad or "none", flush=True)
            assert not bad and not page.errors(), page.errors()


def check_stopped(films, shots=None):
    with Trial(films, "stopped", (1440, 900), shots, view={"cam": "first", "fov": 70, "hud": False, "live": False, "span": 0}) as page:
        page.until("document.querySelector('video.on')")
        end = page.server.world.clips[-1]["to"]
        assert end - 60 < page.run("Number(document.getElementById('seek').value)") <= end
        page.until("document.querySelector('canvas.bar').hidden && document.querySelector('[data-cam=first]').getAttribute('aria-pressed') === 'true'", 5)  # chosen on the page of before
        page.until("document.getElementById('doing').textContent.includes('The run has stopped')", 40)
        assert page.run("document.getElementById('pause').hidden")  # only the video
        page.run("document.getElementById('showhud').click()")
        page.until("!document.getElementById('pause').hidden && document.getElementById('pause').textContent.includes('The run has stopped')", 40)
        page.picture("end")
        page.words()
        assert not page.errors(), page.errors()
    print("a run that does not go on: good", flush=True)


def check_less(films, shots=None):
    with Trial(films, "plain", (1440, 900), shots) as page:
        page.until("document.querySelector('video.on') && document.querySelectorAll('#log > [data-at]').length > 3")
        assert page.run("document.getElementById('stats').hidden && document.getElementById('mini').hidden && !document.querySelector('canvas.bar').hidden")
        page.picture("page")
        assert not page.errors(), page.errors()
    with Trial(films, "empty", (390, 844), shots) as page:
        page.until("document.getElementById('pause')?.textContent.includes('Filming')")
        page.picture("page")
        assert not page.errors(), page.errors()
    print("a server that knows less: good", flush=True)


def check_phone(films, shots=None):
    """One part of the page at a time and nothing to scroll past; the buttons that moved work."""
    with Trial(films, "rich", (390, 664), shots) as page:
        page.until("document.querySelector('#lens video.on') && document.querySelectorAll('#log > [data-at]').length > 1")
        inside = "(() => {{ const r = document.querySelector({!r}).getBoundingClientRect(); return r.width > 0 && r.top >= 0 && r.bottom <= innerHeight + 1; }})()"
        for part, there in (("bag", "#bag"), ("quests", "#quests"), ("run", "#run"), ("log", "#log")):
            page.run(f"document.querySelector('#dock [data-part={part}]').click()")
            time.sleep(0.4)
            assert all(page.run(inside.format(x)) for x in (there, "#picture", "#buttons", "#dock")), part
            assert page.run("['#bag', '#quests', '#run', '#log'].filter(x => document.querySelector(x).getClientRects().length && document.querySelector(x).clientHeight).length") == 1, part
            page.picture(part)
        assert page.run("[document.scrollingElement.scrollHeight - innerHeight, document.documentElement.scrollWidth - innerWidth].every(n => n <= 0)"), "the page itself does not scroll"
        page.run("document.getElementById('toset').click(); document.querySelectorAll('#settings [role=tab]')[3].click()")
        assert page.run("document.getElementById('settings').contains(document.getElementById('camera'))")
        page.run("document.querySelector('[data-cam=first]').click()")
        page.until("document.querySelector('#lens video.on').dataset.key.startsWith('first') && !document.getElementById('view').hidden")
        page.run("document.querySelector('[data-cam=third]').click(); document.querySelector('#settings .top button').click()")
        page.until("document.querySelector('#lens video.on').dataset.key.startsWith('third')")
        assert not page.errors(), page.errors()
    with Trial(films, "rich", (844, 390), shots) as page:
        page.until("document.querySelector('#lens video.on')")
        assert page.run("document.getElementById('stage').classList.contains('full') && document.getElementById('picture').clientHeight === innerHeight"), "on its side it shows the picture alone"
        page.picture("side")
        page.until("getComputedStyle(document.getElementById('controls')).opacity === '0'", 8)
        page.run("document.getElementById('lens').dispatchEvent(new PointerEvent('click', {pointerType: 'touch', clientX: 200, clientY: 150, bubbles: true}))")
        page.until("getComputedStyle(document.getElementById('controls')).opacity === '1'", 2)
        assert not page.errors(), page.errors()
    with Trial(films, "rich", (683, 640), shots, view={"log": False}) as page:  # half of a small screen: no phone, so the page scrolls as before
        page.until("document.querySelector('#lens video.on')")
        assert page.run("document.scrollingElement.scrollHeight > innerHeight + 200 && !document.getElementById('dock').getClientRects().length && !document.getElementById('stage').classList.contains('full')")
        page.chrome.call("Emulation.setDeviceMetricsOverride", width=683, height=900, deviceScaleFactor=1, mobile=False)  # and now it is one, with a part that is switched off
        page.until("document.getElementById('dock').getClientRects().length && document.querySelector('main').dataset.part === 'bag' && !document.querySelector('#dock [aria-current=true]').hidden", 5)
        page.chrome.call("Emulation.setDeviceMetricsOverride", width=1000, height=450, deviceScaleFactor=1, mobile=False)  # a low window of a computer keeps the whole page
        time.sleep(0.5)
        assert page.run("!document.getElementById('stage').classList.contains('full') && document.getElementById('buttons').contains(document.getElementById('toset')) && document.getElementById('buttons').contains(document.getElementById('camera'))")
        assert not page.errors(), page.errors()
    print("a phone: good", flush=True)


CHECKS = {"phone": check_phone, "words": check_words, "overlaps": check_overlaps, "stopped": check_stopped, "less": check_less}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("films", type=pathlib.Path)
    parser.add_argument("--scenario", choices=("rich", "plain", "stopped", "empty"), default="rich")
    parser.add_argument("--port", type=int, default=8791)
    parser.add_argument("--seconds", type=float, default=600)
    parser.add_argument("--only", choices=tuple(CHECKS), help="one part of --check")
    parser.add_argument("--check", action="store_true", help="try the page out in Chrome")
    parser.add_argument("--shots", type=pathlib.Path, help="a folder for pictures of the page, which are private like the films")
    args = parser.parse_args()
    if args.check:
        for name in [args.only] if args.only else CHECKS:
            CHECKS[name](args.films, args.shots)
        return
    server = serve(args.films, args.scenario, args.port, args.seconds)
    print(server.address, flush=True)
    time.sleep(args.seconds)


if __name__ == "__main__":
    main()
