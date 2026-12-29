"""The recipe index made from an export of Just Enough Items (harness/import_jei.py). No Minecraft.

    python3 tests/campaign/test_import_jei.py            # small made-up pages
    python3 tests/campaign/test_import_jei.py FOLDER     # also looks through a finished index of Divine Journey 2, such as packs/divine-journey-2/generated

The second part is the systematic look for what the export says in a wrong way: a result that is the same in nearly every recipe of a kind, a result that is also an
input, a result that is the machine. What is right all the same is in the lists below, each with its reason. A new export that adds such a case fails here.
"""
import collections
import json
import pathlib
import re
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path[:0] = [str(ROOT / "harness"), str(ROOT / "sdk")]

import import_jei
from import_jei import Importer, Scripts, base
from pack import Pack

INDEX: pathlib.Path | None = None


def page(uid, *slots, **more):
    """A recipe of the export. A slot is (side, x, y, what) or (side, x, y, what, tips); what is a text or the number of a list."""
    made = []
    for side, x, y, what, *tips in slots:
        s = {"i": len(made), **({"out": True} if side == "out" else {}), "at": [x, y], ("list" if isinstance(what, int) else "is"): what}
        made.append(s | ({"tip": tips[0]} if tips else {}))
    return {"c": uid, "slots": made, **more}


LISTS = [["fluid 1000 pyrotheum", "fluid 1000 lava"], ['1x mekanism:gastank:0{tier:0,mekData:{stored:{gasName:"oxygen"}}}', "1x minecraft:flint:0"],
         ['1x bloodmagic:blood_orb:0{orb:"bloodmagic:weak"}', '1x bloodmagic:blood_orb:0{orb:"bloodmagic:master"}'],
         ['1x a:tank:0{f:"water"}', '1x a:tank:0{f:"lava"}'], [f"1x a:log:{i}" for i in range(60)], ["1x a:ingot:0", "1x a:ingot:1"],
         [f"fluid 1000 f{i}" for i in range(30)], ['1x a:stairs:0{display:{Lore:["Turn"]}}', '1x a:chest:0{display:{Lore:["Turn most"]}}', "1x a:pipe:0"]]
ITEMS = [{"id": "a:ingot:0", "name": "Ingot", "ores": ["ingotA"], "tip": ["Burns for 67 ticks in a furnace"]}, {"id": "a:ingot:1", "name": "Ingot", "ores": ["ingotA"]},
         {"id": 'a:drill:0{Energy:5}', "name": "Drill"}, {"id": 'a:upgrade:1{"b:speed":{level:1}}', "name": "Upgrade"},
         {"id": 'a:upgrade:1{"b:jump":{level:1}}', "name": "Upgrade"}, {"id": "a:deleted:0", "name": "Deleted"},
         {"id": "a:gem:0", "name": "Gem", "tip": ["Holds %s will"]}, {"id": "a:shy:3", "name": "Shy"}, {"type": "FluidStack", "id": "lava", "name": "Lava"}]


