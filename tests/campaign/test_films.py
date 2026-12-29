"""The choice of scenes and the serving of films: python3 tests/campaign/test_films.py"""
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "harness"))
import feed  # noqa: E402
from films import LONGEST, part_of, said  # noqa: E402
from windows import inputs, spans  # noqa: E402

NOW = 1_000_000


def verb(segment, ms, name, place=(0, 0, 0), ticks=0, ago=60):
    return {"type": "verb", "segment": segment, "ms": ms, "tick": 0, "end_tick": ticks, "time": (NOW - ago) * 1000, "verb": name,
            "position": list(place)}


def still(segment, ago=60):
    return [verb(segment, ms, "status", ago=ago) for ms in range(0, 60000, 1000)]


class Scenes(unittest.TestCase):
    def pick(self, rows, done=()):
        ends = [{"type": "segment_end", "segment": n} for n in {r["segment"] for r in rows}]
        return feed.choose(feed.segments(rows + ends), list(done), NOW)

    def test_work_is_better_than_standing(self):
        busy = [verb(2, ms, "mine", (ms / 1000, 0, 0)) for ms in range(0, 60000, 1000)]
        self.assertEqual(self.pick(still(1) + busy)[0], 2)

    def test_newer_is_better(self):
        rows = [verb(n, ms, "mine", ago=ago) for n, ago in ((1, 1500), (2, 60)) for ms in range(0, 60000, 1000)]
        self.assertEqual(self.pick(rows)[0], 2)

    def test_nothing_twice_and_nothing_empty(self):
        rows = [verb(1, ms, "mine") for ms in range(0, 40000, 1000)]
        first = self.pick(rows)
        self.assertIsNone(self.pick(rows, [(1, first[1][0][1], first[1][-1][1])]))
        self.assertIsNone(self.pick(still(1)))

    def test_unfinished_and_old_are_left_out(self):
        rows = [verb(1, ms, "mine") for ms in range(0, 40000, 1000)]
        self.assertIsNone(feed.choose(feed.segments(rows), [], NOW))
        self.assertIsNone(self.pick([verb(1, ms, "mine", ago=4000) for ms in range(0, 40000, 1000)]))

    def test_length(self):
        rows = [verb(1, ms, "mine") for ms in range(0, 300000, 1000)] + [verb(1, 20000, "advance", ticks=2000)]
        _, line, _ = self.pick(rows)
        self.assertLessEqual(line[-1][0], feed.SECONDS * 1000)
        self.assertEqual(sorted(line), line)


class Screens(unittest.TestCase):
    """The windows of the player in a film, and what he does inside."""
    def rows(self):
        return [verb(1, 1000, "right_click", ticks=2),
                {**verb(1, 1200, "gui_click", ticks=2), "args": {"name": "Upgrades", "button": 0}, "at": [180, 12], "screen": "GuiUpgradeManagement"},
                {**verb(1, 1300, "gui_type", ticks=2), "args": {"text": "iron"}},
                {**verb(1, 1400, "gui_click", ticks=2), "args": {"name": "nothing"}, "error": "nothing on the screen says nothing"},
                verb(1, 1500, "close"),
                {**verb(1, 2000, "gui_use", ticks=2), "args": {}, "screen": "GuiLexicon"},
                {**verb(1, 2100, "gui_click", ticks=2), "args": {"x": 30, "y": 40}, "screen": "GuiLexicon"},
                verb(1, 2500, "move", ticks=2)]

    def test_a_click_can_open_the_next_window(self):
        shown = spans([1000, 1200], self.rows())
        self.assertEqual(shown, [[1000, 1200, "block", 0], [1200, 1500, "block", 2], [2000, 2500, "block", 1]])

    def test_the_camera_gets_what_he_did(self):
        done = inputs(self.rows(), spans([1000, 1200], self.rows()), 1250, 2400)
        self.assertEqual([(d["ms"], d["verb"], d.get("at")) for d in done],
                         [(1200, "gui_click", [180, 12]), (1300, "gui_type", None), (2000, "gui_use", None), (2100, "gui_click", [30, 40])])

    def test_a_click_that_is_only_a_name_is_left_out(self):
        rows = [{**verb(1, 1200, "gui_click", ticks=2), "args": {"name": "Upgrades"}}]
        self.assertEqual(inputs(rows, [], 0, 5000), [])


class GoingOn(unittest.TestCase):
    """A film can take the recording that is still open when it shows a later part of it."""

    def test_the_next_part(self):
        self.assertEqual(feed.follow((3, 5000), 3, [[0, 5000], [900, 9000]]), ([[0, 5000], [900, 9000]], True))

    def test_a_little_before_the_end_of_the_last_film(self):
        self.assertEqual(feed.follow((3, 5000), 3, [[0, 4200], [100, 4900], [900, 9000]]), ([[0, 5000], [100, 5000], [900, 9000]], True))

    def test_another_part_needs_a_new_start(self):
        line = [[0, 1000], [900, 9000]]
        for shown in (None, (2, 500), (3, 8000), (3, 9000)):
            self.assertEqual(feed.follow(shown, 3, line), (line, False))


