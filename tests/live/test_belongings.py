"""The statistics and the bags of the page: python3 tests/live/test_belongings.py

The files of the player are built here, bags in the form in which each mod writes them (read in its classes). Nobody had one of them in a real
run yet, so a bag from the game itself is still to be seen.
"""
import gzip
import hashlib
import json
import os
import pathlib
import struct
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "harness"), str(ROOT / "client")]
import belongings  # noqa: E402
import mirror  # noqa: E402
from belongings import Belongings, Byte, Float, History, Ints, Long, Longs, Short  # noqa: E402

KINDS = {Byte: (1, "b"), Short: (2, "h"), int: (3, "i"), Long: (4, "q"), Float: (5, "f"), float: (6, "d")}
UUID = "00000000-0000-3000-8000-000000000001"


def written(tag, name=""):
    """The tag as a file of the game, not packed."""
    def text(value):
        raw = value.encode()
        return struct.pack(">H", len(raw)) + raw

    def kind(value):
        return next(n for of, n in ((dict, 10), (Ints, 11), (Longs, 12), (list, 9), (bytes, 7), (str, 8)) if isinstance(value, of)) \
            if type(value) not in KINDS else KINDS[type(value)][0]

    def body(value):
        if type(value) in KINDS:
            return struct.pack(">" + KINDS[type(value)][1], value)
        if isinstance(value, dict):
            return b"".join(bytes([kind(v)]) + text(k) + body(v) for k, v in value.items()) + b"\0"
        if isinstance(value, (Ints, Longs)):
            return struct.pack(f">i{len(value)}{'i' if isinstance(value, Ints) else 'q'}", len(value), *value)
        if isinstance(value, list):
            return bytes([kind(value[0]) if value else 0]) + struct.pack(">i", len(value)) + b"".join(map(body, value))
        return struct.pack(">i", len(value)) + value if isinstance(value, bytes) else text(value)
    return b"\x0a" + text(name) + body(tag)


def stack(name, count=1, damage=0, slot=None, tag=None, caps=None, wide=False):
    """A stack as ItemStack.writeToNBT. WIDE: the number of the slot is an int, as Forge's ItemStackHandler writes it."""
    out = {} if slot is None else {"Slot": slot if wide else Byte(slot if slot < 128 else slot - 256)}
    out |= {"id": name, "Count": Byte(count), "Damage": Short(damage)}
    return out | ({"tag": tag} if tag else {}) | ({"ForgeCaps": {"Parent": caps}} if caps else {})


def handler(size, *rows):
    return {"Items": list(rows), "Size": size}


DIRT, IRON = ("minecraft:dirt", 64), ("minecraft:iron_ingot", 3)
WIDE = [stack(*DIRT, slot=0, wide=True), stack(*IRON, slot=10, wide=True)]
SLIM = [stack(*DIRT, slot=0), stack(*IRON, slot=10)]
PACKED = bytes([1 | 16, 4]) + b"dirt" + struct.pack(">h", 2)  # Extra Utilities: 64 coarse dirt
CARD = stack("enderutilities:enderpart", damage=50, slot=1, tag={"Items": SLIM})
# (item, columns, slots): what is in it is DIRT in the first slot and IRON in slot 10, if there are so many
BAGS = [
    (stack("simplybackpacks:commonbackpack", caps={"Inventory": WIDE}), 9, 18),
    (stack("simplybackpacks:epicbackpack", caps={"Inventory": WIDE}), 11, 99),
    (stack("simplybackpacks:rarebackpack", tag={"inv": handler(66, *WIDE)}), 11, 66),
    (stack("danknull:dank_null_1", tag={"DankNullCap": {"danknull-inventory": [{**WIDE[0], "Count": 64}, {**WIDE[1], "Count": 3}]}}), 9, 18),
    (stack("botania:baublebox", caps=WIDE), 6, 24),
    (stack("botania:flowerbag", caps=WIDE), 8, 16),
    (stack("thaumcraft:focus_pouch", tag={"Items": SLIM}), 6, 18),
    (stack("actuallyadditions:item_bag", tag={"Items": [stack(*DIRT), *[{} for _ in range(9)], stack(*IRON), *[{} for _ in range(17)]]}), 7, 28),
    (stack("abyssalcraft:crystalbag_medium", tag={"InvSize": 36, "ItemInventory": WIDE}), 9, 36),
    (stack("evilcraft:exalted_crafter", damage=1, tag={"NBTSimpleInventory": SLIM}), 9, 27),
    (stack("immersiveengineering:toolbox", caps=handler(23, *WIDE)), 8, 23),
    (stack("thermalexpansion:satchel", damage=1, tag={"Inventory": {"Slot0": stack(*DIRT), "Slot10": stack(*IRON)}}), 9, 18),
    (stack("thermalexpansion:satchel", tag={"Inventory": {"Slot0": stack(*DIRT), "Slot10": stack(*IRON)}}), 9, 18),  # enchanted: one level more
    (stack("roots:wildwood_quiver", tag={"quiver": handler(6, WIDE[0])}), 3, 6),
    (stack("bloodmagic:sigil_holding", tag={"itemInventory": {"Items": [SLIM[0]]}}), 5, 5),
    (stack("enderutilities:nullifier", tag={"Items": [{**SLIM[0], "Count": Byte(1), "ActualCount": 64}]}), 9, 9),
    (stack("enderutilities:handybag", tag={"Items": [CARD], "Selected_memorycard_items": Byte(1)}), 9, 27),
    (stack("appliedenergistics2:portable_cell", tag={"it": Short(2), "#0": stack("minecraft:dirt"), "@0": Long(64), "#10": stack("minecraft:iron_ingot"),
                                                    "@10": Long(3)}), 9, 27),
    (stack("mekanism:machineblock", damage=13, tag={"mekData": {"Items": SLIM}}), 9, 54),
    (stack("minecraft:red_shulker_box", tag={"BlockEntityTag": {"Items": SLIM}}), 9, 27),
    (stack("ironchest:iron_shulker_box_red", damage=2, tag={"BlockEntityTag": {"Items": SLIM, "ShulkerBoxSize": 108}}), 12, 108),
]


