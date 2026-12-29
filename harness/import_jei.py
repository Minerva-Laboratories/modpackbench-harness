"""import_jei.py PACK DUMP: make the recipe index of a pack from what Just Enough Items shows in the running game.

DUMP is the folder that harness/export_jei.py filled. The result goes to the folder "recipes" of the pack (docs/recipe_index.md has the format):
recipes.jsonl, sources.jsonl, items.jsonl, fluids.jsonl, ores.json, multiblocks.json, stations.json, kinds.json and counts.json. natural.json is copied from the
pack's folder. Pages that the export does not have come from jei_pages.py.

Rule: the index has all that a player finds in the viewer, and nothing that the viewer does not show. The export starts the viewer without the scripts that the pack
has for it (groovy/postInit/modspecific/jei), so the categories that they hide, the machines that they add and the texts of the pack are put in here.

An index that is there already is kept in the folder "map" next to it. What only that index knows
goes on being used: kinds that no recipe viewer shows, such as Thaumcraft's research table, and the aspects of items.
"""
from __future__ import annotations

import collections
import json
import pathlib
import re
import shutil
import sys

from pack import Pack

# The categories that keep the names that other packs use. All others get a name from their own.
KINDS = {
    "minecraft.crafting": "crafting", "minecraft.smelting": "furnace", "minecraft.brewing": "brewing_stand", "minecraft.anvil": "anvil",
    "mekanism.enrichmentchamber": "mekanism_enrichment_chamber", "mekanism.metallurgicinfuser": "mekanism_metallurgic_infuser",
    "mekanism.precisionsawmill": "mekanism_precision_sawmill", "mekanism.pressurizedreactionchamber": "mekanism_pressurized_reaction_chamber",
    "tconstruct.smeltery": "tconstruct_melting", "tconstruct.alloy": "tconstruct_alloy", "tconstruct.casting_table": "tconstruct_casting",
    "Avatitia.Extreme": "avaritia_extreme_crafting", "Avatitia.Compressor": "avaritia_neutronium_compressor", "SagMill": "enderio_sag_mill",
    "AlloySmelter": "enderio_alloy_smelter", "SliceNSPlice": "enderio_slice_and_splice", "SoulBinder": "enderio_soul_binder", "Vat": "enderio_vat",
    "Enchanter": "enderio_enchanter", "EXTRACTOR_RECIPE": "industrialforegoing_tree_fluid_extractor",
    # The pages of jei_pages.py, which an export does not have so far.
    "jetif": "thrown_in_fluid", "divine_journey_2.matrix_stability": "matrix_stabilizers", "divine_journey_2.altar_upgrades": "altar_upgrades",
    "divine_journey_2.lightning": "lightning_conversion",
}
# Pages that become fields of items.jsonl instead of recipes: information texts, the start of an entry of a manual, and burn times.
INFORMATION = {"jei.information", "actuallyadditions.booklet", "if_manual_category"}
FUEL = "minecraft.fuel"
# Our own code (Thaumaturgy.java) writes this category, but neither ThaumicJEI nor the pack has such a page. Three of its recipes are in requious_activate_block_or_entity.
NO_PAGE = {"thaumcraft.salis_mundus"}
# Kinds of the older index that the recipe viewer shows under another name.
RENAMED = re.compile(r"^tinkers_construct_|^casting_table$|_buffer_loading$|^modular_machine$|^inworldcrafting_fluidtoitem$|^furnace_fuel$")

# The categories that the pack hides (CategoryOrder.groovy) although the export has recipes for them. They are not in the index, for these reasons:
#   Said of almost every item, "typically communicated very little": thermalexpansion.factorizer_combine and factorizer_split (9 to 1 and back), Painter,
#     minecraft.anvil, thermaldynamics.covers, moretweaker.erebus.compost.recipes.
#   The fuel of a furnace once more, and the burn time is in items.jsonl: petrified_burn_time, StirlingGenerator, thermalexpansion.steam, and generator,
#     generator_survival and generator_overclock of Extra Utilities. EIOTank fills and empties every container.
#   Every item that holds power: thermalexpansion.enervation, EIOWC, thermalexpansion.charger. The four recipes of the charger that change an item are in requious_charge,
#     and what the dynamo burns is in requious_enervation_dynamo.
#   The same as a kind that is shown: the furnace of Extra Utilities (furnace), mysticalagradditions:tier_6_crop_jei and mysticalagriculture:reprocessor_jei (every pair
#     of seed and essence is in agricraft_produce, with the block under the farmland), roots.block_break (see SAME_AS_WORLD).
#   Disabled in the pack: thermalexpansion.insolator and insolator_tree, abyssalcraft.materialization, roots.chrysopoeia, roots.loot, and bloodmagic:binding, whose
#     recipes the pack replaced in bloodmagic_alchemy_array.
#   "Obvious" for the pack, so that a human does not find it in the viewer either: SolarPanel, and runed_wood, spell_costs, pyre_light, ritual_visualise,
#     spell_imbuing and spell_imposing of Roots.
SAME_AS_WORLD = "roots.block_break"  # the drops of grass are on the page World Gen; without its lines in sources.jsonl this kind stays

# Where the place in the grid matters.
SHAPED = re.compile(r"^minecraft\.crafting$|table_crafting|ender_crafting|Avatitia\.Extreme|biggerct|arcane|astralsorcery\.altar", re.I)
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
PITCHES = 18, 19, 27  # pixels from one slot to the next
RELAYS = 25  # Astral Sorcery: slots after these are not in the window but on spectral relays around the altar

