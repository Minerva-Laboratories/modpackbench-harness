"""Offline recipe search: what a player looks up in JEI, tooltips and the in-game manuals.

    from recipes import Recipes
    r = Recipes()                                   # or Recipes("folder with recipes.jsonl")
    r.search("induction smelter")                   # [("thermalexpansion:machine:3", "Induction Smelter (Basic)")]
    r.search("dropped by", tips=True)               # also looks in tooltips and information texts
    print(r.ways("minecraft:iron_ingot"))           # start here: every way to get it, one line for each kind of recipe
    for x in r.makes("minecraft:iron_ingot", "furnace"): print(r.show(x))
    r.uses("minecraft:redstone", kind="crafting")
    print(r.drops("diamond ore"))                   # the other direction: what a block, mob, chest or plant gives
    print(r.tree("thermalexpansion:machine:3", 1, stock={"minecraft:iron_ingot:0": 20}))
    r.multiblock("coke")

Items are "mod:name:meta", fluids are plain names. "mod:name" means meta 0 and a display name works too.
In recipes, "2x ore:ingotIron" accepts every item of that ore dictionary name (`members`), "mod:name:*" accepts any
meta, and a list means any one of its entries. `chance` lists percentages in the order of `out`. `needs` is required and
`gives` comes out without being an item or a fluid, such as gases: makes("Hydrogen") and uses("Hydrogen") find them too.

makes() and uses() return the first recipe of each kind, then the second of each kind, and so on: the first few are of
different kinds, and there can be many more. A program that slices the list or leaves a loop over it gets a line about the
rest; a copy such as list(...) or [x for x in ... if ...] is a plain list and says nothing.
"""
import difflib
import itertools
import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent

# Which way some blocks of a structure have to look, as the manual draws it. The other machines of Immersive Engineering form with any direction: the Squeezer
# with its piston, the Assembler and the Automated Workbench with their conveyors.
DIRECTIONS = {
    "IE:MetalPress": "The piston faces down. Both conveyors run the same way, along the row.",
    "IE:BottlingMachine": "The three conveyors run the same way, from the side of the iron sheetmetal to that of the light engineering blocks.",
}

# Where each kind of recipe is made: an item to place or hold, or the name of a multiblock. A pack can replace this with its stations.json.
STATION = {
    "crafting": "minecraft:crafting_table:0", "crafting_shapeless": "minecraft:crafting_table:0",
    "furnace": "minecraft:furnace:0", "sieve": "exnihilocreatio:block_sieve:0",
    "crucible_stone": "exnihilocreatio:block_crucible:1", "crucible_wood": "exnihilocreatio:block_crucible_wood:0",
    "miniaturization": "compactmachines3:fieldprojector:0", "chisel": "chisel:chisel_iron:0",
    "te_furnace": "thermalexpansion:machine:0", "te_furnace_pyrolysis": "thermalexpansion:machine:0",
    "te_pulverizer": "thermalexpansion:machine:1", "te_sawmill": "thermalexpansion:machine:2",
    "te_smelter": "thermalexpansion:machine:3", "te_insolator": "thermalexpansion:machine:4",
    "te_compactor": "thermalexpansion:machine:5", "te_crucible": "thermalexpansion:machine:6",
    "te_refinery": "thermalexpansion:machine:7", "te_transposer": "thermalexpansion:machine:8",
    "te_charger": "thermalexpansion:machine:9", "te_centrifuge": "thermalexpansion:machine:10",
    "te_brewer": "thermalexpansion:machine:12", "te_enchanter": "thermalexpansion:machine:13",
    "te_precipitator": "thermalexpansion:machine:14", "te_extruder": "thermalexpansion:machine:15",
    "te_factorizer": "thermalexpansion:device:10", "te_tapper": "thermalexpansion:device:3",
    "te_fisher": "thermalexpansion:device:4",
    "ie_alloy_kiln": "IE:AlloySmelter", "ie_arc_furnace": "IE:ArcFurnace", "ie_blast_furnace": "IE:BlastFurnace",
    "ie_bottling": "IE:BottlingMachine", "ie_coke_oven": "IE:CokeOven", "ie_crusher": "IE:Crusher",
    "ie_fermenter": "IE:Fermenter", "ie_metal_press": "IE:MetalPress", "ie_mixer": "IE:Mixer",
    "ie_refinery": "IE:Refinery", "ie_squeezer": "IE:Squeezer",
    "ip_reservoir": "IP:Pumpjack", "ip_distillation": "IP:DistillationTower",
    "nc_fission": "nuclearcraft:fission_controller_new_fixed:0", "nc_fusion": "nuclearcraft:fusion_core:0",
    "ie_blueprint": "immersiveengineering:wooden_device0:2", "ie_garden_cloche": "immersiveengineering:metal_device1:13",
    "id_squeezer": "integrateddynamics:squeezer:0", "id_drying_basin": "integrateddynamics:drying_basin:0",
    "id_mechanical_squeezer": "integrateddynamics:mechanical_squeezer:0",
    "id_mechanical_drying_basin": "integrateddynamics:mechanical_drying_basin:0",
    "gc_compressor": "galacticraftcore:machine:12", "gc_circuit_fabricator": "galacticraftcore:machine2:4",
    "gc_nasa_workbench": "galacticraftcore:rocket_workbench:0", "gc_refinery": "galacticraftcore:refinery:0",
    **{f"nc_{m}": f"nuclearcraft:{m}_idle:0" for m in (
        "manufactory", "isotope_separator", "decay_hastener", "fuel_reprocessor", "alloy_furnace", "infuser", "melter",
        "supercooler", "electrolyser", "irradiator", "ingot_former", "pressurizer", "chemical_reactor", "salt_mixer",
        "crystallizer", "dissolver", "extractor", "centrifuge", "rock_crusher")},
}
FIRST = {"crafting": 0, "crafting_shapeless": 1, "furnace": 2, "brewing_stand": 3}  # the first pages of the viewer, when kinds.json has no "tab"
# Pages that only show things: no step of a tree.
LISTS = {"chisel", "item_stage", "mob_drop", "modularmachinery_preview", "extrautils2_block_patterns", "bewitchment_brew",
         "altar_upgrades", "matrix_stabilizers"}