class Tags(unittest.TestCase):
    def test_types_come_back(self):
        tag = {"b": Byte(-3), "s": Short(7), "i": 5, "l": Long(1 << 40), "f": Float(0.5), "d": 0.1, "t": "a \"b\" \\", "n": [Short(1)], "e": [], "c": {"x:y": 1},
               "ba": b"\x01\xff", "ia": Ints([1, 2]), "la": Longs([3])}
        self.assertEqual(belongings.mojangson(belongings.read_nbt(gzip.compress(written(tag)))),
                         r'{b:-3b,s:7s,i:5,l:1099511627776L,f:0.5f,d:0.1d,t:"a \"b\" \\",n:[1s],e:[],c:{"x:y":1},ba:[B;1B,-1B],ia:[I;1,2],la:[L;3L]}')

    def test_numbers_as_java(self):
        for value, text in ((1.0, "1.0"), (1e7, "1.0E7"), (1234567.5, "1234567.5"), (0.001, "0.001"), (0.00012, "1.2E-4"), (-0.5, "-0.5"), (0.0, "0.0")):
            self.assertEqual(belongings.java_double(value), text)
        self.assertEqual(belongings.java_float(struct.unpack(">f", struct.pack(">f", 0.1))[0]), "0.1")

    def test_half_a_file(self):
        whole = written({"Inventory": [stack(*DIRT)]})
        for n in range(len(whole)):
            with self.assertRaises(belongings.BROKEN):
                belongings.read_nbt(whole[:n])


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        rows = [{"id": "minecraft:dirt:0", "name": "Dirt", "tip": ["Earth"]}, {"id": "minecraft:iron_pickaxe:0", "name": "Iron Pickaxe", "durability": 250},
                {"id": "minecraft:iron_ingot:0", "name": "Iron Ingot"}, {"id": "thermalexpansion:satchel:0{Accessible:1b}", "name": "Satchel (Basic)"}]
        (self.folder / "items.jsonl").write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows))
        (self.folder / "game" / "mods").mkdir(parents=True)
        (self.folder / "icons").mkdir()
        self.names = {}
        self.all = Belongings(self.folder / "run", None, self.folder / "icons", self.names, {}, self.folder / "items.jsonl", self.folder / "game",
                              self.folder / "history")
        self.world = self.folder / "world"

    def save(self, clock, stats=None, player=None):
        for name, data in (("stats", stats and json.dumps(stats).encode()), ("playerdata", player and gzip.compress(written(player)))):
            if data:
                path = self.world / name / f"{UUID}.{'json' if name == 'stats' else 'dat'}"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                os.utime(path, (clock, clock))

    def bag(self, *carried, clock=1000, **more):
        self.save(clock, player={"Inventory": list(carried), "EnderItems": [], **more})
        self.all.history.take(self.world)
        return self.all.bag(clock)


