"""Everything that the live page answers, also to odd questions, with a made-up run and without a camera: python3 tests/live/test_routes.py"""
import contextlib
import http.client
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "harness"), str(pathlib.Path(__file__).resolve().parent)]
import belongings  # noqa: E402
import extras  # noqa: E402
import films  # noqa: E402
import live  # noqa: E402
import pack  # noqa: E402
import stream  # noqa: E402
import worldmap  # noqa: E402
from gate import clean  # noqa: E402

LONG = 5000 * "9"
ODD = (*"""
    .. ../films.py ..%2ffilms.py /etc/passwd index.html films.py site/app.js app.js/ quests.jsx scene scene- scene-x scene--7 scene-99 scene-7/ scene-7.json
    scene-9999999999999999 extra extra- extra-0 extra--1 extra-7-7 extra-../live-7 third-99 first- new-7 poster-7 now log scenes stats stats- stats--5 stats-1.5
    stats-9999999999999 stats-1e9 bag- bag-x belongings belongings/stats-5 extras/english.json names.json map/ maps map.json tile tile-0-day-0-0
    tile-0-day-0-0-0-0 tile-0-day--1-0-0 tile-0-DAY-0-0-0 tile-0-../../x-0-0-0 tile-9-day-0-0-0 tile-0-day-0-0-0.png skin skin- skin-.. skin-../looks skin-none
    icon- icon-../x icon-gui- icon-gui-none mc-font.ttf mc-fonts live live- live--1 live-x live-1- said- said-x said--1 3d
    """.split(),
       *(front + LONG for front in ("scene-", "extra-", "stats-", "bag-", "tile-0-day-0-0-", "skin-", "icon-", "live-", "live-1-", "said-")),
       "a\nb", "map\n", "scene-7\n", "\0", "scene-\u0667x")


def nothing(*_, **__):
    """Instead of what needs the game."""


class Made(unittest.TestCase):
    """A run of three lines, a pack with two quests, and one clip with the number 7. The computer has no camera and nothing of the game."""
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.box = pathlib.Path(box.name)
        self.run_folder, self.folder = self.box / "results" / "mirror" / "test", self.box / "results" / "live-films" / "test"
        (self.run_folder / "recording").mkdir(parents=True)
        (self.run_folder / "workspace").mkdir()
        book = self.box / "server-cc" / "Server 1.3.5.2" / "config" / "betterquesting"
        book.mkdir(parents=True)
        named = lambda name: {"betterquesting:10": {"name:8": name, "desc:8": ""}}
        quest = lambda n, *needs: {"questID:3": n, "preRequisites:11": list(needs), "properties:10": named(f"Quest {n}"), "tasks:9": {}, "rewards:9": {}}
        (book / "DefaultQuests.json").write_text(json.dumps({"questDatabase:9": {"0:10": quest(1), "1:10": quest(2, 1)}, "questLines:9": {
            "0:10": {"properties:10": named("First"), "quests:9": {f"{i}:10": {"id:3": i + 1, "x:3": 30 * i, "y:3": 0} for i in range(2)}}}}))
        self.now = time.time()
        verb = {"type": "verb", "segment": 1, "ms": 0, "tick": 0, "end_tick": 1, "time": 1000 * (self.now - 90), "verb": "look"}
        (self.run_folder / "recording" / "index.jsonl").write_text(json.dumps(verb) + "\n")
        said = {"type": "assistant", "received": self.now - 80, "message": {"content": [{
            "type": "text", "text": "Written by me@example.com in /home/somebody/x for 01234567-89ab-cdef-0123-456789ABCDEF"}]}}
        (self.run_folder / "transcript.jsonl").write_text(json.dumps(said) + "\n")
        (self.run_folder / "results.json").write_text(json.dumps({
            "model": "claude-sonnet-5-5", "tokens": {}, "quests": [{"id": "1", "tick": 0}], "quests_done": 1, "quests_total": 2, "status": "running", "ticks": 72000, "model_seconds": 60}))
        place = self.folder / "live-0"
        place.mkdir(parents=True)
        for name in ("third", "first"):
            (place / f"{name}.mp4").write_bytes(b"0123456789")
        self.clip = {"id": 7, "place": "live-0", "from": self.now - 90, "to": self.now - 60, "plan": [[0, 30, 0, 30, ""]], "film": True,
                     "words": "me@example.com", "segment": 1, "made": self.now, "seconds": 30, "items": [], "inventory": [], "states": [], "menus": []}
        (place / "scene.json").write_text(json.dumps(self.clip))
        for patch in (mock.patch.object(pack, "ROOT", self.box), mock.patch.object(films.camera, "INSTANCES", self.box / "none" / "a" / "b" / "instances"),
                      mock.patch.object(films, "cost", lambda *_: 1.5), mock.patch.object(belongings, "texts", lambda *_: {})):
            patch.start()
            self.addCleanup(patch.stop)
        self.films = films.Films(self.run_folder, clean, folder=self.folder)
        self.addCleanup(self.films.end)

    def get(self, name, **more):
        found = self.films.answer(name, **more)
        self.assertEqual(found[0], 200, (name, found))
        return json.loads(found[1])


