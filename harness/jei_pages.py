"""Pages that Just Enough Items shows in the game and that the export of harness/export_jei.py does not have, read from files of the installed pack.

    pages(pack) -> {"recipes": [...], "kinds": {kind: {"title", "mod", "machines"}}, "sources": [...], "amounts": function(recipe) -> recipe, "without_info": [ids]}

recipes and sources have the format of recipes.jsonl and sources.jsonl. amounts() completes a recipe of the export with what its page shows and the export lost:
heat, laser energy, essentia, life essence and will of Modular Machinery, all heights of the laser drill, and conditions that are only drawn. without_info are the
items whose information text the pack takes away. What stands only in classes is in jei_pages.json of the pack's folder; a pack without that file has no such pages.

    jei_pages.py PACK      print how many there are of each
"""
from __future__ import annotations

import collections
import json
import pathlib
import re
import sys
import zipfile
from xml.etree import ElementTree

from pack import Pack

ITEM = re.compile(r"item\('([\w.]+:[\w.]+)(:\*)?'(?:, ?(\d+))?\)(?:\.withNbt\(\[(.*?)\]\))?")
STONES = re.compile(r"undergroundbiomes:(?:igneous|metamorphic|sedimentary)_(.+):\d+")  # Underground Biomes: three groups of eight stones, each with its own ores
NEEDS = ("aspect", "mekheat", "meklaser", "lifeessence", "will")


def two_digits(x: float) -> float:
    """As jeresources.api.drop.LootDrop.chanceString writes an average."""
    return float(f"{x:.2g}")


def item_id(text: str, sign: str = ":") -> str:
    """"mod:name", "mod:name:meta" or "mod:name:meta:{tag}" -> "mod:name:meta{tag}"."""
    mod, name, *rest = text.replace(sign, ":", 2).split(":", 3)
    return f"{mod}:{name}:{rest[0] if rest else 0}{rest[1] if len(rest) > 1 else ''}"


# World Gen of Just Enough Resources

def world(file: pathlib.Path, facts: dict) -> list[dict]:
    """The page "World Gen". With diyData=true jeresources reads it from this file only (json.WorldGenAdapter), and shows for each block of a dimension
    the share of all blocks at each height, whether it needs silk touch, and the average drops without Fortune and with Fortune 1 to 3.
    The stone variants of Underground Biomes that drop the same become one entry: the shares are added, the other blocks are in "also"."""
    if not file.exists():
        return []
    no_block, names = set(facts["no_block"]["ids"]), facts["dimensions"]
    groups = collections.defaultdict(list)
    for x in json.loads(file.read_text(encoding="utf-8")):
        dimension, word = re.fullmatch(r"Dim (-?\d+): (.*)", x["dim"]).groups()
        # Between two points of the file the share is the same, so that the points alone would do, but the sum of several stones needs all heights.
        shares, last = [0.0] * 256, (0, 0.0)
        for y, share in ((int(a), float(b)) for a, b in (p.split(",") for p in x["distrib"].split(";") if p)):
            shares[last[0]:y] = [last[1]] * (y - last[0])
            shares[y], last = share, (y, share)
        if not any(shares):
            continue
        drops = {item_id(d["itemStack"]): [d["fortunes"].get(str(n), 0) for n in range(4)] for d in x.get("dropsList") or ()}
        drops.pop("minecraft:air:0", None)
        block = item_id(x["block"]).split("{")[0]
        if block.rsplit(":", 1)[0] in no_block:
            if not drops:
                continue
            block = next(iter(drops))
        stone = STONES.fullmatch(block)
        groups[stone[1] if stone else block, int(dimension), bool(x.get("silktouch")), tuple(sorted(drops))].append((block, shares, drops))
        names.setdefault(dimension, word)
    out = []
    for (_, dimension, silk, dropped), entries in groups.items():
        entries.sort(key=lambda e: e[0])
        shares = [sum(s) for s in zip(*(e[1] for e in entries))]
        heights = [y for y, share in enumerate(shares) if share > 0]
        best = max(heights, key=shares.__getitem__)
        weights = [sum(e[1]) for e in entries]
        block, *also = dict.fromkeys(e[0] for e in entries)
        line = {"source": "world", "block": block} | ({"also": also} if also else {})
        # The page writes "<0.01%" when it is less.
        line |= {"dimension": dimension, "in": names[str(dimension)], "y": [heights[0], heights[-1]], "best_y": best, "percent": max(round(100 * shares[best], 2), 0.01)}
        if silk:
            line["silk_touch"] = True
        line["drops"] = [[d, *(two_digits(sum(w * e[2][d][n] for w, e in zip(weights, entries)) / sum(weights)) for n in range(4))] for d in dropped]
        out.append(line)
    return sorted(out, key=lambda s: (abs(s["dimension"]), s["dimension"], s["block"]))