class PagesTest(unittest.TestCase):
    """One page after the other, through convert()."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dump = pathlib.Path(self.tmp.name)
        self.write("jei_lists.jsonl", LISTS)
        self.write("jei_categories.jsonl", [])
        self.write("jei_ingredients.jsonl", ITEMS)
        self.jei = Importer(self.dump, {"dj2.where": "\u00a7r\u00a7bIn the Nether"}, {"minecraft:redstone:0": 64000})

    def write(self, name, rows):
        (self.dump / name).write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    def convert(self, uid, *slots, **more):
        made = self.jei.convert(page(uid, *slots, **more), "k")
        return made and {k: v for k, v in made.items() if k != "kind"}

    def test_fuel_upgrades_and_structure_are_no_results(self):
        self.assertEqual(self.convert("tconstruct.smeltery", ("out", 115, 6, "fluid 144 iron", ["1 Ingots", "Hold Shift for buckets"]), ("out", 72, 38, 0, ["1000 mb"]),
                                      ("in", 27, 20, "1x a:plate:0"), text=["350\u00b0C"]),
                         {"in": ["1x a:plate:0"], "needs": [["1000 pyrotheum", "1000 lava"]], "fluids_out": ["144 iron"], "note": "1 Ingots; 350\u00b0C"})
        self.assertEqual(self.convert("aether_legacy.enchantment", ("out", 30, 11, "1x a:dart:0"), ("out", 30, 47, "1x a:shard:0"), ("in", 90, 29, "1x a:dart:2")),
                         {"in": ["1x a:dart:0"], "needs": ["1x a:shard:0"], "out": ["1x a:dart:2"]})
        self.assertEqual(self.convert("evilcraft:bloodInfuser", ("in", 6, 6, "fluid 500 blood"), ("in", 41, 27, "1x a:book:0"), ("out", 41, 7, "1x evilcraft:promise:1"),
                                      ("out", 95, 27, "1x a:blook:0")),
                         {"in": ["1x a:book:0"], "fluids_in": ["500 blood"], "needs": ["1x evilcraft:promise:1"], "out": ["1x a:blook:0"]})
        self.assertEqual(self.convert("botania.terrestrialAgglomeration", ("in", 57, 0, "1x a:mana:0"), ("out", 77, 36, "1x a:mana:4"), ("out", 77, 63, "1x a:plate:0"),
                                      ("out", 77, 79, "1x a:rock:0"), ("out", 45, 95, "1x a:rock:0")),
                         {"in": ["1x a:mana:0"], "needs": ["1x a:plate:0", "2x a:rock:0"], "out": ["1x a:mana:4"]})
        self.assertEqual(self.convert("ie.alloysmelter", ("in", 29, 3, "1x a:copper:0"), ("out", 57, 3, "1x a:zinc:0"), ("out", 111, 21, "2x a:brass:0")),
                         {"in": ["1x a:copper:0", "1x a:zinc:0"], "out": ["2x a:brass:0"]})
        self.assertEqual(self.convert("ie.metalPress", ("in", 20, 3, "1x a:copper:0"), ("in", 71, 0, "1x a:mold:0"), ("out", 102, 3, "1x a:plate:0")),
                         {"in": ["1x a:copper:0"], "needs": ["1x a:mold:0"], "out": ["1x a:plate:0"]})
        self.assertEqual(self.convert("jei.brew",("out", 55, 2, "1x a:root:0"), text=["Weakness"]), {"in": ["1x a:root:0"], "note": "Weakness"})

    def test_a_tank_is_one_way_to_give_the_gas(self):
        self.assertEqual(self.convert("mekanism.purificationchamber", ("in", 33, 21, "GasStack 200 Oxygen [gas:oxygen]"), ("in", 27, 0, "1x a:ore:0"), ("out", 87, 18, "3x a:clump:0"),
                                      ("out", 27, 36, 1)),
                         {"in": ["1x a:ore:0"], "needs": ["200 Oxygen"], "out": ["3x a:clump:0"], "note": "the gas can also come from mekanism:gastank:0 or minecraft:flint:0"})

    def test_the_word_output_on_an_input(self):
        self.assertEqual(self.convert("thermalexpansion.sawmill_tapper", ("in", 141, 1, "fluid 10 resin", ["Output"]), ("in", 42, 14, "1x a:log:1"), ("out", 105, 14, "6x a:plank:1")),
                         {"in": ["1x a:log:1"], "out": ["6x a:plank:1"], "fluids_out": ["10 resin"]})

    def test_what_the_recipe_names_nowhere(self):
        """A newer export says it for each slot, see jei_dump.py."""
        slots = page("x.mill", ("in", 0, 0, "1x a:ore:0"), ("out", 9, 9, "1x a:dust:0"), ("out", 9, 30, "1x a:fuel:0"))
        slots["slots"][2]["side"] = "none"
        self.assertEqual(self.jei.convert(slots, "k"), {"kind": "k", "in": ["1x a:ore:0"], "needs": ["1x a:fuel:0"], "out": ["1x a:dust:0"]})
        vein = page("requious.excavator", ("out", 36, 0, "90x a:ore:0"), ("out", 54, 0, "10x a:sand:*"))  # the blocks of a vein stay together
        vein["slots"][1]["side"] = "none"
        self.assertEqual(self.jei.convert(vein, "k"), {"kind": "k", "out": ["1x a:ore:0", "1x a:sand:*"], "chance": [90, 10]})
        rock = page("alchemistry.dissolver", ("in", 90, 2, "1x a:rock:0"), ("out", 45, 45, "0x minecraft:air:0", ["90.00%"]), ("out", 45, 63, "1x a:c:1", ["10.00%"]))
        rock["slots"][1]["side"] = "none"
        self.assertEqual(self.jei.convert(rock, "k"), {"kind": "k", "in": ["1x a:rock:0"], "out": ["1x a:c:1"], "chance": [10], "note": "90% nothing"})

    def test_pyrolysis_makes_the_creosote(self):
        self.assertEqual(self.convert("thermalexpansion.furnace_pyrolysis", ("in", 42, 14, "1x a:coal:0"), ("in", 141, 1, "fluid 250 creosote"), ("out", 105, 23, "1x a:coke:0")),
                         {"in": ["1x a:coal:0"], "out": ["1x a:coke:0"], "fluids_out": ["250 creosote"]})

    def test_a_page_with_an_empty_input_is_no_recipe(self):
        self.assertIsNone(self.convert("thermalexpansion.pulverizer", ("out", 105, 14, "3x minecraft:diamond:0"), hover=["Energy: 6,000 RF"]))
        self.assertIsNone(self.convert("bioreactor_accepted_items", ("out", 57, 1, "fluid 80 biofuel"), text=["Efficiency"]))
        self.assertIsNotNone(self.convert("infinityPowder", ("out", 85, 20, "1x a:grains:0")))

    def test_the_sag_mill_does_not_need_a_ball(self):
        made = self.convert("SagMill", ("in", 100, 55, "EnergyIngredient 3600 3,600 \u00b5I [enderio:energy]"), ("in", 45, 8, "1x a:ore:0"), ("out", 14, 55, "2x a:gem:0"),
                            ("out", 35, 55, "1x a:gem:0", ["Chance: 50% (modified by grinding ball)"]), ("in", 87, 19, "1x a:ball:0", ["SAG Mill Grinding Ball", "Main Output 120%"]))
        self.assertEqual((made["in"], made["needs"], made["chance"]), (["1x a:ore:0"], ["3600 \u00b5I"], [100, 50]))
        self.assertIn("enderiomachines_grinding_ball", made["note"])

    def test_chances_go_to_their_result(self):
        two = ("in", 0, 0, "1x a:ore:0"), ("out", 100, 46, "1x a:dust:0"), ("out", 118, 46, "1x a:dust:1")
        self.assertEqual(self.convert("ie.crusher", *two, text=["10%"]), {"in": ["1x a:ore:0"], "out": ["1x a:dust:0", "1x a:dust:1"], "chance": [100, 10]})
        self.assertEqual(self.convert("appliedenergistics2.grinder", *two, text=["90%", "0%"])["chance"], [100, 90])
        self.assertEqual(self.convert("appliedenergistics2.grinder", *two[:2], text=["0%"]), {"in": ["1x a:ore:0"], "out": ["1x a:dust:0"]})
        self.assertEqual(self.convert("mekanism.precisionsawmill", *two, text=["100%"]), {"in": ["1x a:ore:0"], "out": ["1x a:dust:0", "1x a:dust:1"]})
        self.assertEqual(self.convert("agricraft.mutation", ("in", 24, 39, "1x a:seed:0"), ("in", 55, 65, "1x a:dirt:0"), ("out", 55, 39, "1x a:seed:1"), text=["50%"]),
                         {"in": ["1x a:seed:0"], "needs": ["1x a:dirt:0"], "out": ["1x a:seed:1"], "chance": [50]})

    def test_the_rows_of_the_dissolver(self):
        slots = ("in", 95, 7, "1x a:rock:0"), ("out", 45, 45, "1x a:c:1"), ("out", 63, 45, "2x a:c:2"), ("out", 45, 63, "1x a:c:3"), ("out", 45, 81, "1x a:c:4")
        self.assertEqual(self.convert("alchemistry.dissolver", *slots, text=["30.00%", "50.00%", "20.00%", "Rolls: 1"])["chance"], [30, 30, 50, 20])
        self.assertEqual(self.convert("alchemistry.dissolver", *slots, text=["33.30%", "Rolls: 1"])["chance"], [33.3] * 4)
        unknown = self.convert("alchemistry.dissolver", *slots, text=["40.00%", "20.00%", "Rolls: 1"])  # one of them is there twice
        self.assertNotIn("chance", unknown)
        self.assertEqual(unknown["note"], "chances of these results, not known which is which: 40%, 20%; Rolls: 1")
        known = self.convert("alchemistry.dissolver", *slots, ("out", 45, 99, "1x a:c:5"), text=["40.00%", "20.00%", "Type: Relative"])  # the rows add up to 100
        self.assertEqual(known["chance"], [40, 40, 20, 20, 20])
        self.assertNotIn("chance", self.convert("alchemistry.dissolver", *slots, text=["45.00%", "10.00%", "Type: Relative"]))  # 45, 45, 10 or 45, 10, 45

    def test_a_row_of_the_dissolver_can_be_nothing(self):
        cobblestone = ("in", 90, 2, "1x a:rock:0"), ("out", 45, 45, "0x minecraft:air:0"), ("out", 45, 63, "1x a:c:1"), ("out", 45, 81, "1x a:c:2")
        self.assertEqual(self.convert("alchemistry.dissolver", *cobblestone, text=["90.00%", "5.00%", "Type: Relative", "Rolls: 1"]),
                         {"in": ["1x a:rock:0"], "out": ["1x a:c:1", "1x a:c:2"], "chance": [5, 5], "note": "90% nothing; Type: Relative; Rolls: 1"})
        self.assertNotIn("chance", self.convert("alchemistry.dissolver", *cobblestone, text=["90.00%", "5.00%", "Type: Absolute"]))
        self.assertEqual(import_jei.rows_of_100([33.33, 33.34], 3), None)
        self.assertEqual(import_jei.rows_of_100([50.0, 10.0], 6), [50, 10, 10, 10, 10, 10])

    def test_casting_table_or_basin(self):
        """The table comes first, and the first whole block without a cast is the first recipe of the basin."""
        cast = lambda mb, *more, **text: page("tconstruct.casting_table", ("in", 22, 10, f"fluid {mb} iron"), ("in", 64, 15, f"fluid {mb} iron"), *more, **text)  # noqa: E731
        made = ("out", 113, 24, "1x a:thing:0")
        recipes = [cast(144, ("in", 58, 25, "1x a:cast:0"), made), cast(1296, ("in", 58, 25, "1x a:gem:0"), made), page("x"), cast(1296, made, text=["29 s"]), cast(18, ("in", 58, 25, "1x a:rock:0"), made)]
        self.jei.table_or_basin(recipes)
        self.assertEqual([r.get("text") for r in recipes], [["on a Casting Table"], ["on a Casting Table"], None, ["in a Casting Basin", "29 s"], ["in a Casting Basin"]])
        self.jei.table_or_basin(recipes)  # a newer export has the words already
        self.assertEqual(recipes[0]["text"], ["on a Casting Table"])

    def test_a_generator_burns_its_lava(self):
        self.assertEqual(self.convert("xu2_machine_extrautils2:generator_redstone", ("out", 1, -2, "fluid 50 lava"), ("in", 22, 4, "1x minecraft:redstone:0"), text=["20,000RF 6.25s 160RF/T"]),
                         {"in": ["1x minecraft:redstone:0"], "fluids_in": ["50 lava"], "note": "20,000RF 6.25s 160RF/T"})

    def test_a_tank_with_every_fluid(self):
        tank = lambda fluids: self.convert("thermalexpansion.transposer_extract", ("out", 103, 1, fluids), ("in", 30, 10, "1x a:tank:0"), ("out", 30, 41, "1x a:tank:0"))  # noqa: E731
        self.assertEqual(tank(6)["note"], "the container must already hold this fluid")
        self.assertNotIn("note", tank(0))

    def test_the_crusher_with_results_in_any_order(self):
        wool = page(import_jei.CRUSHER, ("in", 0, 4, "1x minecraft:wool:0"), ("out", 1, 1, "1x minecraft:dye:15"), ("out", 1, 1, "3x minecraft:string:0"), text=["4,000RF 10s", "5%"])
        self.assertNotIn("chance", self.jei.convert(wool, "k"))
        self.jei.crusher_extra([wool])
        self.assertEqual(self.jei.convert(wool, "k")["chance"], [5, 100])

    def test_a_text_says_its_slot(self):
        self.assertEqual(self.convert("x", ("in", 8, 0, "1x a:clock:0", ["Doesn't get consumed."]), ("out", 92, 0, "4x a:pearl:0"))["note"], "Doesn't get consumed. (in: 1x a:clock:0)")
        self.assertEqual(self.convert("x", ("in", 8, 0, "fluid 200 potion", ["Speed"]), ("out", 92, 0, "fluid 150 potion", ["Speed II"]))["note"],
                         "Speed (in: 200 potion); Speed II (out: 150 potion)")

    def test_the_number_after_average_stays(self):
        self.assertIn("Average:; 4800mb", self.convert("EXTRACTOR_RECIPE", ("out", 57, 1, "fluid 3 latex"), ("in", 0, 16, "1x a:log:0"), text=["Production:", "3mb/5ticks", "Average:", "4800mb"])["note"])

    def test_long_lists_are_whole(self):
        self.assertEqual(len(self.convert("x", ("in", 0, 0, 4), ("out", 9, 9, "1x a:plank:0"))["in"][0]), 60)

    def test_tags_that_tell_something_stay(self):
        self.assertEqual(self.convert("x", ("in", 0, 0, 2), ("in", 9, 0, 3), ("in", 18, 0, 5), ("out", 9, 9, "1x a:b:0"))["in"], [LISTS[2], "1x a:tank:0", "1x ore:ingotA"])

    def test_amounts_first_and_names_of_dimensions(self):
        self.assertEqual(self.convert("requious.enervation_dynamo", ("out", 37, 1, "Energy Energy [energy]"), ("in", 0, 0, "1x minecraft:redstone:0")),
                         {"in": ["1x minecraft:redstone:0"], "gives": ["64000 RF"]})
        self.assertEqual(self.convert("x", ("in", 0, 0, "HybridFluid 8000 Life Essence [fluid:lifeessence]"), ("in", 1, 1, "AspectList Cognitio [cognitio]"), ("out", 9, 9, "1x a:b:0")),
                         {"fluids_in": ["8000 lifeessence"], "needs": ["essentia cognitio"], "out": ["1x a:b:0"]})
        self.assertEqual(self.convert("x", ("out", 9, 9, "1x a:b:0"), text=["Location: DIM51"])["note"], "Location: Dreadlands")

    def test_the_amounts_come_from_jei_pages(self):
        jei = Importer(self.dump, amounts=lambda r: r | {"needs": ["500 heat"]} if r.get("needs") == ["MekHeat Heat"] else r)
        self.assertEqual(jei.convert(page("x", ("in", 0, 0, "MekHeat Heat [mekheat]"), ("out", 9, 9, "1x a:b:0")), "k")["needs"], ["500 heat"])

    def test_the_pages_of_the_pack(self):
        raw = json.dumps(page("requious.configure", ("out", 0, 0, "1x a:wrench:0"), ("in", 36, 0, '1x a:cable:16{display:{Lore:["dj2.where"]}}')))
        self.assertEqual(self.jei.convert(json.loads(self.jei.translate(raw)), "k"),
                         {"kind": "k", "in": ["1x a:wrench:0", "1x a:cable:16"], "note": "In the Nether (in: 1x a:cable:16)"})
        self.assertEqual(self.convert("requious.configure", ("out", 0, 0, "1x a:wrench:0"), ("in", 36, 0, 7))["note"],  # each option has its own text
                         "a:stairs:0: Turn, a:chest:0: Turn most (in: 1x a:stairs:0 or 2 more)")
        self.assertEqual(self.convert("requious.excavator", ("in", 0, 0, '1x immersiveengineering:coresample:0{display:{Lore:["In the Nether","Rare"],Name:"\u00a7r\u00a7cGold"},mineral:"Gold"}'),
                                      ("out", 36, 0, "90x a:ore:0"), ("out", 54, 0, "10x a:sand:0")),
                         {"out": ["1x a:ore:0", "1x a:sand:0"], "chance": [90, 10], "note": "Gold; In the Nether; Rare"})
        self.assertEqual(self.convert("requious.roots_block_conversion", ("in", 0, 0, "1x a:bush:0"), ("in", 36, 0, '1x thaumcraft:barrier:0{display:{Name:"No catalyst"}}'), ("out", 72, 0, "3x a:dye:3")),
                         {"in": ["1x a:bush:0"], "out": ["3x a:dye:3"], "note": "No catalyst"})


ORDER = """def hide = mods.jei.category.&hideCategory
hide('a.disabled')
/// a comment
hide('roots.block_break') // duplicate of jeresources.worldgen
mods.jei.category.setOrder([
    'minecraft.crafting',
    'x.mill', // two
])
"""
CATALYSTS = """def add(id, stacks) {
    mods.jei.catalyst.add(id, stacks)
}
remove('minecraft.crafting', item('a:uncrafting'))
def both(stacks) {
    add('x.mill', stacks)
    add('x.fuel', stacks)
}
both([item('a:mill', 4), item('a:machine').withNbt(['Type': 'a:big'])]) // more
add('x.oven', item('a:brick', 1) * 27)
add('minecraft.crafting', [
    item('a:not_read')
])
"""
CATEGORIES = [{"uid": "minecraft.crafting", "title": "Crafting", "mod": "Minecraft", "machines": ["minecraft:crafting_table:0", "a:uncrafting:0"], "recipes": 0},
              {"uid": "x.mill", "title": "Mill", "mod": "A", "machines": ["a:mill:0"], "recipes": 2}, {"uid": "a.disabled", "title": "Disabled", "mod": "A", "machines": [], "recipes": 1},
              {"uid": "roots.block_break", "title": "Block Breaking", "mod": "Roots", "machines": [], "recipes": 1},
              {"uid": "x.oven", "title": "Oven", "mod": "A", "machines": ["a:oven:0"], "recipes": 1}, {"uid": "jei.information", "title": "Information", "mod": "JEI", "machines": [], "recipes": 4},
              {"uid": "minecraft.fuel", "title": "Fuel", "mod": "Minecraft", "machines": [], "recipes": 1},
              {"uid": "thaumcraft.salis_mundus", "title": "Salis", "mod": "Thaumcraft", "machines": [], "recipes": 1}]


class RunTest(unittest.TestCase):
    """A whole import of a made-up pack."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        folder = pathlib.Path(self.tmp.name)
        self.pack = Pack("divine-journey-2")
        self.pack.server, self.pack.folder, self.pack.recipes, self.pack.lang = folder / "server", folder / "pack", folder / "index", folder / "lang"
        self.dump = folder / "dump"
        jei = self.pack.server / "groovy/postInit/modspecific/jei"
        for d in (self.dump, jei, self.pack.folder, self.pack.server / "config/jei", self.pack.server / "scripts/ModSpecific"):
            d.mkdir(parents=True)
        (jei / "CategoryOrder.groovy").write_text(ORDER)
        (jei / "CategoryCatalysts.groovy").write_text(CATALYSTS)
        (jei / "CustomCategories.groovy").write_text("mods.jei.description.remove(item('a:deleted'))\n")
        (self.pack.server / "config/jei/itemBlacklist.cfg").write_text("advanced {\n    S:itemBlacklist <\n        a:shy:3\n     >\n}\n")
        (self.pack.server / "scripts/ModSpecific/BloodMagic.zs").write_text('<a:gem:0>.addTooltip(I18n.format("dj2.gem", "16,384"));\n')
        info = lambda what, text: page("jei.information", ("out", 71, 0, what), text=[text])  # noqa: E731
        rows = {"jei_lists.jsonl": LISTS, "jei_categories.jsonl": CATEGORIES, "jei_ingredients.jsonl": ITEMS, "jei_recipes.jsonl": [
            page("x.mill", ("in", 0, 0, "1x a:ore:0"), ("out", 9, 9, "1x a:dust:0")), page("x.mill", ("in", 0, 0, "1x a:ore:0"), ("out", 9, 9, "1x a:dust:0")),
            page("a.disabled", ("in", 0, 0, "1x a:ore:0"), ("out", 9, 9, "1x a:gem:0")), page("roots.block_break", ("in", 0, 0, "1x a:grass:0"), ("out", 9, 9, "1x a:spore:0")),
            page("thaumcraft.salis_mundus", ("in", 0, 0, "1x a:shelf:0"), ("out", 9, 9, "1x a:book:0")),
            page("x.oven", ("in", 0, 0, "1x a:clay:0"), ("out", 9, 9, "1x a:brick:0")), page("minecraft.fuel", ("in", 0, 16, 5), text=["Smelts 0.34 items"]),
            info("1x a:drill:0", "Digs."), info('1x a:upgrade:1{"b:speed":{level:1}}', "Runs."), info("1x a:deleted:0", "An old recipe."), info("fluid 1 lava", "Hot.")]}
        for name, lines in rows.items():
            (self.dump / name).write_text("".join(json.dumps(r) + "\n" for r in lines), encoding="utf-8")

    def index(self, pages=None):
        nothing = {"recipes": [], "kinds": {}, "sources": []}
        with mock.patch.object(import_jei, "extra_pages", lambda pack: nothing | (pages or {})):
            self.result = import_jei.run(self.pack, self.dump)
        read = lambda name: [json.loads(line) for line in (self.pack.recipes / name).read_text().splitlines()]  # noqa: E731
        return read("recipes.jsonl"), {x["id"]: x for x in read("items.jsonl")}, json.loads((self.pack.recipes / "kinds.json").read_text()), read("sources.jsonl")

    def test_without_other_pages(self):
        recipes, items, kinds, sources = self.index()
        self.assertEqual({r["kind"] for r in recipes}, {"x_mill", "x_oven", "roots_block_break"})
        self.assertEqual(sources, [])
        self.assertEqual(self.result["left out"], {"Information": 4, "Fuel": 1, "Salis": 1})
        self.assertEqual(self.result["hidden by the pack"], {"Disabled": 1})
        self.assertEqual(kinds["crafting"]["machines"], ["minecraft:crafting_table:0"])
        self.assertEqual(kinds["x_mill"], {"title": "Mill", "mod": "A", "machines": ["a:mill:0", "a:mill:4", 'a:machine:0{Type:"a:big"}'], "recipes": 1, "tab": 1})
        self.assertEqual(kinds["x_oven"]["structure"], ["27x a:brick:1"])
        self.assertEqual([items[i].get("burn_ticks") for i in ("a:ingot:0", "a:ingot:1")], [67, 68])  # the tooltip is exact, the page is rounded
        self.assertEqual({i: x["info"] for i, x in items.items() if "info" in x}, {'a:drill:0{Energy:5}': "Digs.", 'a:upgrade:1{"b:speed":{level:1}}': "Runs."})
        self.assertEqual(items["a:gem:0"]["tip"], ["Holds 16,384 will"])
        self.assertEqual([i for i, x in items.items() if "hidden" in x], ["a:shy:3"])
        self.assertIn("Hot.", (self.pack.recipes / "fluids.jsonl").read_text())

    def test_with_other_pages(self):
        world = {"source": "world", "block": "a:grass:0", "drops": [["a:spore:0", 0.1, 0.1, 0.1, 0.1]]}
        mob = {"source": "mob", "mob": "Zombie", "drops": [["a:flesh:0", 0, 2, 100, ""]]}
        (self.dump / "jei_sources.jsonl").write_text(json.dumps(mob) + "\n")
        recipes, _, kinds, sources = self.index({"recipes": [{"kind": "thrown_in_fluid", "in": ["1x a:b:0"], "fluids_in": ["1000 water"], "out": ["1x a:c:0"]}],
                                                 "kinds": {"thrown_in_fluid": {"title": "Throwing In Fluid", "mod": "jetif", "machines": []}}, "sources": [world]})
        self.assertEqual({r["kind"] for r in recipes}, {"x_mill", "x_oven", "thrown_in_fluid"})  # the drops of grass are on the page of the world now
        self.assertEqual(kinds["thrown_in_fluid"]["recipes"], 1)
        self.assertEqual(sources, [world, mob])


