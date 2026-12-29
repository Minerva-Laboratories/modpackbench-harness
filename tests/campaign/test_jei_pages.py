"""The pages that harness/jei_pages.py reads from files of a pack, with small made-up files, and with the installed pack when it is there. No Minecraft.

    python3 tests/campaign/test_jei_pages.py
"""
import collections
import json
import pathlib
import sys
import tempfile
import types
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path[:0] = [str(ROOT / "harness")]

import jei_pages
from pack import Pack


def ore(block, dim, distrib, silk=False, **drops):
    return {"block": block, "dim": dim, "distrib": distrib, "silktouch": silk,
            "dropsList": [{"itemStack": i.replace("__", ":"), "fortunes": dict(zip("0123", f))} for i, f in drops.items()]}


UB = "undergroundbiomes:"
FACTS = {
    "dimensions": {"from": "x", "0": "Overworld", "-1": "The Nether"}, "no_block": {"from": "x", "ids": ["a:seed", "a:placer"]},
    "thrown_in_fluid": {"from": "x", "recipes": [
        {"in": ["1x a:dirty:0"], "fluids_in": ["1000 water"], "out": ["1x a:clean:0"], "chance": [35]},
        {"in": ["1x a:seed:0"], "fluids_in": ["1000 water"], "out": ["1x a:crystal:0"], "setting": "InWorldFluix"},
        {"in": ["1x a:seed:1"], "fluids_in": ["1000 water"], "out": ["1x a:crystal:1"], "setting": "InWorldPurification"}]},
    "biomes": {"from": "x", "minecraft:hell": "Hell", "minecraft:sky": "The End", "a:none": None}}
WORLD = [
    ore(UB + "igneous_stone_coal_ore:1", "Dim 0: overworld", "0,0.0;5,0.0;6,0.01;7,0.03;8,0.0;", True, a__coal__0=(1, 2, 3, 4)),
    ore(UB + "metamorphic_stone_coal_ore:2", "Dim 0: overworld", "0,0.0;6,0.0;7,0.02;8,0.02;9,0.0;", True, a__coal__0=(2, 2, 3, 4)),
    ore(UB + "igneous_stone:1", "Dim 0: overworld", "0,0.5;9,0.5;10,0.0;", True, undergroundbiomes__igneous_cobble__1=(1, 1, 1, 1)),
    ore(UB + "igneous_stone:2", "Dim 0: overworld", "0,0.25;1,0.0;", True, undergroundbiomes__igneous_cobble__2=(1, 1, 1, 1)),
    ore("a:rare", "Dim -1: the_nether", "0,0.0;3,0.00001;4,0.0;", a__gem__2=(0.01234, 0), minecraft__air__0=(1, 1, 1, 1)),
    ore("a:seed:0", "Dim 7: some_wood", "0,0.0;3,0.1;4,0.0;", a__rice__0=(1.4961, 1.5, 1.5, 1.5)),
    ore("a:placer:1", "Dim 0: overworld", "0,0.0;3,0.1;4,0.0;"),
    ore("a:never:0", "Dim 0: overworld", "0,0.0;")]
MACHINES = {
    "one": {"machine": "matrix", "recipeTime": 1, "requirements": [
        {"type": "item", "io-type": "input", "item": "a:crystal", "nbt": {"key": "aer"}}, {"type": "item", "io-type": "input", "item": "a:crystal", "nbt": {"key": "ordo"}},
        {"type": "item", "io-type": "input", "item": "ore:gem", "amount": 2}, {"type": "aspect", "io-type": "input", "aspect": "machina", "amount": 50},
        {"type": "aspect", "io-type": "input", "aspect": "ignis", "amount": 7}, {"type": "item", "io-type": "output", "item": "a:thing@3", "amount": 4}]},
    "two": {"machine": "caster", "recipeTime": 1, "requirements": [
        {"type": "item", "io-type": "input", "item": "a:dust@5"}, {"type": "mekheat", "io-type": "input", "temperatureRequiredMin": 500},
        {"type": "item", "io-type": "output", "item": "a:ingot"}]},
    "three": {"machine": "caster", "recipeTime": 1, "requirements": [
        {"type": "item", "io-type": "input", "item": "a:dust@6"}, {"type": "mekheat", "io-type": "input", "temperatureRequiredMin": 900},
        {"type": "item", "io-type": "output", "item": "a:ingot"}]},
    "four": {"machine": "loot", "recipeTime": 1, "requirements": [
        {"type": "meklaser", "io-type": "input", "energy": 2560000}, {"type": "lifeessence", "io-type": "output", "essenceamount": 2500},
        {"type": "will", "io-type": "output", "willtype": "raw", "willamount": 100, "min": 0}, {"type": "will", "io-type": "output", "willtype": "vengeful", "willamount": 20, "min": 0}]},
    "five": {"machine": "shard", "recipeTime": 1, "requirements": [
        {"type": "lifeessence", "io-type": "input", "essenceamount": 500}, {"type": "lifeessence", "io-type": "output", "essenceamount": 2500}]}}
