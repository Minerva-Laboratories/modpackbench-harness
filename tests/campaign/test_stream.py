"""Which clips the stream films, without a client: python3 tests/campaign/test_stream.py"""
import json
import pathlib
import sys
import tempfile
import time
import unittest
import unittest.mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "harness"))
import stream  # noqa: E402
from test_realtime import result, use, verb  # noqa: E402


class Fake(stream.Stream):
    """Keeps what it would film."""
    big = 1000

    def file(self, segment):
        return pathlib.Path(f"segment-{segment:06d}.mcpr")

    def make(self, rows, events, begin, end, segment, line, plan):
        self.put({"id": self.number(), "place": self.place(), "from": begin, "to": end, "plan": plan, "film": True, "words": "", "size": self.big,
                  "made": time.time()})


class Choice(unittest.TestCase):
    def setUp(self):
        self.box = tempfile.TemporaryDirectory()
        self.addCleanup(self.box.cleanup)
        self.run_folder = pathlib.Path(self.box.name)
        (self.run_folder / "recording").mkdir()
        self.now = time.time()
        rows, events = [], []
        for i in range(400):  # every ten seconds: four of work, six of thinking
            at = self.now - 4000 + 10 * i
            events += [use(at, str(i)), result(at + 4, str(i))]
            rows += [verb(at + s / 2, 40_000 * i + 5000 * s, 100) for s in range(8)]
        for name, lines in (("recording/index.jsonl", rows), ("transcript.jsonl", events)):
            (self.run_folder / name).write_text("".join(json.dumps(x) + "\n" for x in lines))
        self.count = 0
        self.stream = Fake(self.run_folder, None, self.run_folder / "none", self.number)
        self.disk = unittest.mock.Mock(free=2 * stream.LEAVE)
        patch = unittest.mock.patch("stream.shutil.disk_usage", return_value=self.disk)
        patch.start()
        self.addCleanup(patch.stop)

    def number(self):
        self.count += 1
        return self.count

    def test_newest_first_then_the_viewer_then_the_past(self):
        s = self.stream
        self.assertTrue(s.step())
        newest = s.clips[1]
        self.assertAlmostEqual(newest["from"], self.now - stream.START, delta=1)
        self.assertGreater(newest["to"], self.now - 9)
        at = int(self.now - 3000)
        s.told(0, at)
        s.step()
        self.assertEqual(s.clips[2]["from"], at)
        self.assertLess(s.clips[2]["to"] - at, stream.SOON + 7)
        s.step()
        self.assertAlmostEqual(s.clips[3]["from"], s.clips[2]["to"], places=3)
        while len(s.holes(at, at + stream.AHEAD)):
            s.step()
        before = len(s.clips)
        s.step()
        self.assertAlmostEqual(s.clips[before + 1]["from"], s.back - stream.MOST, delta=1)

    def test_the_whole_last_hour_without_holes(self):
        s = self.stream
        for _ in range(200):
            if not s.step():
                break
        self.assertEqual(s.holes(self.now - stream.BACK + stream.MOST, s.at), [])
        self.assertEqual({p[4] for c in s.clips.values() for p in c["plan"]}, {"", "thinking"})

    def test_the_newest_moments_do_not_wait_for_a_viewer_of_the_past(self):
        s = self.stream
        s.always = True
        s.step()
        at = int(self.now - 3000)
        s.told(0, at)
        s.step()
        self.assertLess(s.clips[2]["to"], self.now - 2900)
        s.at = late = self.now - 100  # that clip took long
        s.step()
        self.assertEqual(s.clips[3]["from"], late)
        for _ in range(20):
            if not s.step():
                break
        self.assertEqual(s.holes(at, at + stream.AHEAD), [])
        self.assertFalse(s.step())  # and nothing that nobody asked for

    def test_one_slow_clip_does_not_hold_the_pages_back(self):
        s, now = self.stream, time.time()
        s.needs.append((now, 246))
        self.assertEqual(s.told(0)["delay"], 246 + stream.SURE)  # nothing else is known yet
        s.needs.extend((now, n) for n in (15, 18, 20))
        self.assertEqual(s.told(0)["delay"], 60)
        s.needs.append((now, 120))  # it happens again
        self.assertEqual(s.told(0)["delay"], 120 + stream.SURE)

    def test_a_full_disk_forgets_what_nobody_saw(self):
        s = self.stream
        s.big = stream.SIZE / 3
        for _ in range(3):
            s.step()
        s.clips[1]["seen"] = time.time() + 5
        known = s.told(0)["version"]
        s.step()
        told = s.told(known)
        self.assertEqual(told["gone"], [2])
        self.assertIn(4, [c["id"] for c in told["clips"]])
        self.assertEqual(sorted(s.clips), [1, 3, 4])

    def test_the_disk_of_the_computer_does_not_get_full(self):
        s = self.stream
        for _ in range(2):
            s.step()
        self.disk.free = stream.LEAVE - 1
        s.step()
        self.assertEqual(sorted(s.clips), [2, 3])


if __name__ == "__main__":
    unittest.main()