class Answers(Case):
    def test_nothing_yet(self):
        self.assertEqual(self.all.answer("stats-5"), {"at": None, "general": [], "blocks": [], "mobs": []})
        self.assertEqual(self.all.answer("bag-5"), {"at": None, "items": [], "baubles": [], "backpacks": [], "ender": None})
        self.assertIsNone(self.all.answer("stats-x"))
        self.assertIsNone(self.all.answer("bag-5/../../x"))

    def test_statistics(self):
        self.save(1000, {"stat.walkOneCm": 1234567, "stat.playOneMinute": 72000 * 3, "stat.damageDealt": 25, "stat.jump": 12345, "stat.mineBlock.minecraft.dirt": 7,
                         "stat.pickup.minecraft.dirt": 5, "stat.useItem.some.a.b": 2, "stat.killEntity.Zombie": 3, "stat.entityKilledBy.totemic:baykok": 1,
                         "achievement.x": {"value": 1}})
        self.all.texts = {"stat.jump": "Jumps", "entity.Zombie.name": "Zombie", "entity.totemic:baykok.name": "Baykok"}
        self.all.history.take(self.world)
        told = self.all.stats(2000)
        general = {g["key"]: g for g in told["general"]}
        self.assertEqual(told["at"], 1000)
        self.assertEqual([general[f"stat.{k}"]["text"] for k in ("walkOneCm", "playOneMinute", "damageDealt", "jump", "deaths", "swimOneCm", "sneakTime")],
                         ["12.35 km", "3.00 h", "2.50", "12,345", "0", "0 cm", "0.0 s"])
        self.assertEqual((general["stat.jump"]["name"], general["stat.jump"]["value"]), ("Jumps", 12345))
        self.assertEqual(told["general"][0]["key"], "stat.leaveGame")
        self.assertEqual(told["blocks"][0], {"id": "minecraft:dirt", "name": "Dirt", "icon": None, "mined": 7, "crafted": 0, "used": 0, "broken": 0, "picked": 5,
                                             "dropped": 0})
        self.assertEqual(told["blocks"][1]["id"], "some:a.b")
        self.assertEqual(told["mobs"], [{"id": "Zombie", "name": "Zombie", "killed": 3, "killedBy": 0}, {"id": "totemic:baykok", "name": "Baykok", "killed": 0, "killedBy": 1}])

    def test_every_bag(self):
        for item, columns, size in BAGS:
            with self.subTest(item["id"]):
                self.world = self.folder / f"world-{BAGS.index((item, columns, size))}"
                self.all.history = History("", self.folder / f"history-{self.world.name}")
                self.all.kept.clear()
                told = self.bag({**item, "Slot": Byte(2)})
                pack, = told["backpacks"]
                self.assertEqual((pack["where"], pack["columns"], len(pack["slots"])), ("Hotbar slot 3", columns, size))
                found = {n: (told["items"][s[0]]["name"], *s[1:]) for n, s in enumerate(pack["slots"]) if s}
                self.assertEqual(found, {0: ("Dirt", 64), 10: ("Iron Ingot", 3)} if size > 10 else {0: ("Dirt", 64)})

    def test_packed_and_shared_bags(self):
        told = self.bag(stack("extrautils2:bagofholding", slot=9, tag={"Items": {"0": PACKED, "a": stack(*IRON)}}),
                        stack("projecte:item.pe_alchemical_bag", damage=8, slot=10), ForgeCaps={"projecte:alch_bags": {"silver": WIDE}})
        first, second = told["backpacks"]
        self.assertEqual((first["where"], first["columns"], first["slots"][0][1], first["slots"][10][1]), ("Inventory slot 1", 9, 64, 3))
        self.assertEqual((second["columns"], len(second["slots"]), second["slots"][10][1]), (13, 104, 3))

    def test_a_bag_that_is_broken_hides_nothing_else(self):
        told = self.bag(stack("extrautils2:bagofholding", slot=0, tag={"Items": {"0": b"\x13\x40x"}}), stack("simplybackpacks:commonbackpack", slot=1))
        self.assertEqual([(b["where"], len(b["slots"]), any(b["slots"])) for b in told["backpacks"]], [("Hotbar slot 2", 18, False)])

    def test_baubles_and_ender_chest(self):
        types_ = [{"Name": "baubles:amulet", "Count": 1, "Items": []}, {"Name": "baubles:ring", "Count": 2, "Items": [stack("a:gold_ring", slot=1, wide=True)]},
                  {"Name": "baubles:body", "Count": 1, "Items": [stack("simplybackpacks:commonbackpack", slot=0, wide=True, caps={"Inventory": WIDE})]}]
        told = self.bag(ForgeCaps={"baubles:container": {"Types": types_}}, EnderItems=[stack("minecraft:iron_pickaxe", damage=125, slot=26)])
        self.assertEqual([(b["slot"], b["item"] and told["items"][b["item"][0]]["name"]) for b in told["baubles"]],
                         [("Amulet", 0), ("Ring", 0), ("Ring", "Gold Ring"), ("Body", "Commonbackpack")])
        self.assertEqual(told["backpacks"][0]["where"], "Bauble slot Body")
        self.assertEqual((len(told["ender"]), told["ender"][0], told["ender"][26][1:]), (27, 0, [1, 0.5]))

    def test_pictures(self):
        tag = {"ench": [{"id": Short(34), "lvl": Short(3)}]}
        key = hashlib.sha1(b"minecraft:iron_pickaxe:0{ench:[{id:34s,lvl:3s}]}").hexdigest()[:16]
        told = self.bag(EnderItems=[stack("minecraft:iron_pickaxe", damage=9, slot=0, tag=tag), stack(*DIRT, slot=1)])
        self.assertEqual([i["icon"] for i in told["items"]], [None, None])
        self.assertIn({"key": key, "id": "minecraft:iron_pickaxe", "damage": 0, "nbt": "{ench:[{id:34s,lvl:3s}]}"}, self.all.wanted())
        (self.folder / "icons" / f"{key}.png").write_bytes(b"x")
        self.names[key] = {"name": "Iron Pickaxe", "tip": ["Unbreaking III"]}
        self.assertEqual(self.all.bag(1000)["items"][0], {"icon": key, "name": "Iron Pickaxe", "tip": ["Unbreaking III"]})
        for _ in range(3):  # nothing is counted while the client does not open
            self.assertEqual([w["id"] for w in self.all.wanted()], ["minecraft:dirt"])
        for _ in range(2):
            self.all.tried(self.all.wanted())
        self.assertEqual(self.all.wanted(), [])  # twice is enough

    def test_a_tag_that_changes_with_every_save(self):
        asked = []
        for n in range(40):
            self.bag(clock=1000 + n, EnderItems=[stack("botania:manaring", slot=0, tag={"mana": n, "owner": "me"}), stack("botania:manaring", slot=1, tag={"mana": n, "owner": "you"})])
            wanted = self.all.wanted()
            self.all.tried(wanted)
            for item in wanted:
                (self.folder / "icons" / f"{item['key']}.png").write_bytes(b"x")
                asked.append(item["key"])
        self.assertEqual(len(asked), 2 * belongings.ALIKE)
        self.all.kept.clear()
        told = self.bag(clock=2000, EnderItems=[stack("botania:manaring", slot=0, tag={"mana": 99, "owner": "me"}), stack("botania:manaring", slot=1, tag={"mana": 99, "owner": "you"})])
        self.assertEqual({i["icon"] for i in told["items"]}, {asked[-2], asked[-1]})  # the newest picture of each


