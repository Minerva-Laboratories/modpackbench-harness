"""The recipe library of the player, with a small index that is made here. Needs no game.

    python3 tests/test_recipes.py

The forms of use are those of real runs: programs of a player that worked with an older library must go on working.
"""
import contextlib
import io
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "sdk"))
import recipes  # noqa: E402

COPPER, IRON, TOOTH, GRASS = "a:copper:0", "a:iron:0", "a:tooth:1", "a:grass:0"
ITEMS = [
    {"id": COPPER, "name": "Copper Ingot", "info": "Smelt it."}, {"id": IRON, "name": "\u00a7fIron Ingot"},
    {"id": TOOTH, "name": "Buffalo Tooth", "tip": ["From a buffalo"]}, {"id": "a:ore:0", "name": "Copper Ore"},
    {"id": "a:ore:1", "name": "Rich Copper Ore"}, {"id": GRASS, "name": "Grass"}, {"id": "a:furnace:0", "name": "Furnace"},
    {"id": "a:h:0", "name": "Hydrogen"}, {"id": "a:crystal:0", "name": "Crystal", "info": "Drop dust into water."},
    {"id": "a:cop:0", "name": "Copper", "hidden": True}, {"id": "a:moon_ore:0", "name": "Moon Copper Ore"},
    {"id": "a:lost_ore:0", "name": "Lost Copper Ore"}, {"id": "a:sword:0{level:1}", "name": "Sword"}, {"id": "a:sword:0{level:2}", "name": "Sword"},
    {"id": "a:candle:0", "name": "Candle"}, {"id": "a:blueprint:0", "name": "Blueprint"},
    {"id": "b:bar:3", "name": "Bronze"}, {"id": "c:bronze:0", "name": "Bronze"}, {"id": "a:morb:0", "name": "Morb (Empty)"},
    {"id": 'a:egg:0{EntityTag:{id:"m:cow"}}', "name": "Spawn Cow"}, {"id": 'a:egg:0{EntityTag:{id:"m:pig"}}', "name": "Spawn Pig"},
    {"id": "a:mill:2{Level:0b}", "name": "Mill (Basic)"}, {"id": "a:tank:0", "name": "Tank"}, {"id": "a:slab:0", "name": "Slab"}, {"id": "a:saw:0", "name": "Saw"}]
RECIPES = [
    *({"kind": "alloying", "in": [f"{n}x a:dust:0", "1x a:sand:0"], "out": [f"1x {COPPER}", "1x a:slag:0"], "chance": [100, 25]} for n in range(1, 4)),
    {"kind": "altar_upgrades", "in": ["1x a:candle:0"], "out": ["1x a:candle:0"]},
    {"kind": "crafting", "in": ["1x a:block:0"], "out": [f"9x {COPPER}"], "grid": [[1]]},
    {"kind": "furnace", "in": ["1x ore:oreCopper"], "out": [f"1x {COPPER}"]}, {"kind": "furnace", "in": ["1x a:other:0"], "out": [f"1x {COPPER}"]},
    {"kind": "infuser", "needs": ["GasStack 5 Hydrogen", ["1x a:fuel:0", "2x a:coal:0"], "500 heat"], "out": [f"1x {IRON}"]},
    {"kind": "separator", "fluids_in": ["100 water"], "gives": ["10 Hydrogen", "5 Oxygen"]},
    {"kind": "washer", "in": ["1x a:crystal:0"], "out": ["1x a:slag:0"], "chance": [25]},
    {"kind": "modularmachinery_preview", "out": ["1x a:blueprint:0"]},
    {"kind": "enchanting", "in": ["1x a:sword:0{level:1}"], "out": ["1x a:sword:0{level:2}"]},
    {"kind": "smelting", "in": ["1x a:tin:0"], "out": ["1x c:bronze:0"]}, {"kind": "smelting_fast", "in": ["1x a:tin:0", "1x a:tin:1"], "out": ["1x c:bronze:0"]},
    {"kind": "mobs", "in": ['1x a:morb:0{id:"m:husk"}'], "out": ["2x a:flesh:0", "1x a:pearl:0{level:9}"]},
    {"kind": "summoning", "in": ["1x a:leather:0"], "out": ['1x a:egg:0{EntityTag:{id:"m:cow"}}']}, {"kind": "summoning", "in": ["1x a:pork:0"], "out": ['1x a:egg:0{EntityTag:{id:"m:pig"}}']},
    {"kind": "mekanism_precision_sawmill", "in": ["1x a:slab:0"], "out": ["1x a:plank:0", "1x a:sawdust:0"], "chance": [100, 1300]},
    {"kind": "thermalexpansion_transposer_extract", "in": ["1x a:tank:0"], "out": ["1x a:tank:0"], "fluids_out": [["1000 brine", "1000 steam", *(f"1000 other{n}" for n in range(30))]]},
    {"kind": "caster", "in": ["1x a:tin:0"], "needs": ["more than 500 heat"], "out": ["1x a:mold:0"]}, {"kind": "boiler", "in": ["1x a:salt:0"], "fluids_out": ["50 brine"]}]