class ScriptsTest(unittest.TestCase):
    def test_a_pack_without_scripts(self):
        s = Scripts(pathlib.Path("/nowhere"))
        self.assertEqual((s.hidden, s.order, s.no_information, s.machines_of("a", ["b"])), (set(), {}, [], ["b"]))
        self.assertEqual((import_jei.numbers(pathlib.Path("/nowhere")), import_jei.blacklist(pathlib.Path("/nowhere"))), ({}, set()))

    def test_ids_of_the_blacklist(self):
        for item, listed in (("a:b:0", "a:b"), ("a:b:7", "a:b:7"), ('a:b:0{x:"y",n:4}', 'a:b:{x:"y",n:4}'), ('a:b:1{id:"m:deer"}', "a:b:m:deer")):
            self.assertTrue(import_jei.in_blacklist(item, {listed}), item)
        for item, listed in (("a:b:1", "a:b:0"), ("a:bc:0", "a:b"), ('a:b:1{id:"m:deer"}', "a:b:m:cow")):
            self.assertFalse(import_jei.in_blacklist(item, {listed}), item)


# The same result in more than half of the recipes of a kind, and right.
SAME_RESULT = {
    "roots_terra_moss": "the moss that is scraped off", "ie_fermenter": "it makes ethanol", "bioreactor_accepted_items": "it makes biofuel",
    "protein_reactor_accepted_items": "it makes protein", "galacticraft_astro_miner": "one machine with more or less in it", "botania_pure_daisy": "living wood from every log",
    "thermalexpansion_crucible_lava": "that is what the upgrade is for", "enderio_soul_binder": "the empty vial comes back", "bewitchment_witches_oven": "ash is a by-product",
    "thermalexpansion_centrifuge_mobs": "experience", "thermalexpansion_transposer_extract": "containers that can hold every fluid", "thermalexpansion_sawmill_tapper": "resin",
    "thermalexpansion_furnace_pyrolysis": "creosote", "ie_squeezer": "it presses plant oil out of seeds", "mekanism_precision_sawmill": "sticks from every plank",
}
BY_PRODUCT = re.compile(r"^(thermalfoundation:material:(800|833|864|865|866)|minecraft:(gravel|sand|cobblestone|coal):\d|bewitchment:empty_jar:0|astralsorcery\.liquidstarlight|latex|[a-z_]*potion[a-z_]*|water)$")
# A result that is also an input or a need in more than a third of the recipes of a kind, and right.
SAME_AS_INPUT = {
    "brewing_stand": "potions", "chisel_chiseling": "variants of a block", "thermalexpansion_brewer": "potions", "thermalexpansion_refinery_potion": "potions",
    "thermalexpansion_centrifuge_mobs": "the morb comes back", "ie_mixer": "potions", "bloodmagic_salchemy_table": "potion flasks", "draconic_evolution_fusion": "upgrades of a tool",
    "mysticalagriculture_tinkering_table_jei": "upgrades of a tool", "agricraft_mutation": "seeds", "botania_brewery": "brews", "aether_legacy_enchantment": "repairs",
    "thermalexpansion_transposer_extract": "the container",
}
# Tables, altars and injectors that make the next better one, which can do their recipes too; compressed tables; the visited world; and the crafter of Roots.
MACHINE_IS_RESULT = {"crafting", "crafting_shapeless", "extendedcrafting_table_crafting_5x5", "extendedcrafting_table_crafting_7x7", "astralsorcery_altar_discovery", "astralsorcery_altar_attunement",
                     "astralsorcery_altar_constellation", "draconic_evolution_fusion", "requious_explore_world", "roots_fey_crafting"}