# Throwing In Fluid

def thrown(server: pathlib.Path, facts: dict) -> list[dict]:
    """The page of jetif. The mod has its recipes in its classes; some depend on a switch of Applied Energistics."""
    settings = server / "config/AppliedEnergistics2/AppliedEnergistics2.cfg"
    on = set(re.findall(r"^\s*B:(\w+)=true", settings.read_text(encoding="utf-8"), re.M)) if settings.exists() else set()
    recipes = [r for r in facts["thrown_in_fluid"]["recipes"] if "setting" not in r or r["setting"] in on]
    return [{"kind": "thrown_in_fluid", **{k: v for k, v in r.items() if k != "setting"}} for r in recipes]


# The three pages of the pack's own scripts

def script_items(text: str) -> list[str]:
    """What item('mod:name', meta).withNbt([...]) stands for. A tag on any meta only makes the picture nicer, so it is left out there."""
    return [f"1x {name}:*" if any_meta else f"1x {name}:{meta or 0}" + (f"{{{re.sub(r'[ ' + chr(39) + ']', '', tag)}}}" if tag else "")
            for name, any_meta, meta, tag in ITEM.findall(text)]


def script_lines(file: pathlib.Path) -> list[str]:
    lines = (line.strip() for line in file.read_text(encoding="utf-8").splitlines()) if file.exists() else ()
    return [line for line in lines if not line.startswith("//")]


def inner(text: str) -> tuple[str, str]:
    """(what is in the first pair of brackets, what follows it)"""
    start = text.index("(")
    depth = 0
    for i in range(start, len(text)):
        depth += (text[i] == "(") - (text[i] == ")")
        if depth == 0:
            return text[start + 1:i], text[i + 1:]
    raise ValueError(text)


def one_or_all(options: list[str]) -> list:
    return [options[0] if len(options) == 1 else options]