SOURCES = [
    {"source": "world", "block": "a:ore:0", "also": ["a:ore:1"], "dimension": 0, "in": "Overworld", "y": [5, 60], "best_y": 40, "percent": 0.7},
    {"source": "world", "block": "a:ore:0", "dimension": -1, "in": "The Nether", "y": [5, 120], "best_y": 90, "percent": 0.1},
    {"source": "world", "block": "a:moon_ore:0", "dimension": -28, "in": "Moon", "y": [5, 60], "best_y": 40, "percent": 9},
    {"source": "world", "block": GRASS, "dimension": 0, "in": "Overworld", "y": [60, 90], "best_y": 64, "percent": 5, "silk_touch": True, "drops": [["a:dirt:0", 1, 1, 1, 1]]},
    {"source": "world", "block": "a:gem_ore:0", "dimension": 1, "in": "The End", "y": [1, 9], "best_y": 5, "percent": 0.2, "drops": [["a:gem:0", 1, 1.3, 1.8, 2.2]]},
    {"source": "mob", "mob": "Buffalo", "mod": "Totemic", "light": "any", "biomes": ["Plains"], "xp": 3, "drops": [[TOOTH, 0, 2, 50, "killed by a player"], [TOOTH, 1, 1, 5]]},
    {"source": "chest", "chest": "Hut", "mod": "A", "items": [[IRON, 1, 5, 12.5]]}, {"source": "plant", "plant": "Tall Grass", "drops": [["a:seed:0", 1, 1, 10]]}]
KINDS = {"furnace": {"title": "Smelting", "machines": ["a:furnace:0", "b:kiln:0"], "tab": 2},
         "crafting": {"title": "Crafting", "machines": [], "tab": 0}, "alloying": {"title": "Alloying", "machines": [], "tab": 7},
         "smelting": {"title": "Fast Smelting", "machines": ["a:mill:2{Level:1b}"]}, "ie_mill": {"title": "Large Mill", "machines": ["ie:multiblock:3"]},
         "caster": {"title": "Caster", "machines": ["modularmachinery:itemblueprint:0{dynamicmachine:\"m:caster\"}"]}, "mobs": {"title": "Mobs", "machines": ["a:nameless:4", "a:x:1"]}}


def write(folder, sources=True, kinds=True):
    folder.mkdir()
    lines = lambda rows: "".join(json.dumps(x) + "\n" for x in rows)  # noqa: E731
    (folder / "items.jsonl").write_text(lines(ITEMS))
    (folder / "fluids.jsonl").write_text(lines([{"id": i, "name": i.title()} for i in ("water", "steam", "brine")]))
    (folder / "recipes.jsonl").write_text(lines(RECIPES))
    (folder / "ores.json").write_text(json.dumps({"oreCopper": ["a:lost_ore:0", "a:moon_ore:0", "a:ore:0", "a:ore:1"], "ingotCopper": [COPPER]}))
    (folder / "multiblocks.json").write_text(json.dumps({"IE:Mill": {}, "modularmachinery:caster": {"name": "Caster"}}))
    if kinds:
        (folder / "kinds.json").write_text(json.dumps(KINDS))
        (folder / "stations.json").write_text(json.dumps({"washer": "a:furnace:0"}))
    if sources:
        (folder / "sources.jsonl").write_text(lines(SOURCES))
    return folder