class Copies(Case):
    def test_the_newest_not_after(self):
        for clock, n in ((100, 1), (200, 1), (300, 2)):
            self.save(clock, {"stat.jump": n})
            self.all.history.take(self.world)
        self.assertEqual(self.all.history.clocks("stats"), [100, 300])  # nothing changed at 200
        self.assertEqual([self.all.stats(c)["at"] for c in (50, 100, 299, 300, 999)], [100, 100, 100, 300, 300])

    def test_half_written_and_missing(self):
        self.save(100, {"stat.jump": 1}, {"Inventory": []})
        (self.world / "stats" / f"{UUID}.json").write_text('{"stat.jump": ')
        file = self.world / "playerdata" / f"{UUID}.dat"
        file.write_bytes(file.read_bytes()[:20])
        self.assertFalse(self.all.history.take(self.world))
        self.assertFalse(self.all.history.take(self.folder / "no world"))
        self.save(145, {"stat.jump": 2})
        self.assertTrue(self.all.history.take(self.world))
        self.assertEqual(self.all.history.clocks("stats"), [145])

    def test_old_copies_become_fewer(self):
        history, day = self.all.history, 86400
        for clock in range(0, 4 * day, 450):
            history.folder.mkdir(exist_ok=True)
            history.path("stats", clock).write_bytes(b"")
        for clock in range(4 * day - 7200, 4 * day, 45):
            history.path("stats", clock).write_bytes(b"")
        history.thin()
        clocks = history.clocks("stats")
        self.assertEqual((clocks[0], clocks[-1]), (0, 4 * day - 45))
        self.assertGreaterEqual(len([c for c in clocks if c >= 4 * day - 7200]), 160)
        self.assertLess(max(b - a for a, b in zip(clocks, clocks[1:])), 1900)
        self.assertLess(len([c for c in clocks if c < 2 * day]), 150)
        history.thin()
        self.assertEqual(history.clocks("stats"), clocks)

    def test_only_plain_names_of_folders(self):
        run = self.folder / "run"
        run.mkdir()
        for world, good in (("run-a.r12", True), ("../x", False), ("a b", False), ("$(x)", False), ("-e", False), ("..", False), (None, False)):
            (run / "state.json").write_text(json.dumps({"config": {"lane": "l"}, "world": world}))
            self.assertEqual(belongings.world_of(run, self.folder) == self.folder / "l" / str(world), good)
        (run / "state.json").write_text("{")
        self.assertIsNone(belongings.world_of(run, self.folder))

    def test_mirror(self):
        """The real rsync with its patterns, from a folder that plays the other computer."""
        there = self.folder / "there"
        project = there / mirror.ROOT.relative_to(pathlib.Path.home())
        self.world = project / "lanes" / "lane" / "run-x"
        self.save(500, {"stat.jump": 5}, {"Inventory": []})
        (self.world / "region").mkdir()
        for name in ("level.dat", "region/r.0.0.mca", f"playerdata/{UUID}.astral", f"playerdata/{UUID}.dat_old", "stats/secret.txt"):
            (self.world / name).write_text("x")
        self.world = project / "results" / "runs" / "x" / "snapshots" / "001-tick9"
        self.save(400, {"stat.jump": 4}, {"Inventory": [stack(*DIRT)]})
        (self.world / "level.dat").write_text("x")

        def rsync(this, *arguments):
            subprocess.run(["rsync", "-a", *(a.replace("other:", f"{there}/") for a in arguments)], check=True, capture_output=True, text=True, timeout=20)
        with mock.patch.object(mirror.Mirror, "rsync", rsync), mock.patch.object(mirror, "ROOT", mirror.ROOT):
            copy = object.__new__(mirror.Mirror)
            copy.place, copy.host, copy.source = self.folder / "here", "other", f"other:{mirror.ROOT.relative_to(pathlib.Path.home())}/results/runs/x"
            copy.lanes = pathlib.PurePosixPath(mirror.ROOT.relative_to(pathlib.Path.home())) / "lanes"
            copy.history, copy.next, copy.older, copy.told = self.all.history, 0, False, None
            copy.place.mkdir()
            (copy.place / "state.json").write_text(json.dumps({"config": {"lane": "lane"}, "world": "run-x"}))
            copy.copy_player()
        self.assertEqual(sorted(str(p.relative_to(copy.place)) for p in copy.place.rglob("*") if p.is_file()),
                         [f"player/playerdata/{UUID}.dat", f"player/stats/{UUID}.json", f"snapshots/001-tick9/playerdata/{UUID}.dat",
                          f"snapshots/001-tick9/stats/{UUID}.json", "state.json"])
        self.assertEqual((copy.history.clocks("stats"), copy.history.clocks("player")), ([400, 500], [400, 500]))

    def test_mirror_without_the_other_computer(self):
        copy = object.__new__(mirror.Mirror)
        copy.place, copy.host, copy.source, copy.lanes = self.folder, "other", "other:x", pathlib.PurePosixPath("lanes")
        copy.history, copy.next, copy.older, copy.told = self.all.history, 0, False, None
        copy.rsync = types.MethodType(lambda *_: (_ for _ in ()).throw(subprocess.CalledProcessError(23, "rsync", stderr="no such folder")), copy)
        with mock.patch("builtins.print") as told:
            copy.copy_player()
            copy.next = 0
            copy.copy_player()
        self.assertLessEqual(told.call_count, 1)

    def test_older_copies_are_asked_for_again_after_a_fault(self):
        copy = object.__new__(mirror.Mirror)
        copy.place, copy.source, copy.history, copy.older, copy.told = self.folder, "other:x", self.all.history, False, None
        asked, faults = [], [True, False]

        def rsync(*_):
            asked.append(True)
            if faults.pop(0):
                raise subprocess.CalledProcessError(23, "rsync", stderr="gone")
        copy.rsync = rsync
        with mock.patch("builtins.print"), mock.patch.object(mirror, "world_of", lambda *_: None):
            for later, count in ((0, 1), (20, 1), (mirror.AGAIN + 1, 2), (2 * mirror.AGAIN + 2, 2)):
                copy.next = 0
                with mock.patch.object(mirror.time, "monotonic", lambda now=10_000 + later: now):
                    copy.lanes = None
                    copy.copy_player()
                self.assertEqual(len(asked), count, later)
        self.assertTrue(copy.older)


if __name__ == "__main__":
    unittest.main()
