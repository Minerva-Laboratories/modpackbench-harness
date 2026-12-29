"""What the later chapters use: a table of 9 x 9, crops on sticks, the portal and the guardian of Botania, a tank of many blocks, chemistry."""
import json

from dj2 import Stage, check, show
from dj2_bosses import armed, beat, dressed, duel, enchanted
from dj2_mechanics import hold
from dj2_more import INDEX
from dj2_rituals import places


def dire_table(st: Stage):
    """Avaritia: a recipe of 9 x 9 from the index, slot by slot."""
    g = st.game
    recipe = next(r for r in map(json.loads, (INDEX / "recipes.jsonl").open()) if r["kind"] == "avaritia_extreme_crafting" and "skullfire_sword" in str(r["out"]))
    names = [i.split("x ", 1)[1] for i in recipe["in"]]
    names = ["minecraft:log:0" if n == "ore:logWood" else n for n in names]
    st.give(*(f"{i.split('x ', 1)[0]}x {n}" for i, n in zip(recipe["in"], names)))
    st.put(2, 0, 0, "avaritia:extreme_crafting_table")
    st.open(st.at(2, 0, 0))
    rows = max(g.gui()["slot_rows"], key=len) if not isinstance(g.gui()["slot_rows"][0], list) else g.gui()["slot_rows"]
    grid = [r for r in rows if len(r) >= 9][:9]
    show(rows)
    for r, row in enumerate(recipe["grid"]):
        for c, n in enumerate(row):
            if n:
                item, meta = names[n - 1].rsplit(":", 1)
                g.transfer(st.slot(item, int(meta)), to=grid[r][c], count=1)
    g.transfer(next(s["slot"] for s in g.window()["slots"] if s["section"] == "crafting result"))
    check(g.count("avaritia:skullfire_sword") == 1, "a table of 9 x 9 makes the recipe of the index")


def crops(st: Stage):
    """AgriCraft: a seed on sticks grows, gives its fruit, and the clipper takes a cutting."""
    g = st.game
    st.put(2, -2, 0, "minecraft:stone")
    st.put(2, -1, 0, "minecraft:farmland", 7)
    st.put(2, -1, 1, "minecraft:water")
    st.put(3, 3, 0, "minecraft:glowstone")
    hold(st, "agricraft:crop_sticks", count=2)
    g.right_click(st.at(2, -1, 0), face="up")
    print("    on the ground:", g.inspect(st.at(2, 0, 0)).get("id"))
    hold(st, "minecraft:wheat_seeds")
    g.right_click(st.at(2, 0, 0))
    show(g.inspect(st.at(2, 0, 0)))
    st.command("gamerule randomTickSpeed 300")
    for _ in range(20):
        g.advance(100)
        probe = str(g.inspect(st.at(2, 0, 0)).get("probe"))
        if "100" in probe or "ature" in probe:
            break
    st.command("gamerule randomTickSpeed 3")
    show(g.inspect(st.at(2, 0, 0)))
    hold(st, "agricraft:clipper")
    g.right_click(st.at(2, 0, 0))
    g.advance(40)
    g.pick_up(radius=5)
    check("Growth: Mature" in probe, probe)
    clipped = any("clipping" in s["item"] for s in g.inventory()["slots"])
    check(clipped, "the clipper takes a cutting from the grown crop")