# The viewer shows a tank or a cell that can hold any fluid once for each fluid, with the full one on the left. That is no way to make the fluid.
EMPTYING, ANY_FLUID = "thermalexpansion_transposer_extract", 20
ONCE = {"mekanism_precision_sawmill"}  # its pages have chances up to 1300%, but one run gives the second result once at most (ChanceOutput.checkSecondary)
AMOUNT = re.compile(r"\d[\d.]*(?:-\d[\d.]*)?x ")  # of an item
COUNTED = re.compile(r"\d[\d.,]*x? (?=\S)")  # what a program copies from a recipe together with the name
# The value of a tag that tells one variant of an item from another. An "id" deeper inside is that of something else.
TELLING = re.compile(r'(?:(?:^\{|:\{)id|\b(?:type|Type|Potion|PartType|Material|dynamicmachine|FluidName|gasName|orb|key|brewKey|blueprint|mobId|EntityName)):"([^"]+)"')
# What can stand before the name in `needs` and `gives`: the type in the viewer, and amounts.
BEFORE = re.compile(r"(?:(?:GasStack|HybridFluid|AspectList|MekHeat|MekLaser|LifeEssence|DemonWill|EnergyIngredient|Energy) )?(?:(?:more|less) than )?(?:\d[\d.,-]*%? )*")
POWER = {"\u00b5i", "rf", "fe", "energy"}  # too many recipes need it to search for it
LONGEST = 6000  # letters of the texts of ways() and drops()
DEPTHS = {0: 1, -1: 5, 1: 20}  # a rough effort to work in the overworld, the Nether and the End; 100 for other dimensions
NOTHING = "minecraft:air:0"
told = set()  # (item, what the line was about). Every program is a new process, so an item gets one line about a part of a list and one about an empty list.


def base(item):
    """The id without NBT."""
    return item.split("{", 1)[0]


def split(entry):
    """"3x mod:name:0" -> (3, "mod:name:0"); a range such as "0-2x" gives its average."""
    n, name = entry.split("x ", 1)
    low, _, high = n.partition("-")
    return (float(low) + float(high or low)) / 2 if high else int(low), name


def count(n, what, many=None):
    return f"{n:,} {what if n == 1 else many or what + 's'}"


def cut(text, most):
    return text if len(text) <= most else text[:max(0, most - 3)].rstrip() + "..."


class Found(list):
    """The recipes that makes() and uses() return: a list that says so when a program takes only a part of it."""

    def __init__(self, recipes, tell=None):
        super().__init__(recipes)
        self.tell = tell

    def __getitem__(self, i):
        part = super().__getitem__(i)
        if isinstance(i, slice):
            if len(part) == len(self):
                return Found(part, self.tell)
            if part:
                self.tell(part, f": {len(part)} of {len(self)} shown")
        elif len(self) > 1:
            self.tell([part], f"[{i}] is 1 of {len(self)}")
        return part

    def __iter__(self):
        at = 0
        try:
            for at, x in enumerate(super().__iter__(), 1):
                yield x
        finally:  # also when the program leaves the loop
            if 0 < at < len(self):
                self.tell(super().__getitem__(slice(at)), f": the program stopped at {at} of {len(self)}")

    def __reduce__(self):
        return list, (list(self),)