# What a place of a page is when the category says something else, by its pixels: many categories call every slot that is no input a result. "gas" is a slot for an item
# that can give the gas of the recipe, and None is left out. tests/campaign/test_import_jei.py looks for results that need a line here.
PLACES = {
    ("tconstruct.smeltery", 72, 38): "needs",  # the fuels under the smeltery
    ("aether_legacy.freezable", 30, 11): "in", ("aether_legacy.freezable", 30, 47): "needs", ("aether_legacy.freezable", 90, 29): "out",  # item, fuel, result
    ("aether_legacy.enchantment", 30, 11): "in", ("aether_legacy.enchantment", 30, 47): "needs", ("aether_legacy.enchantment", 90, 29): "out",
    ("SliceNSPlice", 19, 5): "needs", ("SliceNSPlice", 37, 5): "needs",  # an axe and shears, which the machine wears out
    ("evilcraft:bloodInfuser", 41, 7): "needs",  # the Promise, an upgrade of the machine
    ("mekanism.purificationchamber", 27, 36): "gas", ("mekanism.chemicalinjectionchamber", 27, 36): "gas", ("mekanism.osmiumcompressor", 27, 36): "gas",
    **{("botania.terrestrialAgglomeration", x, y): "needs"  # the plate and the blocks under it
       for x, y in ((77, 63), (77, 79), (45, 95), (77, 95), (109, 95), (77, 111), (61, 87), (93, 87), (61, 103), (93, 103))},
    ("botania.petals", 47, 49): "needs", ("botania.runicAltar", 47, 49): "needs", ("botania.runicAltar", 55, 33): "needs",  # the altars, and the wand to finish a rune
    ("botania.manaPool", 62, 12): "needs", ("botania.manaPool", 12, 12): "needs",  # the pool, and the catalyst under it
    ("botania.pureDaisy", 39, 12): "needs", ("botania.orechid", 39, 12): "needs", ("botania.orechid_ignem", 39, 12): "needs",  # the flower
    ("abyssalcraft.ritual", 14, 108): "needs",  # the book
    ("ie.workbench", 24, 16): "needs",  # the blueprint
    ("thermalexpansion.furnace_pyrolysis", 141, 1): "out",  # the creosote that it makes; the page calls it an input
    ("ie.alloysmelter", 57, 3): "in",  # the second metal; the page calls it a result
    ("ie.metalPress", 71, 0): "needs",  # the mold, which stays in the press
    ("agricraft.produce", 15, 54): "needs", ("agricraft.mutation", 55, 65): "needs",  # the soil
    ("requious.configure", 0, 0): "in",  # the tool for the block: the page has no result
    ("tile.bewitchment.frostfire.name", 4, 3): "in",
    ("SagMill", 87, 19): None,  # a grinding ball, which is possible and not necessary
    ("xu2_machine_extrautils2:generator_lava", 1, -2): "in", ("xu2_machine_extrautils2:generator_redstone", 1, -2): "in",  # the lava that they burn
    ("tinkersjei:tool_stats", 6, 0): "in",  # the material; the other slots are all its parts
    ("tinkersjei:tool_stats", 28, 1): None, ("tinkersjei:tool_stats", 158, 0): None, ("tinkersjei:tool_stats",): None,
}
# Pages about an item where nothing is made. What the category calls a result is the item itself.
NOTHING_MADE = {"jei.brew", "GrindingBall", "modularmachinery.preview", "extrautils2.blockPatterns"}

PERCENT = re.compile(r"(\d+(?:\.\d+)?) ?%")
LONE_PERCENT = re.compile(r"^(?:Chance: )?(\d+(?:\.\d+)?)%$")
# A percentage that a page draws beside its results belongs to this one, counted from 0. Read from the classes of the pages.
CHANCE_OF = {"agricraft.mutation": 0, "sludge_refiner_category": 0, "ie.crusher": 1, "mekanism.precisionsawmill": 1, "actuallyadditions.crushing": 1,
             "appliedenergistics2.grinder": 1, "alchemistry.electrolyzer": 2}
EMPTYING, ANY_FLUID = "thermalexpansion.transposer_extract", 20  # a page for a container that can hold more fluids than this shows it with each of them
EXCAVATOR = "requious.excavator"
CASTING, PLACE_OF_CASTING ="tconstruct.casting_table", ("on a Casting Table", "in a Casting Basin")  # the same words as in Pictures.java
CRUSHER = "xu2_machine_extrautils2:crusher"  # its results come in an order that changes with every start, see crusher_extra

NOISE = re.compile(r"^(Recipe ID: .*|Accepts any: .*|Recipe By: .*|Slot \d+|\(?optional\)?|Hold Shift for buckets|Open Book|-|%)$", re.I)
NOISE_OF_SLOTS = re.compile(r"^(\d[\d,.]* ?m?b|Input|Output)$", re.I)  # the amount and the side are in the recipe
PIECES = re.compile(r"^[\d,.]+ (Ingots|Nuggets|Blocks|Gems)$")
ITEM = re.compile(r"\d+x ")
HYBRID = re.compile(r"HybridFluid (\d+) .* \[fluid:([^\]]+)\]$")  # Modular Machinery has a type of its own for fluids
DISPLAY = re.compile(r'display:\{((?:[^{}"]|"(?:[^"\\]|\\.)*")*)\},?')
QUOTED = re.compile(r'"((?:[^"\\]|\\.)*)"')
# The pack's own pages (scripts/JEI) say some things with an item that has a text: a barrier for "no block", a core sample for a vein.
SIGNS = {"thaumcraft:barrier:0", "immersiveengineering:coresample:0"}

# Items whose tag says what they are: the orb, the mob in the vial, the enchantment, the flower. A slot with several of them names each, up to so many.
TELLING = {"bloodmagic:blood_orb:0", "enderio:item_soul_vial:1", "enderio:item_broken_spawner:0", "minecraft:enchanted_book:0", "immersiveengineering:bullet:2",
           "botania:specialflower:0", "botania:floatingspecialflower:0"}
MANY = 120

# AbyssalCraft gives its dimensions their names on a client only (ClientProxy). These are from its language file.
DIMENSIONS = {"DIM50": "Abyssal Wasteland", "DIM51": "Dreadlands", "DIM52": "Omothol", "DIM53": "Dark Realm"}
TITLES = {"agricraft.produce": "Crop Produce", "agricraft.mutation": "Crop Mutation"}  # from the language file of the mod, which the export did not find
# Categories that the scripts of the pack name and that come from our own code (mod/src/modbench/play/Thaumaturgy.java).
OURS = {"THAUMCRAFT_ARCANE_WORKBENCH": "thaumcraft.arcane_workbench", "THAUMCRAFT_CRUCIBLE": "thaumcraft.crucible", "THAUMCRAFT_INFUSION": "thaumcraft.infusion"}