def own_pages(groovy: pathlib.Path) -> tuple[list[dict], dict[str, dict], list[str]]:
    """Altar Upgrades, Runic Matrix Stabilizers and Lightning Conversion of CustomCategories.groovy, with the words of its category classes."""
    scripts, lang = groovy / "postInit/modspecific", groovy / "assets/divine_journey_2/lang/en_us.lang"
    pages = script_lines(scripts / "jei/CustomCategories.groovy")
    if not pages:
        return [], {}, []
    texts = dict(line.split("=", 1) for line in lang.read_text(encoding="utf-8").splitlines() if "=" in line and not line.startswith("#"))
    say = lambda key, *values: re.sub("\u00a7.", "", texts["dj2.jei." + key]) % values  # noqa: E731
    recipes = []

    # AltarUpgradeStorage.Entry.getUpgradeDescription: a sword multiplies, a wand adds 64 for each point, a pentacle adds to the gain, a cup may do both.
    signed = lambda x: f"{'-' if x < 0 else '+'}{x}"  # noqa: E731
    upgrades = []
    for line in script_lines(scripts / "bewitchment/Altar.groovy"):
        if not (m := re.match(r"(addJei\()?add(Sword|Wand|Pentacle|Cup)(?=\()", line)):
            continue
        call, after = inner(line[m.end():])
        values = [float(v) for v in re.search(r"((?:, ?-?[\d.]+)+)(?:, ?false)?$", call)[1].split(",")[1:]]
        kind = m[2].lower()
        gain, factor = (int(values[0]), 0) if kind == "pentacle" else (int(values[1]), values[0]) if kind == "cup" else (0, values[0])
        text = (say("bewitchment.nothing") if not gain and not factor else say("bewitchment.sword", f"*{factor}") if kind == "sword"
                else say("bewitchment.wand", signed(round(factor * 64, 3))) if kind == "wand" else say("bewitchment.pentacle", signed(gain)) if kind == "pentacle"
                else say("bewitchment.cup_add", signed(gain)) if not factor else say("bewitchment.cup_times", f"*{factor}") if not gain
                else say("bewitchment.cup_both", signed(gain), f"*{factor}"))
        more = re.search(r"translateToLocal\('dj2\.jei\.([\w.]+)'\)", after)
        note = "; ".join([say(f"bewitchment.type.{kind}"), text] + ([say(more[1])] if more else []))
        items = script_items(after if m[1] else call)
        upgrades.append((["sword", "wand", "pentacle", "cup"].index(kind), gain, factor, {"kind": "altar_upgrades", "in": one_or_all(items), "note": note}))
    recipes += [u[3] for u in sorted(upgrades, key=lambda u: u[:3])]

    # MatrixStabilityStorage.Entry.getDescription
    blocks = []
    for line in script_lines(scripts / "thaumcraft/MatrixStability.groovy"):
        if m := re.search(r"block\('([\w:]+)'\), ([\d.]+)(?:, ([\d.]+))?", line):
            more, less = float(m[2]), float(m[3] or 0)
            note = [say("thaumcraft.matrix.base")] + ([say("thaumcraft.matrix.increase", more)] if more else []) + ([say("thaumcraft.matrix.decrease", less)] if less else [])
            blocks.append((-more, {"kind": "matrix_stabilizers", "in": [f"1x {m[1]}:*"], "note": " ".join(note)}))
    recipes += [b[1] for b in sorted(blocks, key=lambda b: b[0])]

    for line in script_lines(scripts / "lightningcraft/LightningConversion.groovy"):
        if m := re.search(r"new LightningConversionRecipe\(\[(.*)\], (item\(.*\))\)$", line):
            recipes.append({"kind": "lightning_conversion", "in": script_items(m[1]), "out": script_items(m[2]), "note": say("lightningcraft.lightning.instruction")})

    lists = {m[1]: m[2] for line in pages if (m := re.match(r"def (\w+) = (\[.*\])$", line))}
    machines = [[i[3:] for i in script_items(lists.get(m[1], m[1]))] for line in pages if (m := re.match(r"\.catalyst\((.*)\)$", line))]
    ids = [m[1] for line in pages if (m := re.match(r"\.id\((\w+)\.UID\)", line))]
    names = {"AltarUpgradeCategory": ("altar_upgrades", "altar_upgrades"), "LightningCategory": ("lightning_conversion", "lightning"),
             "MatrixStabilizerCategory": ("matrix_stabilizers", "matrix_stability")}
    kinds = {}
    for (kind, uid), items in zip((names[i] for i in ids), machines, strict=True):
        kinds[kind] = {"title": texts[f"jei.category.divine_journey_2.{uid}.name"], "mod": "Divine Journey 2", "machines": items}
    return recipes, kinds, [i[3:] for line in pages if line.startswith("mods.jei.description.remove(") for i in script_items(line)]


# What a page of the export shows and the export lost

def names_of(entries: list) -> list[str]:
    """The entries of a recipe, in order and without tags; "" for what has more than one option, which both sides may name in different ways."""
    return sorted(e.split("{")[0] if isinstance(e, str) and "x ore:" not in e else "" for e in entries)


