"""The quest book for the page: python3 tests/campaign/test_questbook.py"""
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "harness"))
import quest_dump  # noqa: E402
from pack import Pack  # noqa: E402
from questbook import ANY, Book, mojangson, readable, satisfied  # noqa: E402


def typed(quests, lines=()):
    """A book in the format of the mod. QUESTS: {id: (properties, prerequisites, tasks, rewards)}."""
    def listed(entries):
        return {f"{i}:10": e for i, e in enumerate(entries)}
    return {"format:8": "2.0.0", "questLines:9": listed(lines), "questDatabase:9": listed(
        {"questID:3": n, "preRequisites:11": needs, "properties:10": {"betterquesting:10": p}, "tasks:9": listed(tasks), "rewards:9": listed(rewards)}
        for n, (p, needs, tasks, rewards) in quests.items())}


def book(data, texts=None):
    with tempfile.TemporaryDirectory() as folder:
        path = pathlib.Path(folder) / "DefaultQuests.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return Book(path, texts)


def refs(o):
    """Every reference to an item, wherever it is."""
    if isinstance(o, dict):
        if isinstance(o.get("key"), str):
            yield o
        o = list(o.values())
    for x in o if isinstance(o, list) else []:
        yield from refs(x)


class RealBook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not Pack().quest_book.exists():
            raise unittest.SkipTest("the files of the modpack are not here")
        cls.book = Book(Pack().quest_book)
        cls.told = cls.book.static()

    def test_nothing_is_lost(self):
        quests, lines = quest_dump.load_quests()
        self.assertEqual(set(self.told["quests"]), set(quests))
        self.assertEqual(sorted(len(c["quests"]) for c in self.told["chapters"]), sorted(len(ids) for _, _, ids in lines))
        for number, q in quests.items():
            self.assertEqual(len(self.told["quests"][number]["tasks"]), len(q["tasks"]))
            self.assertEqual(len(self.told["quests"][number]["rewards"]), len(q["rewards"]))
        json.dumps(self.told)

    def test_every_type_of_the_pack_is_known(self):
        for q in self.told["quests"].values():
            for part in q["tasks"] + q["rewards"]:
                self.assertIn(part["type"].split(":")[1], ("retrieval", "fluid", "location", "block_break", "checkbox", "item", "choice", "command"))
                self.assertTrue(part["title"])
                if part["type"].split(":")[1] in ("retrieval", "block_break", "item", "choice"):
                    self.assertTrue(part["items"], q["name"])

    def test_names_that_are_keys(self):
        told = book(typed({1: ({"name:8": "a.title", "desc:8": "a.text"}, [], [], []), 2: ({"name:8": "Plain"}, [1], [], [])}),
                    {"a.title": "Stone", "a.text": "Find some."}).static()["quests"]
        self.assertEqual([(q["name"], q["desc"]) for q in told.values()], [("Stone", "Find some."), ("Plain", "")])

    def test_prerequisites_exist(self):
        for q in self.told["quests"].values():
            for n in q["needs"]:
                self.assertIn(n, self.told["quests"])

    def test_items_are_named_once(self):
        items = self.book.items()
        self.assertEqual(len({i["key"] for i in items}), len(items))
        self.assertEqual(len({(i["id"], i["damage"], i["nbt"]) for i in items}), len(items))
        self.assertEqual({r["key"] for r in refs([self.told["chapters"], *self.told["quests"].values()])}, {i["key"] for i in items})
        self.assertEqual(set(self.told["items"]), {i["key"] for i in items})

    def test_state_of_a_run(self):
        start = self.book.state(set())
        self.assertEqual({n for n, s in start.items() if s == "open"}, {n for n, q in self.told["quests"].items() if not q["needs"]})
        self.assertEqual(set(self.book.state(set(start)).values()), {"done"})