class Answers(Made):
    def test_the_page(self):
        for name in ("", "app.js", "style.css", "hud.js", "bag.js", "stats.js", "settings.js", "thoughts.js", "quests.js", "map.js", "map.css"):
            self.assertEqual(self.films.answer(name)[0], 200, name)
        self.assertIn("text/html", self.films.answer("")[2])

    def test_a_clip(self):
        self.assertEqual(self.films.answer("first-7", "bytes=2-4")[:3], (206, b"234", "video/mp4"))
        self.assertEqual(self.films.answer("third-7", "bytes=20-")[0], 416)
        told = self.get("scene-7")
        self.assertEqual((told["id"], told["words"]), (7, "[email]"))
        self.assertFalse({"place", "size", "seen", "version"} & set(told))

    def test_news(self):
        told = self.get("live-0")
        self.assertEqual([c["id"] for c in told["clips"]], [7])
        self.assertEqual((told["viewers"], told["done"], told["left"], told["marks"][0][1:]), (0, 1, [], ["1", "Quest 1"]))
        self.assertNotIn("scenes", told)
        self.assertEqual(self.get("live-1-55")["clips"], [])

    def test_history_of_the_notes(self):
        self.assertEqual((self.get("notebook")["updates"], self.get("live-0")["notebook"]), ([], self.films.notebook.version))
        write = lambda at, name, text: {"type": "assistant", "received": at, "message": {"content": [{"type": "tool_use", "id": name, "name": "mcp__game__write_file", "input": {"path": "notes.md", "content": text}}]}}
        done = lambda at, name, text: {"type": "user", "received": at, "message": {"content": [{"type": "tool_result", "tool_use_id": name, "content": f"wrote {len(text)} bytes"}]}}
        with (self.run_folder / "transcript.jsonl").open("a") as f:
            for at, text in ((self.now - 70, "# Notes\n- by me@example.com\n"), (self.now - 60, "# Notes\n- a house\n")):
                f.write(json.dumps(write(at, str(at), text)) + "\n" + json.dumps(done(at + 1, str(at), text)) + "\n")
        self.films.notebook.step()
        first, second = self.get("notebook")["updates"]
        self.assertEqual((first["added"], second["added"], second["removed"], second["sure"]), (2, 1, 1, True))
        rows = self.get(f"notebook-{second['id']}")["rows"]
        self.assertEqual([(kind, "".join(p[0] for p in parts)) for kind, _, _, parts in rows if kind != "same"], [("gone", "- by [email]"), ("new", "- a house")])
        self.assertGreater(self.get("live-0")["notebook"], 0)
        for odd in ("notes", "notebook-", "notebook-1", "notebook-x", "notebook-../state", f"notebook-{second['id']}.json"):
            self.assertIsNone(self.films.answer(odd), odd)

    def test_texts_are_cleaned(self):
        self.assertEqual(self.get(f"said-{int(self.now - 80) // films.BLOCK}")["items"][0]["text"], "Written by [email] in /home/user/x for [id]")
        (self.run_folder / "workspace" / "waypoints.json").write_text(json.dumps({"me@example.com": {"pos": [1, 2, 3], "dimension": 0, "kind": "base", "note": "secret"}}))
        told = self.get("map")
        self.assertEqual([(w["name"], w["kind"]) for w in told["waypoints"]], [("[email]", "home")])
        self.assertNotIn("secret", json.dumps(told))
        facts = {**extras.Facts.EMPTY, "id": 7, "chat": [[1, "in /home/somebody/x"]], "whole": True}
        (self.folder / "live-0" / extras.FILE).write_text(json.dumps(facts))
        self.assertEqual(self.get("extra-7")["chat"], [[1, "in /home/user/x"]])

    def test_a_run_without_statistics_and_map(self):
        told = self.get("stats-999999999999")
        self.assertEqual((told["at"], told["general"], told["blocks"], told["mobs"]), (None, [], [], []))
        self.assertEqual(self.get("bag-0"), {"at": None, "items": [], "baubles": [], "backpacks": [], "ender": None})
        told = self.get("map")
        self.assertEqual((told["dimensions"], told["waypoints"], told["claims"], told["skins"]), ([], [], [], []))

    def test_pictures_of_the_map(self):
        for name in ("tiles/0-day-0--1-2.png", "skins/arrow.png"):
            (self.folder / "map" / name).parent.mkdir(parents=True, exist_ok=True)
            (self.folder / "map" / name).write_bytes(b"png")
        for name in ("tile-0-day-0--1-2", "skin-arrow"):
            code, body, kind, more = self.films.answer(name)
            self.assertEqual((code, body, kind), (200, b"png", "image/png"))
            self.assertIn("immutable", more["Cache-Control"])

    def test_nothing_of_the_game_without_a_game(self):
        for name in ("mc-font", "icon-gui-inventory", "icon-gui-icons", "icon-0123456789abcdef"):
            self.assertIsNone(self.films.answer(name), name)

    def test_odd_names(self):
        before = sorted(self.box.rglob("*"))
        for name in ODD:
            self.assertIsNone(self.films.answer(name, query="me=../../x"), name[:60])
        self.assertEqual(sorted(self.box.rglob("*")), before)

    def test_odd_names_through_the_server(self):
        server = live.serve("127.0.0.1", 0, live.handler(None, "secret", films=self.films))
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        told = io.StringIO()
        with contextlib.redirect_stdout(told), contextlib.redirect_stderr(told):
            for name in ODD:
                connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
                line = "/secret/" + name.encode("ascii", "replace").decode().replace("\n", "%0a").replace("\0", "%00")
                connection.request("GET", line)
                self.assertEqual(connection.getresponse().status, 404, line[:60])
                connection.close()
        self.assertEqual(told.getvalue(), "")