class Machinery:
    """The amounts of Modular Machinery (with Modular Diversity and Modular Magic), from the files that its machines use."""

    def __init__(self, folder: pathlib.Path):
        self.known = collections.defaultdict(list)
        for file in sorted(folder.rglob("*.json")) if folder.exists() else ():
            r = json.loads(file.read_text(encoding="utf-8"))
            sides = {"input": [], "output": []}
            for q in r["requirements"]:
                if q["type"] == "item":
                    name = q["item"] if q["item"].startswith("ore:") else item_id(q["item"], "@")
                    tag = json.dumps(q["nbt"], sort_keys=True) if "nbt" in q else ""  # only tells two slots of the same item apart
                    sides[q["io-type"]].append(f"{q.get('amount', 1)}x {name}{tag}")
            special = [q for q in r["requirements"] if q["type"] in NEEDS]
            if special:
                self.known[r["machine"], tuple(names_of(sides["output"]))].append((sides["input"], special))

    def complete(self, r: dict) -> dict:
        lost = [e for k in ("needs", "gives") for e in r.get(k, ()) if isinstance(e, str) and self.type_of(e)]
        machine = r["kind"].removeprefix("modularmachinery_recipes_")
        if not lost or machine == r["kind"]:
            return r
        aspects = {e.split()[-1].lower() for e in lost if self.type_of(e) == "aspect"}
        mine = collections.Counter(names_of(r.get("in", [])))
        found = []
        for inputs, special in self.known.get((machine, tuple(names_of(r.get("out", [])))), ()):
            if aspects != {q["aspect"] for q in special if q["type"] == "aspect"}:
                continue
            # The export joins equal slots and may show an ore name with one member as that item: what is plain here has to be there too.
            theirs = collections.Counter(names_of(self.joined(inputs)))
            if not [e for e in theirs - mine if e] and len(self.joined(inputs)) == len(r.get("in", [])) and special not in found:
                found.append(special)
        if len(found) != 1:  # better no amount than a wrong one
            return r
        # The same type can be on both sides with different amounts.
        amounts = {(q["io-type"], q["type"], q.get("aspect") or q.get("willtype", "").replace("raw", "default")): self.text(q) for q in found[0]}

        def with_amount(side, entry):
            what = self.type_of(entry) if isinstance(entry, str) else None
            return amounts.get((side, what, entry.split()[-1].lower() if what in ("aspect", "will") else ""), entry) if what else entry
        return r | {k: [with_amount(side, e) for e in r[k]] for k, side in (("needs", "input"), ("gives", "output")) if k in r}

    @staticmethod
    def type_of(entry: str) -> str | None:
        """The kind of an entry without its amount, such as "MekHeat Heat" or "AspectList Machina"."""
        return {"AspectList": "aspect", "MekHeat": "mekheat", "MekLaser": "meklaser", "LifeEssence": "lifeessence", "DemonWill": "will"}.get(entry.split(" ")[0])

    @staticmethod
    def joined(entries: list[str]) -> list[str]:
        count = collections.Counter()
        for n, name in (e.split("x ", 1) for e in entries):
            count[name] += int(n)
        return [f"{n}x {name}" for name, n in count.items()]

    @staticmethod
    def text(q: dict) -> str:
        """The amount as the renderer of the mod writes it, and first."""
        if q["type"] == "mekheat":
            return f"more than {q['temperatureRequiredMin']} heat"  # the words of RendererMekHeat: it has to be that hot, and none is used up
        if q["type"] == "meklaser":  # RendererMekLaser.getTooltip
            power, unit = next((p, u) for p, u in ((1e9, "GJ"), (1e6, "MJ"), (0, "kJ")) if q["energy"] >= p)
            return f"{q['energy'] / (power or 1e3):.12g} {unit} laser energy"
        if q["type"] == "aspect":
            return f"{q['amount']} essentia {q['aspect']}"
        return f"{q['essenceamount']} LP life essence" if q["type"] == "lifeessence" else f"{q['willamount']} {q['willtype'].replace('raw', 'default')} will"


class Drill:
    """All heights of the laser drill of Industrial Foregoing. Its page has a button for the next ones, and the export pressed no button."""

    def __init__(self, file: pathlib.Path, biomes: dict):
        self.biomes, self.entries = biomes, {}
        for x in json.loads(file.read_text(encoding="utf-8")) if file.exists() else ():
            # An item that is there twice has one page, with the lens of the first (LaserDrillEntry.LASER_DRILL_UNIQUE_VALUES).
            self.entries.setdefault(x["item"], (x["color"], []))[1].extend(x["rarity"])

    def text(self, r: dict) -> str:
        shown = {k: [self.biomes.get(b, b) for b in map(str.strip, r[k].split(",")) if b and self.biomes.get(b, b)] for k in ("whitelist", "blacklist")}
        where = "only " + ", ".join(shown["whitelist"]) if shown["whitelist"] else "any"
        return f"Y {r['depth_min']}-{r['depth_max']}, weight {r['weight']}, biomes: {where}" + (" but not " + ", ".join(shown["blacklist"]) if shown["blacklist"] else "")

    def complete(self, r: dict) -> dict:
        numbers = [re.search(name + r": (\d+)", r.get("note", "")) for name in ("Min Y", "Max Y", "Weight")]
        if r["kind"] != "laser_category" or not all(numbers) or not all(isinstance(r.get(side, [None])[0], str) for side in ("in", "out")):
            return r
        made, lens, first = r["out"][0].split("x ", 1)[1], int(r["in"][0].rsplit(":", 1)[1]), [int(n[1]) for n in numbers]
        same = {item: ranges for item, (color, ranges) in self.entries.items() if color == lens and [ranges[0][k] for k in ("depth_min", "depth_max", "weight")] == first}
        # The file has ids or names of the ore dictionary.
        found = [v for k, v in same.items() if ":" in k and item_id(k) == made] or [v for k, v in same.items() if ":" not in k]
        return r | {"note": "; ".join(map(self.text, found[0]))} if len(found) == 1 else r


