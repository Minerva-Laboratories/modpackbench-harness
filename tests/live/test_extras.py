"""What the game showed besides the picture (harness/extras.py): python3 tests/live/test_extras.py

    python3 tests/live/test_extras.py results/mirror/RUN results/live-films/RUN 40    # also 40 clips of a real run against the notes of the camera
"""
import contextlib
import io
import json
import pathlib
import statistics
import struct
import sys
import tempfile
import time
import unittest
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "harness"))
import extras  # noqa: E402

ME = 189
BOSS = bytes(range(16))
BODY = extras.varint(ME)
WORDS = {"effect.moveSpeed": "Speed", "death.attack.mob": "%1$s was slain by %2$s", "wait": "Wait %d seconds, 100%%"}


def said(words):
    data = words.encode()
    return extras.varint(len(data)) + data


def packet(ms, kind, data):
    data = bytes([kind]) + data
    return struct.pack(">ii", ms, len(data)) + data


def join(dimension=0):
    return packet(0, 0x23, struct.pack(">iBiBB", ME, 0, dimension, 2, 20) + said("default") + b"\0")


def spawn(x, y, z, yaw=0, absorption=0.0):
    data = b"\x00\x00\x00" + b"\x01\x01" + extras.varint(300) + b"\x07\x02" + struct.pack(">f", 20) + b"\x0b\x02" + struct.pack(">f", absorption) + b"\xff"
    return packet(0, 0x05, BODY + bytes(16) + struct.pack(">dddbb", x, y, z, yaw, 0) + data)


def air(ms, left):
    return packet(ms, 0x3C, BODY + b"\x01\x01" + extras.varint(left) + b"\xff")


def health(ms, now, food=20, saturation=5.0):
    return packet(ms, 0x41, struct.pack(">f", now) + extras.varint(food) + struct.pack(">f", saturation))


def armor(ms, *points, name="generic.armor"):
    more = b"".join(bytes(16) + struct.pack(">db", p, 0) for p in points)
    return packet(ms, 0x4E, BODY + struct.pack(">i", 1) + said(name) + struct.pack(">d", 0) + extras.varint(len(points)) + more)


def go(ms, x, y, z, yaw=0, who=BODY):
    return packet(ms, 0x4C, who + struct.pack(">dddbb?", x, y, z, yaw, 0, True))


def effect(ms, number, level, ticks, flags=2):
    return packet(ms, 0x4F, BODY + bytes([number, level]) + extras.varint(ticks) + bytes([flags]))


def bar(ms, what, data=b""):
    return packet(ms, 0x0C, BOSS + bytes([what]) + data)


def appears(ms, name, part, color=6):
    return bar(ms, 0, said(json.dumps({"text": name})) + struct.pack(">f", part) + bytes([color, 0, 0]))


def chat(ms, component, kind=1):
    return packet(ms, 0x0F, said(json.dumps(component)) + bytes([kind]))


def hour(ms, ticks):
    return packet(ms, 0x47, struct.pack(">qq", ticks, ticks))


NOTHING = {"armor": 0, "most": 20, "bars": {}, "find": lambda which: None, "whole": True}


def facts(*packets, line=((0, 1000), (10_000, 11_000)), before=()):
    return extras.facts(b"".join(packets), [list(mark) for mark in line], {**NOTHING, **dict(before)}, lambda: WORDS)