class Rules(unittest.TestCase):
    def test_logic(self):
        table = {"AND": [0, 0, 0, 1], "NAND": [1, 1, 1, 0], "OR": [0, 1, 1, 1], "NOR": [1, 0, 0, 0], "XOR": [0, 1, 0, 0], "XNOR": [0, 0, 1, 0]}
        for logic, wanted in table.items():
            self.assertEqual([satisfied(logic, n, 3) for n in range(4)], [bool(x) for x in wanted], logic)
            b = book(typed({**{n: ({}, [], [], []) for n in (1, 2, 3)}, 9: ({"questlogic:8": logic}, [1, 2, 3], [], [])}))
            for n in range(4):
                self.assertEqual(b.state(set(range(1, n + 1)))[9], "open" if wanted[n] else "locked", (logic, n))
            self.assertEqual(b.state({9})[9], "done")

    def test_a_prerequisite_that_does_not_exist(self):
        b = book(typed({1: ({}, [77], [], []), 2: ({"questlogic:8": "NOR"}, [77], [], [])}))
        self.assertEqual(b.state({77}), {1: "locked", 2: "open"})

    def test_chapters_are_in_the_order_of_the_book(self):
        def line(name, order):
            return {"lineID:3": 5, "order:3": order, "properties:10": {"betterquesting:10": {"name:8": name}}, "quests:9": {"0:10": {"id:3": 1}, "1:10": {"id:3": 8}}}
        told = book(typed({1: ({}, [], [], [])}, [line("b", 2), line("a", 0)])).static()
        self.assertEqual([c["name"] for c in told["chapters"]], ["a", "b"])
        self.assertEqual(told["chapters"][0]["quests"], [{"id": 1, "x": 0, "y": 0, "w": 24, "h": 24}])

    def test_missing_fields(self):
        self.assertEqual(book({}).static(), {"chapters": [], "quests": {}, "items": {}})
        b = book({"questDatabase:9": {"0:10": {}}, "questLines:9": {"0:10": {}}})
        self.assertEqual(b.state(set()), {0: "open"})
        self.assertIsNone(b.static()["quests"][0]["icon"])


class Tags(unittest.TestCase):
    def test_types(self):
        tag = {"Facing:1": 3, "short:2": -4, "Energy:3": 32000, "long:4": 512, "float:5": 1.5, "ncRadiationResistance:6": 1.0, "text:8": 'say "a\\b"',
               "SideCache:7": [0, 200], "ints:11": [1, -2], "longs:12": [3]}
        self.assertEqual(mojangson(tag, "10"), '{Facing:3b,short:-4s,Energy:32000,long:512L,float:1.5f,ncRadiationResistance:1.0d,text:"say \\"a\\\\b\\"",'
                         'SideCache:[B;0b,-56b],ints:[I;1,-2],longs:[L;3L]}')

    def test_names_and_lists(self):
        self.assertEqual(mojangson({"oc:data:10": {"a b:3": 1}, "owners:9": {}, "none:10": {}}, "10"), '{"oc:data":{"a b":1},owners:[],none:{}}')
        many = {f"{i}:3": i for i in range(11)}
        self.assertEqual(mojangson({"l:9": dict(reversed(many.items()))}, "10"), "{l:[0,1,2,3,4,5,6,7,8,9,10]}")
        self.assertEqual(mojangson({"l:9": {"0:10": {"id:2": 5}, "1:10": {"id:2": 6}}, "s:9": ["x"]}, "10"), '{l:[{id:5s},{id:6s}],s:["x"]}')