class Watching(Made):
    def test_each_page_counts_once(self):
        for me in ("page-one", "page-two", "page-one"):
            told = self.get("live-0", query=f"me={me}")
        self.assertEqual(told["viewers"], 2)

    def test_who_is_gone_does_not_count(self):
        viewers = films.Viewers()
        self.assertEqual(viewers.count("me=page-one"), 1)
        with mock.patch.object(films.time, "time", lambda now=time.time() + films.STAYS + 1: now):
            self.assertEqual(viewers.count("me=page-two"), 1)

    def test_odd_names_of_pages(self):
        viewers = films.Viewers()
        for query in ("", "me", "me=", "me=ab", "you=page-one", "me=" + 41 * "a", "me=" + 100000 * "a", "me=../../x", "me=%00%00%00%00", "me=<b>page</b>",
                      "&&&==;", "me=\u0661\u0662\u0663\u0664"):
            self.assertEqual(viewers.count(query), 0, query[:40])

    def test_a_flood(self):
        viewers = films.Viewers()
        for n in range(3 * films.CROWD):
            viewers.count(f"me=page-{n}")
        self.assertEqual(viewers.count("me=one-more"), films.CROWD)
        self.assertEqual(viewers.count("me=page-1"), films.CROWD)
        for n in range(3 * stream.WAITING):
            self.films.stream.told(0, 1000 + n)
        self.assertEqual(len(self.films.stream.viewers), stream.WAITING)
        self.assertIn(999 + 3 * stream.WAITING, self.films.stream.viewers)