class Program:
    """A client that takes a job and then does nothing, until its own clock finds the file."""

    def __init__(self, game):
        self.game = game

    def poll(self):
        return 3 if (self.game / "film.stop").exists() else None

    def wait(self, seconds):
        if self.poll() is None:
            raise subprocess.TimeoutExpired("client", seconds)
        return self.poll()


class Stuck(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.game = pathlib.Path(temporary.name)
        (self.game / "film/feed").mkdir(parents=True)
        self.log = self.game / "film/feed/log.txt"
        self.log.write_text("1 job done\n")
        for patch in (mock.patch.object(feed.camera, "GAME", self.game), mock.patch.object(feed, "QUIET", 0.6)):
            patch.start()
            self.addCleanup(patch.stop)
        self.client = feed.Client()
        self.client.process, self.client.started = Program(self.game), time.time()

    def test_a_client_that_writes_nothing_is_closed(self):
        began = time.time()
        with self.assertRaisesRegex(RuntimeError, "stuck"):
            self.client.send({"replay": "a"})
        self.assertLess(time.time() - began, 5)
        self.assertTrue((self.game / "film.stop").exists())
        self.assertFalse(self.client.running())

    def test_a_slow_one_that_still_films_is_not(self):
        def film():
            for n in range(6):
                time.sleep(0.25)
                (self.game / "film/feed/first.mp4").write_bytes(bytes(n))
            with open(self.log, "a", encoding="utf-8") as f:
                f.write("2 film done\n3 job done\n")
        worker = threading.Thread(target=film)
        worker.start()
        self.assertIn("film done", self.client.send({"replay": "a"}))
        worker.join()
        self.assertFalse((self.game / "film.stop").exists())


class Serving(unittest.TestCase):
    def test_parts(self):
        for asked, want in ((None, None), ("bytes=0-1", (0, 1)), ("bytes=5-", (5, 9)), ("bytes=-3", (7, 9)), ("bytes=2-99", (2, 9)),
                            ("bytes=10-", False), ("bytes=-", None), ("lines=1-2", None), ("bytes=0-1,3-4", None)):
            self.assertEqual(part_of(10, asked), want, asked)

    def test_what_the_model_wrote(self):
        event = {"type": "assistant", "received": 5, "message": {"content": [
            {"type": "text", "text": "Hello"}, {"type": "text", "text": " "}, {"type": "tool_use", "input": {"code": "x = 1"}}]}}
        self.assertEqual([(x["kind"], x["text"]) for x in said([{"type": "user"}, event])[0]], [("says", "Hello"), ("program", "x = 1")])

    def test_answer_of_a_program(self):
        event = {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "a", "input": {"code": "x = 1"}}]}}
        answer = {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "a", "content": [{"type": "text", "text": "done"}]}]}}
        self.assertNotIn("reply", said([event])[0][0])
        self.assertEqual(said([event, answer])[0][0]["reply"], "done")

    def test_said_in_a_piece_of_time(self):
        def wrote(at, **part):
            return {"type": "assistant", "received": at, "message": {"content": [part]}}

        def ended(at, name):
            return {"type": "user", "received": at, "message": {"content": [{"type": "tool_result", "tool_use_id": name, "content": "done"}]}}
        events = [wrote(90, type="text", text="Before"), wrote(110, type="thinking", thinking="Why"), wrote(119, type="tool_use", id="a", input={"code": "x"}),
                  wrote(130, type="text", text="After"), ended(150, "a"), wrote(160, type="text", text="Later")]
        items, whole = said(events, 100, 120)
        self.assertEqual([(x["at"], x["text"], x.get("end")) for x in items], [(110, "Why", None), (119, "x", 150)])
        self.assertTrue(whole)
        self.assertFalse(said(events[:4], 100, 120)[1])  # the program still runs
        self.assertFalse(said(events[:2], 100, 120)[1])  # more can come
        self.assertTrue(said([*events[:4], wrote(120 + LONGEST, type="text", text="Later")], 100, 120)[1])  # its answer was lost

    def test_clock_of_a_film(self):
        stamps = [(0, 100.0), (1000, 101.0), (1100, 101.1), (5000, 140.0), (9000, 144.0)]
        self.assertEqual(feed.clock([[0, 1000], [1000, 2000], [1500, 5000], [5500, 9000]], stamps), [[0, 101.0], [1.5, 140.0], [5.5, 144.0]])


if __name__ == "__main__":
    unittest.main()