class Parts(unittest.TestCase):
    def tell(self, tasks=(), rewards=()):
        self.book = book(typed({1: ({}, [], list(tasks), list(rewards))}))
        q = self.book.static()["quests"][1]
        return q["tasks"], q["rewards"]

    def test_unknown_types(self):
        stack = {"id:8": "minecraft:stick", "Count:3": 2, "Damage:2": 0}
        tasks, rewards = self.tell([{"taskID:8": "othermod:dance_well", "steps:3": 7, "where:10": {"floor:8": "wood"}, "prize:9": {"0:10": stack}}, {}],
                                   [{"rewardID:8": "othermod:applause"}])
        self.assertEqual((tasks[0]["title"], tasks[0]["facts"]), ("Dance Well", ["Steps: 7", "Where, Floor: wood"]))
        self.assertEqual(tasks[0]["items"][0]["count"], 2)
        self.assertEqual([x["title"] for x in (tasks[1], rewards[0])], ["Unknown", "Applause"])

    def test_known_type_with_strange_data(self):
        tasks, _ = self.tell([{"taskID:8": "bq_standard:fluid", "requiredFluids:9": ["lava"]}, {"taskID:8": "bq_rf:rf_charge"}])
        self.assertEqual([t["title"] for t in tasks], ["Fluid", "Rf Charge"])

    def test_every_type_of_the_standard_expansion(self):
        kinds = ("retrieval crafting hunt scoreboard location fluid meeting xp block_break checkbox advancement tame interact_item interact_entity trigger").split()
        tasks, rewards = self.tell([{"taskID:8": f"bq_standard:{k}"} for k in kinds],
                                   [{"rewardID:8": f"bq_standard:{k}"} for k in ("item", "choice", "xp", "command", "scoreboard", "recipe")])
        for part, kind in zip(tasks, kinds):
            self.assertTrue(kind == "tame" or part["title"] != readable(kind), kind)
        self.assertEqual([r["title"] for r in rewards], ["You get", "Choose one", "Experience", "Command", "Score", "Recipes"])

    def test_readable(self):
        tasks, rewards = self.tell([
            {"taskID:8": "bq_standard:hunt", "target:8": "minecraft:wither_skeleton", "required:3": 5},
            {"taskID:8": "bq_standard:fluid", "requiredFluids:9": {"0:10": {"FluidName:8": "liquid_mana", "Amount:3": 4000}, "1:10": {"FluidName:8": "lava", "Amount:3": 1}}},
            {"taskID:8": "bq_standard:block_break", "blocks:9": {"0:10": {"blockID:8": "minecraft:log", "meta:3": -1, "amount:3": 3}}},
            {"taskID:8": "bq_standard:scoreboard", "scoreDisp:8": "Fame", "target:3": 1500, "operation:8": "MORE_THAN"},
            {"taskID:8": "bq_rf:rf_charge", "rf:3": 4000}],
            [{"rewardID:8": "bq_standard:xp", "amount:3": 1, "isLevels:1": 1}, {"rewardID:8": "bq_standard:scoreboard", "score:8": "Rep", "value:3": 10, "relative:1": 1}])
        self.assertEqual(tasks[0]["entities"], [{"id": "minecraft:wither_skeleton", "name": "Wither Skeleton", "count": 5}])
        self.assertEqual(tasks[3]["facts"], ["Fame: more than 1,500"])
        self.assertEqual((tasks[4]["energy"], rewards[0]["xp"], rewards[1]["facts"]), (4000, "1 level", ["Rep: +10"]))
        found = {i["key"]: i for i in self.book.items()}
        mana, lava = (found[f["key"]] for f in tasks[1]["fluids"])
        self.assertEqual((mana["id"], mana["nbt"], lava["id"]), ("forge:bucketfilled", '{FluidName:"liquid_mana",Amount:1000}', "minecraft:lava_bucket"))
        self.assertEqual(found[tasks[2]["items"][0]["key"]]["damage"], ANY)

    def test_names(self):
        self.tell([{"taskID:8": "bq_standard:retrieval", "requiredItems:9": {"0:10": {"id:8": "minecraft:iron_ingot"}, "1:10": {"id:8": "a:b"}}}])
        iron, other = (i["key"] for i in self.book.items())
        told = self.book.static({iron: {"name": "Lingot de fer", "tip": ["x"]}})["items"]
        self.assertEqual((told[iron]["name"], told[iron]["tip"], told[other]["name"], told[other]["tip"]), ("Lingot de fer", ["x"], "B", []))


if __name__ == "__main__":
    unittest.main()
