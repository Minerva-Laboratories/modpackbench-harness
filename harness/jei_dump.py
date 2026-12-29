"""jei_dump.py DUMP: put what the newer export of the recipe viewer adds into the form that import_jei.py reads. harness/export_jei.py runs it.

What mod/src/modbench/play/JeiIndex.java writes since then, all of it optional:

    jei_loot.jsonl          mobs, chests and plants of Just Enough Resources, as the mod has them. sources() makes the lines of sources.jsonl from it, and
                            prepare() puts these into jei_sources.jsonl for the import
    jei_ingredients.jsonl   the fields emc, food and saturation of an item
    jei_recipes.jsonl       "percents" of a recipe: [text, x, y], the percentages that the page draws, with their places. "side" of a slot: what the recipe itself
                            says about it when the page puts it on another side: "in", "out", or "none" for what the recipe names nowhere, such as fuel and upgrades
    jei_report.jsonl        the counts, and what failed

An older export has none of this and stays as it is. A second run changes nothing.
"""
from __future__ import annotations

import collections
import json
import pathlib
import re
import sys

PERCENT = re.compile(r"^(?:Chance: )?(\d+(?:\.\d+)?) ?%$")
NEAR = 30  # pixels from the middle of a text to the middle of its slot
HALF = 8  # of a slot, and a letter is 6 wide
BY_ROW = {"alchemistry.dissolver"}  # one percentage for each row of results
VALUES = "emc", "food", "saturation"