DRILL = [
    {"item": "a:coal_ore", "color": 15, "rarity": [{"whitelist": "", "blacklist": "minecraft:hell, minecraft:sky", "depth_min": 5, "depth_max": 132, "weight": 20},
                                                 {"whitelist": "minecraft:hell, a:none", "blacklist": "", "depth_min": 0, "depth_max": 255, "weight": 2}]},
    {"item": "oreTin", "color": 8, "rarity": [{"whitelist": "", "blacklist": "", "depth_min": 1, "depth_max": 9, "weight": 3}]},
    {"item": "oreTin", "color": 9, "rarity": [{"whitelist": "", "blacklist": "", "depth_min": 0, "depth_max": 99, "weight": 1}]}]
ALTAR = """
def addSword(def entry, double mult, boolean hasJei = true) {
    if (hasJei && entry instanceof ItemStack) addJei(upgrade, entry)
}
addJei(addSword(item('a:reaper').withNbt(['souls': 1024]), 2.2, false), item('a:reaper').withNbt(['souls': 1024]), { I18n.translateToLocal('dj2.jei.bewitchment.entry.reaper') })
addSword(item('a:athame'), 1.3) // sharp (very)
addJei(addWand(s -> s.getBlockState().getBlock() instanceof some.Rod, 1.5), [item('a:rod'), item('a:rod', 1)])
addPentacle(item('a:heart', 5), 10)
// addPentacle(item('a:never', 5), 33)
addJei(addCup(s -> s.getTileEntity() instanceof Pot && !s.isEmpty(), 1.1, 1), item('a:pot:*').withNbt(['x': 1]))
addCup(item('a:jar'), 3, 0)
"""
STABILITY = """
def add(Block block, float stabilityValue) {
}
MatrixStabilityStorage.ENTRIES << new MatrixStabilityStorage.Entry(block('a:skull'), 0.1, 0.0, [item('a:skull:*')])
add(block('a:candle'), 0.5)
add(block('a:pedestal'), 0.0, 0.1)
"""
LIGHTNING = """
LightningConversionRecipe.RECIPES << new LightningConversionRecipe([item('a:mana', 2), item('a:gold')], item('a:electric', 11))
"""
CATEGORIES = """
def altars = [item('a:altar'), item('a:dark_altar')]
    .id(AltarUpgradeCategory.UID)
    .catalyst(altars)
mods.jei.description.remove(item('a:electric', 11))
    .id(LightningCategory.UID)
    .catalyst(item('a:club'), item('a:grenade'))
    .id(MatrixStabilizerCategory.UID)
    .catalyst(item('a:matrix'))
"""
LANG = """# a comment = not a text
jei.category.divine_journey_2.altar_upgrades.name=Altar Upgrades
jei.category.divine_journey_2.matrix_stability.name=Stabilizers
jei.category.divine_journey_2.lightning.name=Lightning Conversion
dj2.jei.bewitchment.type.sword=Sword
dj2.jei.bewitchment.type.wand=Wand
dj2.jei.bewitchment.type.pentacle=Pentacle
dj2.jei.bewitchment.type.cup=Cup
dj2.jei.bewitchment.nothing=Does nothing
dj2.jei.bewitchment.sword=Multiplies \u00a75Power\u00a7r by %s\u00a7r
dj2.jei.bewitchment.wand=Base power by %s
dj2.jei.bewitchment.pentacle=Gain by %s
dj2.jei.bewitchment.cup_add=Gain by %s
dj2.jei.bewitchment.cup_times=Power by %s
dj2.jei.bewitchment.cup_both=Gain by %s and power by %s
dj2.jei.bewitchment.entry.reaper=Requires \u00a7c1024\u00a7r souls
dj2.jei.thaumcraft.matrix.base=In range.
dj2.jei.thaumcraft.matrix.increase=Up by %s.
dj2.jei.thaumcraft.matrix.decrease=Down by %s.
dj2.jei.lightningcraft.lightning.instruction=Strike them
"""
ENDERIO = """
    infinitypowder {
        # Which dimensions for enableInDimensions.
        B:enableInAllDimensions=false
        I:enableInDimensions <
            0
         >
        B:inWorldCraftingEnabled=true
        B:inWorldCraftingFireEnabled=true
        B:inWorldCraftingFireWaterEnabled=true
        S:infiniteBlocks <
            minecraft:bedrock
         >
    }
"""


class PagesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        base = pathlib.Path(tmp.name)
        files = {
            "pack/jei_pages.json": json.dumps(FACTS), "server/config/jeresources/world-gen.json": json.dumps(WORLD),
            "server/config/AppliedEnergistics2/AppliedEnergistics2.cfg": "crafting {\n    B:InWorldFluix=true\n    B:InWorldPurification=false\n}\n",
            "server/config/laser_drill_ores/default_ores.json": json.dumps(DRILL), "server/config/enderio/enderio.cfg": ENDERIO,
            "server/groovy/postInit/modspecific/jei/CustomCategories.groovy": CATEGORIES, "server/groovy/postInit/modspecific/bewitchment/Altar.groovy": ALTAR,
            "server/groovy/postInit/modspecific/thaumcraft/MatrixStability.groovy": STABILITY,
            "server/groovy/postInit/modspecific/lightningcraft/LightningConversion.groovy": LIGHTNING,
            "server/groovy/assets/divine_journey_2/lang/en_us.lang": LANG,
            **{f"server/config/modularmachinery/recipes/{n}.json": json.dumps(m) for n, m in MACHINES.items()}}
        for name, text in files.items():
            (base / name).parent.mkdir(parents=True, exist_ok=True)
            (base / name).write_text(text, encoding="utf-8")
        cls.found = jei_pages.pages(types.SimpleNamespace(folder=base / "pack", server=base / "server"))
        cls.nothing = jei_pages.pages(types.SimpleNamespace(folder=base / "server", server=base / "server"))
        cls.amounts = staticmethod(cls.found["amounts"])

    def of(self, kind):
        return [r for r in self.found["recipes"] if r["kind"] == kind]

    def test_a_pack_without_facts_changes_nothing(self):
        recipe = {"kind": "laser_category", "note": "x"}
        self.assertIs(self.nothing.pop("amounts")(recipe), recipe)
        self.assertEqual(self.nothing, {"recipes": [], "kinds": {}, "sources": [], "without_info": []})

    def test_world(self):
        lines = {s["block"]: s for s in self.found["sources"]}
        coal = lines[UB + "igneous_stone_coal_ore:1"]  # two stones in one line; the average counts how many there are of each
        self.assertEqual(coal, {"source": "world", "block": UB + "igneous_stone_coal_ore:1", "also": [UB + "metamorphic_stone_coal_ore:2"], "dimension": 0, "in": "Overworld",
                                "y": [6, 8], "best_y": 7, "percent": 5.0, "silk_touch": True, "drops": [["a:coal:0", 1.5, 2.0, 3.0, 4.0]]})
        self.assertNotIn("also", lines[UB + "igneous_stone:1"])  # it drops another item than the next stone
        self.assertEqual((lines[UB + "igneous_stone:1"]["y"], lines[UB + "igneous_stone:2"]["y"]), ([0, 9], [0, 0]))
        self.assertEqual(lines["a:rare:0"], {"source": "world", "block": "a:rare:0", "dimension": -1, "in": "The Nether", "y": [3, 3], "best_y": 3, "percent": 0.01,
                                             "drops": [["a:gem:2", 0.012, 0.0, 0.0, 0.0]]})
        self.assertEqual((lines["a:rice:0"]["in"], lines["a:rice:0"]["drops"]), ("some_wood", [["a:rice:0", 1.5, 1.5, 1.5, 1.5]]))  # an id that is no block
        self.assertEqual(len(lines), 5)

    def test_thrown_in_fluid(self):
        self.assertEqual(self.of("thrown_in_fluid"), [
            {"kind": "thrown_in_fluid", "in": ["1x a:dirty:0"], "fluids_in": ["1000 water"], "out": ["1x a:clean:0"], "chance": [35]},
            {"kind": "thrown_in_fluid", "in": ["1x a:seed:0"], "fluids_in": ["1000 water"], "out": ["1x a:crystal:0"]}])

    def test_altar_upgrades(self):
        self.assertEqual([(r["in"], r["note"]) for r in self.of("altar_upgrades")], [
            (["1x a:athame:0"], "Sword; Multiplies Power by *1.3"), (["1x a:reaper:0{souls:1024}"], "Sword; Multiplies Power by *2.2; Requires 1024 souls"),
            ([["1x a:rod:0", "1x a:rod:1"]], "Wand; Base power by +96.0"), (["1x a:heart:5"], "Pentacle; Gain by +10"),
            (["1x a:jar:0"], "Cup; Power by *3.0"), (["1x a:pot:*"], "Cup; Gain by +1 and power by *1.1")])

    def test_stabilizers_and_lightning(self):
        self.assertEqual([(r["in"], r["note"]) for r in self.of("matrix_stabilizers")], [
            (["1x a:candle:*"], "In range. Up by 0.5."), (["1x a:skull:*"], "In range. Up by 0.1."), (["1x a:pedestal:*"], "In range. Down by 0.1.")])
        self.assertEqual(self.of("lightning_conversion"), [{"kind": "lightning_conversion", "in": ["1x a:mana:2", "1x a:gold:0"], "out": ["1x a:electric:11"], "note": "Strike them"}])

    def test_kinds(self):
        self.assertEqual({k: (v["title"], v["machines"]) for k, v in self.found["kinds"].items()}, {
            "thrown_in_fluid": ("Throwing In Fluid", []), "altar_upgrades": ("Altar Upgrades", ["a:altar:0", "a:dark_altar:0"]),
            "lightning_conversion": ("Lightning Conversion", ["a:club:0", "a:grenade:0"]), "matrix_stabilizers": ("Stabilizers", ["a:matrix:0"])})
        self.assertEqual(self.found["without_info"], ["a:electric:11"])

    def test_machinery(self):
        matrix = {"kind": "modularmachinery_recipes_matrix", "in": ['1x a:crystal:0{key:"aer"}', '1x a:crystal:0{key:"ordo"}', ["2x a:gem:0", "2x a:gem:1"]],
                  "needs": ["AspectList Machina", "AspectList Ignis"], "out": ["4x a:thing:3"]}
        self.assertEqual(self.amounts(matrix)["needs"], ["50 essentia machina", "7 essentia ignis"])
        self.assertEqual(self.amounts(self.amounts(matrix)), self.amounts(matrix))  # a newer export may have the amounts already
        self.assertEqual(matrix["needs"][0], "AspectList Machina")  # the recipe itself is not changed
        self.assertEqual(self.amounts(matrix | {"out": ["5x a:thing:3"]})["needs"], matrix["needs"])  # better no amount than a wrong one
        caster = {"kind": "modularmachinery_recipes_caster", "in": ["1x a:dust:6"], "needs": ["MekHeat Heat"], "out": ["1x a:ingot:0"]}
        self.assertEqual(self.amounts(caster)["needs"], ["more than 900 heat"])  # the item of the input tells the two recipes apart
        self.assertEqual(self.amounts(caster | {"in": [["1x a:dust:5", "1x a:dust:6"]]})["needs"], ["MekHeat Heat"])
        loot = {"kind": "modularmachinery_recipes_loot", "needs": ["MekLaser Laser Energy"], "gives": ["LifeEssence Life Essence", "DemonWill default", "DemonWill vengeful", "Other 5"]}
        self.assertEqual(self.amounts(loot), loot | {"needs": ["2.56 MJ laser energy"], "gives": ["2500 LP life essence", "100 default will", "20 vengeful will", "Other 5"]})
        shard = {"kind": "modularmachinery_recipes_shard", "needs": ["LifeEssence Life Essence"], "gives": ["LifeEssence Life Essence"]}  # the same on both sides
        self.assertEqual(self.amounts(shard), shard | {"needs": ["500 LP life essence"], "gives": ["2500 LP life essence"]})

    def test_laser_drill(self):
        recipe = {"kind": "laser_category", "in": ["1x a:lens:15"], "out": ["1x a:coal_ore:0"], "note": "Min Y: 5; Weight: 20; Max Y: 132; Biomes; Next Rarity Information"}
        self.assertEqual(self.amounts(recipe)["note"], "Y 5-132, weight 20, biomes: any but not Hell, The End; Y 0-255, weight 2, biomes: only Hell")
        tin = {"kind": "laser_category", "in": ["1x a:lens:8"], "out": ["1x a:tin_ore:4"], "note": "Min Y: 1; Weight: 3; Max Y: 9"}
        self.assertEqual(self.amounts(tin)["note"], "Y 1-9, weight 3, biomes: any; Y 0-99, weight 1, biomes: any")  # by its ore name, which is there twice
        self.assertEqual(self.amounts(tin | {"note": "Min Y: 2; Weight: 3; Max Y: 9"})["note"], "Min Y: 2; Weight: 3; Max Y: 9")

    def test_grains_of_infinity(self):
        recipe = {"kind": "enderio_infinity_powder", "out": ["1x a:grains:0"]}
        self.assertEqual(self.amounts(recipe)["note"], "Fire or Fire Water on top of bedrock; Overworld Only")
        self.assertEqual(self.amounts(self.amounts(recipe)), self.amounts(recipe))
        self.assertEqual(self.amounts({"kind": "crafting"}), {"kind": "crafting"})