class Library(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.place = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.place.cleanup)
        base = pathlib.Path(cls.place.name)
        cls.r = recipes.Recipes(write(base / "new"))
        cls.old = recipes.Recipes(write(base / "old", sources=False, kinds=False))
        cls.old_with_stations = recipes.Recipes(write(base / "between", sources=False))
        cls.r.hints = cls.old.hints = True

    def setUp(self):
        recipes.told.clear()

    def said(self, do):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            do()
        return out.getvalue()

    def test_kinds_take_turns_in_the_order_of_the_viewer(self):
        self.assertEqual([x["kind"] for x in self.r.makes(COPPER)], ["crafting", "furnace", "alloying", "furnace", "alloying", "alloying"])
        self.assertEqual([x["kind"] for x in self.old.makes(COPPER)][:3], ["crafting", "furnace", "alloying"])
        self.assertEqual({x["kind"] for x in self.r.makes(COPPER, "fur")}, {"furnace"})

    def test_a_part_of_the_list_brings_one_line_for_an_item(self):
        text = self.said(lambda: self.r.makes(COPPER)[:2])
        self.assertEqual(text, f"makes({COPPER}): 2 of 6 shown; 1 more kind: alloying 3; ways({COPPER}) lists all, also the information text of the viewer\n")
        self.assertEqual(self.said(lambda: (self.r.makes(COPPER)[:2], self.r.makes("a:copper")[0], self.r.uses(COPPER))), "")

    def test_the_first_recipe_alone_brings_the_line_too(self):
        self.assertIn(f"makes({COPPER})[0] is 1 of 6; 2 more kinds: furnace 2, alloying 3", self.said(lambda: self.r.makes(COPPER)[0]))

    def test_a_loop_that_stops_brings_the_line(self):
        def stops():
            for _ in self.r.makes(COPPER):
                break
        self.assertIn(f"makes({COPPER}): the program stopped at 1 of 6; 2 more kinds", self.said(stops))
        self.assertIn("the program stopped at 1 of 2", self.said(lambda: next((x for x in self.r.uses("a:tin:0", "smelting") if x), None)))
        self.assertEqual(self.said(lambda: [x for x in zip(self.r.makes("c:bronze"), range(9))]), "")

    def test_the_line_for_uses_names_all_kinds(self):
        many = recipes.Recipes(pathlib.Path(self.place.name) / "new")
        many.hints, many._in["a:tin:0"] = True, [{"kind": f"kind{n}", "in": ["1x a:tin:0"]} for n in range(30)]
        self.assertIn("kind29 1; uses(item, kind)", self.said(lambda: many.uses("a:tin")[:1]))

    def test_a_program_that_takes_everything_gets_no_line(self):
        def all_forms():
            for x in self.r.makes(COPPER):
                self.r.show(x)[:300]
            found = self.r.makes(COPPER)
            self.assertIsInstance(found, list)
            self.assertEqual(len(found[:40]), len(found))
            self.assertEqual(len([x for x in found if x["kind"].startswith("fur")][:1]), 1)
            self.assertEqual(sorted(found, key=lambda x: x["kind"])[0]["kind"], "alloying")
            self.assertEqual(len(found + self.r.makes(IRON)), 7)
            self.assertEqual(json.loads(json.dumps(found)), list(found))
            self.r.ways(COPPER), self.r.tree(COPPER), self.r.uses("a:dust:0")
        self.assertEqual(self.said(all_forms), "")

    def test_an_empty_list_names_the_other_sources(self):
        self.assertEqual(self.said(lambda: self.r.makes(TOOTH)), f"makes({TOOTH}): no recipe, but ways({TOOTH}) shows mobs (Buffalo)\n")
        self.assertIn("information text", self.said(lambda: self.r.makes("Crystal")))
        self.assertIn("there are crafting 1, furnace 2, alloying 3", self.said(lambda: self.r.makes(COPPER, "te_")))
        self.assertIn("no item has this id", self.said(lambda: self.r.makes("a:nothing")))
        self.assertEqual(self.said(lambda: self.old.makes(TOOTH)), "")

    def test_an_empty_list_has_its_own_line(self):
        self.r.hints = True
        text = self.said(lambda: (self.r.makes(COPPER)[:2], self.r.makes(COPPER, "te_"), self.r.makes(COPPER, "te_")))
        self.assertEqual(text.count("\n"), 2)
        self.assertIn("none of this kind", text)

    def test_tools_that_name_a_folder_get_no_lines(self):
        self.assertFalse(recipes.Recipes(pathlib.Path(self.place.name) / "new").hints)

    def test_ways_shows_everything(self):
        text = self.r.ways(COPPER)
        for part in ("Copper Ingot", "Information: Smelt it.", "6 recipes of 3 kinds",
                     "furnace: Smelting, Furnace or 1 more, 2; 1x ore:oreCopper -> 1x this", "crafting: no machine, 1; 1x a:block:0 -> 9x this",
                     "1x a:dust:0 + 1x a:sand:0 -> 1x this + 1 more"):
            self.assertIn(part, text)
        self.assertIn("-> 1x this (25%)", self.r.ways("a:slag:0"))
        text = self.r.ways(IRON)
        self.assertIn("5 Hydrogen + 1x a:fuel:0 or 1 more + 500 heat -> 1x this", text)
        self.assertIn("Hut (A): 1-5, 12.5%", text)
        text = self.r.ways(TOOTH)
        self.assertIn("Buffalo (Totemic): 0-2, 50%, killed by a player\n  Buffalo (Totemic): 1, 5%", text)
        self.assertIn("Tooltip: From a buffalo", text)

    def test_ways_in_the_world(self):
        self.assertIn("Overworld: a:ore:0 and 1 like it, Y 5 to 60, best 40 (0.7%)\n  The Nether: a:ore:0, Y 5 to 120, best 90 (0.1%)", self.r.ways("a:ore:0"))
        self.assertIn("Overworld: a:ore:1 and 1 like it", self.r.ways("Rich Copper Ore"))
        self.assertIn("a:gem_ore:0, Y 1 to 9, best 5 (0.2%), gives 1 (Fortune III 2.2)", self.r.ways("a:gem:0"))
        self.assertIn("only with silk touch", self.r.ways(GRASS))
        self.assertIn("gives a:gem:0", self.r.ways("a:gem_ore:0"))

    def test_ways_says_what_an_index_lacks(self):
        self.assertIn("does not have the pages for blocks in the world, mobs, chests, plants", self.old.ways(TOOTH))
        self.assertNotIn("does not have the pages", self.r.ways("a:candle:0"))

    def test_an_id_that_does_not_exist(self):
        self.assertEqual(self.r.ways("a:copper:7"), "a:copper:7: no item has this id; a:copper exists with meta 0.")
        self.assertEqual(self.r.ways("z:copper"), "z:copper:0: no item has this id; near to it: a:copper, a:ore:0, a:lost_ore:0, a:moon_ore:0, a:ore:1.")
        self.assertEqual(self.r.ways("ore:ingotCoper"), "ore:ingotCoper: the ore dictionary does not have this name; near to it: ore:ingotCopper.")
        for verb in (self.r.makes, self.r.uses):
            recipes.told.clear()
            self.assertIn("exists with meta 0", self.said(lambda: verb("a:iron:7")))
        self.assertIn("exists with meta 3", self.said(lambda: self.r.makes("b:bar")))
        self.assertIn("6 recipes of 3 kinds", self.r.ways("ore:ingotCopper"))
        self.assertIn("1 recipe of 1 kind", self.r.ways("a:flesh:0"))  # in a recipe, but not in the list of items

    def test_a_name_of_several_items(self):
        text = self.r.ways("bronze")
        self.assertEqual(text.splitlines()[1:], ["  c:bronze:0: 2 recipes of 2 kinds, 0 recipes take it", "  b:bar:3: no way to get it, 0 recipes take it"])
        with self.assertRaisesRegex(KeyError, "2 items have this name; use one of these ids, those with the most recipes first: c:bronze:0, b:bar:3"):
            self.r.makes("Bronze")
        with self.assertRaisesRegex(KeyError, "0 items have this name.*a:copper:0"):
            self.r.makes("ingot copper")

    def test_amounts_and_types_in_front_of_a_name(self):
        for text, item in ((f"3x {COPPER}", COPPER), ("1000 steam", "steam"), ("fluid:steam", "steam"), ("5 Oxygen", "Oxygen"), ("2x ore:ingotCopper", "ore:ingotCopper")):
            self.assertEqual(self.r.resolve(text), item)

    def test_emptying_a_tank_is_no_way_to_make_a_fluid(self):
        self.assertEqual(self.r.ways("steam").splitlines()[1:], ["Out of a container that already holds it: 1 container of the kind thermalexpansion_transposer_extract", "The viewer shows no way to make it."])
        text = self.r.ways("brine")
        self.assertIn("1 recipe of 1 kind", text)
        self.assertIn("50 mB this\n", text)
        self.assertNotIn("shows no way", text)
        self.assertEqual([x["kind"] for x in self.r.makes("brine")], ["boiler", "thermalexpansion_transposer_extract"])  # last, whatever the order of the pages is
        self.assertIn("runs of boiler", self.r.tree("brine", stock={"a:salt": 9}))
        self.assertIn("no full chain known", self.r.tree("steam", stock={"a:tank": 9}))

    def test_nbt_in_examples(self):
        self.assertIn("1x a:morb:0{husk} -> 2x this + 1 more", self.r.ways("a:flesh:0"))
        self.assertIn("-> 1x this{...} + 1 more", self.r.ways("a:pearl:0"))
        mob = next(x for x in self.r.recipes if x["kind"] == "mobs")
        self.assertIn("(Morb (Empty), with this NBT)", self.r.show(mob))
        self.assertIn("a:egg:0{EntityTag:{id:\"m:cow\"}} (Spawn Cow)", self.r.show(next(x for x in self.r.recipes if x.get("in") == ["1x a:leather:0"])))

    def test_an_id_with_variants(self):
        text = self.r.ways("a:egg")
        self.assertIn("a:egg:0 (Spawn Cow or another)\nIt exists in 2 variants with NBT (Spawn Cow, Spawn Pig). What follows is for any of them", text)
        self.assertIn("1x a:pork:0 -> 1x this{pig}", text)
        text = self.r.ways('a:egg:0{EntityTag:{id:"m:pig"}}')
        self.assertIn("1 recipe of 1 kind", text)
        self.assertIn("1x a:pork:0 -> 1x this\n", text)
        self.assertEqual(self.r.name("a:mill:2"), "Mill (Basic)")
        self.assertNotIn("variants", self.r.ways("a:mill:2"))

    def test_names_of_machines(self):
        page = lambda kind: self.r._page(kind, {"kind": kind})  # noqa: E731
        self.assertEqual(page("smelting"), "Fast Smelting, Mill (Basic)")
        self.assertEqual(page("ie_mill"), "Large Mill, multiblock('mill')")
        self.assertEqual(self.r._machine("caster", "Caster", KINDS["caster"]["machines"][0]), "multiblock('caster')")
        self.assertEqual(page("mobs"), "no machine")  # the title says no more than the kind, and the block has no name

    def test_the_start_of_a_kind(self):
        self.assertEqual({x["kind"] for x in self.r.makes("c:bronze", "smelting")}, {"smelting", "smelting_fast"})
        self.assertIn("prints one kind in full, here with smelting_fast", self.r.ways("c:bronze"))

    def test_heat_is_found_by_its_name(self):
        self.assertEqual([x["kind"] for x in self.r.uses("heat")], ["infuser", "caster"])
        self.assertIn("1x a:tin:0 + more than 500 heat -> 1x this", self.r.ways("a:mold:0"))

    def test_a_chance_over_100_is_one_result(self):
        stock = {"a:slab": 99, "a:furnace": 1}
        self.assertIn("26 runs of mekanism_precision_sawmill\n", self.r.tree("a:sawdust:0", 26, stock))
        self.assertIn("(1300%)", self.r.ways("a:sawdust:0"))  # what the page says

    def test_ways_is_short(self):
        many = recipes.Recipes(pathlib.Path(self.place.name) / "new")
        many._out[COPPER] = [{"kind": f"kind_with_a_long_name_{n}", "in": ["1x a:something_with_a_long_name:0"] * 9, "out": [f"1x {COPPER}"]} for n in range(200)]
        text = many.ways(COPPER)
        self.assertLessEqual(len(text), recipes.LONGEST)
        self.assertIn("more lines; r.makes(item, kind)", text)

    def test_drops_is_the_other_direction(self):
        self.assertIn("mob Buffalo (Totemic) gives a:tooth:1 (Buffalo Tooth): 0-2, 50%", self.r.drops("buffalo"))
        self.assertIn("light any; biomes Plains; xp 3", self.r.drops("buffalo"))
        self.assertIn("gives a:dirt:0 (a:dirt:0) 1, and itself with silk touch\n  Overworld: Y 60 to 90", self.r.drops("a:grass"))
        self.assertIn("like it gives itself", self.r.drops("a:ore:1"))
        self.assertIn("chest Hut", self.r.drops("hut"))
        self.assertIn("no block, mob", self.old.drops("buffalo"))

    def test_gases(self):
        self.assertEqual([x["kind"] for x in self.r.makes("Oxygen")], ["separator"])
        self.assertEqual([x["kind"] for x in self.r.makes("Hydrogen")], ["separator"])  # an item has the same name
        self.assertEqual([x["kind"] for x in self.r.uses("hydrogen")], ["infuser"])
        self.assertEqual([x["kind"] for x in self.r.uses("a:coal")], ["infuser"])
        self.assertIn("Oxygen", [i for i, _ in self.r.search("oxygen")])
        self.assertIn("100 water mB -> 5 this + 1 more", self.r.ways("Oxygen"))

    def test_search(self):
        self.assertEqual([i for i, _ in self.r.search("copper")], ["a:ore:0", COPPER, "a:lost_ore:0", "a:moon_ore:0", "a:ore:1", "a:cop:0"])  # the hidden one is last, although it is the shortest
        self.assertEqual(self.r.search("buffalo from"), [])
        self.assertEqual(self.r.search("buffalo from", tips=True), [(TOOTH, "Buffalo Tooth")])
        self.assertEqual(self.r.search("dust water", tips=True), [("a:crystal:0", "Crystal")])

    def test_names(self):
        self.assertEqual(len(self.r.makes("ore:ingotCopper")), 6)
        self.assertEqual(self.r.resolve("iron ingot"), IRON)
        self.assertEqual(self.r.resolve("Water"), "water")
        self.assertEqual(self.r.resolve("Sword"), "a:sword:0")  # two variants of one id
        self.assertEqual(len(self.r.makes("a:sword:0{level:2}")), 1)
        self.assertEqual(len(self.r.makes("a:sword:0{level:1}")), 0)

    def test_tree(self):
        text = self.r.tree(COPPER, 2)
        self.assertIn("2x a:copper:0 (Copper Ingot)  <- 2 runs of furnace", text)
        self.assertIn("2x a:ore:0 (Copper Ore)  from the world, Overworld: a:ore:0", text)  # not the ore of the Moon, and not one that is nowhere
        self.assertIn("a:lost_ore:0 (Lost Copper Ore)  perhaps from the world", self.r.tree("a:lost_ore:0"))
        self.assertIn("a:lost_ore:0 (Lost Copper Ore)  from the world", self.old_with_stations.tree("a:lost_ore:0"))
        self.assertIn("from mob Buffalo (Totemic): 0-2, 50%", self.r.tree(TOOTH))
        self.assertIn("4 runs of washer, chance 25%", self.r.tree("a:slag:0", stock={"a:crystal": 9, "a:furnace": 1}))
        for only_a_list in ("a:candle:0", "a:blueprint:0"):
            self.assertNotIn("runs of", self.r.tree(only_a_list))
        self.assertIn("2x a:copper:0 (Copper Ingot) from stock", self.old.tree(COPPER, 2, {"Copper Ingot": 5}))

    def test_a_few_blocks_of_a_building_are_no_source_to_plan_with(self):
        block = {"source": "world", "block": "a:x:0", "dimension": 0, "in": "Overworld", "y": [54, 59], "best_y": 56,
                 "percent": 0.01}
        self.assertGreater(self.r._hard(block, ["a:x:0", 1]), 10 * self.r._hard({**block, "percent": 0.1}, ["a:x:0", 1]))

    def test_command(self):
        folder = pathlib.Path(self.place.name) / "command"
        write(folder)
        (folder / "recipes.py").write_text((ROOT / "sdk" / "recipes.py").read_text())

        def run(*words):
            return subprocess.run([sys.executable, str(folder / "recipes.py"), *words], capture_output=True, text=True, check=True).stdout
        self.assertIn("Information: Smelt it.\n[crafting]", run("makes", COPPER))
        self.assertIn("Buffalo (Totemic)", run("makes", TOOTH))
        self.assertIn("Buffalo (Totemic)", run("ways", "Buffalo", "Tooth"))
        self.assertIn(TOOTH, run("tips", "from", "a", "buffalo"))
        self.assertIn("nothing for this id", run("makes", "a:nothing"))
        wrong = subprocess.run([sys.executable, str(folder / "recipes.py"), "makes", "bronze"], capture_output=True, text=True)
        self.assertEqual((wrong.returncode, "Traceback" in wrong.stderr, "c:bronze:0" in wrong.stderr), (1, False, True))


if __name__ == "__main__":
    unittest.main()
