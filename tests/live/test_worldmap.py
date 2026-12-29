"""The map of the run, with chunks made here: python3 tests/live/test_worldmap.py

Needs numpy: python3 harness/fetch_packages.py numpy. No game, no camera and no recording.
"""
import io
import json
import os
import pathlib
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
import zlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "harness"))
import worldmap  # noqa: E402

try:
    np = worldmap.numbers()
except ImportError:
    np = None
from PIL import Image  # noqa: E402

BLOCKS = {0: "minecraft:air", 1: "minecraft:stone", 2: "minecraft:grass", 7: "minecraft:bedrock", 9: "minecraft:water", 12: "minecraft:sand", 50: "minecraft:torch",
          5000: "mod:far"}  # its number needs 17 bits
SOLID, NOTHING = worldmap.SOLID | worldmap.FULL, worldmap.NOTHING
LOOKS = {"blocks": {"minecraft:air": {"0": [0, 0, 0, 0, 0, NOTHING, 0]}, "minecraft:stone": {"0": [100, 100, 100, 255, 0, SOLID, 0]},
                    "minecraft:grass": {"0": [150, 150, 150, 255, worldmap.GRASS, SOLID, 0]}, "minecraft:bedrock": {"0": [50, 50, 50, 255, 0, SOLID, 0]},
                    "minecraft:water": {"0": [40, 60, 240, 179, 0, worldmap.WATER, 0]}, "minecraft:sand": {"0": [200, 190, 150, 255, 0, SOLID, 0]},
                    "minecraft:torch": {"5": [0, 0, 0, 0, 0, NOTHING, 14]}, "mod:far": {"3": [10, 200, 30, 255, 0, SOLID, 0]}},
         "maps": {}, "theme": {"frame": "#123456"}}
STONE, WATER, SAND, BEDROCK, TORCH, FAR = 1 << 4, 9 << 4, 12 << 4, 7 << 4, 50 << 4 | 5, 5000 << 4 | 3


def varint(n):
    out = bytearray()
    while n > 127:
        out.append(n & 127 | 128)
        n >>= 7
    return bytes((*out, n))


def text(s):
    return varint(len(s)) + s.encode()


def packet(ms, kind, body):
    return struct.pack(">ii", ms, len(body) + 1) + bytes((kind,)) + body


def registry(name, entries):
    return packet(0, 0x18, text("FML|HS") + b"\x03\x01" + text(name) + varint(len(entries)) + b"".join(text(v) + varint(k) for k, v in entries.items()))


def join(dimension):
    return packet(0, 0x23, struct.pack(">iBi", 1, 0, dimension))


def section(states, lamp, sky, direct):
    palette = [] if direct else sorted(set(states))
    bits = 17 if direct else max(4, (len(palette) - 1).bit_length())
    value = 0
    for i, state in enumerate(states):
        value |= (state if direct else palette.index(state)) << i * bits
    longs = [value >> 64 * i & (1 << 64) - 1 for i in range(64 * bits)]
    out = bytes((bits,)) + varint(len(palette)) + b"".join(map(varint, palette)) + varint(len(longs)) + struct.pack(f">{len(longs)}Q", *longs)
    for light in (lamp, sky):
        if light is not None:
            out += bytes(light[i] | light[i + 1] << 4 for i in range(0, 4096, 2))
    return out


def chunk(cx, cz, block, sky=True, direct=False, lamp=None, biome=1, high=5):
    """BLOCK gives the state at x, y, z in the chunk, up to HIGH sections."""
    out, mask = b"", 0
    top = {(x, z): next((y for y in range(16 * high - 1, -1, -1) if block(x, y, z)), -1) for x in range(16) for z in range(16)}
    for s in range(high):
        places = [(x, 16 * s + y, z) for y in range(16) for z in range(16) for x in range(16)]
        states = [block(*p) for p in places]
        if any(states):
            mask |= 1 << s
            out += section(states, [lamp(*p) if lamp else 0 for p in places], [15 if p[1] > top[p[0], p[2]] else 0 for p in places] if sky else None, direct)
    out += bytes((biome,)) * 256
    return packet(0, 0x20, struct.pack(">ii?", cx, cz, True) + varint(mask) + varint(len(out)) + out + varint(0))