def layout(blocks: list[tuple[int, int, int, str]]) -> dict:
    """Layers from bottom to top, rows by z, one letter per x; what stands for the letters is in "key"."""
    low = [min(b[i] for b in blocks) for i in range(3)]
    size = [max(b[i] for b in blocks) - low[i] + 1 for i in range(3)]
    names = list(dict.fromkeys(what for *_, what in sorted(blocks, key=lambda b: (b[1], b[2], b[0]))))
    letters = {n: LETTERS[i] for i, n in enumerate(names)}
    grid = [[["."] * size[0] for _ in range(size[2])] for _ in range(size[1])]
    for x, y, z, what in blocks:
        grid[y - low[1]][z - low[2]][x - low[0]] = letters[what]
    return {"layers": [["".join(row) for row in layer] for layer in grid],
            "key": {letters[n]: (many if len(many := n.split(" | ")) > 1 else n) for n in names}}


def multiblocks(dump: pathlib.Path, machines: pathlib.Path) -> dict[str, dict]:
    """The structures that the books of the mods show, from the game, and those of Modular Machinery from its files."""
    out = {}
    for name, m in (json.loads(dump.read_text()) if dump.exists() else {}).items():
        out[name] = {**layout([tuple(b) for b in m["blocks"]]), **{k: m[k] for k in ("note", "materials") if k in m}}
    groups = {k: v for f in machines.glob("variables/*") for k, v in json.loads(f.read_text(encoding="utf-8")).items()} if machines.exists() else {}
    for file in sorted(machines.glob("*.json")) if machines.exists() else ():
        m = json.loads(file.read_text(encoding="utf-8"))
        blocks = [(0, 0, 0, "modularmachinery:blockcontroller:0")]
        count = collections.Counter({"modularmachinery:blockcontroller:0": 1})
        for p in m["parts"]:
            options = [p["elements"]] if isinstance(p["elements"], str) else p["elements"]
            options = [o.replace("@", ":") for e in options for o in groups.get(e, [e])]
            what = " | ".join(o if o.count(":") == 2 else o + ":*" for o in dict.fromkeys(options))
            count[what] += 1
            as_list = lambda v: v if isinstance(v, list) else [v]  # noqa: E731
            blocks += [(x, y, z, what) for x in as_list(p["x"]) for y in as_list(p["y"]) for z in as_list(p["z"])]
        note = "Modular Machinery. The controller looks to the side of the first row; any of the four horizontal rotations."
        if m.get("requires-blueprint"):
            note += f" The controller needs the blueprint of {m['localizedname']}."
        out[f"modularmachinery:{m['registryname']}"] = {**layout(blocks), "name": m["localizedname"], "note": note,
                                                         "materials": [f"{n}x {what.split(' | ')[0]}" for what, n in count.most_common()]}
    return out


def slug(category: dict) -> str:
    uid = category["uid"]
    if uid in KINDS:
        return KINDS[uid]
    text = re.sub(r"^(tile\.|jei\.)", "", uid)
    if not re.search(r"[.:_]", text):
        text = f"{category['mod']}_{text}"
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", text)
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_").removesuffix("_name")


def base(item: str) -> str:
    return item.split("{", 1)[0]


def plain(text: str) -> str:
    """Without the colours of the game."""
    return re.sub("\u00a7.", "", text)


def as_options(what: str | list[str]) -> list[str]:
    return what if isinstance(what, list) else [what]


# What the pack changes in the viewer with scripts

class Scripts:
    """The lines of the pack's GroovyScript files about the recipe viewer. Everything is empty for a pack without them."""

    STACK = re.compile(r"item\('([\w.]+:[\w.]+)'(?:, (\d+))?\)(?:\.withNbt\(\[('\w+'): '([^']*)'\]\))?(?: \* (\d+))?")

    def __init__(self, folder: pathlib.Path):
        read = lambda name: "\n".join(f.read_text(encoding="utf-8") for f in sorted(folder.rglob(name))) if folder.exists() else ""  # noqa: E731
        name = lambda uid: OURS.get(uid, uid)  # noqa: E731
        order = read("CategoryOrder.groovy")
        self.hidden = {name(uid) for uid in re.findall(r"^hide\('([^']+)'\)", order, re.M)}
        listed = re.findall(r"^\s*'([^']+)'", order.partition("setOrder(")[2], re.M)
        self.order = {name(uid): i for i, uid in enumerate(listed)}
        self.no_information = [f"{i}:{meta or 0}" for i, meta in re.findall(r"^mods\.jei\.description\.remove\(item\('([\w.]+:[\w.]+)'(?:, (\d+))?\)\)", read("CustomCategories.groovy"), re.M)]
        self.machines, self.structure = collections.defaultdict(list), collections.defaultdict(list)
        self.no_machines = collections.defaultdict(set)
        catalysts = read("CategoryCatalysts.groovy")
        # A function of the script adds the same things to several categories.
        several = {m[1]: re.findall(r"add\('([^']+)', stacks\)", m[2]) for m in re.finditer(r"^def (\w+)\(stacks\) \{\n(.*?)^\}", catalysts, re.M | re.S)}
        for verb, uid, stacks in re.findall(r"^(\w+)\((?:'([^']+)', )?(.+)\)[ \t]*(?://.*)?$", catalysts, re.M):
            for what, meta, key, value, count in self.STACK.findall(stacks):
                machine = f"{what}:{meta or 0}" + (f'{{{key[1:-1]}:"{value}"}}' if key else "")
                for c in map(name, several.get(verb) or ([uid] if uid else [])):
                    if verb == "remove":
                        self.no_machines[c].add(machine)
                    elif count:  # so many blocks of a structure
                        self.structure[c].append(f"{count}x {machine}")
                    else:
                        self.machines[c].append(machine)

    def machines_of(self, uid: str, machines: list[str]) -> list[str]:
        gone = self.no_machines.get(uid, ())
        have = [m for m in machines if m not in gone]
        return have + [m for m in dict.fromkeys(self.machines.get(uid, ())) if m not in have]