class Facts(Made):
    """extra-<id>: one is worked out at a time, and what fails or is not whole does not stay."""
    def setUp(self):
        super().setUp()
        self.whole = {**extras.Facts.EMPTY, "whole": True}
        self.active, self.most, self.calls = 0, 0, 0
        for n in range(8, 40):
            self.films.stream.put({**self.clip, "id": n, "place": f"live-{n}"})

    def slow(self, run, clip, folder, keep):
        self.active += 1
        self.calls += 1
        self.most = max(self.most, self.active)
        time.sleep(0.15)
        self.active -= 1
        return extras.save(folder, {"id": clip["id"], **self.whole})

    def test_a_flood(self):
        with mock.patch.object(extras, "known", self.slow):
            codes = []
            threads = [threading.Thread(target=lambda n=n: codes.append(self.films.answer(f"extra-{n}")[0])) for n in range(8, 40)]
            for each in threads:
                each.start()
            for each in threads:
                each.join()
        self.assertEqual((self.most, set(codes), codes.count(200)), (1, {200, 503}, self.calls))
        self.assertLessEqual(self.calls, extras.Facts.ROOM + 1)

    def test_the_same_one_is_made_once(self):
        with mock.patch.object(extras, "known", self.slow):
            threads = [threading.Thread(target=self.get, args=("extra-8",)) for _ in range(6)]
            for each in threads:
                each.start()
            for each in threads:
                each.join()
        self.assertEqual(self.calls, 1)
        self.assertEqual(self.get("extra-8")["id"], 8)

    def test_a_clip_that_nothing_is_known_about(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.get("extra-7"), {"id": 7, **extras.Facts.EMPTY})  # its segment is not there
        self.assertFalse((self.folder / "live-0" / extras.FILE).exists())

    def film(self, make):
        """Let the stream make a clip with a client that films nothing, and give the clip."""
        made = self.box / "made"
        made.mkdir()
        (made / "notes.json").write_text(json.dumps({"sounds": [], "seconds": 2.0, "items": [], "inventory": [], "states": [], "menus": []}))
        (self.run_folder / "recording" / "segment-000001.mcpr").write_bytes(b"")

        def add(sounds, folder, seconds, pairs):
            for _, to in pairs:
                to.write_bytes(b"film")
        client, self.films.stream.at = mock.Mock(submit=mock.Mock(return_value=made)), self.now
        with (mock.patch.object(extras, "make", make), mock.patch.object(stream, "add", add), mock.patch.object(stream.realtime, "read", lambda path: (b"", 9000)),
              mock.patch.object(self.films.stream, "client", client), mock.patch.object(stream, "LEAVE", 0)):
            self.films.stream.make([], [], self.now - 50, self.now - 40, 1, [[0, 100], [2000, 4000]], [[0, 10, 0, 2, ""]])
            return max(self.films.stream.clips.values(), key=lambda c: c["version"])

    def test_one_thread_does_it_for_all(self):
        names = set()
        with mock.patch.object(extras, "known", lambda run, clip, *_: names.add(threading.get_ident()) or {"id": clip["id"], **self.whole}):
            for n in range(8, 14):
                each = threading.Thread(target=self.get, args=(f"extra-{n}",))
                each.start()
                each.join()
            self.films.facts.begin(1, b"", [])  # that of the camera waits for its turn without a lock
            self.get("extra-20")
        self.assertEqual(len(names), 1)
        self.films.facts.stop()
        self.assertEqual(self.films.answer("extra-21")[0], 503)

    def test_segments_that_end_later(self):
        calls = []
        self.films.facts.warm = lambda: calls.append(True)
        self.films.catch_up()
        (self.run_folder / "recording" / "segment-000001.mcpr").write_bytes(b"")
        self.films.catch_up()
        self.films.facts.keep.mkdir(parents=True)
        (self.films.facts.keep / "segment-000001.json").write_text("{}")
        self.films.catch_up()
        self.assertEqual(len(calls), 1)

    def test_beside_the_camera(self):
        clip = self.film(lambda *_: {**self.whole, "chat": [[0.5, "Hello"]]})
        self.films.facts.pool.shutdown()
        self.assertEqual(json.loads((self.folder / clip["place"] / extras.FILE).read_text())["id"], clip["id"])
        self.assertEqual(self.get(f"extra-{clip['id']}")["chat"], [[0.5, "Hello"]])

    def test_a_clip_does_not_wait_and_does_not_fail(self):
        go = threading.Event()

        def broken(*_):
            go.wait(5)
            raise ValueError("an odd packet")
        began, told = time.time(), io.StringIO()
        with contextlib.redirect_stdout(told):
            clip = self.film(broken)
            self.assertLess(time.time() - began, 2)
            self.assertTrue((self.folder / clip["place"] / "scene.json").exists())
            go.set()
            self.films.facts.pool.shutdown()
        self.assertIn("an odd packet", told.getvalue())