def rows(file: pathlib.Path) -> list[dict]:
    if not file.exists():
        return []
    with open(file, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write(file: pathlib.Path, lines: list[dict]) -> None:
    new = file.with_suffix(".new")
    with open(new, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(x, ensure_ascii=False, separators=(",", ":")) + "\n" for x in lines)
    new.replace(file)


# Mobs, chests and plants

def percent(share: float) -> float | int:
    """As the page writes it: one decimal below 10, none from there on."""
    p = round(share * 100, 4)  # the game has the share as a float
    return round(p, 1) if p < 10 else min(100, int(p))


def item(what: str) -> str:
    return what.split("{", 1)[0]


def loot(drops: list[dict], conditions: bool) -> list[list]:
    out = []
    for d in drops:
        line = [item(d["id"]), d["min"], d["max"], percent(d["chance"])]
        out.append(line + ["; ".join(d.get("when", ()))] if conditions else line)
    return out


def number(text: str) -> int | str:
    return int(text) if text.isdigit() else text


def source(x: dict) -> dict | None:
    """One line of sources.jsonl. What drops nothing has a page too, but nobody finds an item there."""
    if not x["drops"]:
        return None
    if "mob" in x:
        return {"source": "mob", "mob": x["mob"], "mod": x["mod"], "light": x["light"].partition(":")[2].strip() or x["light"], "biomes": x["biomes"], "xp": number(x["xp"]),
                "drops": loot(x["drops"], True)}
    if "chest" in x:
        return {"source": "chest", "chest": x["chest"], "mod": x["mod"], "stacks": re.sub(r" Stacks$", "", x["stacks"]), "items": loot(x["drops"], False)}
    # A plant either gives so many, or one with a chance.
    return {"source": "plant", "plant": x["plant"], "item": item(x["id"]),
            "drops": [[item(d["id"]), d.get("min", 1), d.get("max", 1), percent(d["chance"]) if "chance" in d else 100] for d in x["drops"]]}


def sources(dump: pathlib.Path) -> list[dict]:
    """The lines of sources.jsonl for mobs, chests and plants, or none for an export without them."""
    made = [s for x in rows(dump / "jei_loot.jsonl") if (s := source(x))]
    made.sort(key=lambda s: (s["source"], s.get("mod", ""), s[s["source"]]))  # the game has them in another order after each start
    return list({json.dumps(s): s for s in made}.values())


def extra(dump: pathlib.Path) -> dict[str, dict]:
    """{item: {"emc", "food", "saturation"}} for the items that have one of them. import_jei.py takes these fields over with all others."""
    return {x["id"]: found for x in rows(dump / "jei_ingredients.jsonl") if (found := {k: x[k] for k in VALUES if k in x})}


# Recipes

def middle(slot: dict) -> tuple[int, int]:
    return slot["at"][0] + HALF, slot["at"][1] + HALF


def join(r: dict) -> dict:
    """Gives each percentage of a page to the result that it stands at. It becomes a text of the slot, where the import looks for a chance."""
    drawn = r.pop("percents", None)
    results = [s for s in r["slots"] if s.get("out") and (s.get("side") not in ("in", "none") or r["c"] in BY_ROW and "x minecraft:air:" in s.get("is", ""))  # a row for nothing
               and "at" in s and "x " in s.get("is", "x ") and not s.get("is", "").startswith("fluid ")]
    if not drawn or not results or any("%" in t for s in results for t in s.get("tip", ())):
        return r  # nothing to join, or the slots say it themselves
    texts = [(m[1], t, x + 3 * len(t), y + 4) for t, x, y in drawn if (m := PERCENT.match(t))]
    if r["c"] in BY_ROW:
        given = [(s, min(texts, key=lambda t: abs(t[3] - middle(s)[1]))) for s in results] if texts else []
    else:
        given = []
        for t in texts:
            if float(t[0]) == 0:
                continue  # a page writes this for a result that is not there
            s = min(results, key=lambda s: (middle(s)[0] - t[2]) ** 2 + (middle(s)[1] - t[3]) ** 2)
            if (middle(s)[0] - t[2]) ** 2 + (middle(s)[1] - t[3]) ** 2 > NEAR ** 2:
                return r
            given.append((s, t))
        if len({id(s) for s, _ in given}) != len(given):
            return r  # two at the same slot: not known which is which
    for s, t in given:
        s["tip"] = [*s.get("tip", ()), t[0] + "%"]
    if given:
        r["text"] = [t for t in r.get("text", ()) if not PERCENT.match(t)]
    return r


def turn(r: dict) -> dict:
    """Puts a slot on the side where the recipe itself has it. "none" stays: import_jei.py decides what that is."""
    for s in r["slots"]:
        if s.get("side") == "in":
            s.pop("out", None)
        elif s.get("side") == "out":
            s["out"] = True
        if s.get("side") != "none":
            s.pop("side", None)
    return r


def prepare(dump: pathlib.Path, known: frozenset = frozenset()) -> dict:
    """Rewrites the export where that is needed. For the categories in known, the import knows better which result a percentage belongs to."""
    recipes, count = rows(dump / "jei_recipes.jsonl"), collections.Counter()
    none = collections.Counter()
    for r in recipes:
        count["sides"] += any(s.get("side") in ("in", "out") for s in r["slots"])
        none[r["c"]] += any(s.get("side") == "none" for s in r["slots"])
        turn(r)
        if "percents" in r:
            before = len(r.get("text", ()))
            if r["c"] in known:
                r.pop("percents")
            else:
                join(r)
            count["chances"] += len(r.get("text", ())) != before
            count["changed"] += 1
    if count["sides"] or count["changed"]:
        write(dump / "jei_recipes.jsonl", recipes)
    if found := sources(dump):
        write(dump / "jei_sources.jsonl", found)
    return {"recipes with a slot on the wrong side": count["sides"], "recipes with a chance joined to its result": count["chances"],
            "recipes with something that they name nowhere": dict((+none).most_common()), **collections.Counter(s["source"] for s in found),
            "items with": dict(collections.Counter(k for x in extra(dump).values() for k in x))}


def report(dump: pathlib.Path) -> dict:
    """What failed in the export: {text: times}."""
    found = rows(dump / "jei_report.jsonl")
    return found[0]["problems"] if found else {}


if __name__ == "__main__":
    print(json.dumps(prepare(pathlib.Path(sys.argv[1])), indent=1, ensure_ascii=False))