def alfheim(st: Stage):
    """Botania: the portal of the lexicon with mana under two pylons, opened with the wand, trades wood for dreamwood."""
    g = st.game
    core = None
    for x, y, z, what in places("botania:aIntro"):
        name, meta = what.rsplit(":", 1)
        put = st.put(5, y, x - 2, name, int(meta))
        if "alfheimportal" in name:
            core = put
    for z in (-4, 4):
        st.put(3, 0, z, "botania:pool", 1)
        st.put(3, 1, z, "botania:pylon", 1)
    hold(st, "botania:twigwand")
    g.move(st.at(3, 0, 0))
    show(g.right_click(core))
    g.advance(100)
    show(g.inspect(core))
    hold(st, "botania:livingwood")
    g.move(st.at(3, 0, 0))
    g.turn(pos=st.at(5, 2, 0))
    g.drop(count=1)
    g.advance(20)
    check(not [i for i in g.look(radius=8, kind="items")["items"] if "livingwood" in i["item"]], "the wood is gone through the portal")
    g.advance(180)
    show(g.inspect(core)["state"])
    g.pick_up(radius=8)
    if not g.count("botania:dreamwood"):  # it can come out on the other side, where the frame hides it
        g.move(st.at(7, 0, 0))
        g.pick_up(radius=8)
    show([(s["item"], s["count"]) for s in g.inventory()["slots"]])
    check(g.count("botania:dreamwood") == 1, "the elves give dreamwood for livingwood")


def gaia(st: Stage):
    """Botania: the ritual of the lexicon and the Guardian of Gaia, who wants a fight without tricks."""
    armed(st, wide=14)
    call_gaia(st)
    beat(st, "guardian of gaia", 90)
    check(st.game.count("botania:manaresource", 5) >= 1, "the Guardian falls and leaves its spirit")


def gaia_in_time(st: Stage):
    """With what chapter 18 gives: Terrasteel with enchantments, and many apples."""
    dressed(st, enchanted([f"botania:terrasteel{part}" for part in ("helm", "chest", "legs", "boots")], 4), "botania:terrasword{ench:[{id:16s,lvl:5s}]}", wide=14, apples=40)
    call_gaia(st)
    won = duel(st, "guardian of gaia", "botania:terrasword", 300, careful=14)
    check(won and st.game.count("botania:manaresource", 5) >= 1, "the Guardian falls to a player of chapter 18")


def call_gaia(st: Stage):
    g = st.game
    low = {}
    for x, y, z, what in places("botania:gaiaRitual"):
        name, meta = what.rsplit(":", 1)
        low[name] = st.put(x - 4, y - 1, z - 4, name, int(meta))
    st.command(f"fill {st.x - 1} {st.y + 14} {st.z - 1} {st.x + 1} {st.y + 14} {st.z + 1} air")  # the beacon needs the sky
    g.advance(120)
    g.move(st.at(2, 0, 0))
    hold(st, "botania:manaresource", 4)
    st.give("botania:manaresource:4")
    show(g.right_click(low["minecraft:beacon"], sneak=True))
    show([m["text"] for m in g.messages()[-3:]])
    g.advance(200)
    show([e["name"] for e in g.look(radius=24, kind="entities")["entities"]])


def tank(st: Stage):
    """Mekanism: a dynamic tank of 3 x 3 x 3 takes water through its valve."""
    g = st.game
    for x in range(3):
        for y in range(3):
            for z in range(3):
                if (x, y, z) != (1, 1, 1):
                    valve = (x, y, z) == (0, 1, 1)
                    st.put(x + 2, y, z - 1, "mekanism:basicblock", 11 if valve else 9)
    valve = st.at(2, 1, 0)
    g.advance(20)
    st.give("minecraft:water_bucket")
    g.hold(item="minecraft:water_bucket")
    show(g.right_click(valve))
    g.advance(20)
    show(g.inspect(valve))
    g.empty_hand()
    g.right_click(valve)
    check("1,000" in str(g.gui()) or "1000" in str(g.gui()), "the tank holds a bucket of water")
    g.close()