def change(x, y, z, state, ms=50):
    return packet(ms, 0x0B, struct.pack(">Q", (x & 0x3FFFFFF) << 38 | y << 26 | z & 0x3FFFFFF) + varint(state))


def flat(height, state=STONE):
    return lambda x, y, z: state if y <= height else 0


HEAD = registry("minecraft:blocks", BLOCKS) + registry("minecraft:biomes", {1: "minecraft:plains", 8: "minecraft:hell"})


@unittest.skipIf(np is None, "python3 harness/fetch_packages.py numpy")
class Map(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.run_folder, self.out = pathlib.Path(box.name, "run"), pathlib.Path(box.name, "map")
        (self.run_folder / "recording").mkdir(parents=True)
        (self.run_folder / "workspace").mkdir()
        self.out.mkdir()
        (self.out / "looks.json").write_text(json.dumps(LOOKS))

    def segment(self, n, *packets, dimension=0):
        with zipfile.ZipFile(self.run_folder / "recording" / f"segment-{n:06d}.mcpr", "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("recording.tmcpr", join(dimension) + HEAD + b"".join(packets))

    def index(self, *rows):
        with open(self.run_folder / "recording" / "index.jsonl", "a") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)

    def work(self, **more):
        worker = worldmap.Worker(self.run_folder, self.out, LOOKS, np)
        worker.work(rest=0, **more)
        return worker

    def page(self):
        return worldmap.WorldMap(self.run_folder, self.out)

    def tile(self, name):
        found = self.page().answer(name)
        self.assertIsNotNone(found, name)
        return np.array(Image.open(io.BytesIO(found[1])))

    def test_blocks_light_and_biomes_of_a_chunk(self):
        def block(x, y, z):
            return FAR if (x, y, z) == (3, 20, 5) else STONE if y < 4 + x % 3 else 0
        for sky in (True, False):
            for direct in (True, False):
                data = chunk(-2, 7, block, sky, direct, lamp=lambda x, y, z: (x + y) % 16, biome=8, high=2)
                got = worldmap.Chunk(np, [data[9:]])
                self.assertEqual(got.states[20, 5, 3], FAR)
                self.assertTrue(all(got.states[y, z, x] == block(x, y, z) for x in range(16) for y in range(0, 32, 3) for z in (0, 9)))
                self.assertEqual((got.lamp[9, 2, 13], got.bright, got.biomes[4, 4]), (22 % 16, sky, 8))
                self.assertEqual(got.sky[31, 0, 0], 15 if sky else 0)

    def test_steps_and_daylight(self):
        self.segment(1, chunk(-1, 0, lambda x, y, z: STONE if y <= (10 if x < 8 else 12) else 0))
        self.work()
        day, night = self.tile("tile-0-day-0--1-0"), self.tile("tile-0-night-0--1-0")
        self.assertEqual(day[8, 500].tolist(), [106, 106, 106, 255])
        self.assertGreater(day[8, 504, 0], 110, "up the step")
        self.assertEqual(day[8, 510].tolist(), [106, 106, 106, 255])
        self.assertEqual(day[8, 100, 3], 0, "nothing is known there")
        self.assertEqual(night[8, 510].tolist(), [23, 23, 33, 255])

    def test_water_shows_the_ground_less_when_it_is_deep(self):
        self.segment(1, chunk(0, 0, lambda x, y, z: SAND if y <= (29 if x < 5 else 27 if x < 10 else 10) else WATER if y <= 30 else 0))
        self.work()
        day = self.tile("tile-0-day-0-0-0")[8].astype(int)
        self.assertGreater(day[2, 0], day[7, 0])
        self.assertGreater(day[7, 0], day[14, 0])
        self.assertEqual(day[14, :3].tolist(), [33, 50, 199])

    def test_topographic_lines(self):
        self.segment(1, chunk(0, 0, lambda x, y, z: STONE if y <= (62 if x < 8 else 65) else 0))
        self.work()
        topo = self.tile("tile-0-topo-0-0-0")[8, :, :3].tolist()
        self.assertEqual(topo[3], [0x2D, 0x58, 0x34])
        self.assertEqual(topo[8], [0x3F, 0x25, 0x0B])
        self.assertEqual(topo[12], [0x37, 0x5F, 0x41])
        self.assertLess(topo[7][1], topo[3][1])

    def test_caves(self):
        def block(x, y, z):  # a tunnel at y 5 and 6 below land that ends at y 40
            return 0 if z == 8 and y in (5, 6) or y > 40 else STONE
        self.segment(1, chunk(0, 0, block, lamp=lambda x, y, z: 12 if y == 5 and z == 8 and x < 4 else 0))
        worker = self.work()
        cave = self.tile("tile-0-cave-0-0-0").astype(int)
        self.assertEqual(cave[3, 3].tolist(), [0, 0, 0, 255])
        self.assertGreater(cave[8, 1, 0], cave[8, 12, 0] + 30)
        self.assertGreater(cave[8, 12, 0], 10, "a cave without light can still be seen")
        self.assertEqual(self.tile("tile-0-cave-1-0-0")[:16, :16, :3].max(), 0)
        self.assertGreater(self.tile("tile-0-cave-2-0-0")[8, 8, 0], 10, "the land itself is the floor of the open space above it")
        self.assertEqual(sorted(worker.regions[0, 0, 0].caves), [0, 1, 2])

    def test_a_roof_leaves_only_the_caves(self):
        self.segment(1, chunk(0, 0, lambda x, y, z: BEDROCK if y == 127 else STONE if y < 32 or y > 110 else 0, sky=False, biome=8, high=8), dimension=-1)
        self.segment(2, chunk(0, 0, lambda x, y, z: STONE if y <= 20 and y != 9 else 0))
        self.work()
        told = self.page().map()["dimensions"]
        self.assertEqual([(d["id"], d["name"]) for d in told], [(0, "Overworld"), (-1, "The Nether")])
        self.assertEqual(told[0]["types"], ["day", "night", "topo", "biome", "cave"])
        self.assertEqual((told[1]["types"], told[1]["bounds"]), (["cave"], [0, 0, 15, 15]))
        self.assertIn(1, told[1]["layers"])

    def listed(self):
        """{name of a picture: its version} as the page is told."""
        out = {}
        for d in self.page().map()["dimensions"]:
            for kind, rows in d["tiles"].items():
                for layer, places in rows.items() if kind == "cave" else [(0, rows)]:
                    out.update({f"{d['id']}-{kind}-{layer}-{x}-{z}": version for x, z, version in places})
        return out

    def test_an_end_between_a_picture_and_the_list(self):
        def ends(*_):
            raise SystemExit
        self.segment(1, chunk(0, 0, flat(20)))
        worker = worldmap.Worker(self.run_folder, self.out, LOOKS, np)
        worker.write = ends
        self.assertRaises(SystemExit, worker.work, rest=0)
        self.assertEqual(self.listed(), {})
        self.work()
        files = {p.stem for p in (self.out / "tiles").glob("*.png")}
        self.assertEqual((set(self.listed()), len(files) > 4), (files, True))
        before = self.listed()
        self.segment(2, chunk(1, 0, flat(20)))  # and now with pictures that are in the list already
        worker = worldmap.Worker(self.run_folder, self.out, LOOKS, np)
        worker.write = ends
        self.assertRaises(SystemExit, worker.work, rest=0)
        self.work()
        after = self.listed()
        self.assertTrue(all(after[name] > before[name] for name in before), (before, after))
        self.work()
        self.assertEqual(self.listed(), after)

    def test_what_is_not_painted_comes_after_the_next_start(self):
        self.segment(1, *(chunk(32 * i, 0, flat(20)) for i in range(worldmap.MOST + 2)))
        worker = worldmap.Worker(self.run_folder, self.out, LOOKS, np)
        worker.finished(1, self.run_folder / "recording" / "segment-000001.mcpr")  # some regions had to leave the memory, and nothing is painted
        self.assertTrue(list((self.out / "regions").glob("*.zip")))
        self.assertEqual(self.listed(), {})
        self.assertGreater(self.work().skipped, 0)
        self.assertEqual({name for name in self.listed() if "-day-" in name}, {f"0-day-0-{i}-0" for i in range(worldmap.MOST + 2)})

    def test_the_order_to_end_waits_for_the_picture(self):
        self.segment(1, chunk(0, 0, flat(20)))
        self.segment(2, chunk(40, 0, flat(20)))
        worker = worldmap.Worker(self.run_folder, self.out, LOOKS, np)
        plain = worker.finished
        worker.finished = lambda *a: (plain(*a), setattr(worker, "ended", True))
        worker.work(rest=0)
        self.assertEqual((len(worker.done), worker.drawn), (1, 1))
        self.work()
        self.assertEqual({name for name in self.listed() if "-day-" in name}, {"0-day-0-0-0", "0-day-0-1-0"})

    def test_waypoints_that_are_no_places(self):
        rows = '{"a": {"pos": [NaN, 1, 2], "dimension": 0}, "b": {"pos": [1e999, 1, 2], "dimension": 0}, "c": {"pos": [1, 2, 3], "dimension": Infinity}, ' \
               '"d": {"pos": [1, 2, 3], "dimension": 7}}'
        (self.run_folder / "workspace" / "waypoints.json").write_text(rows)
        told = self.page().map()
        self.assertEqual(([w["name"] for w in told["waypoints"]], told["names"]), (["d"], {7: "Twilight Forest"}))

    def test_newer_knowledge_wins_in_any_order(self):
        self.segment(5, chunk(0, 0, flat(20, SAND)))
        self.work()
        self.segment(3, chunk(0, 0, flat(20)), chunk(1, 0, flat(20)))
        worker = self.work()
        day = self.tile("tile-0-day-0-0-0")
        self.assertEqual((worker.drawn, day[8, 8, 0], day[8, 24, 0]), (1, 212, 106))
        self.segment(6, chunk(0, 0, flat(20, SAND)))
        version = self.page().map()["version"]
        worker = self.work()
        self.assertEqual((worker.drawn, worker.skipped), (0, 1), "the same content")
        self.assertEqual(self.page().map()["version"], version)
        self.segment(7, chunk(0, 0, flat(20, SAND)), change(3, 20, 4, STONE), change(3, 20, 4, STONE))
        self.work()
        self.assertEqual(self.tile("tile-0-day-0-0-0")[4, 3, 0], 106)
        self.assertGreater(self.page().map()["version"], version)

    def test_a_new_torch_gives_light(self):
        self.segment(1, chunk(0, 0, flat(20)), change(8, 21, 8, TORCH))
        self.work()
        night = self.tile("tile-0-night-0-0-0").astype(int)
        self.assertGreater(night[8, 8, 0], 80)
        self.assertGreater(night[8, 12, 0], night[8, 15, 0])

    def test_the_segment_that_is_still_written(self):
        """Its file grows, and only what is new is drawn. Later it has its last name."""
        last = chunk(1, 0, flat(20))
        whole = join(0) + HEAD + chunk(0, 0, flat(20)) + change(3, 20, 4, SAND) + last
        squeeze, name = zlib.compressobj(6, zlib.DEFLATED, -15), b"recording.tmcpr"
        cut = len(whole) - len(last) - 2
        first = b"PK\x03\x04" + bytes(22) + struct.pack("<HH", len(name), 0) + name + squeeze.compress(whole[:cut]) + squeeze.flush(zlib.Z_SYNC_FLUSH)
        second = first + squeeze.compress(whole[cut:]) + squeeze.flush(zlib.Z_SYNC_FLUSH)
        part = self.run_folder / "recording" / "segment-000004.mcpr.part"
        part.write_bytes(first)
        worker = worldmap.Worker(self.run_folder, self.out, LOOKS, np)
        self.assertTrue(worker.newest(worker.segments()[1]))
        self.assertTrue(worker.show())
        day = self.tile("tile-0-day-0-0-0")
        self.assertEqual((day[4, 9, 0], day[4, 3, 0], day[4, 20, 3]), (106, 106, 0), "the change is not whole yet")
        self.assertFalse(worker.newest(worker.segments()[1]))
        part.write_bytes(second)
        self.assertTrue(worker.newest(worker.segments()[1]))
        worker.show()
        day = self.tile("tile-0-day-0-0-0")
        self.assertEqual((day[4, 3, 0], day[4, 20, 0]), (212, 106))
        self.segment(4, chunk(0, 0, flat(20)), change(3, 20, 4, SAND), last)
        drawn = worker.drawn
        self.assertIsNone(worker.segments()[1], "the finished file counts")
        worker.finished(4, part.with_suffix(""))
        self.assertEqual(worker.drawn, drawn)

    def test_a_broken_segment_stops_nothing(self):
        (self.run_folder / "recording" / "segment-000002.mcpr").write_bytes(b"not a zip")
        self.segment(1, chunk(0, 0, flat(20)))
        self.assertEqual(self.work().drawn, 1)

    def test_deaths_claims_and_waypoints(self):
        def claim(action, chunks, **more):
            return {"type": "verb", "verb": "chunks_set", "dimension": 0, "args": {"action": action, "chunks": chunks}, **more}
        self.index(*({"type": "death", "time": 1000 * i, "dimension": -1, "position": [i, 5.5, -3], "cause": "Player fell"} for i in range(70)),
                   claim("load", [[1, 2], [1, 3]]), claim("load", [[9, 9]], error="not on the screen"), claim("unclaim", [[1, 2]]))
        (self.run_folder / "workspace" / "waypoints.json").write_text(json.dumps({
            "base": {"pos": [-329, 64, 209], "dimension": 0, "kind": "base", "note": {"secret": 1}}, "Death 1": {"pos": [1, 2, 3], "dimension": 0, "kind": "death"},
            "iron": {"pos": [1, 2, 3], "dimension": 0, "kind": "mine", "note": None}, "bad": {"pos": "?"}}))
        self.work()
        self.index(claim("unload", [[1, 3]]))
        self.work()
        told = self.page().map()
        self.assertEqual(told["claims"], [{"dimension": 0, "cx": 1, "cz": 3, "loaded": False}])
        deaths = [w for w in told["waypoints"] if w["kind"] == "death"]
        self.assertEqual((len(deaths), deaths[-1]["name"], deaths[-1]["at"], deaths[-1]["x"]), (60, "Death 70", 69, 69))
        self.assertEqual([(w["name"], w["kind"], w["at"]) for w in told["waypoints"] if w["kind"] != "death"], [("base", "home", 0), ("iron", "waypoint", 0)])
        self.assertNotIn("secret", json.dumps(told))

    def test_the_colours_of_blocks(self):
        """A computer without a camera has no JourneyMap and no pictures of the game itself, only those of the mods."""
        game = self.out / "game"
        (game / "mods").mkdir(parents=True)
        picture = io.BytesIO()
        half = Image.new("RGBA", (16, 16), (100, 100, 100, 255))
        half.paste((0, 0, 0, 0), (0, 0, 16, 8))
        half.save(picture, "PNG")
        solid = io.BytesIO()
        Image.new("RGBA", (16, 16), (10, 200, 30, 255)).save(solid, "PNG")
        with zipfile.ZipFile(game / "mods" / "mod.jar", "w") as z:
            for name, top in (("box", "mod:blocks/green"), ("oak_leaves", "mod:blocks/half")):
                z.writestr(f"assets/mod/blockstates/{name}.json", json.dumps({"variants": {"normal": {"model": f"mod:{name}"}}}))
                sides = {s: {"texture": "#top" if s == "up" else "#side", "tintindex": 0} for s in ("up", "down", "north")}
                z.writestr(f"assets/mod/models/block/{name}.json", json.dumps({
                    "textures": {"top": top, "side": "mod:blocks/none"}, "elements": [{"from": [0, 0, 0], "to": [16, 16, 16], "faces": sides}]}))
            z.writestr("assets/mod/textures/blocks/green.png", solid.getvalue())
            z.writestr("assets/mod/textures/blocks/half.png", picture.getvalue())
        (self.out / "blocks.json").write_text(json.dumps({"blocks": {
            "mod:box": {"0": {"render": "MODEL", "opaque": True}}, "mod:oak_leaves": {"0": {"render": "MODEL", "opaque": True, "color": 31744}},
            "minecraft:air": {"0": {"render": "INVISIBLE"}}, "minecraft:sand": {"0": {"render": "MODEL", "opaque": True, "state": "variant=sand"}},
            "minecraft:water": {"0": {"render": "LIQUID", "liquid": True, "state": "level=0"}}, "minecraft:torch": {"5": {"render": "MODEL"}}}}))
        worldmap.make_looks(self.out, "any", game, self.out / "blocks.json")
        made = json.loads((self.out / "looks.json").read_text())
        blocks = {name: metas[next(iter(metas))] for name, metas in made["blocks"].items()}
        self.assertEqual(blocks["mod:box"], [10, 200, 30, 255, 0, SOLID, 0])
        self.assertEqual(blocks["mod:oak_leaves"], [82, 82, 82, 128, worldmap.FOLIAGE, SOLID, 0])
        self.assertEqual((blocks["minecraft:air"][5], blocks["minecraft:torch"][5:], blocks["minecraft:water"][5]), (NOTHING, [NOTHING, 14], worldmap.WATER))
        self.assertGreater(blocks["minecraft:sand"][0], 180)
        self.assertEqual((made["theme"], made["faults"]), ({}, 0))

    def test_only_names_of_the_map(self):
        page = self.page()
        self.assertEqual(json.loads(page.answer("map")[1])["dimensions"], [])
        for name in ("", "now", "map.json", "tile-0-day-0-0", "tile-0-day-0-9-9", "skin-..", "skin-../looks", "tile-0-../../x-0-0-0", "skin-none"):
            self.assertIsNone(page.answer(name), name)

    def test_the_worker_ends_with_its_parent(self):
        self.segment(1, chunk(0, 0, flat(20)))
        code = ("import sys, time; sys.path.insert(0, sys.argv[1]); import worldmap\n"
                "m = worldmap.WorldMap(sys.argv[2], sys.argv[3], 'divine-journey-2'); m.start(); end = time.time() + 30\n"
                "while time.time() < end and not m.map()['dimensions']: time.sleep(0.2)\n"
                "print(m.process.pid, len(m.map()['dimensions']))")
        environment = {**os.environ, "PYTHONPATH": str(pathlib.Path(np.__file__).parents[1])}
        told = subprocess.run([sys.executable, "-c", code, str(ROOT / "harness"), str(self.run_folder), str(self.out)], env=environment, capture_output=True,
                              text=True, timeout=50)
        self.assertEqual(told.returncode, 0, told.stderr)
        number, dimensions = map(int, told.stdout.split())
        self.assertEqual(dimensions, 1, (self.out / "worker.log").read_text())
        end = time.time() + 15
        while time.time() < end and pathlib.Path(f"/proc/{number}/cmdline").exists():
            time.sleep(0.2)
        self.assertFalse(pathlib.Path(f"/proc/{number}/cmdline").exists())


if __name__ == "__main__":
    unittest.main()
