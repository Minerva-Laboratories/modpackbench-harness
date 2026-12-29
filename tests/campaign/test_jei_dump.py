"""harness/jei_dump.py on made-up files, as an export of the recipe viewer writes them. Needs no game.

    python3 tests/campaign/test_jei_dump.py
"""
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "harness"))
import jei_dump  # noqa: E402

LOOT = [
    {"plant": "Beetroot Seeds", "id": "test:seeds:0", "drops": [{"id": "test:root:0", "min": 1, "max": 4}, {"id": "test:rare:0", "chance": 0.02}]},
    {"mob": "Zombie", "mod": "Minecraft", "entity": "minecraft:zombie", "light": "Light Level: Below 8", "biomes": ["Any"], "xp": "5",
     "drops": [{"id": "test:flesh:0", "min": 0, "max": 2, "chance": 1.0, "when": ["Affected by Looting"]},
               {"id": 'test:key:3{a:"b"}', "min": 1, "max": 1, "chance": 0.025, "when": ["Affected by Looting", "Killed by a Player"]}]},
    {"mob": "Bat", "mod": "Minecraft", "light": "Light Level: Any", "biomes": ["Any"], "xp": "0", "drops": []},
    {"chest": "Iceika Hut Chest", "mod": "DivineRPG", "stacks": "3 - 9 Stacks", "drops": [{"id": "test:coin:0", "min": 1, "max": 3, "chance": 0.12345}]},
]


def out(at, what="1x test:a:0", **more):
    return {"i": 0, "out": True, "at": at, "is": what, **more}


class JeiDumpTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.dump = pathlib.Path(self.folder.name)

    def put(self, name, lines):
        (self.dump / name).write_text("".join(json.dumps(x) + "\n" for x in lines))

    def test_sources(self):
        self.put("jei_loot.jsonl", LOOT)
        self.assertEqual(jei_dump.sources(self.dump), [
            {"source": "chest", "chest": "Iceika Hut Chest", "mod": "DivineRPG", "stacks": "3 - 9", "items": [["test:coin:0", 1, 3, 12]]},
            {"source": "mob", "mob": "Zombie", "mod": "Minecraft", "light": "Below 8", "biomes": ["Any"], "xp": 5,
             "drops": [["test:flesh:0", 0, 2, 100, "Affected by Looting"], ["test:key:3", 1, 1, 2.5, "Affected by Looting; Killed by a Player"]]},
            {"source": "plant", "plant": "Beetroot Seeds", "item": "test:seeds:0", "drops": [["test:root:0", 1, 4, 100], ["test:rare:0", 1, 1, 2.0]]}])

    def test_an_export_without_them(self):
        self.put("jei_recipes.jsonl", [{"c": "x", "slots": [out([0, 0])], "text": ["5%"]}])
        self.put("jei_ingredients.jsonl", [{"id": "test:a:0", "name": "A"}])
        before = (self.dump / "jei_recipes.jsonl").read_bytes()
        jei_dump.prepare(self.dump)
        self.assertEqual((jei_dump.sources(self.dump), jei_dump.extra(self.dump), jei_dump.report(self.dump)), ([], {}, {}))
        self.assertEqual((self.dump / "jei_recipes.jsonl").read_bytes(), before)
        self.assertEqual(sorted(f.name for f in self.dump.iterdir()), ["jei_ingredients.jsonl", "jei_recipes.jsonl"])

    def test_values_of_items(self):
        self.put("jei_ingredients.jsonl", [{"id": "test:bread:0", "food": 5, "saturation": 6.0, "emc": 72}, {"id": "test:dirt:0", "emc": 1}, {"id": "test:x:0"}])
        self.assertEqual(jei_dump.extra(self.dump), {"test:bread:0": {"emc": 72, "food": 5, "saturation": 6.0}, "test:dirt:0": {"emc": 1}})

    def test_a_percentage_belongs_to_the_nearest_result(self):
        r = jei_dump.join({"c": "mill", "slots": [{"at": [10, 10], "is": "1x test:log:0"}, out([80, 10]), out([110, 10])], "text": ["100 RF", "25%"], "percents": [["25%", 112, 28]]})
        self.assertEqual([s.get("tip") for s in r["slots"]], [None, None, ["25%"]])
        self.assertEqual(r["text"], ["100 RF"])
        self.assertNotIn("percents", r)

    def test_what_is_not_certain_stays_a_text(self):
        for slots, percents in (([out([80, 10])], [["25%", 0, 100]]),  # too far away
                                ([out([80, 10])], [["25%", 80, 28], ["50%", 84, 28]]),  # two at one slot
                                ([out([80, 10], tip=["Chance: 5%"])], [["25%", 80, 28]]),  # the slot has one
                                ([out([80, 10], side="none")], [["25%", 80, 28]])):  # no result
            r = jei_dump.join({"c": "mill", "slots": slots, "text": [p[0] for p in percents], "percents": percents})
            self.assertEqual(r["text"], [p[0] for p in percents])

    def test_a_result_that_is_not_there(self):
        r = jei_dump.join({"c": "grinder", "slots": [out([80, 10]), out([98, 10])], "text": ["90%", "0%"], "percents": [["90%", 98, 28], ["0%", 116, 28]]})
        self.assertEqual([s.get("tip") for s in r["slots"]], [None, ["90%"]])
        self.assertEqual(r["text"], [])

    def test_one_percentage_for_a_row(self):
        r = jei_dump.join({"c": "alchemistry.dissolver", "slots": [out([60, 0]), out([78, 0]), out([60, 18])], "text": ["50%"], "percents": [["50%", 20, 4], ["50%", 20, 22]]})
        self.assertEqual([s["tip"] for s in r["slots"]], [["50%"]] * 3)
        nothing = {"i": 0, "out": True, "at": [60, 0], "is": "0x minecraft:air:0", "side": "none"}
        r = jei_dump.join({"c": "alchemistry.dissolver", "slots": [nothing, out([60, 18])], "text": ["90%", "10%"], "percents": [["90%", 20, 4], ["10%", 20, 22]]})
        self.assertEqual(([s["tip"] for s in r["slots"]], r["text"]), ([["90%"], ["10%"]], []))  # a row can also give nothing

    def test_sides(self):
        slots = [out([0, 0], side="in"), {"at": [0, 0], "is": "1x test:b:0", "side": "out"}, out([0, 0], side="none"), out([0, 0])]
        self.assertEqual(jei_dump.turn({"c": "x", "slots": slots})["slots"],
                         [{"i": 0, "at": [0, 0], "is": "1x test:a:0"}, {"at": [0, 0], "is": "1x test:b:0", "out": True}, out([0, 0], side="none"), out([0, 0])])

    def test_a_second_run_changes_nothing(self):
        self.put("jei_loot.jsonl", LOOT)
        self.put("jei_ingredients.jsonl", [{"id": "test:dirt:0", "emc": 1}])
        self.put("jei_recipes.jsonl", [{"c": "mill", "slots": [out([80, 10]), out([110, 10], side="none")], "text": ["25%"], "percents": [["25%", 80, 28]]},
                                       {"c": "known", "slots": [out([80, 10])], "text": ["7%"], "percents": [["7%", 80, 28]]}])
        first = jei_dump.prepare(self.dump, frozenset({"known"}))
        self.assertEqual((first["mob"], first["chest"], first["plant"], first["items with"]), (1, 1, 1, {"emc": 1}))
        self.assertEqual(first["recipes with something that they name nowhere"], {"mill": 1})
        files = {f.name: f.read_bytes() for f in self.dump.iterdir()}
        self.assertIn("jei_sources.jsonl", files, "import_jei.py reads this name")
        made = [json.loads(line) for line in files["jei_recipes.jsonl"].splitlines()]
        self.assertEqual((made[0]["slots"][0]["tip"], made[1]["text"]), (["25%"], ["7%"]))
        jei_dump.prepare(self.dump, frozenset({"known"}))
        self.assertEqual({f.name: f.read_bytes() for f in self.dump.iterdir()}, files)


if __name__ == "__main__":
    unittest.main()