INSTALLED = (ROOT / "server-dj2/server/config/jeresources/world-gen.json").exists()


@unittest.skipUnless(INSTALLED, "the server of Divine Journey 2 is not installed")
class InstalledTest(unittest.TestCase):
    """Numbers counted in the files of version 2.23.4 with other means."""

    @classmethod
    def setUpClass(cls):
        cls.pack = Pack("divine-journey-2")
        cls.found = jei_pages.pages(cls.pack)

    def test_counts(self):
        self.assertEqual(collections.Counter(r["kind"] for r in self.found["recipes"]),
                         {"thrown_in_fluid": 44, "altar_upgrades": 38, "matrix_stabilizers": 53, "lightning_conversion": 3})
        self.assertEqual(len({s["dimension"] for s in self.found["sources"]}), 26)
        self.assertEqual(self.found["without_info"], ["lightningcraft:guide:0", "lightningcraft:ingot:0", "lightningcraft:material:11"])

    def test_examples(self):
        moon = next(s for s in self.found["sources"] if s["block"] == "mekanism:oreblock:0" and s["in"] == "Moon")
        self.assertEqual((moon["y"], moon["best_y"]), ([2, 58], 16))
        idol = next(r for r in self.found["recipes"] if r.get("out") == ["1x atum:loot_gold_idol:0"])
        self.assertEqual((idol["in"], idol["chance"]), (["1x atum:loot_dirty_idol:0"], [18]))
        steel = {"kind": "modularmachinery_recipes_chemical_caster", "in": ["16x alchemistry:element:28"], "needs": ["MekHeat Heat"], "out": ["1x thermalfoundation:material:133"]}
        self.assertEqual(self.found["amounts"](steel)["needs"], ["more than 500 heat"])
        crafter = {"kind": "evilcraft_environmental_accumulator", "in": ["1x evilcraft:exalted_crafter:0"], "out": ["1x evilcraft:exalted_crafter:2"]}
        self.assertEqual(self.found["amounts"](crafter)["note"], "weather before: thunderstorm, after: rain")

    def test_every_biome_of_the_drill_has_a_name(self):
        named = json.loads((self.pack.folder / "jei_pages.json").read_text(encoding="utf-8"))["biomes"]
        ores = json.loads((self.pack.server / "config/laser_drill_ores/default_ores.json").read_text(encoding="utf-8"))
        used = {b.strip() for x in ores for r in x["rarity"] for k in ("whitelist", "blacklist") for b in r[k].split(",") if b.strip()}
        self.assertEqual(used - set(named), set())


if __name__ == "__main__":
    unittest.main()