class Work(Made):
    def test_client_that_ended_gives_its_turn_back(self):
        lock = open(self.box / "lock", "w")
        self.addCleanup(lock.close)
        self.films.feed.missing, self.films.feed.client.lock = False, lock
        with mock.patch.object(films.camera, "GAME", self.box):
            threading.Thread(target=self.films.work, daemon=True).start()
            for _ in range(50):
                if lock.closed:
                    break
                time.sleep(0.1)
        self.assertTrue(lock.closed)

    def test_end_closes_the_client(self):
        closed = []
        self.films.feed.client.close = lambda: closed.append(True)
        self.films.end()
        self.films.feed.missing = False
        self.films.work()  # comes back at once: nothing is filmed any more
        self.assertEqual(closed, [True])

    def test_films_come_before_pictures_of_items(self):
        done = []
        self.films.feed.missing, self.films.always = False, True
        self.films.feed.client = mock.Mock(running=lambda: True, items=lambda items: done.append("items") or {"a": {"name": "Stone", "tip": []}})
        self.films.belongings.wanted = lambda most=400: [{"key": "a"}]
        steps = iter((True, True, False, False, False))

        def step():
            more = next(steps, None)
            if more is None:
                self.films.ended = True
            done.append("film" if more else "nothing")
            return more
        self.films.stream.step, self.films.painted = step, 0
        with mock.patch.object(films.time, "sleep", nothing):
            self.films.work()
        self.assertEqual(done[:5], ["film", "film", "nothing", "items", "nothing"])
        self.assertEqual(done.count("items"), 1)
        self.assertEqual(json.loads((self.folder / "names.json").read_text())["a"]["name"], "Stone")

    def test_items_count_only_when_the_client_was_open(self):
        class Client:
            started, on, opens = 0, False, False

            def running(self):
                return self.on

            def items(self, wanted):
                if self.opens:
                    self.started = 5
                raise RuntimeError("no screen" if not self.opens else "the client closed")
        client, counted = Client(), []
        self.films.feed.client, self.films.belongings.tried = client, counted.append
        self.assertRaises(RuntimeError, self.films.learn, [{"key": "a"}])
        self.assertEqual(counted, [])
        client.opens = True
        self.assertRaises(RuntimeError, self.films.learn, [{"key": "a"}])
        client.on = True
        self.assertRaises(RuntimeError, self.films.learn, [{"key": "a"}])
        self.assertEqual(len(counted), 2)
        self.films.feed.client = mock.Mock(running=lambda: False)

    def test_few_groups_of_items_in_an_hour(self):
        self.films.lacking, done = lambda most: [{"key": "a"}], []
        self.films.learn = lambda items: done.append(items)
        for _ in range(20):
            self.films.paint()
        self.assertEqual(len(done), films.HOURLY)

    def test_way_out(self):
        quests = {1: {}, 2: {"preRequisites": [1]}, 3: {"preRequisites": [2, 1, 99]}, 4: {"preRequisites": [1]}}
        self.assertEqual(films.before(quests, 3), [1, 2, 3])

    def test_the_map_ends_with_a_page_that_crashes(self):
        """Also when that happens in the first moments, while the worker makes the colours."""
        try:
            worldmap.numbers()
        except ImportError:
            self.skipTest("numpy is not here: harness/fetch_packages.py")
        (self.box / "blocks.json").write_text('{"blocks": {"minecraft:air": {"0": {"render": "INVISIBLE"}}}}')
        (self.box / "mods").mkdir()
        program = f"""import os, sys, time
sys.path.insert(0, {str(ROOT / "harness")!r})
from worldmap import WorldMap
w = WorldMap({str(self.run_folder)!r}, {str(self.box / "map")!r}, "any", ("--blocks", {str(self.box / "blocks.json")!r}, "--game", {str(self.box)!r}))
w.start()
time.sleep(float(sys.argv[1]))
print(w.process.pid, w.process.poll(), flush=True)
os._exit(1)"""
        for wait in ("0.4", "3"):
            number, code = subprocess.run([sys.executable, "-c", program, wait], capture_output=True, text=True, timeout=30).stdout.split()
            self.assertEqual(code, "None", (self.box / "map" / "worker.log").read_text())
            end = time.time() + 20
            while time.time() < end and os.path.exists(f"/proc/{number}"):
                time.sleep(0.1)
            self.assertFalse(os.path.exists(f"/proc/{number}"), wait)


if __name__ == "__main__":
    unittest.main()
