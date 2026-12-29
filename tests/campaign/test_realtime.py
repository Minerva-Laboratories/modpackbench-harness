"""The run by the clock: python3 tests/campaign/test_realtime.py"""
import json
import pathlib
import struct
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "harness"))
import realtime as rt  # noqa: E402


def use(at, name):
    return {"received": at, "message": {"content": [{"type": "tool_use", "id": name}]}}


def result(at, name):
    return {"received": at, "message": {"content": [{"type": "tool_result", "tool_use_id": name}]}}


def verb(at, ms, ticks=0, segment=1):
    return {"type": "verb", "time": at * 1000, "segment": segment, "ms": ms, "tick": ms // 50, "end_tick": ms // 50 + ticks}


class Clock(unittest.TestCase):
    def test_runs(self):
        self.assertEqual(rt.runs([use(1, "a"), use(1.5, "b"), result(3, "a"), result(5, "b"), use(9, "c")]), [(1, 5), (9, None)])
        self.assertEqual(rt.runs([use(1, "lost"), use(20, "a"), result(22, "a")]), [(20, 22)])

    def test_pauses(self):
        self.assertEqual(rt.pauses([(1, 5), (9, None)], 0, 20), [(0, 1), (5, 9)])
        self.assertEqual(rt.pauses([(1, 5)], 2, 4), [])
        self.assertEqual(rt.pauses([], 2, 4), [(2, 4)])

    def test_thinking_and_waiting(self):
        rows = [verb(10, 0, 100), verb(11, 5000), verb(11.5, 5000, 20), verb(20, 6000), verb(25, 6000)]
        found = rt.pieces(rows, [(9, 12), (19, None)], 25)
        self.assertEqual(found, [[10, 11, 1, 0, 5000, ""], [11, 11.5, 1, 5000, 5000, ""], [11.5, 12, 1, 5000, 6000, ""],
                                 [12, 19, 1, 6000, 6000, "thinking"], [19, 25, 1, 6000, 6000, "program"]])

    def test_many_short_stops_are_one_pause(self):
        lost = {"error": "no way to walk there; the closest place"}
        rows = [verb(10, 0), verb(11, 1000), *({**verb(12 + n, 2000), **lost} for n in range(4)), verb(16, 2000), verb(16.1, 2050), verb(16.6, 2050), verb(17, 2100)]
        found = rt.pieces(rows, [(9, None)], 17)
        self.assertEqual(found, [[10, 11, 1, 0, 1000, ""], [11, 12, 1, 1000, 2000, ""], [12, 16, 1, 2000, 2000, "way"], [16, 16.1, 1, 2000, 2050, ""],
                                 [16.1, 16.6, 1, 2050, 2050, ""], [16.6, 17, 1, 2050, 2100, ""]])

    def test_a_pause_between_two_segments(self):
        found = rt.pieces([verb(10, 0), verb(11, 1000, 20), verb(50, 0, segment=2)], [(9, 12), (49, 60)], 50)
        self.assertEqual(found[1:], [[11, 12, 1, 1000, 1000, ""], [12, 49, 1, 1000, 1000, "thinking"], [49, 50, 1, 1000, 1000, ""]])

    def test_a_start_of_the_server_is_a_pause(self):
        """The line "recording" stands at the new start, still with the last segment, and its ms are those of the whole recording."""
        rows = [verb(10, 0), {**verb(11, 1000), "type": "segment_end"}, {**verb(1100, 294_846_900), "type": "recording"}, {**verb(1100, 0, segment=2), "type": "segment"},
                verb(1104, 0, segment=2), verb(1105, 5000, segment=2), verb(1106, 6000, segment=2)]
        found = rt.pieces(rows, [(9, 11), (1103, None)], 1106)
        self.assertEqual(found, [[10, 11, 1, 0, 1000, ""], [11, 1100, 1, 1000, 1000, "thinking"], [1100, 1103, 2, 0, 0, "thinking"], [1103, 1104, 2, 0, 0, ""],
                                 [1104, 1105, 2, 0, 5000, ""], [1105, 1106, 2, 5000, 6000, ""]])
        begin, end, segment, line, _ = rt.clip(rt.between(found, 11, 1106), 60)  # nothing to film before the end of the pause
        self.assertEqual((begin, end, segment, line), (11, 1100, None, []))
        self.assertEqual(rt.clip(rt.between(found, 1100, 1106), 60)[2:4], (2, [[0, 0], [1000, 0], [2000, 5000], [3000, 6000]]))

    def test_it_thinks_at_this_moment(self):
        found = rt.pieces([verb(10, 0), verb(11, 1000, 20)], [(9, 12)], 30)
        self.assertEqual(found[-2:], [[11, 12, 1, 1000, 2000, ""], [12, 30 - rt.LATE, 1, 2000, 2000, "thinking"]])
        self.assertEqual(rt.pieces([verb(10, 0), verb(11, 1000, 20)], [(9, None)], 30)[-1][1], 11)

    def test_clip(self):
        found = [[10, 12, 1, 0, 18000, ""], [12, 20, 1, 18000, 18000, "thinking"], [20, 21, 1, 18000, 27000, ""],
                 [21, 21.2, 2, 0, 0, ""], [21.2, 24, 3, 0, 900, ""]]
        begin, end, segment, line, plan = rt.clip(found, 60)
        self.assertEqual((begin, end, segment, line), (10, 21.2, 1, [[0, 0], [2000, 18000], [3000, 27000]]))
        self.assertEqual(plan, [[0, 2, 0, 2, ""], [2, 10, 2, 2, "thinking"], [10, 11, 2, 3, ""], [11, 11.2, 3, 3, "room"]])
        self.assertEqual(rt.clip(rt.between(found, 21.2, 99), 60)[2], 3)
        begin, end, segment, line, plan = rt.clip([[12, 20, 1, 5, 5, "thinking"]], 60)
        self.assertEqual((segment, line, plan), (None, [], [[0, 8, 0, 0, "thinking"]]))

    def test_thin_line_keeps_its_ends(self):
        found = [[i / 100, (i + 1) / 100, 1, i * 90, i * 90 + 90, ""] for i in range(1000)]
        line = rt.clip(found, 60)[3]
        self.assertEqual((line[0], line[-1]), ([0, 0], [10000, 90000]))
        self.assertTrue(all(b[0] - a[0] >= rt.KEY and b[1] >= a[1] for a, b in zip(line, line[1:])))

    def test_known(self):
        found = [[0, 1, 1, 0, 1000, ""], [1, 11, 1, 1000, 11000, ""], [11, 12, 1, 11000, 11000, "thinking"]]
        self.assertEqual(rt.known(found, 1, 6000), [found[0], [1, 6, 1, 1000, 6000, ""]])
        self.assertEqual(rt.known(found, 1, 10500), found)

    def test_join(self):
        self.assertEqual(rt.join([[0, 2, 0, 2, ""], [2, 5, 2, 2, "thinking"]], [[0, 4, 0, 0, "thinking"], [4, 6, 0, 0, "program"]], 5),
                         [[0, 2, 0, 2, ""], [2, 9, 2, 2, "thinking"], [9, 11, 2, 2, "program"]])

    def test_visible(self):
        self.assertEqual(rt.visible([[0, 50, "own"], [1000, 9000, "block"]], [[0, 0], [1000, 9000]]), [[1000, 9000, "block"]])


class Files(unittest.TestCase):
    def test_a_part_of_a_long_file(self):
        with tempfile.TemporaryDirectory() as name:
            path = pathlib.Path(name) / "index.jsonl"
            path.write_text("".join(json.dumps({"n": i, **({"time": 10 * i} if i % 3 else {})}) + "\n" for i in range(3000)))
            for first, last in ((0, 40), (12345, 12400), (29_900, 99_999)):
                rows = list(rt.part(path, "time", first, last))
                stamps = [r["time"] for r in rows if "time" in r]
                self.assertTrue(first == 0 or stamps[0] < first)
                self.assertTrue(stamps[-1] > last or stamps[-1] == 29_990)
                self.assertEqual([r["n"] for r in rows], list(range(rows[0]["n"], rows[-1]["n"] + 1)))
                self.assertLess(len(rows), 250)

    def test_a_file_that_is_still_written(self):
        packets = b"".join(struct.pack(">ii", ms, 3) + bytes([kind, 1, 2]) for ms, kind in ((0, 2), (50, 0x13), (900, 5)))
        with tempfile.TemporaryDirectory() as name:
            folder = pathlib.Path(name)
            like, part = folder / "a.mcpr", folder / "b.mcpr.part"
            with zipfile.ZipFile(like, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("recording.tmcpr", packets)
                z.writestr("metaData.json", '{"duration": 5, "protocol": 340}')
                z.writestr("mods.json", "[]")
            data = like.read_bytes()
            self.assertEqual(rt.read(like), (packets, 900))
            part.write_bytes(data[:data.index(b"metaData.json") - 30])
            self.assertEqual(rt.read(part), (packets, 900))
            self.assertEqual(rt.whole(packets[:-1]), (packets[:-11], 50))
            self.assertEqual(rt.openings(packets), [50])
            rt.write(packets, 900, like, folder / "c.mcpr")
            with zipfile.ZipFile(folder / "c.mcpr") as z:
                self.assertEqual(json.loads(z.read("metaData.json")), {"duration": 900, "protocol": 340})


if __name__ == "__main__":
    unittest.main()