def infinity(config: pathlib.Path, dimensions: dict) -> str | None:
    """The page "infinityPowder" of Ender IO only draws fire, and Fire Water, on top of each block of a list (InfinityRecipeCategory)."""
    if not config.exists():
        return None
    part = config.read_text(encoding="utf-8").partition("infinitypowder {")[2].partition("\n    }")[0]
    on = lambda name: f"B:{name}=true" in part  # noqa: E731
    many = lambda name: re.search(name + r" <\s*(.*?)\s*>", part, re.S)[1].split()  # noqa: E731
    if not on("inWorldCraftingEnabled"):
        return None
    blocks = " or ".join(b.split(":")[1].replace("_", " ") for b in many("infiniteBlocks"))
    ways = [w for w, name in (("Fire", "inWorldCraftingFireEnabled"), ("Fire Water", "inWorldCraftingFireWaterEnabled")) if on(name)]
    places = many("enableInDimensions")
    where = "" if on("enableInAllDimensions") else "; Overworld Only" if places == ["0"] else "; Can be crafted in: " + ", ".join(dimensions.get(p, p) for p in places)
    return " or ".join(ways) + f" on top of {blocks}{where}"


def weather(mods: pathlib.Path) -> dict[tuple[str, str], str]:
    """{(item in, item out): weather before and after}, for the recipes of EvilCraft's accumulators that are in a file of the mod. The page draws an icon for each.
    Those of the weather container and the biome extract are made in classes and are not here."""
    out = {}
    icons = {"CLEAR": "clear", "RAIN": "rain", "LIGHTNING": "thunderstorm"}
    for jar in mods.glob("EvilCraft-*.jar"):
        with zipfile.ZipFile(jar) as z:
            root = ElementTree.fromstring(z.read("assets/evilcraft/recipes/environmentalaccumulator.xml"))
        for r in root.iter("recipe"):
            sides = [r.find(side) for side in ("input", "output")]
            items = [f"{s.find('item').text}:{s.find('item').get('meta', 0)}" for s in sides]
            items = ["evilcraft:inverted_potentia:1" if i == "evilcraft:empowered_inverted_potentia:0" else i for i in items]
            out[items[0], items[1]] = "weather before: {}, after: {}".format(*(icons[s.find("weather").text] for s in sides))
    return out


def pages(pack: Pack) -> dict:
    file = pack.folder / "jei_pages.json"
    if not file.exists():
        return {"recipes": [], "kinds": {}, "sources": [], "amounts": lambda recipe: recipe, "without_info": []}
    facts = json.loads(file.read_text(encoding="utf-8"))
    config = pack.server / "config"
    recipes, kinds, without_info = own_pages(pack.server / "groovy")
    recipes = thrown(pack.server, facts) + recipes
    kinds = {"thrown_in_fluid": {"title": "Throwing In Fluid", "mod": "Just Enough Throwing In Fluids", "machines": []}} | kinds
    machinery, drill = Machinery(config / "modularmachinery/recipes"), Drill(config / "laser_drill_ores/default_ores.json", facts["biomes"])
    grains, weathers = infinity(config / "enderio/enderio.cfg", facts["dimensions"]), weather(pack.server / "mods")

    def amounts(recipe: dict) -> dict:
        kind, note = recipe["kind"], None
        if kind.startswith("modularmachinery_recipes_"):
            return machinery.complete(recipe)
        if kind == "laser_category":
            return drill.complete(recipe)
        if kind == "enderio_infinity_powder":
            note = grains
        elif kind.startswith("evilcraft_") and kind.endswith("environmental_accumulator"):
            note = weathers.get(tuple(e[0].split("x ", 1)[-1] if e and isinstance(e[0], str) else "" for e in (recipe.get("in"), recipe.get("out"))))
        have = recipe.get("note", "")
        said = note and (note in have or "Weather needed: " in have or "In the world, " in have)  # a newer export has it already, see Pictures.java
        return recipe if not note or said else recipe | {"note": f"{have}; {note}" if have else note}

    return {"recipes": recipes, "kinds": kinds, "sources": world(config / "jeresources/world-gen.json", facts), "amounts": amounts, "without_info": without_info}


if __name__ == "__main__":
    found = pages(Pack(sys.argv[1]))
    count = collections.Counter(r["kind"] for r in found["recipes"]) + collections.Counter(s["source"] for s in found["sources"])
    print(json.dumps({**count, "kinds": found["kinds"], "without_info": found["without_info"]}, indent=1, ensure_ascii=False))