class Facts(unittest.TestCase):
    def test_hearts_food_armor_air(self):
        found = facts(join(), spawn(0, 64, 0, absorption=4), health(0, 20), health(500, 12, 18), health(3000, 9.5, 18, 2), air(3050, 280), armor(4000, 2, 6),
                      packet(5000, 0x18, b"\x09appleskin\x02" + struct.pack(">f", 1.5)), health(20_000, 1))
        self.assertEqual(found["hud"], [[0.0, 12.0, 20, 4.0, 18, 5.0, 0, 300], [2.0, 9.5, 20, 4.0, 18, 2.0, 0, 300], [2.05, 9.5, 20, 4.0, 18, 2.0, 0, 280],
                                        [3.0, 9.5, 20, 4.0, 18, 2.0, 8, 280], [4.0, 9.5, 20, 4.0, 18, 1.5, 8, 280]])

    def test_what_nothing_tells_is_null(self):
        found = facts(join(), before={"armor": None, "most": None})
        self.assertEqual(found["hud"], [[0.0] + [None] * 7])
        self.assertEqual(found["world"], [[0.0, 0, "Overworld", None, None]])

    def test_other_bodies_do_not_count(self):
        other = extras.varint(ME + 1)
        found = facts(join(), spawn(1, 64, 1), health(0, 20), go(2000, 9, 9, 9, who=other), go(3000, 2, 64, 1, 64))
        self.assertEqual(found["track"], [[0.0, 1, 64, 1, 0.0], [2.0, 2, 64, 1, 90.0]])

    def test_a_film_that_goes_faster_and_stands(self):
        line = (0, 1000), (1000, 11_000), (3000, 11_000), (4000, 12_000)
        found = facts(join(), spawn(0, 64, 0), health(0, 20), health(6000, 19), health(11_000, 18), health(11_500, 17), line=line)
        self.assertEqual([row[:2] for row in found["hud"]], [[0.0, 20], [0.5, 19], [1.0, 18], [3.5, 17]])

    def test_ten_places_a_second_and_the_last_one(self):
        moves = [go(1000 + 50 * i, i, 64, 0) for i in range(1, 31)]  # a second and a half, then he stands
        track = facts(join(), spawn(0, 64, 0), *moves, go(8000, 31, 64, 0))["track"]
        times = [row[0] for row in track]
        self.assertTrue(all(b - a >= 0.0999 for a, b in zip(times, times[1:])), times)
        self.assertEqual([row[1] for row in track[-2:]], [30, 31])
        self.assertLessEqual(facts(join(), spawn(0, 64, 0), *moves, line=((0, 1000), (1470, 2470)))["track"][-1][0], 1.47)

    def test_effects(self):
        found = facts(join(), spawn(0, 64, 0), effect(0, 1, 1, 200), effect(2000, 17, 0, 40_000), packet(4000, 0x33, BODY + b"\x01"), effect(5000, 11, 0, 100, 1))["effects"]
        speed = {"id": "minecraft:speed", "name": "Speed", "level": 2, "left": 9.0, "good": True, "icon": [0, 198]}
        hunger = {"id": "minecraft:hunger", "name": "Hunger", "level": 1, "left": None, "good": False, "icon": [18, 216]}
        self.assertEqual(found[0], [0.0, [speed]])
        self.assertEqual(found[1], [1.0, [{**speed, "left": 8.0}, hunger]])
        self.assertEqual(found[2], [3.0, [hunger]])
        self.assertEqual(found[3][1][1], {"id": "minecraft:resistance", "name": "Resistance", "level": 1, "left": 5.0, "good": True, "icon": [108, 216], "hidden": True})

    def test_effects_of_mods_have_their_name_from_the_recording(self):
        names = b"\x06FML|HS\x03\0" + said("minecraft:potions") + extras.varint(1) + said("roots:slow_fall") + extras.varint(200)
        found = facts(packet(0, 0x18, names), join(), spawn(0, 64, 0), effect(0, 200, 0, 100))["effects"]
        self.assertEqual([(e["id"], e["name"], e["icon"]) for e in found[0][1]], [("roots:slow_fall", "Slow Fall", None)])

    def test_bars(self):
        found = facts(join(), appears(2000, "Wither", 1), bar(3000, 2, struct.pack(">f", 0.25)), bar(4000, 4, b"\x02\0"), bar(5000, 1))["bosses"]
        self.assertEqual(found, [[0.0, []], [1.0, [{"name": "Wither", "part": 1.0, "color": "white"}]], [2.0, [{"name": "Wither", "part": 0.25, "color": "white"}]],
                                 [3.0, [{"name": "Wither", "part": 0.25, "color": "red"}]], [4.0, []]])

    def test_a_bar_that_only_ends_was_there_from_the_start(self):
        known = {"find": lambda which: ['{"text":"Baykok"}', 0.5, 6] if which == BOSS.hex() else None}
        self.assertEqual([len(row[1]) for row in facts(join(), bar(3000, 1), before=known)["bosses"]], [1, 0])
        self.assertEqual([len(row[1]) for row in facts(join(), bar(90_000, 1), before=known)["bosses"]], [1])
        self.assertEqual([len(row[1]) for row in facts(join(), bar(90_000, 1))["bosses"]], [0])

    def test_chat(self):
        found = facts(join(), chat(500, "before the film"), chat(2000, {"translate": "death.attack.mob", "with": [{"text": "", "extra": ["Player"]}, "Husk"]}),
                      chat(3000, {"translate": "wait", "with": [5], "extra": [" \u00a7cnow"]}, 2), chat(4000, {"translate": "unknown.key"}), chat(5000, ""))
        self.assertEqual(found["chat"], [[1.0, "Player was slain by Husk"], [3.0, "unknown.key"]])
        self.assertEqual(found["over"], [[2.0, "Wait 5 seconds, 100% now"]])

    def test_biome(self):
        lands = b"\x06FML|HS\x03\0" + said("minecraft:biomes") + extras.varint(2) + said("minecraft:extreme_hills") + extras.varint(3) + said("mod:odd.land") + extras.varint(200)
        chunk = lambda cx, cz, low, high: packet(0, 0x20, struct.pack(">ii?", cx, cz, True) + b"\0" + extras.varint(256) + bytes([low]) * 128 + bytes([high]) * 128 + b"\0")  # noqa: E731
        part = packet(0, 0x20, struct.pack(">ii?", 0, -1, False) + b"\0" + extras.varint(256) + bytes(256) + b"\0")
        found = facts(packet(0, 0x18, lands), join(), chunk(0, -1, 3, 200), part, chunk(1, 0, 77, 77), spawn(5, 64, -10), go(2000, 5, 64, -9.5), go(3000, 5, 64, -8), go(4000, 17, 64, 1))
        self.assertEqual(found["biome"], [[0.0, "Extreme Hills"], [2.0, "Odd Land"]])  # and nothing for a number without a name

    def test_time_of_the_day(self):
        found = facts(join(-1), hour(0, 47_990), hour(6000, 48_110), line=((0, 1000), (2000, 7000)))["world"]
        self.assertEqual(found[0], [0.0, -1, "The Nether", 47_990 + 20 - 48_000, 2])
        self.assertEqual(found[-1], [2.0, -1, "The Nether", 130, 2])
        self.assertTrue(all(b[0] - a[0] <= 2 for a, b in zip(found, found[1:])))
        self.assertEqual(facts(join(), hour(0, -6000))["world"], [[0.0, 0, "Overworld", 6000, 0]])  # the time stands still