@unittest.skipUnless(len(sys.argv) > 1 and pathlib.Path(sys.argv[1], "recipes.jsonl").exists(), "no finished index given")
class IndexTest(unittest.TestCase):
    """A finished index of Divine Journey 2."""

    @classmethod
    def setUpClass(cls):
        read = lambda name: [json.loads(line) for line in (INDEX / name).read_text(encoding="utf-8").split("\n") if line]  # noqa: E731
        cls.recipes, cls.items, cls.sources = read("recipes.jsonl"), {x["id"]: x for x in read("items.jsonl")}, read("sources.jsonl")
        cls.kinds = json.loads((INDEX / "kinds.json").read_text(encoding="utf-8"))
        cls.of = collections.defaultdict(list)
        for r in cls.recipes:
            cls.of[r["kind"]].append(r)

    @staticmethod
    def names(r, *fields, tags=False):
        entries = [o for f in fields for e in r.get(f, []) for o in import_jei.as_options(e)]
        return {o if tags else base(o) for o in (re.sub(r"^\d+x? ", "", o) for o in entries)}

    def test_no_result_is_the_same_everywhere(self):
        for kind, recipes in self.of.items():
            count = collections.Counter(n for r in recipes for n in self.names(r, "out", "fluids_out", tags=True))  # the tag tells one potion from another
            for name, n in count.items() if len(recipes) >= 5 and kind not in SAME_RESULT else ():
                with self.subTest(kind=kind, name=name):  # all of them, not only the first
                    self.assertTrue(n <= len(recipes) / 2 or BY_PRODUCT.match(name), f"{n} of {len(recipes)}")

    def test_no_result_is_an_input(self):
        for kind, recipes in self.of.items():
            n = sum(bool(self.names(r, "out", "fluids_out") & self.names(r, "in", "fluids_in", "needs")) for r in recipes)
            with self.subTest(kind=kind):
                self.assertTrue(kind in SAME_AS_INPUT or len(recipes) < 3 or n <= len(recipes) / 3, f"{n} of {len(recipes)}")

    def test_no_result_is_the_machine(self):
        for kind, recipes in self.of.items():
            machines = {base(m) for m in self.kinds[kind]["machines"]}
            wrong = [r for r in recipes if machines & self.names(r, "out")]
            with self.subTest(kind=kind):
                self.assertTrue(not wrong or kind in MACHINE_IS_RESULT, f"{wrong[:1]}")

    def test_known_faults(self):
        lava = [r["kind"] for r in self.recipes if "lava" in self.names(r, "fluids_out")]
        self.assertNotIn("tconstruct_melting", lava)
        self.assertFalse([k for k in lava if k.startswith("xu2_")])
        self.assertIn(sum("not known which is which" in r.get("note", "") for r in self.of["alchemistry_dissolver"]), (0, 8))  # a newer export knows all of them
        self.assertEqual([r["chance"] for r in self.of["alchemistry_dissolver"] if r["in"] == ["1x ore:cobblestone"]], [[5, 5]])
        blood = [r for r in self.of["modularmachinery_recipes_mob_loot_fabricator"] if "2500 LP life essence" in r.get("gives", ())]
        self.assertEqual([r["needs"] for r in blood], [["500 LP life essence"]])
        self.assertNotIn("thaumcraft_salis_mundus", self.of)
        self.assertIn("thermalexpansion_crucible", lava)
        self.assertFalse([r for r in self.of["evilcraft_blood_infuser"] if "evilcraft:promise:" in str(r.get("out"))])
        self.assertFalse(Scripts(ROOT / "server-dj2/server/groovy").hidden & {uid for uid in import_jei.KINDS if import_jei.KINDS[uid] in self.of})
        for kind in ("thermalexpansion_insolator", "abyssalcraft_materialization", "roots_chrysopoeia", "bloodmagic_binding"):
            self.assertNotIn(kind, self.of)
        self.assertEqual(len(self.of["aether_legacy_enchantment"]), 84)
        for r in self.of["ie_alloysmelter"]:
            self.assertEqual((len(r["in"]), len(r["out"])), (2, 1), r)
        self.assertTrue(all(any("immersiveengineering:mold" in str(n) for n in r["needs"]) for r in self.of["ie_metal_press"]))

    def test_every_casting_recipe_says_where(self):
        """The recipes of the pack's scripts, which name the table or the basin (addTableRecipe, addBasinRecipe)."""
        where = collections.defaultdict(set)
        for r in self.of["tconstruct_casting"]:
            place = [p for p in import_jei.PLACE_OF_CASTING if p in r["note"]]
            self.assertEqual(len(place), 1, r)
            for name in self.names(r, "out"):
                where[name] |= set(place)
        for name in ("galacticraftplanets:item_basic_asteroids:0", "contenttweaker:titanium_nugget:0", "contenttweaker:cold_void_seed:0", "enderio:item_material:14", "enderio:item_material:15"):
            self.assertEqual(where[name], {"on a Casting Table"}, name)
        for name in ("galacticraftplanets:asteroids_block:7", "botania:storage:0", "botania:storage:1", "botania:storage:2", "bewitchment:coquina:0", "tconstruct:seared:0"):
            self.assertEqual(where[name], {"in a Casting Basin"}, name)

    def test_nothing_is_left_of_the_export(self):
        for r in self.recipes:
            text = json.dumps(r, ensure_ascii=False)
            self.assertNotRegex(text, r"dj2\.\w|\bDIM\d|GasStack|EnergyIngredient|HybridFluid|AspectList|MekHeat|MekLaser|LifeEssence |DemonWill", text[:200])
            self.assertEqual(len(r.get("chance", r.get("out", []))), len(r.get("out", [])), text[:200])
            self.assertGreater(len(r), 1)
        self.assertFalse([i for i, x in self.items.items() if "%s" in str(x.get("tip"))])
        self.assertEqual({r["kind"] for r in self.recipes} - set(self.kinds), set())
        self.assertEqual({k: v["recipes"] for k, v in self.kinds.items() if v["recipes"] != len(self.of[k])}, {})

    def test_information_and_burn_time(self):
        self.assertIn("info", self.items["appliedenergistics2:material:7"])
        for i in ("lightningcraft:guide:0", "lightningcraft:ingot:0", "lightningcraft:material:11"):
            self.assertNotIn("info", self.items[i])
        self.assertGreater(sum(i.startswith("enderio:item_dark_steel_upgrade") and "info" in x for i, x in self.items.items()), 40)
        self.assertEqual(self.items["minecraft:carpet:0"]["burn_ticks"], 67)

    def test_sources(self):
        self.assertTrue(any(s["source"] == "world" for s in self.sources))
        for s in self.sources:
            self.assertTrue(s.get("drops") is not None or s.get("items"), s)


if __name__ == "__main__":
    INDEX = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
    unittest.main(argv=sys.argv[:1])