def chemistry(st: Stage):
    """Alchemistry: the dissolver takes a thing apart, with power next to it."""
    g = st.game
    recipe = next(r for r in map(json.loads, (INDEX / "recipes.jsonl").open()) if r["kind"] == "alchemistry_dissolver" and r["in"][0].startswith("1x minecraft:") and "chance" not in str(r))
    show(recipe)
    machine = st.put(2, 0, 0, "alchemistry:chemical_dissolver")
    st.put(3, 0, 0, "draconicevolution:creative_rf_source")
    item, meta = recipe["in"][0].split("x ", 1)[1].rsplit(":", 1)
    st.give(f"{item}:{meta}")
    st.open(machine)
    g.transfer(st.slot(item))
    g.advance(400)
    w = g.window()
    show([s for s in w["slots"] if s.get("item") and s["section"] not in ("hotbar", "main")])
    check(any("alchemistry" in str(s.get("item")) for s in w["slots"]), "the dissolver gives elements")


def golem(st: Stage):
    """Thaumcraft: a golem collects what lies around and stores it, as the seals say."""
    g = st.game
    st.command(f"thaumcraft research {st.name} all")
    chest = st.put(4, 0, 3, "minecraft:chest")
    st.give("thaumcraft:golem{props:0L}", "thaumcraft:seal:1", "thaumcraft:seal:3", "thaumcraft:golem_bell", "16x minecraft:cobblestone")
    g.hold(item="thaumcraft:golem")
    show(g.right_click(st.at(2, -1, 0), face="up"))
    g.hold(item="thaumcraft:seal", meta=1)
    show(g.right_click(st.at(3, -1, -2), face="up"))
    g.move(chest, near=3)
    g.hold(item="thaumcraft:seal", meta=3)
    show(g.right_click(chest, face="up"))
    g.move(st.at(0, 0, 0))
    show([e["name"] for e in g.look(radius=16, kind="entities")["entities"]])
    g.hold(item="minecraft:cobblestone")
    g.turn(pos=st.at(3, 0, -2))
    g.drop()
    g.move(st.at(-6, 0, 0))
    g.advance(1200)
    held = str(g.window()) if g.move(chest, near=3) and g.empty_hand() is not None and g.right_click(chest, face="north") else ""
    check("cobblestone" in held.split("'section': 'hotbar'")[0], "the golem puts the cobblestone into the chest")
    g.close()


def second_altar(st: Stage):
    """Astral Sorcery: the second altar on its floor of marble, and a recipe of it by night."""
    g = st.game
    st.command("time set 18000")
    altar = None
    for x, y, z, what in places("astralsorcery:AltarAttunement"):
        name, meta = what.rsplit(":", 1)
        put = st.put(x + 2, y - 1, z - 4, name, int(meta))
        if "blockaltar" in name:
            altar = put
    st.give("3x astralsorcery:itemusabledust:1", "astralsorcery:itemcraftingcomponent:3", "astralsorcery:itemcraftingcomponent:2")
    st.command(f"advancement grant {st.name} everything")
    g.advance(60)
    g.move(altar, near=3)
    g.empty_hand()
    g.right_click(altar)
    look = g.gui()
    rows = look["slot_rows"]
    show(rows)
    grid = [r for r in rows if len(r) in (3, 5)]
    middle = [r[1:4] if len(r) == 5 else r for r in (grid[1:4] if len(grid) >= 5 else grid[:3])]
    for (r, c), (item, meta) in {(0, 1): ("itemusabledust", 1), (1, 0): ("itemusabledust", 1), (1, 1): ("itemcraftingcomponent", 3), (1, 2): ("itemusabledust", 1), (2, 1): ("itemcraftingcomponent", 2)}.items():
        g.transfer(st.slot("astralsorcery:" + item, meta), to=middle[r][c], count=1)
    g.close()
    g.advance(600)
    show(g.inspect(altar))
    hold(st, "astralsorcery:itemwand")
    g.right_click(altar)
    g.advance(400)
    g.pick_up(radius=6)
    show([(s["item"], s["meta"], s["count"]) for s in g.inventory()["slots"]])
    check(g.count("astralsorcery:itemperkseal") == 1, "the second altar makes the recipe of the index")


ALL = [dire_table, crops, alfheim, gaia, gaia_in_time, tank, chemistry, golem, second_altar]