def numbers(scripts: pathlib.Path) -> dict[str, list[str]]:
    """{item: the numbers and names for the "%s" in its tooltip}. The scripts put them into a text of the language file of the pack, and the export asked for that text
    before the file was read."""
    read = lambda name: (scripts / name).read_text(encoding="utf-8") if (scripts / name).exists() else ""  # noqa: E731
    out = {}
    item = lambda i: i if i.count(":") == 2 else i + ":0"  # noqa: E731
    blood, keys = read("ModSpecific/BloodMagic.zs"), read("ModSpecific/ContentTweakerRecipes.zs")
    for i, value in re.findall(r'^<([\w:]+)>\.addTooltip\(I18n\.format\("[\w.]+", "?([\d,.]+)"?\)\);', blood + read("ModSpecific/BuildingGadgets.zs"), re.M):
        out[item(i)] = [value]
    for i, energy, tank, box in re.findall(r"^thermalKitTooltip\(<([\w:]+)>, (\d+), (\d+), (\d+)\);", read("ModSpecific/ThermalFoundation.zs"), re.M):
        out[item(i)] = [energy, tank, tank, box]
    for orb, amount, tier in re.findall(r'^add_blood_orb_tooltip\("(\w+)", "([\d,]+)", (\d+)\);', blood, re.M):
        out[f'bloodmagic:blood_orb:0{{orb:"bloodmagic:{orb}"}}'] = [amount, tier]
    doors = re.search(r"^val divinerpg_galacticraft_keys = \[(.*)\];", keys, re.M)
    places = re.search(r"divinerpg_galacticraft_dimension_names_upper as string\[\] = \[(.*)\];", read("Unique/GlobalVariables.zs"))
    if doors and places:
        out |= {item(i): [place] for i, place in zip(re.findall(r"<([\w:]+)>", doors[1]), re.findall(r'"([^"]+)"', places[1]))}
    return out


def blacklist(file: pathlib.Path) -> set[str]:
    """What the pack took out of the item list with the edit mode of the viewer: ids as the viewer writes them."""
    text = file.read_text(encoding="utf-8") if file.exists() else ""
    lines = [line.strip() for line in text.partition("itemBlacklist <")[2].splitlines()]
    return set(lines[:lines.index(">")]) - {""} if ">" in lines else set()


def in_blacklist(item: str, listed: set[str]) -> bool:
    """An id of the viewer is the name alone (every variant, or an item without variants), or the name with the meta, with the tag, or with a value of the tag."""
    name, meta = base(item).rsplit(":", 1)
    tag = item[len(base(item)):]
    return name in listed or f"{name}:{meta}" in listed or bool(tag) and (f"{name}:{tag}" in listed or f"{name}:{meta}:{tag}" in listed
                                                                         or any(f"{name}:{value}" in listed for value in QUOTED.findall(tag)))


def rows_of_100(found: list[float], rows: int) -> list[float] | None:
    """The percentages of so many rows that add up to 100, from a list that has equal ones only once. None when more than one order is possible."""
    ways = [([], 0)]
    for _ in range(rows):
        ways = [(way + [found[i]], max(known, i + 1)) for way, known in ways for i in range(min(known + 1, len(found)))]
    ways = [way for way, known in ways if known == len(found) and abs(sum(way) - 100) < 0.01 * rows]
    return ways[0] if len(ways) == 1 else None