class Names(unittest.TestCase):
    def test_dimensions(self):
        kind = b"\x05FORGE\x01" + struct.pack(">ih", 420, 14) + b"divinerpg:eden"
        self.assertEqual(extras.dimensions(packet(0, 0x18, kind) + join())[420], "Eden")
        self.assertEqual([extras.dimension(n, {50: "the_abyssal_wasteland", 7: "twilight_forest", -29: "planet.mars"}) for n in (0, -1, 1, 50, 7, -29, 144)],
                         ["Overworld", "The Nether", "The End", "The Abyssal Wasteland", "The Twilight Forest", "Mars", "Dimension 144"])


class Before(unittest.TestCase):
    """What comes from the segments before."""

    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.run_folder, self.count = pathlib.Path(box.name), 0
        (self.run_folder / "recording").mkdir()

    def segment(self, reason, *packets):
        self.count += 1
        with zipfile.ZipFile(self.run_folder / "recording" / f"segment-{self.count:06d}.mcpr", "w") as z:
            z.writestr("recording.tmcpr", b"".join((join(), spawn(0, 64, 0), *packets)))
        with open(self.run_folder / "recording" / "index.jsonl", "a") as f:
            f.write(json.dumps({"type": "segment", "segment": self.count, "reason": reason, "time": 1000 * self.count}) + "\n")

    def start(self, segment, keep=None):
        found = extras.start(self.run_folder, segment, keep)
        return found["armor"], found["most"], [bar[1:] for bar in found["bars"].values()], found["whole"]

    def test_armor_and_bars_go_on(self):
        self.segment("start", armor(150, 2, 6), appears(500, "Wither", 1))
        self.segment("length", bar(900, 2, struct.pack(">f", 0.5)))
        self.segment("length", armor(900, 30, name="generic.maxHealth"))
        self.segment("length")
        self.segment("dimension", health(1000, 0))
        self.segment("respawn")
        self.segment("length", bar(1000, 1))
        self.assertEqual(self.start(1), (0, 20, [], True))
        self.assertEqual(self.start(3), (8, 20, [[0.5, 6]], True))
        self.assertEqual(self.start(4), (8, 30, [[0.5, 6]], True))
        self.assertEqual(self.start(6), (0, 20, [], True))
        self.assertEqual(extras.start(self.run_folder, 7)["find"](BOSS.hex()), None)  # five segments are too many when none was looked through
        extras.warm(self.run_folder, self.run_folder / "keep")
        self.assertEqual(self.start(5, self.run_folder / "keep"), (8, 30, [], True))
        self.assertEqual(extras.start(self.run_folder, 7, self.run_folder / "keep")["find"](BOSS.hex())[1:], [0.5, 6])

    def test_far_back_only_when_it_was_looked_through(self):
        self.segment("start", armor(150, 5))
        for _ in range(7):
            self.segment("length")
        keep = self.run_folder / "keep"
        self.assertEqual(self.start(8, keep), (None, None, [], False))
        extras.warm(self.run_folder, keep)
        self.assertEqual(self.start(8, keep), (5, 20, [], True))

    def test_a_death_in_the_nether(self):
        self.segment("start", armor(150, 5))
        self.segment("dimension", health(1000, 0))
        self.segment("dimension")
        self.assertEqual(self.start(2)[0], 5)
        self.assertEqual(self.start(3)[0], 0)


    def test_a_damaged_segment_is_passed_over(self):
        self.segment("start", armor(150, 5))
        self.segment("length")
        self.segment("length")
        (self.run_folder / "recording" / "segment-000002.mcpr").write_bytes(b"no zip")
        keep = self.run_folder / "keep"
        with contextlib.redirect_stdout(io.StringIO()):
            extras.warm(self.run_folder, keep)
        self.assertEqual(sorted(p.name for p in keep.iterdir()), ["segment-000001.json", "segment-000003.json"])