class Recipes:
    def __init__(self, folder=None):
        self.hints = folder is None  # the lines about what is not shown are for the player; a tool that names a folder does not want them
        folders = [folder] if folder else [HERE, HERE / "generated", HERE.parent / "docs" / "generated"]
        folder = next(pathlib.Path(f) for f in folders if (pathlib.Path(f) / "recipes.jsonl").exists())
        self.items, self.fluids = ({}, {})
        for name, table in (("items", self.items), ("fluids", self.fluids)):
            for x in self.rows(folder / f"{name}.jsonl"):
                x["name"] = re.sub("\u00a7.", "", x["name"])  # colour codes
                table[x["id"]] = x
        self.ores = json.loads((folder / "ores.json").read_text(encoding="utf-8"))
        self.multiblocks = json.loads((folder / "multiblocks.json").read_text(encoding="utf-8"))
        stations, kinds = folder / "stations.json", folder / "kinds.json"
        self.stations = json.loads(stations.read_text(encoding="utf-8")) if stations.exists() else STATION
        self.kinds = json.loads(kinds.read_text(encoding="utf-8")) if kinds.exists() else {}
        self.sources_file, self._sources, self.all_sources = folder / "sources.jsonl", None, []
        self.open_world = stations.exists()  # what nothing makes can be found there; for the rough efforts only, ores count as easy to get
        natural = folder / "natural.json"
        self.guessed, self.unplaced = not natural.exists(), set()  # without the file every ore counts as natural; unplaced: those that sources.jsonl lacks
        names = json.loads(natural.read_text(encoding="utf-8")) if natural.exists() else ["ore:ore*"] if self.open_world else []
        names = [n for name in names for n in (["ore:" + o for o in self.ores if o.startswith(name[4:-1])] if name.endswith("*") and name.startswith("ore:") else [name])]
        self.recipes = self.rows(folder / "recipes.jsonl")
        self.metas, self.ores_of, self.variants = {}, {}, {}  # variants: {id without NBT: ids with NBT}
        for i in self.items:
            self.metas.setdefault(base(i).rsplit(":", 1)[0], set()).add(base(i))
            if "{" in i:
                self.variants.setdefault(base(i), []).append(i)
        for ore in self.ores:
            for i in self.members("ore:" + ore):
                self.ores_of.setdefault(i, []).append(ore)
        self.natural = {i for name in names for i in self.members(name)}
        self._out, self._in = {}, {}
        self.substances = {}  # {name in small letters: name} of what is no item and no fluid
        fields = {k: (index, {}) for index, keys in ((self._out, ("out", "fluids_out", "gives")), (self._in, ("in", "on_relays", "fluids_in", "soil", "needs"))) for k in keys}
        for r in self.recipes:
            for k in fields.keys() & r.keys():
                index, known = fields[k]  # known: entry -> its name, because most entries are there many times
                for e in r[k] if isinstance(r[k], list) else ():
                    if isinstance(e, str):
                        index.setdefault(known.get(e) or known.setdefault(e, self._key(k, e)), []).append(r)
                    else:
                        for x in {known.get(a) or known.setdefault(a, self._key(k, a)) for a in e}:
                            index.setdefault(x, []).append(r)

    @staticmethod
    def rows(file):
        with open(file, encoding="utf-8") as f:
            return [json.loads(line) for line in f]

    # Names

    @staticmethod
    def options(entry):
        return entry if isinstance(entry, list) else [entry]

    @staticmethod
    def name_of(key, entry):
        return entry.split(" ", 1)[1] if key.startswith("fluids") else split(entry)[1]

    def _key(self, field, entry):
        """The name under which an entry of a recipe is found."""
        if field not in ("needs", "gives"):
            return base(self.name_of(field, entry))
        if AMOUNT.match(entry):
            return base(entry.split(" ", 1)[1])
        name = entry[BEFORE.match(entry).end():]
        if name.lower() not in POWER and name not in self.fluids:
            self.substances.setdefault(name.lower(), name)
        return name.lower()

    def members(self, name):
        """Every item id (without NBT) that "ore:x", "mod:name:*" or a plain id stands for."""
        if name.startswith("ore:"):
            return sorted({m for i in self.ores.get(name[4:], []) for m in self.members(i)})
        if name.endswith(":*"):
            return sorted(self.metas.get(name[:-2], {name[:-1] + "0"}))
        return [base(name)]

    def resolve(self, item):
        """An id, "mod:name" or display name -> id. Names of fluids and gases stay as they are, and an amount in front is left out."""
        ids = self._ids(item)
        if len(ids) == 1:
            return ids[0]
        if ids:
            raise KeyError(f"{item!r}: {len(ids)} items have this name; use one of these ids, those with the most recipes first: {self._some(ids)}")
        near = list(dict.fromkeys(base(i) for i, _ in self.search(item, 20)))[:5]
        raise KeyError(f"{item!r}: 0 items have this name; use search() and an id." + (f" Names with these words: {', '.join(near)}" if near else ""))

    def _ids(self, item):
        """The ids that a text can mean: one for an id, whether it exists or not, and all for a display name, those with the most recipes first."""
        if item in self.items or item in self.fluids:
            return [item]
        if counted := COUNTED.match(item):  # "3x minecraft:stick:0" and "1000 lava", but some display names start with a number too
            rest = item[counted.end():]
            if ":" in rest or rest in self.fluids or rest.lower() in self.substances:
                item = rest
        item = item[6:] if item.startswith("fluid:") and item[6:] in self.fluids else item
        if item in self.fluids or item.startswith("ore:") or "{" in item:
            return [item]
        if ":" in item:
            return [item + ":0" if item.count(":") == 1 else item]
        same = [i for i, x in self.items.items() if x["name"].lower() == item.lower()]
        if len(same) > 1:
            same = sorted(dict.fromkeys(map(base, same)), key=lambda i: -sum(len(index.get(k, ())) for index in (self._out, self._in) for k in self._keys(index, i, i)))
        same = same or [i for i, x in self.fluids.items() if x["name"].lower() == item.lower()]
        gas = self.substances.get(item.lower())
        return [gas] if gas and len(same) != 1 else same

    @staticmethod
    def _some(names, most=15):
        return ", ".join(names[:most]) + (f" and {len(names) - most} more" if len(names) > most else "")

    def _unknown(self, item):
        """What to say of an id that nothing here has, with ids that are near to it. "" for one that exists."""
        if item in self.fluids or item.lower() in self.substances:
            return ""
        if item.startswith("ore:"):
            if item[4:] in self.ores or item in self._in or item in self._out:
                return ""
            by_letters = {o.lower(): "ore:" + o for o in self.ores}
            near = [by_letters[o] for o in difflib.get_close_matches(item[4:].lower(), by_letters, 5, 0.8)]
            return "the ore dictionary does not have this name" + (f"; near to it: {', '.join(near)}" if near else "")
        stem, _, meta = base(item).rpartition(":")
        metas = self.metas.get(stem, ())
        if metas and meta == "*" or base(item) in metas or any(base(item) in t for t in (self._in, self._out, self._load_sources())):
            return ""
        if metas:
            numbers = sorted((m.rpartition(":")[2] for m in metas), key=lambda n: (len(n), n))
            return f"no item has this id; {stem} exists with meta {self._some(numbers)}"
        mod, _, path = stem.partition(":")
        near = [s for s in self.metas if s.partition(":")[2] == path]
        near += [base(i) for i, _ in self.search(" ".join(re.findall(r"[a-z0-9]+", path.lower())), 20) if base(i).rpartition(":")[0] not in near] if path else []
        near += difflib.get_close_matches(stem, [s for s in self.metas if s.startswith(mod + ":")], 3)
        return "no item has this id" + (f"; near to it: {', '.join(list(dict.fromkeys(near))[:5])}" if near else "; search() finds ids by name")

    def name(self, item):
        """The display name. An id that exists only with NBT has that of its variants."""
        x = self.items.get(item) or self.fluids.get(item) or self.items.get(base(item))
        if x or base(item) not in self.variants:
            return x["name"] if x else item
        names = list(dict.fromkeys(self.items[i]["name"] for i in self.variants[base(item)]))
        return names[0] + (" or another" if len(names) > 1 else "")

    def _tag(self, item):
        """What the NBT of an item says, in short, such as "{husk}". "" without NBT."""
        tag = item[len(base(item)):]
        if not tag:
            return ""
        value = m[1].rsplit(":", 1)[-1] if (m := TELLING.search(tag)) else self.items[item]["name"] if item in self.items else "..."
        return "{" + cut(value, 40) + "}"

    def search(self, text, limit=30, tips=False):
        """[(id, name)] of items, fluids, gases and the like whose display name or id has every word of the text.

        Shortest names first, and last what the viewer hides. With `tips` the words can also be in the tooltip or the information text.
        """
        words = text.lower().split()

        def has(i, x):
            where = f"{x['name']} {i}".lower()
            if tips and ("tip" in x or "info" in x):
                where += " ".join(("", *x.get("tip", ()), x.get("info", ""))).lower()
            return all(w in where for w in words)
        found = [("hidden" in x, len(x["name"]), i, x["name"]) for table in (self.items, self.fluids) for i, x in table.items() if has(i, x)]
        found += [(False, len(name), name, name + " (no item: a gas, an aspect or the like)")
                  for key, name in self.substances.items() if all(w in key for w in words)]
        return [x[2:] for x in sorted(found)[:limit]]

    # Lookup

    def _keys(self, index, text, item):
        """The names under which an item, a fluid or a gas stands in the recipes. `text` is what the caller wrote for it."""
        if item in self.fluids:
            return [item, self.fluids[item]["name"].lower()]
        if index is self._out and (item.startswith("ore:") or item.endswith(":*")):
            return [item, *self.members(item)]
        keys = [base(item), *("ore:" + o for o in self.ores_of.get(base(item), ())), base(item).rsplit(":", 1)[0] + ":*"]
        return keys + [text.lower()] if text.lower() in self.substances else keys

    def _find(self, index, text, kind=None):
        item = self.resolve(text)
        found, seen = [], set()
        for k in dict.fromkeys(self._keys(index, text, item)):
            for r in index.get(k, ()):
                if id(r) not in seen and (kind is None or r["kind"].startswith(kind)) and self._same(r, index, k, item):
                    seen.add(id(r))
                    found.append(r)
        return found

    def _same(self, r, index, key, item):
        """An item with NBT matches entries with the same NBT and entries without NBT."""
        if "{" not in item:
            return True
        entries = [e for k in (("out", "gives") if index is self._out else ("in", "on_relays", "needs")) for x in r.get(k, []) for e in self.options(x)]
        return any(split(e)[1] in (item, key) for e in entries if AMOUNT.match(e))

    def _by_kind(self, found):
        """{kind: recipes}, the kinds in the order of the pages in the viewer."""
        kinds = {}
        for r in found:
            kinds.setdefault(r["kind"], []).append(r)
        return dict(sorted(kinds.items(), key=lambda x: self.kinds.get(x[0], {}).get("tab", FIRST.get(x[0], 1000))))

    @classmethod
    def _empties(cls, r):
        return r["kind"] == EMPTYING and any(len(cls.options(e)) > ANY_FLUID for e in r.get("fluids_out", ()))

    def makes(self, item, kind=None):
        """Recipes with this item, fluid or gas as a result, the kinds in turns. ways() knows more than recipes.

        `kind` can be the start of a name: "te_" gives many kinds, and "crafting" gives crafting_shapeless too.
        """
        return self._answer("makes", self._out, item, kind)

    def uses(self, item, kind=None):
        """Recipes that take or need this item, fluid or gas, also through an ore dictionary name, the kinds in turns."""
        return self._answer("uses", self._in, item, kind)

    def _answer(self, verb, index, text, kind):
        found = self._find(index, text, kind)
        if not found:
            self._tell_empty(verb, index, text, kind)
        turns = itertools.zip_longest(*self._by_kind(found).values())
        ordered = [r for turn in turns for r in turn if r is not None]
        return Found(sorted(ordered, key=self._empties), lambda part, what: self._tell_part(verb, text, found, part, what))

    def _tell(self, text, line, about="part"):
        """Print a line about what a program does not see, once for an item. An empty list looks like an answer, so it has its own line."""
        key = self.resolve(text), about
        if self.hints and key not in told:
            told.add(key)
            print(line)

    def _tell_part(self, verb, text, found, part, what):
        shown = {r["kind"] for r in part}
        rest = [f"{k} {len(v)}" for k, v in self._by_kind(found).items() if k not in shown]
        short = cut(text, 100)  # an id with NBT can be very long
        line = f"{verb}({short}){what}"
        if rest:
            line += f"; {count(len(rest), 'more kind')}"
            if len(told) < 6:  # a program that asks for many items gets short lines
                # ways() names all kinds that make an item. For the uses this line is the only overview.
                most = 6 if verb == "makes" else sum(size <= 700 for size in itertools.accumulate(len(x) + 2 for x in rest))
                line += f": {', '.join(rest[:most])}{', ...' if len(rest) > most else ''}"
        if verb == "uses":
            return self._tell(text, line + "; uses(item, kind) gives one kind")
        more = [n.partition(" (")[0] for n in self._other_ways(self.resolve(text))]
        self._tell(text, line + f"; ways({short}) lists all" + (f", also {' and '.join(more)}" if more else ""))

    def _tell_empty(self, verb, index, text, kind):
        item = self.resolve(text)
        if not self.hints or (item, "empty") in told:
            return
        others, short = self._by_kind(self._find(index, text)) if kind else {}, cut(text, 100)
        if others:
            line = f"{verb}({short}, {kind}): none of this kind; there are {cut(', '.join(f'{k} {len(v)}' for k, v in others.items()), 160)}"
        elif verb == "makes" and (names := self._other_ways(item)):
            line = f"makes({short}): no recipe, but ways({short}) shows {', '.join(names)}"
        elif unknown := self._unknown(item):
            line = f"{verb}({short}): {unknown}"
        else:
            return
        self._tell(text, line, "empty")

    def multiblock(self, name):
        """Layouts whose name has this text. Layers go from bottom to top, rows by z, letters by x, "." is empty."""
        words = name.lower().split()
        return {k: {**v, "directions": DIRECTIONS[k]} if k in DIRECTIONS else v for k, v in self.multiblocks.items()
                if all(w in f"{k} {v.get('name', '')}".lower() for w in words)}

    def station(self, recipe):
        """The machine for a recipe, or None if it needs no machine or the recipe says it in `note` or `tool`."""
        kind = recipe["kind"]
        if kind == "modular_machine":
            return "modularmachinery:" + recipe["machine"]
        return next((self.stations[k] for k in (kind, "_".join(kind.split("_")[:2])) if k in self.stations), None)

    def info(self, item):
        """The information text of the viewer for an item, or ""."""
        item = self.resolve(item)
        return next((x["info"] for i in (item, base(item)) for x in (self.items.get(i), self.fluids.get(i)) if x and x.get("info")), "")

    # What is found and not made

    def _load_sources(self):
        """{item: [(line of sources.jsonl, what it gives of the item, or None)]}. The file is read when it is first asked for."""
        if self._sources is None:
            self._sources, self.all_sources = {}, self.rows(self.sources_file) if self.sources_file.exists() else []
            for s in self.all_sources:
                gives = [(base(d[0]), d) for d in s.get("drops") or s.get("items") or []]
                listed = {item for item, _ in gives}
                for own in self._blocks(s):  # a block without a list gives itself; one with a list only by silk touch, or not at all
                    if own not in listed:
                        gives.append((own, [own, 1] if s.get("silk_touch") or not listed else None))
                for item, d in gives:
                    self._sources.setdefault(item, []).append((s, d))
            if self.guessed and any(s["source"] == "world" for s in self.all_sources):
                self.unplaced = self.natural - self._sources.keys()
        return self._sources

    @staticmethod
    def _blocks(s):
        """The blocks of a line: the variants of one ore in different stones are in "also"."""
        return [base(b) for b in (s["block"], *s.get("also", ()))] if s["source"] == "world" else []

    def _found(self, item):
        table = self._load_sources()
        return [x for i in self.members(self.resolve(item)) for x in table.get(i, ())] if table else []

    def sources(self, item):
        """The lines of sources.jsonl for an item: blocks in the world, mobs, chests and plants that give it. The block itself counts too."""
        return list({id(s): s for s, _ in self._found(item)}.values())

    def _other_ways(self, item):
        """What ways() has besides recipes, in a few words."""
        found = self.sources(item)
        names = ["the information text of the viewer"] if self.info(item) else []
        for kind, field, what in (("world", "in", "places in the world"), ("mob", "mob", "mobs"), ("chest", "chest", "chests"), ("plant", "plant", "plants")):
            if some := dict.fromkeys(s[field] for s in found if s["source"] == kind):
                names.append(f"{what} ({cut(', '.join(some), 80)})")
        return names

    @staticmethod
    def _average(s, d):
        """How many of an item one block, mob, chest or plant gives."""
        if d is None:
            return 0
        if s["source"] == "world" or len(d) < 4:
            return d[1] if len(d) > 1 else 1
        return (d[1] + d[2]) / 2 * d[3] / 100

    def _hard(self, s, d):
        """A rough effort to get one item from a source."""
        many = self._average(s, d)
        if not many:
            return float("inf")
        if s["source"] == "world":
            share = s.get("percent") or 0  # 0.01 is the smallest number of the viewer: a few blocks of a building, not something to look for
            return (DEPTHS.get(s["dimension"], 100) + (0.05 / share if share > 0.01 else 200)) / many
        return {"mob": 20, "chest": 100}.get(s["source"], 3) / many

    @staticmethod
    def _amount(d):
        """The numbers after an item in a line of a mob, chest or plant."""
        low, high, chance, more = (list(d) + [None] * 5)[1:5]
        text = "" if low is None else f": {low:g}" + ("" if high in (None, low) else f"-{high:g}")
        return text + ("" if chance is None else f", {chance:.3g}%") + (f", {more}" if more else "")

    @staticmethod
    def _place(s):
        """Dimension and heights of a block. The share is that of all blocks at the best height."""
        return f"Y {s['y'][0]} to {s['y'][1]}, best {s['best_y']} ({s['percent']:.2g}%)"

    def _from(self, s, d):
        """Where a source is and how much of an item it gives, in one line."""
        if s["source"] != "world":
            return s[s["source"]] + (f" ({s['mod']})" if s.get("mod") else "") + self._amount(d)
        blocks = self._blocks(s)
        text = f"{s['in']}: {d[0] if d and d[0] in blocks else s['block']}{f' and {len(blocks) - 1} like it' if len(blocks) > 1 else ''}, {self._place(s)}"
        if d is None:
            return text + f", gives {' + '.join(x[0] for x in s['drops'][:3] if x[0] != NOTHING) or 'nothing'}"
        if base(d[0]) not in blocks:
            return text + f", gives {d[1]:.3g}" + (f" (Fortune III {d[4]:.3g})" if len(d) > 4 and d[4] != d[1] else "")
        return text + (", only with silk touch" if len(d) < 3 and s.get("silk_touch") else "")

    def _source_lines(self, item, most=12):
        """The part of ways() after the recipes."""
        found, lines, places = self._found(item), [], {}
        for x in found:
            if x[0]["source"] == "world":
                places.setdefault(x[0]["in"], []).append(x)
        if places:
            lines.append("In the world (heights, and the share of all blocks at the best height):")
            order = lambda x: (x[1] is None, -(x[0].get("percent") or 0) * self._average(*x))  # noqa: E731
            best = sorted((sorted(p, key=order) for p in places.values()), key=lambda p: (p[0][0]["dimension"] != 0, *order(p[0])))
            lines += [f"  {self._from(*p[0])}" + (f"; {count(len(p) - 1, 'more block')}" if len(p) > 1 else "") for p in best[:most]]
            if len(best) > most:
                lines.append(f"  and {cut(', '.join(p[0][0]['in'] for p in best[most:]), 300)}")
        for kind, title in (("mob", "Mobs that drop it (without Looting):"), ("chest", "In chests:"), ("plant", "From plants:")):
            if some := sorted((x for x in found if x[0]["source"] == kind), key=lambda x: -self._average(*x)):
                lines += [title, *(f"  {self._from(*x)}" for x in some[:most])] + ([f"  and {len(some) - most} more"] if len(some) > most else [])
        return lines

    def drops(self, name):
        """What a block, mob, chest or plant gives, as a text: the other direction of ways(). An id, or words of the name."""
        self._load_sources()
        words, exact = name.lower().split(), name if name.count(":") == 2 else name + ":0"
        found = [s for s in self.all_sources if exact in self._blocks(s)] or [
            s for s in self.all_sources
            if all(w in (f"{self.name(s['block'])} {s['block']}" if s["source"] == "world" else s[s["source"]]).lower() for w in words)]
        groups, lines = {}, []
        for s in found:
            groups.setdefault(s["block"] if s["source"] == "world" else id(s), []).append(s)
        for group in groups.values():
            s, listed = group[0], group[0].get("drops") or group[0].get("items") or []
            gives = [d for d in listed if d[0] != NOTHING]
            if s["source"] == "world":
                text = "; ".join(f"{d[0]} ({self.name(d[0])}) {d[1]:.3g}" + (f", Fortune III {d[4]:.3g}" if len(d) > 4 and d[4] != d[1] else "") for d in gives)
                like = f" and {len(s['also'])} like it" if s.get("also") else ""
                lines.append(f"{s['block']} ({self.name(s['block'])}){like} gives {text or ('nothing' if listed else 'itself')}" + (", and itself with silk touch" if s.get("silk_touch") and listed else ""))
                lines += [f"  {x['in']}: {self._place(x)}" for x in group]
                continue
            lines.append(f"{s['source']} {s[s['source']]}" + (f" ({s['mod']})" if s.get("mod") else "") + " gives "
                         + ("; ".join(f"{d[0]} ({self.name(d[0])}){self._amount(d)}" for d in gives) or "nothing"))
            about = [f"{k} {', '.join(map(str, v)) if isinstance(v, list) else v}" for k in ("light", "biomes", "xp") if (v := s.get(k)) not in (None, "", [])]
            lines += ["  " + "; ".join(about)] if about else []
        return self._fit(lines, "more words of the name give less") if lines else f"no block, mob, chest or plant here has the name {name!r}{self._missing()}"

    def _missing(self):
        """An index can be without the pages of the viewer for the world or for mobs. Then nobody should think that nothing gives an item."""
        self._load_sources()
        have = {s["source"] for s in self.all_sources}
        pages = (["blocks in the world"] if "world" not in have else []) + (["mobs", "chests", "plants"] if not have - {"world"} else [])
        return f" (this index does not have the pages for {', '.join(pages)})" if pages else ""

    @staticmethod
    def _fit(lines, how):
        """The lines as a text that is not too long to read."""
        some, size = [], 0
        for x in lines:
            size += len(x) + 1
            if size > LONGEST - 120:
                return "\n".join([*some, f"... {count(len(lines) - len(some), 'more line')}; {how}"])
            some.append(x)
        return "\n".join(some)

    # All ways

    def ways(self, item):
        """Every way to get an item, fluid or gas, as a text: the information text of the viewer, one line for each kind of recipe with a small
        example, then the world, mobs, chests and plants. It does not say which way is the best one."""
        ids = self._ids(item)
        if len(ids) > 1:
            return "\n".join([f"{len(ids)} items have the name {item!r}. ways(id) shows one of them:", *(f"  {self._in_short(i)}" for i in ids[:20])]
                             + ([f"  and {len(ids) - 20} more, see search()"] if len(ids) > 20 else []))
        i = self.resolve(item)
        if unknown := self._unknown(i):
            return f"{i}: {unknown}."
        found, info, tail = self._find(self._out, item), self.info(i), self._source_lines(i)
        emptied = [r for r in found if self._empties(r)] if i in self.fluids else []
        kinds = self._by_kind([r for r in found if r not in emptied] if emptied else found)
        variants = [] if "{" in i else self.variants.get(base(i), [])
        x = self.items.get(i) or self.fluids.get(i) or self.items.get(base(i)) or (self.items[variants[0]] if len(variants) == 1 else {})
        title = self.name(i)
        same = len({base(k) for k, y in self.items.items() if y["name"] == title}) if i not in self.fluids else 1
        gas = self.substances.get(item.lower()) if x else None
        lines = [i + (f" ({title})" if title != i else "") + (f", and {gas} that is no item" if gas else "") + (f"; {count(same - 1, 'other item has', 'other items have')} this name" if same > 1 else "")]
        if len(variants) > 1:
            names = list(dict.fromkeys(self.items[v]["name"] for v in variants))
            lines.append(f"It exists in {len(variants)} variants with NBT ({cut(self._some(names, 4), 200)}). What follows is for any of them; search(name) has the full ids, and ways() takes them.")
        if info:
            lines.append("Information: " + cut(info, 1200) + (f" (r.info({i!r}) has all of it)" if len(info) > 1200 else ""))
        if kinds:
            lines.append(f"{count(sum(map(len, kinds.values())), 'recipe')} of {count(len(kinds), 'kind')}. Kind: page, machine, how many; an example with few things")
            heads = [f"  {k}: {self._page(k, v[0])}, {len(v):,}" for k, v in kinds.items()]
            space = (LONGEST - 400 - sum(len(line) + 1 for line in lines + heads + tail)) // len(kinds) - 2
            names = set(self._keys(self._out, item, i))
            first = next(iter(kinds))
            longer = [k for k in kinds if k != first and k.startswith(first)]
            for head, some in zip(heads, kinds.values()):
                least = min(map(self._size, some))
                example = min((self._example(r, names, i) for r in some if self._size(r) == least), key=len) if space > 25 else ""
                lines.append(head + (f"; {cut(example, min(170, space))}" if example else ""))
            lines.append(f"  for x in r.makes({item!r}, {first!r}): print(r.show(x)) prints one kind in full" + (f", here with {' and '.join(longer)}" if longer else ""))
        if emptied:
            lines.append(f"Out of a container that already holds it: {count(len(emptied), 'container')} of the kind {EMPTYING}")
        lines += tail
        if not kinds:
            if not tail:
                lines.append(f"The viewer shows no {'other ' if info else ''}way to {'make' if emptied else 'get'} it{self._missing()}.")
            if x.get("tip"):
                lines.append("Tooltip: " + cut("; ".join(x["tip"]), 500))
        return self._fit(lines, "r.makes(item, kind) and r.sources(item) have the rest")

    def _in_short(self, i):
        """One line about an item, for a list of items that have the same name."""
        kinds = self._by_kind(self._find(self._out, i))
        ways = ([f"{count(sum(map(len, kinds.values())), 'recipe')} of {count(len(kinds), 'kind')}"] if kinds else []) + self._other_ways(i)
        return f"{i}: {'; '.join(ways) or 'no way to get it'}, {count(len(self._find(self._in, i)), 'recipe takes', 'recipes take')} it"

    def _page(self, kind, recipe):
        """The title of a page of the viewer, and the machine."""
        x = self.kinds.get(kind, {})
        machines = x.get("machines") or [m for m in [self.station(recipe)] if m]
        title, machine = cut(x.get("title", ""), 40), cut(self._machine(kind, x.get("title", ""), machines[0]), 60) if machines else ""
        title = "" if title.lower() in (machine.lower(), kind.replace("_", " ")) else title
        return ", ".join(t for t in (title, machine) if t) + (f" or {len(machines) - 1} more" if len(machines) > 1 and machine else "") or "no machine"

    def _machine(self, kind, title, machine):
        """The name of a machine. A block of a large one has no name, and Modular Machinery puts a blueprint there: then where the layout is, or nothing."""
        name = self.name(machine)
        if name != machine and base(machine) != "modularmachinery:itemblueprint:0":
            return name
        if machine in self.multiblocks:
            return f"multiblock({(self.multiblocks[machine].get('name') or machine.partition(':')[2]).lower()!r})"
        return next((f"multiblock({words!r})" for words in (title.lower(), kind.partition("_")[2].replace("_", " ")) if words and self.multiblock(words)), "")

    def _size(self, r):
        """Small for a recipe that takes few things, and then for one that takes them from any mod."""
        parts = [self.options(e)[0] for k in ("in", "on_relays", "fluids_in", "needs") if isinstance(r.get(k), list) for e in r[k]]
        return not parts, len(parts), sum(split(p)[0] for p in parts if AMOUNT.match(p)), not any("x ore:" in p for p in parts)

    def _example(self, r, names, item):
        """A recipe in short, seen from one of its results, which is written as "this"."""
        def part(field, e):
            first, more = self.options(e)[0], len(self.options(e)) - 1
            text = base(first) + (self._tag(split(first)[1]) if AMOUNT.match(first) else "")
            text = re.sub(r"^\w+ (?=\d)", "", text) if text[0].isalpha() else text  # the type before the amount
            return text + (" mB" if field.startswith("fluids") else "") + (f" or {more} more" if more else "")
        takes = " + ".join(part(k, e) for k in ("in", "on_relays", "fluids_in", "needs") if isinstance(r.get(k), list) for e in r[k])
        mine, others = "", 0
        for k in ("out", "fluids_out", "gives"):
            for n, e in enumerate(r.get(k, [])):
                own = next((o for o in self.options(e) if self._key(k, o) in names and ("{" not in o or "{" not in item or o.endswith(item))), None)
                if own is None or mine:
                    others += 1
                    continue
                amount = re.search(r"\d[\d.,-]*x?", own)
                mine = (amount[0] + (" mB " if k == "fluids_out" else " ") if amount else "") + "this" + (self._tag(split(own)[1]) if "{" not in item and AMOUNT.match(own) else "")
                if k == "out" and self._chance(r, n) != 100:
                    mine += f" ({self._chance(r, n):.4g}%)"
        return f"{takes or 'see show()'} -> {mine}" + (f" + {others} more" if others else "")

    @staticmethod
    def _chance(r, i):
        """The percentage of a result."""
        chances = r.get("chance", ())
        return chances[i] if i < len(chances) else 100

    def _share(self, r, i):
        """How often one run gives a result, on average."""
        chance = self._chance(r, i)
        return (min(chance, 100) if r["kind"] in ONCE else chance) / 100

    # Text

    def show(self, r):
        """One recipe as a short text."""
        def side(key, chances=()):
            parts = []
            for i, e in enumerate(r.get(key, [])):
                first = self.options(e)
                text = " | ".join(first[:4]) + (f" | ... {len(first)} options" if len(first) > 4 else "")
                plain = None if key.startswith("fluids") or "ore:" in first[0] else split(first[0])[1]
                if plain and (name := self.name(plain)) != plain:
                    text += f" ({name}{', with this NBT' if '{' in plain and plain not in self.items else ''})"
                if i < len(chances) and chances[i] != 100:
                    text += f" {chances[i]}%"
                parts.append(text + (" mB" if key.startswith("fluids") else ""))
            return parts
        text = " + ".join(side("in") + side("fluids_in")) or "nothing"
        text += " -> " + (" + ".join(side("out", r.get("chance", ())) + side("fluids_out")) or "nothing")
        rest = {k: v for k, v in r.items() if k not in ("kind", "in", "out", "fluids_in", "fluids_out", "chance", "slots")}
        return f"[{r['kind']}] {text}" + (f"  {json.dumps(rest, ensure_ascii=False)}" if rest else "")

    # Costs

    def _efforts(self, stock):
        """A rough effort per item: the cheapest way through all recipes. Only used to choose between recipes.

        A tenth of the effort of the machine and the tool is added, unless they are in stock.
        """
        effort, best = {"empty hand": 0, "water": 0.1, "lava": 5}, {}
        if self.open_world:  # what nothing makes has to be found
            needed = {m for r in self.recipes for e in r.get("in", []) + r.get("on_relays", []) for o in self.options(e) for m in self.members(split(o)[1])}
            sources = self._load_sources()
            effort |= {"a large machine": 500} | {m: 200 for m in needed if m not in self._out} | dict.fromkeys(self.natural, 1) | dict.fromkeys(self.unplaced, 100)
            for m, places in sources.items():
                hard = min(self._hard(*x) for x in places)
                if hard < effort.get(m, float("inf")) or m in self.natural and hard < float("inf"):
                    effort[m] = hard
        for i in stock:
            effort[i] = 0.001
        # The recipes, what they take as numbers of entries, and what they make. An entry has a list of (amount, item), any of which will do; most
        # entries are in many recipes. `cost` is the effort of the best item of an entry, and only recipes with a cost that went down are looked at again.
        table, entries, takers = [], {}, []

        def entry(key, options):
            if key not in entries:
                entries[key] = len(entries), options()
                takers.append([])
            return entries[key][0]

        def items_of(e):
            return lambda: [(split(o)[0], m) for o in self.options(e) for m in ([split(o)[1]] if "{" in o else self.members(split(o)[1]))]

        def fluids_of(e):
            return lambda: [(int(o.split(" ")[0]) / 1000, o.split(" ", 1)[1]) for o in self.options(e)]

        plain = {split(o)[1] for r in self.recipes for e in r.get("out", []) for o in self.options(e) if "{" not in o}
        for r in self.recipes:
            outs = []
            for i, e in enumerate(r.get("out", [])):
                n, name = split(self.options(e)[0])
                n *= self._share(r, i)
                if n > 0:
                    outs += [(m, n) for m in ([name] if "{" in name else self.members(name)[:1])]
                    if "{" in name and base(name) not in plain:  # such as a machine, which always comes with settings
                        outs.append((base(name), n))
            outs += [(self.name_of("fluids", self.options(e)[0]), int(self.options(e)[0].split(" ")[0]) / 1000 or 1)
                     for e in r.get("fluids_out", [])]
            ins = [entry(("item", *self.options(e)), items_of(e)) for e in r.get("in", []) + r.get("on_relays", [])]
            ins += [entry(("fluid", *self.options(e)), fluids_of(e)) for e in r.get("fluids_in", [])]
            if r["kind"] == "scavenge":
                tools = r.get("tool", ["empty hand"])
                ins = [entry(("tool", *tools), lambda: [(0.1, t) for t in tools])]
            station = self.station(r)
            if station in self.items and not r["kind"].startswith("crafting"):
                ins.append(entry(("tool", station), lambda: [(0.1, station)]))
            elif station in self.multiblocks:
                parts = [p.split("x ", 1) for p in self.multiblocks[station].get("materials", ())]
                ins += [entry(("part", n, name), lambda: [(int(n) / 10, name)]) for n, name in parts if name in self.items]
            elif station and self.open_world and not r["kind"].startswith("crafting"):
                ins.append(entry(("tool", "a large machine"), lambda: [(0.1, "a large machine")]))
            if r["kind"] not in LISTS and not self._empties(r):
                for i in ins:
                    takers[i].append(len(table))
                table.append((r, ins, outs))
        cost, places = [], {}
        for i, options in entries.values():
            cost.append(min((n * effort[m] for n, m in options if m in effort), default=float("inf")))
            for n, m in options:
                places.setdefault(m, []).append((i, n))
        look = bytearray(b"\1" * len(table))
        while any(look):
            for at, (r, ins, outs) in enumerate(table):
                if not look[at]:
                    continue
                look[at] = 0
                total = 1
                for i in ins:
                    total += cost[i]
                if total == float("inf"):
                    continue
                for m, n in outs:
                    if total / n < effort.get(m, float("inf")) * 0.999:
                        effort[m], best[m] = total / n, r
                        for i, n_in in places.get(m, ()):
                            if n_in * effort[m] < cost[i]:
                                cost[i] = n_in * effort[m]
                                for other in takers[i]:
                                    look[other] = 1
        return effort, best

    def _origin(self, item):
        """The end of a line of a tree for what is found and not made, or None."""
        found = self._found(item) if self.open_world and item not in self.fluids else []
        s, d = min(found, key=lambda x: self._hard(*x), default=(None, None))
        if self._average(s or {}, d):
            return f"  from {'the world, ' if s['source'] == 'world' else s['source'] + ' '}{self._from(s, d)}"
        if item in self.unplaced:
            return "  perhaps from the world: it is an ore, but the viewer has no place for it"
        return "  from the world" if item in ("water", "lava") or item in self.natural else None

    def tree(self, item, count=1, stock=None, depth=12):
        """How to get `count` of an item from `stock` ({id: count}): an indented text, cheapest known recipes first.

        A guide, not a proof: machines, tools and power are not listed, and the choice of recipe is a rough estimate. ways() shows all of them.
        """
        stock = {self.resolve(k): v for k, v in (stock or {}).items()}
        effort, best = self._efforts(stock)
        lines, raw = [], {}

        def need(options, n, level, path):
            for _, m in options:
                take = min(n, stock.get(m, 0))
                if take > 0:
                    stock[m] -= take
                    n -= take
                    lines.append("  " * level + f"{take:g}x {m} ({self.name(m)}) from stock")
            if n <= 1e-9:
                return
            m = min((m for _, m in options), key=lambda m: (m in path, effort.get(m, float("inf")), not m.startswith("minecraft:"), m))
            r = best.get(m)
            head = "  " * level + (f"{n * 1000:g} mB {m}" if m in self.fluids else f"{n:g}x {m} ({self.name(m)})")
            if r is None or m in path or level >= depth:
                raw[m] = raw.get(m, 0) + n
                lines.append(head + (self._origin(m) or ("  no full chain known, see makes()" if r is None and m in self._out else "  no recipe known" if r is None
                                                         else "  repeats" if m in path else "  ...")))
                return
            made, chance = 0, 100
            for i, e in enumerate(r.get("out", [])):
                k, name = split(self.options(e)[0])
                if m in (name, base(name)) or m in self.members(name):
                    made += k * self._share(r, i)
                    chance = min(chance, self._chance(r, i))
            for e in r.get("fluids_out", []):
                if self.name_of("fluids", self.options(e)[0]) == m:
                    made += int(self.options(e)[0].split(" ")[0]) / 1000
            runs = n / made
            if "chance" not in r and m not in self.fluids and "scavenge" not in r["kind"]:
                runs = -(-n // made)
            lines.append(head + f"  <- {runs:g} runs of {r['kind']}" + (f", chance {chance:.3g}%" if chance != 100 else "")
                         + (f" with {' or '.join(map(self.name, r['tool'][:3]))}" if r.get("tool") else ""))
            if r["kind"] == "scavenge":
                raw[m] = raw.get(m, 0) + n
                return
            for e in r.get("in", []) + r.get("on_relays", []):
                k = split(self.options(e)[0])[0]
                opts = [(k, x) for o in self.options(e)
                        for x in ([split(o)[1]] if "{" in o else self.members(split(o)[1]))]
                need(opts, k * runs, level + 1, path | {m})
            for e in r.get("fluids_in", []):
                k = int(self.options(e)[0].split(" ")[0]) / 1000
                need([(k, o.split(" ", 1)[1]) for o in self.options(e)], k * runs, level + 1, path | {m})

        need([(count, self.resolve(item))], count, 0, frozenset())
        lines.append("raw: " + ", ".join(f"{n:g}x {m}" for m, n in sorted(raw.items())))
        return "\n".join(lines)


if __name__ == "__main__":
    import sys
    index = Recipes()
    index.hints = False  # everything is printed here
    if len(sys.argv) < 3:
        sys.exit("recipes.py search|tips|ways|makes|uses|drops|tree|multiblock TEXT")
    verb, text = sys.argv[1], " ".join(sys.argv[2:])
    if verb in ("makes", "uses", "tree"):
        try:
            index.resolve(text)
        except KeyError as e:  # a name of several items, or of none
            sys.exit(e.args[0])
    if verb in ("makes", "uses"):
        found = list(getattr(index, verb)(text))
        extra = ["Information: " + index.info(text)] if verb == "makes" and index.info(text) else []
        extra += index._source_lines(text) if verb == "makes" else []
        for line in extra + [index.show(recipe) for recipe in found]:
            print(line)
        if not found and not extra:
            print("nothing for this id; search finds ids by name")
    elif verb in ("ways", "drops"):
        print(getattr(index, verb)(text))
    elif verb == "multiblock":
        for title, layout in index.multiblock(text).items():
            print(title, json.dumps(layout, indent=1))
    elif verb in ("search", "tips"):
        for found in index.search(text, tips=verb == "tips"):
            print(*found, sep="  ")
    else:
        print(index.tree(text))