class Importer:
    def __init__(self, dump: pathlib.Path, texts: dict[str, str] | None = None, power: dict[str, int] | None = None, amounts=None):
        """texts: the language file of the pack. power: what a unit of a fuel gives in the enervation dynamo. amounts: completes a recipe, see jei_pages.py."""
        self.dump = dump
        self.texts = {k: json.dumps(plain(v).replace('"', "'"), ensure_ascii=False)[1:-1] for k, v in (texts or {}).items()}
        self.power = power or {}
        self.amounts = amounts or (lambda recipe: recipe)
        self.lists = self.rows("jei_lists.jsonl")
        self.categories = {c["uid"]: c for c in self.rows("jei_categories.jsonl")}
        for c in self.categories.values():  # the order of the mods changes from start to start; the machines of the mod itself come first
            own = re.sub(r"[^a-z0-9]", "", c["mod"].lower())
            c["machines"].sort(key=lambda m: m.split(":")[0].replace("_", "") != own)
        self.items, self.fluids, self.other = {}, {}, {}
        for x in self.rows("jei_ingredients.jsonl"):
            kind = x.pop("type", None)
            (self.items if kind is None else self.fluids if kind == "FluidStack" else self.other).setdefault(x["id"], x)
        self.ores = collections.defaultdict(set)
        for x in self.items.values():
            for ore in x.pop("ores", ()):
                self.ores[ore].add(base(x["id"]))
        self.by_members = {}
        for ore in sorted(self.ores, key=lambda o: (len(o), o)):
            self.by_members.setdefault(frozenset(self.ores[ore]), ore)
        self.folded, self.variants = {}, collections.defaultdict(list)
        self.chance_of = dict(CHANCE_OF)

    def rows(self, name: str) -> list[dict]:
        with open(self.dump / name, encoding="utf-8") as f:
            return [json.loads(self.translate(line)) for line in f]

    def translate(self, line: str) -> str:
        """The export writes the keys of the pack's texts, because the scripts asked for the texts before the language file was read."""
        if "dj2." not in line or not self.texts:
            return line
        return re.sub(r"dj2\.[\w.]*\w", lambda m: self.texts.get(m[0], m[0]), line)

    def fold(self, options: list[str]) -> str | list[str]:
        """The options of a slot, as the name of the ore dictionary that means the same."""
        options = list(dict.fromkeys(options))
        parts = [o.partition("x ") for o in options]
        if all(p[1] and p[0].isdigit() for p in parts) and len({p[0] for p in parts}) == 1:
            ids = frozenset(base(p[2]) for p in parts)
            if ore := self.by_members.get(ids) or self.nearly(ids):
                return f"{parts[0][0]}x ore:{ore}"
            if len(ids) == 1 and len(options) > (MANY if ids <= TELLING else 1):  # only tags tell them apart, such as what a tank holds
                return f"{parts[0][0]}x {next(iter(ids))}"
        return options if len(options) > 1 else options[0]

    def nearly(self, ids: frozenset) -> str | None:
        """An ore dictionary name with almost the same items: some lists also have turned blocks and the like."""
        if len(ids) < 10:
            return None
        best = max(self.by_members, key=lambda members: len(members & ids) / len(members | ids))
        return self.by_members[best] if len(best & ids) >= 0.9 * len(best | ids) else None

    def slot(self, s: dict) -> str | list[str]:
        if "list" not in s:
            return s["is"]
        if s["list"] not in self.folded:
            self.folded[s["list"]] = self.fold(self.lists[s["list"]])
        return self.folded[s["list"]]

    def options(self, s: dict) -> list[str]:
        return self.lists[s["list"]] if "list" in s else [s["is"]]

    def listed(self, option: str) -> list[str]:
        """The items or the fluid of the list that an option of a slot means. Some exist only with a tag, such as a drill with its energy."""
        if option.startswith("fluid "):
            return [name] if (name := option.split(" ", 2)[2]) in self.fluids else []
        if not self.variants:
            for i in self.items:
                self.variants[base(i)].append(i)
        item = option.split("x ", 1)[-1]
        bare = base(item)
        if bare.endswith(":*"):
            return [i for i in self.variants if i.startswith(bare[:-1]) and i in self.items]
        return [item] if item in self.items else [bare] if bare in self.items else self.variants.get(bare, [])

    @staticmethod
    def side(uid: str, s: dict) -> str | None:
        side = "out" if s.get("out") else "in"
        words = s.get("tip", ())
        if "Output" in words or "Input" in words:  # Thermal Expansion says the side of the second tank there
            side = "out" if "Output" in words else "in"
        elif s.get("side") == "none":  # a newer export: the page has it among the results, and the recipe names it nowhere, such as fuel and upgrades
            side = "out" if uid == EXCAVATOR else "needs"  # a vein is no recipe: some of its blocks are only told as "any sand"
        return PLACES.get((uid, *s.get("at", ())), "in" if uid in NOTHING_MADE else side)

    def caption(self, s: dict) -> tuple[str | list[str], list[str]]:
        """The pack's own pages write on some items: (the options without that text, the text). When the options have different texts, each says its item."""
        out, texts = [], {}
        for o in self.options(s):
            if found := DISPLAY.search(o):
                o = (o[:found.start()] + o[found.end():]).replace(",}", "}").removesuffix("{}")
                if text := tuple(self.words(found[1])):
                    texts.setdefault(text, []).append(o.split("x ", 1)[-1])
            out.append(o)
        words = list(next(iter(texts), ())) if len(texts) < 2 else [f"{' or '.join(items)}: {', '.join(text)}" for text, items in texts.items()]
        return self.fold(out) if "list" in s else out[0], words

    @staticmethod
    def words(display: str) -> list[str]:
        """The name and the lines below it in the tag "display" of an item."""
        name, lore = re.search(r'Name:("(?:[^"\\]|\\.)*")', display), re.search(r"Lore:\[(.*?)\](?:,|$)", display)
        return [plain(t) for part in (name, lore) if part for t in QUOTED.findall(part[1])]

    def convert(self, r: dict, kind: str) -> dict | None:
        uid = r["c"]
        own = uid.startswith("requious.")
        sides: dict[str, list] = {k: [] for k in ("in", "fluids_in", "needs", "out", "fluids_out", "gives")}
        chances, heights, empty, notes, places, relays, tips = [], [], [], [], [], [], {}
        for s in r["slots"]:
            what, words = self.caption(s) if own else (self.slot(s), [])
            first = as_options(what)[0]
            if m := HYBRID.match(first):
                what = first = f"fluid {m[1]} {m[2]}"
            if "x minecraft:air:" in first:
                if s.get("out"):  # the page shows that the result can be nothing
                    empty.append(s.get("at", (0, 0))[1])
                    notes += [f"{float(m[1]):g}% nothing" for t in s.get("tip", ()) if (m := PERCENT.search(t))]
                continue
            side = self.side(uid, s)
            lines = [t for t in s.get("tip", ()) if not NOISE.match(t) and not NOISE_OF_SLOTS.match(t)]
            if isinstance(what, str) and "{" not in what and what.partition("x ")[2] in TELLING and len(self.options(s)) > 1:
                notes.append(f"any of {len(set(self.options(s)))} kinds of {what}")
            if own and words and base(first.partition("x ")[2]) in SIGNS:
                notes += words
                continue
            if side == "gas":
                notes.append("the gas can also come from " + " or ".join(dict.fromkeys(base(o.partition("x ")[2]) for o in as_options(what))))
                continue
            if side is None:
                if uid == "SagMill":
                    notes.append("a grinding ball changes amounts, chances and power, see enderiomachines_grinding_ball")
                    notes += [t for t in lines if "disabled" in t]
                continue
            if uid == EXCAVATOR and side == "out":  # the script of the page multiplies the item with its chance to show it
                chance, _, name = first.partition("x ")
                what = first = f"1x {name}"
                chances.append(float(chance))
            elif side == "out" and ITEM.match(first):
                chances.append(next((float(m[1]) for t in lines if (m := PERCENT.search(t))), 100.0))
                lines = [t for t in lines if not PERCENT.search(t) or "<" in t]
            if side == "out" and ITEM.match(first):
                heights.append(s.get("at", (0, 0))[1])
            notes += [t for t in lines if PIECES.match(t)]
            if lines := words + [t for t in lines if not PIECES.match(t)]:  # a text about one slot says which
                more = f" or {len(what) - 1} more" if isinstance(what, list) else ""
                tips.setdefault(", ".join(lines), []).append(f"{'in' if side == 'needs' else side}: {first.removeprefix('fluid ')}{more}")
            if first.startswith("fluid "):
                what = [w.removeprefix("fluid ") for w in what] if isinstance(what, list) else what.removeprefix("fluid ")
                sides[side if side == "needs" else "fluids_" + side].append(what)
            elif ITEM.match(first):
                if side == "in" and uid == "astralsorcery.altar.trait" and s.get("i", 0) > RELAYS:
                    relays.append(what)
                    continue
                if side == "in":
                    places.append((s.get("at"), what))
                sides[side].append(what)
            else:
                sides["gives" if side == "out" else "needs"].append(re.sub(r" \[.*\]$", "", first))
        if not any(sides.values()):
            return None
        if (uid.startswith("thermalexpansion.") or uid == "bioreactor_accepted_items") and (sides["out"] or sides["fluids_out"]) and not sides["in"] and not sides["fluids_in"]:
            return None  # the item of the input does not exist, so the page has an empty slot and nobody can use it
        if kind == "tconstruct_casting":  # the picture shows the fluid twice, in the tank and as it flows
            sides["fluids_in"] = list({json.dumps(f): f for f in sides["fluids_in"]}.values())
        is_item = lambda e: bool(ITEM.match(as_options(e)[0]))  # noqa: E731
        sides["needs"] = self.merge([e for e in sides["needs"] if is_item(e)]) + [e for e in sides["needs"] if not is_item(e)]
        made: dict = {"kind": kind + ("_shapeless" if kind == "crafting" and r.get("shapeless") else "")}
        if SHAPED.search(uid) and not r.get("shapeless") and places and all(p[0] for p in places):
            grid, entries = self.grid(places)
            made |= {"grid": grid, "in": entries} if grid else {"in": self.merge(sides["in"])}
        elif sides["in"]:
            made["in"] = self.merge(sides["in"])
        for k in ("fluids_in", "needs", "out", "fluids_out", "gives"):
            if sides[k]:
                made[k] = sides[k]
        if relays:
            made["on_relays"] = self.merge(relays)
        if uid == EMPTYING and any(len(as_options(f)) > ANY_FLUID for f in sides["fluids_out"]):
            notes.append("the container must already hold this fluid")
        chances, texts = self.chances(uid, chances, heights, empty, r.get("text", []))
        if any(c != 100 for c in chances):
            made["chance"] = [int(c) if c == int(c) else c for c in chances]
        notes += [f"{text} ({', '.join(dict.fromkeys(slots))})" for text, slots in tips.items()] + texts + r.get("hover", [])
        notes = [n for n in dict.fromkeys(notes) if n and not NOISE.match(n)]
        if notes:
            made["note"] = "; ".join(notes)
        return self.finish(self.amounts(made))

    def chances(self, uid: str, chances: list[float], heights: list[int], empty: list[int], texts: list[str]) -> tuple[list[float], list[str]]:
        """Joins the percentages that a page draws to its results. Only where it is certain; otherwise the text says what it is about.
        A newer export has their places, and jei_dump.py has already put them on the slots."""
        found = [float(m[1]) for t in texts if (m := LONE_PERCENT.match(t))]
        rest = [t for t in texts if not LONE_PERCENT.match(t)]
        if not found or not chances:
            return chances, texts
        if uid.startswith("thermalexpansion."):  # the slot says the same
            return chances, rest
        if uid == "appliedenergistics2.grinder":  # the page also draws the chance of results that are not there, as 0%
            found = found[:len(chances) - 1]
            if not found:
                return chances, rest
        if uid == "alchemistry.dissolver":  # one row for each group, also for nothing, with the chance of the group. The export has equal texts only once.
            rows = sorted({*heights, *empty})
            shares = found * len(rows) if len(found) == 1 else found if len(found) == len(rows) else rows_of_100(found, len(rows)) if "Type: Relative" in texts else None
            if shares:
                by_row = dict(zip(rows, shares))
                return [by_row[y] for y in heights], [f"{by_row[y]:g}% nothing" for y in empty] + rest
        elif len(found) == 1 and uid in self.chance_of and len(chances) == (2 if uid == CRUSHER else self.chance_of[uid] + 1):
            return [found[0] if i == self.chance_of[uid] else 100.0 for i in range(len(chances))], rest
        return chances, ["chances of these results, not known which is which: " + ", ".join(f"{c:g}%" for c in found)] + rest

    def crusher_extra(self, recipes: list[dict]) -> None:
        """Which of the two results of the crusher of Extra Utilities is the one with a chance: from wool, where it is the dye (machine.MachineInit)."""
        for r in recipes:
            if r["c"] == CRUSHER and any(s.get("is") == "1x minecraft:wool:0" for s in r["slots"]):
                for i, s in enumerate(s for s in r["slots"] if s.get("out")):
                    if s.get("is", "").startswith("1x minecraft:dye:"):
                        self.chance_of[CRUSHER] = i

    @staticmethod
    def table_or_basin(recipes: list[dict]) -> None:
        """The casting page of Tinkers' Construct draws a table or a basin and says it nowhere. The mod names all recipes of the table first and then those of the basin
        (CastingRecipeChecker), and the first one of the basin is a whole block without a cast. A newer export has the words, see Pictures.java."""
        casting = [r for r in recipes if r["c"] == CASTING]
        if any(t in PLACE_OF_CASTING for r in casting for t in r.get("text", ())):
            return
        whole = lambda r: len(r["slots"]) == 3 and r["slots"][0].get("is", "").startswith("fluid 1296 ")  # noqa: E731
        first = next((n for n, r in enumerate(casting) if whole(r)), None)
        for n, r in enumerate(casting) if first is not None else ():
            r["text"] = [PLACE_OF_CASTING[n >= first], *r.get("text", ())]

    def finish(self, r: dict) -> dict:
        """The amount first and no names of classes in what is neither item nor fluid, and names for dimensions."""
        for side in ("needs", "gives"):
            if side in r:
                r[side] = [self.unit(e, r) if isinstance(e, str) else e for e in r[side]]
        if "DIM" in r.get("note", ""):
            r["note"] = re.sub(r"\bDIM\d+\b", lambda m: DIMENSIONS.get(m[0], m[0]), r["note"])
        if "note" in r:  # jei_pages.py adds some texts that a newer export has already
            r["note"] = "; ".join(dict.fromkeys(r["note"].split("; ")))
        return r

    def unit(self, entry: str, r: dict) -> str:
        kind, _, rest = entry.partition(" ")
        if kind == "EnergyIngredient":  # "EnergyIngredient 20000 20,000 µI"
            return re.sub(r"^(\d+) [\d,]+ ", r"\1 ", rest)
        if kind == "Energy":  # Requious
            have = self.power.get(base(as_options(r["in"][0])[0].partition("x ")[2])) if r.get("in") else None
            return f"{have} RF" if have else "RF"
        if kind == "AspectList":
            return "essentia " + rest.lower()
        return rest if kind in ("GasStack", "MekHeat", "MekLaser", "LifeEssence", "DemonWill") else entry

    @staticmethod
    def merge(entries: list) -> list:
        """Equal slots become one entry with the sum."""
        count, order = collections.Counter(), []
        for e in entries:
            options = e if isinstance(e, list) else [e]
            n = int(options[0].split("x ", 1)[0])
            key = json.dumps([o.split("x ", 1)[1] for o in options] if all(o.startswith(f"{n}x ") for o in options) else e)
            if key not in count:
                order.append((key, isinstance(e, list), n if all(o.startswith(f"{n}x ") for o in options) else 0))
            count[key] += n
        out = []
        for key, many, n in order:
            names = json.loads(key)
            if n == 0:
                out.append(names)
            else:
                out.append([f"{count[key]}x {x}" for x in names] if many else f"{count[key]}x {names[0]}")
        return out

    def grid(self, places: list) -> tuple[list | None, list]:
        xs, ys = sorted({p[0][0] for p in places}), sorted({p[0][1] for p in places})
        x0, y0 = xs[0], ys[0]
        pitch = next((p for p in PITCHES if not any((x - x0) % p for x in xs) and not any((y - y0) % p for y in ys)), None)
        if pitch is None:
            return None, []
        width, height = (xs[-1] - x0) // pitch + 1, (ys[-1] - y0) // pitch + 1
        rows, entries, known = [[0] * width for _ in range(height)], [], {}
        for (x, y), what in places:
            key = json.dumps(what)
            if key not in known:
                known[key] = len(known) + 1
                entries.append(what)
            rows[(y - y0) // pitch][(x - x0) // pitch] = known[key]
        times = collections.Counter(n for row in rows for n in row)
        return rows, [self.times(e, times[i]) for i, e in enumerate(entries, 1)]

    @staticmethod
    def times(e: str | list[str], n: int) -> str | list[str]:
        if isinstance(e, list):
            return [Importer.times(x, n) for x in e]
        k, name = e.split("x ", 1)
        return f"{int(k) * n}x {name}"


def extra_pages(pack: Pack) -> dict:
    """What jei_pages.py knows about the pack. The import works without that file."""
    try:
        import jei_pages
    except ModuleNotFoundError:
        return {"recipes": [], "kinds": {}, "sources": []}
    return jei_pages.pages(pack)


def run(pack: Pack, dump: pathlib.Path) -> dict:
    pages = extra_pages(pack)
    scripts = Scripts(pack.server / "groovy")
    dynamo = pack.server / "scripts/JEI/EnervationDynamo.zs"
    power = {f"{i}:0": int(n) for i, n in re.findall(r"^add\(<([\w:]+)>, (\d+)\);", dynamo.read_text(encoding="utf-8"), re.M)} if dynamo.exists() else {}
    jei = Importer(dump, pack.texts(), power, pages.get("amounts"))
    folder = pack.recipes
    old = folder / "map"
    if not old.exists() and (folder / "recipes.jsonl").exists() and not (folder / "kinds.json").exists():
        old.mkdir()
        for name in ("recipes.jsonl", "items.jsonl", "fluids.jsonl", "ores.json", "stations.json", "natural.json", "counts.json"):
            if (folder / name).exists():
                shutil.copy(folder / name, old / name)

    def rows(name: str) -> list[dict]:
        file = old / name
        return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()] if file.exists() else []

    dumps = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":"))  # noqa: E731
    # Mobs, chests and plants come from the game (jei_dump.py), the world from a file of the pack.
    from_game = jei.rows("jei_sources.jsonl") if (dump / "jei_sources.jsonl").exists() else []
    sources = list(dict.fromkeys(map(dumps, pages["sources"] + from_game)))
    hidden = scripts.hidden - (set() if any('"source":"world"' in s for s in sources) else {SAME_AS_WORLD})

    lines, counts, kinds, burns, info = {}, collections.Counter(), {}, {}, collections.defaultdict(list)
    names = {uid: slug(c) for uid, c in jei.categories.items()}
    made: set[str] = set()

    def add(x: dict) -> None:
        line = dumps(x)
        if line in lines:
            return
        lines[line] = None
        counts[x["kind"]] += 1
        for e in x.get("out", []):
            made.update(base(o.split("x ", 1)[1]) for o in as_options(e))

    raw = jei.rows("jei_recipes.jsonl")
    jei.crusher_extra(raw)
    jei.table_or_basin(raw)
    for r in raw:
        uid = r["c"]
        if uid == FUEL:  # "Smelts 1.5 items", one for each 200 ticks and rounded; the tooltip is exact
            smelts = next((float(m[1].replace(",", "")) for t in r.get("text", []) if (m := re.search(r"Smelts ([\d,.]+) item", t))), None)
            for o in [o for s in r["slots"] for o in jei.options(s)] if smelts else ():
                burns[o.split("x ", 1)[-1]] = round(smelts * 200)
        elif uid in INFORMATION:
            text = " ".join(r.get("text", []))
            about = list(dict.fromkeys(i for s in r["slots"] for o in jei.options(s) for i in jei.listed(o))) if text else []
            if len(about) > MANY:  # the bits of Chisels & Bits: the same page for each of 5,998 blocks
                about = list({base(i): i for i in reversed(about)}.values())
            for i in about:
                if uid != "jei.information" or base(i) not in scripts.no_information:
                    info[i].append(text)
        elif uid not in hidden | NO_PAGE and (x := jei.convert(r, names[uid])):
            add(x)
    exported = set(counts)
    for x in pages["recipes"]:
        if x["kind"] not in exported:
            add(x)

    # What the recipe viewer does not show stays from the older index: kinds of a mod without a category for them.
    kept = collections.Counter()
    machines = {m for c in jei.categories.values() for m in map(base, c["machines"])}
    stations = {k: v for k, v in json.loads((old / "stations.json").read_text(encoding="utf-8")).items()} if (old / "stations.json").exists() else {}
    shown = set(counts)
    for r in rows("recipes.jsonl"):
        kind = r["kind"]
        if kind in shown or RENAMED.search(kind) or stations.get(kind) in machines:
            continue
        results = [base(o.split("x ", 1)[1]) for e in r.get("out", []) for o in as_options(e)]
        if results and all(o in made for o in results) and kind.partition("_")[0] in {k.partition("_")[0] for k in shown}:
            continue
        lines.setdefault(dumps(r), None)
        kept[kind] += 1

    for x in rows("items.jsonl"):
        mine = jei.items.get(x["id"])
        if mine is None:
            jei.items[x["id"]] = {**x, "not_listed": True}
        elif "aspects" in x:
            mine["aspects"] = x["aspects"]
    lost = numbers(pack.server / "scripts")
    listed = blacklist(pack.server / "config/jei/itemBlacklist.cfg")
    for i, x in jei.items.items():
        exact = next((int(m[1].replace(",", "")) for t in x.get("tip", ()) if (m := re.match(r"Burns for ([\d,]+) ticks", t))), None)
        if ticks := exact or burns.get(i):
            x["burn_ticks"] = ticks
        if "%s" in str(x.get("tip")) and (values := lost.get(i) or lost.get(base(i))):
            values = iter(values)
            x["tip"] = [re.sub("%s", lambda m: next(values, m[0]), t) for t in x["tip"]]
        if in_blacklist(i, listed):
            x["hidden"] = True
    for i, texts in info.items():
        (jei.items.get(i) or jei.fluids[i])["info"] = " ".join(dict.fromkeys(texts))
    for x in rows("fluids.jsonl"):
        jei.fluids.setdefault(x["id"], x)

    folder.mkdir(parents=True, exist_ok=True)
    write = lambda name, text: (folder / name).write_text(text, encoding="utf-8")  # noqa: E731
    write("recipes.jsonl", "\n".join(sorted(lines)) + "\n")
    write("sources.jsonl", "".join(s + "\n" for s in sources))
    write("items.jsonl", "\n".join(dumps(jei.items[i]) for i in sorted(jei.items)) + "\n")
    write("fluids.jsonl", "\n".join(dumps(jei.fluids[i]) for i in sorted(jei.fluids)) + "\n")
    write("ores.json", dumps({k: sorted(v) for k, v in sorted(jei.ores.items())}))
    layouts = multiblocks(dump / "multiblocks.json", pack.server / "config/modularmachinery/machinery")
    write("multiblocks.json", dumps(layouts))
    if (pack.folder / "natural.json").exists():
        shutil.copy(pack.folder / "natural.json", folder / "natural.json")
    after = len(scripts.order)  # what the script does not name comes last, in the order of the game
    for n, (uid, c) in enumerate(jei.categories.items()):
        kind = names[uid]
        if not counts[kind] and uid != "minecraft.crafting":
            continue
        title = TITLES.get(uid) or (kind.replace("_", " ") if c["title"].startswith("{*") else c["title"])
        machines = scripts.machines_of(uid, c["machines"])
        if own := [m for m in machines if uid.startswith("requious.") and DISPLAY.search(m)]:  # an icon with a text, such as "Right Clicking", and no machine
            words = [plain(t) for m in own for t in QUOTED.findall(DISPLAY.search(m)[1])]
            title += "".join(f" ({w})" for w in words if w != title)
            machines = [m for m in machines if m not in own]
        kinds[kind] = {"title": title, "mod": c["mod"], "machines": machines, "recipes": counts[kind], "tab": scripts.order.get(uid, after + n)}
        if uid in scripts.structure:
            kinds[kind]["structure"] = scripts.structure[uid]
        stations[kind] = machines[0] if machines else stations.get(kind)
        if (machine := kind.replace("modularmachinery_recipes_", "modularmachinery:")) in layouts:
            stations[kind] = machine
    uids = {kind: uid for uid, kind in KINDS.items()}
    for kind, k in pages["kinds"].items():
        if kind not in exported:
            kinds[kind] = {**k, "recipes": counts[kind], "tab": scripts.order.get(uids.get(kind), after)}
            stations[kind] = k["machines"][0] if k["machines"] else None
    kinds["crafting_shapeless"] = {**kinds["crafting"], "title": "Crafting without a shape", "recipes": counts["crafting_shapeless"]}
    stations["crafting"] = stations["crafting_shapeless"] = "minecraft:crafting_table:0"
    for kind, n in kept.items():
        kinds[kind] = {"title": kind.replace("_", " "), "machines": [stations[kind]] if stations.get(kind) else [], "recipes": n, "not_in_the_viewer": True}
    write("kinds.json", json.dumps(dict(sorted(kinds.items())), ensure_ascii=False, indent=1))
    write("stations.json", dumps({k: v for k, v in stations.items() if v}))
    result = {"recipes": len(lines), "from the older index": dict(kept), "kinds": len(kinds), "items": len(jei.items), "fluids": len(jei.fluids), "ores": len(jei.ores),
              "sources": dict(collections.Counter(json.loads(s)["source"] for s in sources)),
              "hidden by the pack": {c["title"]: c["recipes"] for uid, c in jei.categories.items() if uid in hidden and c["recipes"]},
              "left out": {c["title"]: c["recipes"] for uid, c in jei.categories.items() if uid in INFORMATION | NO_PAGE | {FUEL} and c["recipes"]}}
    write("counts.json", json.dumps({"kinds": dict(counts.most_common()), **result}, ensure_ascii=False, indent=1))
    return result


if __name__ == "__main__":
    print(json.dumps(run(Pack(sys.argv[1]), pathlib.Path(sys.argv[2])), indent=1, ensure_ascii=False))