class Old(unittest.TestCase):
    """Clips that were filmed before, from the plan, the index and the transcript."""

    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.folder = pathlib.Path(box.name)
        (self.folder / "recording").mkdir()
        lines = [{"type": "segment", "segment": 1, "reason": "start", "ms": 0, "tick": 0, "time": 100_000}]
        lines += [{"type": "verb", "segment": 1, "time": 1000 * at, "ms": ms, "tick": ms // 50, "end_tick": ms // 50} for at, ms in ((100, 0), (102, 4000), (110, 8000), (111, 9000))]
        (self.folder / "recording" / "index.jsonl").write_text("".join(json.dumps(each) + "\n" for each in lines))
        talk = [{"received": at, "message": {"content": [{"type": kind, "id": name, "tool_use_id": name}]}}
                for at, kind, name in ((99, "tool_use", "a"), (104, "tool_result", "a"), (108, "tool_use", "b"), (112, "tool_result", "b"))]
        (self.folder / "transcript.jsonl").write_text("".join(json.dumps(each) + "\n" for each in talk))
        self.clip = {"id": 7, "segment": 1, "from": 100, "to": 111, "seconds": 7,
                     "plan": [[0, 4, 0, 4, ""], [4, 8, 4, 4, "thinking"], [8, 11, 4, 7, ""]]}
        packets = join(), spawn(0, 64, 0), health(0, 20), health(2000, 15), health(8500, 10)
        with zipfile.ZipFile(self.folder / "recording" / "segment-000001.mcpr", "w") as z:
            z.writestr("recording.tmcpr", b"".join(packets))

    def test_line(self):
        self.assertEqual(extras.line(self.clip, *extras.around(self.folder, self.clip)), [[0, 0], [2000, 4000], [4000, 8000], [6000, 8000], [7000, 9000]])

    def test_known_keeps_it_for_this_clip_only(self):
        found = extras.known(self.folder, self.clip, self.folder)
        self.assertEqual([row[:2] for row in found["hud"]], [[0.0, 20], [0.987, 15], [6.5, 10]])  # the camera begins at 50 ms, not at 0
        self.assertEqual(json.loads((self.folder / "extra.json").read_text())["id"], 7)
        self.assertEqual(extras.known(self.folder, {"id": 7}, self.folder), found)
        self.assertEqual(extras.known(self.folder, {**self.clip, "id": 8}, self.folder)["id"], 8)


def real(run, films, most):
    """Health, most health and food against what the camera noted, for clips from the whole run. Prints the numbers and says whether all are right."""
    clips = sorted((json.loads(path.read_text(encoding="utf-8")) for path in films.glob("live-*/scene.json")), key=lambda c: c["from"])
    late, wrong, took = [], [], []
    for clip in clips[::max(1, len(clips) // most)]:
        path = run / "recording" / f"segment-{clip['segment']:06d}.mcpr"
        if not path.exists():
            continue
        began = time.time()
        found = extras.make(run, clip["segment"], extras.recording(path), extras.line(clip, *extras.around(run, clip)))
        took.append(time.time() - began)
        same = lambda a, b: abs(a[1] - b[1]) < 0.11 and a[3] == b[4]  # noqa: E731
        rows = [row for i, row in enumerate(found["hud"]) if not i or row[1:2] + row[4:5] != found["hud"][i - 1][1:2] + found["hud"][i - 1][4:5]]
        for i, state in enumerate(clip["states"]):
            if i and state[1:4] == clip["states"][i - 1][1:4]:
                continue
            fits = [row for row, after in zip(rows, rows[1:] + [[1e9]]) if same(state, row) and row[0] - 0.15 <= state[0] <= after[0] + 0.15]
            if not fits:
                wrong.append((clip["place"], state))
            elif i:
                late.append(min(abs(state[0] - row[0]) for row in fits))
    print(f"{len(took)} clips, {len(late)} changes: {statistics.median(late):.3f} s apart in the middle, {max(late):.3f} at most; {len(wrong)} not found {wrong[:5]}")
    print(f"{statistics.median(took):.2f} s for a clip, {max(took):.2f} at most")
    return not wrong and max(late) <= 0.15


if __name__ == "__main__":
    if len(sys.argv) > 3:
        sys.exit(not real(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), int(sys.argv[3])))
    unittest.main()
