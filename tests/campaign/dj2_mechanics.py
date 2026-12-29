"""One mechanic of a mod after the other, each with what a player does with hands: blocks, items in hand, things thrown into a basin."""
from dj2 import Stage, check, refused, show
from dj2_screens import spot


def hold(st, item, meta=0, count=1, nbt=""):
    st.give(f"{count}x {item}:{meta}{nbt}")
    st.game.hold(item=item, meta=meta)


def drawers(st: Stage):
    g = st.game
    pos, side = st.at(2, 0, 0), "west"
    hold(st, "storagedrawers:basicdrawers", nbt='{material:"oak"}')
    g.right_click(st.at(2, -1, 0), face="up")
    hold(st, "minecraft:cobblestone", count=40)
    g.right_click(pos, face=side)
    seen = g.inspect(pos)
    show(seen)
    check(g.count("minecraft:cobblestone") == 0 and "40" in str(seen["probe"]), "right click puts the stack into a drawer")
    g.empty_hand()
    before = g.count("minecraft:cobblestone")
    g.left_click(pos, face=side)
    check(g.count("minecraft:cobblestone") == before + 1, f"a hit takes one out: {before} and {g.count('minecraft:cobblestone')}")
    g.sneak(True)
    g.left_click(pos, face=side)
    g.sneak(False)
    check(g.count("minecraft:cobblestone") > before + 1, "with sneak a stack")


def coke_oven(st: Stage):
    """A structure from the index of the pack, and the hammer that forms it."""
    g = st.game
    for x in range(3):
        for y in range(3):
            for z in range(3):
                st.put(2 + x, y, z - 1, "immersiveengineering:stone_decoration", 0)
    hold(st, "immersiveengineering:tool", 0)
    show(g.right_click(st.at(2, 1, 0), face="west"))
    g.advance(3)
    w = st.open(st.at(2, 1, 0), face="west")
    check("CokeOven" in str(w), f"the hammer forms the coke oven: {w.get('type')}")
    show(g.gui())


def wires(st: Stage):
    g = st.game
    st.tp(st.at(3, 0, 1))
    for x in (2, 5):
        st.put(x, 0, 0, "minecraft:stone")
        hold(st, "immersiveengineering:connector", 0)
        g.right_click(st.at(x, 0, 0), face="up")
    hold(st, "immersiveengineering:wirecoil", 0)
    show(g.right_click(st.at(2, 1, 0)))
    show(g.right_click(st.at(5, 1, 0)))
    check(g.count("immersiveengineering:wirecoil") == 0, "a wire between two connectors uses up the coil")


def apothecary(st: Stage):
    """Water, petals and a seed make a flower."""
    g = st.game
    st.put(2, 0, 0, "botania:altar")
    hold(st, "minecraft:water_bucket")
    refused(lambda: g.right_click(st.at(2, 0, 0), face="up"), "the top of a block that sticks out of its cell", "without face")
    show(g.right_click(st.at(2, 0, 0)))
    show(g.inspect(st.at(2, 0, 0)))
    g.move(st.at(1, 0, 0))
    g.turn(pos=st.at(2, 1, 0))
    for item, meta, count in (("botania:petal", 0, 1), ("botania:petal", 1, 1), ("botania:petal", 12, 2), ("minecraft:wheat_seeds", 0, 1)):
        hold(st, item, meta, count)
        for _ in range(count):
            g.drop(count=1)
            g.advance(15)
    g.pick_up(radius=5)
    check(g.count("contenttweaker:petal_of_a_slice_o_cake") == 1, "water, petals and a seed make what the recipe index says")


def spreader(st: Stage):
    """The wand of Botania ties a spreader to a pool, and the mana goes there."""
    g = st.game
    st.put(2, 0, 0, "botania:spreader")
    st.put(2, 0, -1, "botania:pool", 1)
    st.put(5, 0, 0, "botania:pool")
    hold(st, "botania:twigwand", 0, nbt="{color1:0,color2:0}")
    st.tp(st.at(3, 0, 1))
    g.right_click(st.at(2, 0, 0), sneak=True)
    g.right_click(st.at(5, 0, 0), sneak=True)
    g.advance(200)
    x, y, z = st.at(5, 0, 0)
    check(not st.command(f"testforblock {x} {y} {z} botania:pool 0 {{mana:0}}")["result"], "the wand ties the spreader to a pool, and the mana goes there")


def blood(st: Stage):
    g = st.game
    st.command(f"effect {st.name} clear")
    st.put(1, 0, 0, "bloodmagic:altar")
    hold(st, "bloodmagic:sacrificial_dagger")
    health = g.status()["health"]
    g.use()
    g.advance(5)
    print("    health", health, g.status()["health"])
    check(g.status()["health"] < health, "the dagger takes blood")
    show(g.inspect(st.at(1, 0, 0)))
    hold(st, "bloodmagic:sigil_divination")
    g.right_click(st.at(1, 0, 0))
    g.use()
    show([m["text"] for m in g.messages()[-4:]])


def totem(st: Stage):
    """A totem is carved from a log, and music near a base starts a ceremony."""
    g = st.game
    st.put(2, 0, 0, "totemic:cedar_log")
    hold(st, "totemic:totem_whittling_knife")
    g.sneak(True)
    g.use()
    g.sneak(False)
    show([m["text"] for m in g.messages()[-3:]])
    show(g.gui_use() if False else g.tooltip())
    show(g.right_click(st.at(2, 0, 0)))
    show(g.inspect(st.at(2, 0, 0)))


def crafter(st: Stage):
    """The crafter of RFTools: a recipe in its grid, the button that applies it, and power."""
    g = st.game
    st.put(2, 0, 0, "rftools:crafter1")
    st.put(2, 0, 1, "draconicevolution:creative_rf_source")
    st.give("16x minecraft:log", "minecraft:redstone")
    st.open(st.at(2, 0, 0))
    look = g.gui_click(at=[72, 11])
    log = st.slot("minecraft:log")
    g.click_slot(log)
    g.click_slot(0)
    g.click_slot(log)
    look = g.gui_click("Apply")
    check("Planks" in str(look["texts"]), "the first recipe of the crafter is planks")
    g.transfer(log)
    look = g.gui()
    show([s for s in look["spots"] if "edstone" in str(s)])
    g.close()
    g.advance(100)
    w = st.open(st.at(2, 0, 0))
    made = sum(s["count"] for s in w["slots"] if s["section"] == "window" and s.get("item") == "minecraft:planks" and s["slot"] >= 10)
    check(made == 64, f"it makes planks: {made}")


def fusion(st: Stage):
    """Draconic Evolution: eight injectors that look at the core, an item on each, power, and the button."""
    g = st.game
    st.put(0, 0, 0, "draconicevolution:fusion_crafting_core")
    items = ["minecraft:golden_apple"] * 2 + ["minecraft:diamond"] * 2 + ["minecraft:ender_eye"] * 2 + ["draconicevolution:draconic_core", "draconicevolution:tool_upgrade:5"]
    places = [(x, z) for x in (-3, 3) for z in (-1, 0, 1)] + [(0, -3), (0, 3)]
    for (x, z), item in zip(places, items):
        st.tp(st.at(x // 2 + (x < 0), 0, z) if x else st.at(0, 0, z // 2 + (z < 0)))
        hold(st, "draconicevolution:crafting_injector")
        g.right_click(st.at(x, -1, z), face="up")
        st.put(x + (x > 0) - (x < 0), 0, z + (0 if x else (z > 0) - (z < 0)), "draconicevolution:creative_rf_source")
        name, _, meta = item.rpartition(":") if item.count(":") == 2 else (item, "", "0")
        hold(st, name, int(meta))
        g.right_click(st.at(x, 0, z))
    st.tp(st.at(1, 0, 1))
    st.give("draconicevolution:wyvern_bow{Energy:4000000}")
    st.open(st.at(0, 0, 0))
    g.transfer(st.slot("draconicevolution:wyvern_bow"))
    g.advance(20)
    look = g.gui()
    show(look, 1500)
    g.gui_click(at=look["buttons"][0]["at"])
    g.advance(1500)
    look = g.gui()
    show(look, 600)
    show([s for s in g.window()["slots"] if s["section"] == "window"])
    g.transfer(37)
    show([s for s in g.inventory()["slots"] if "wyvern_bow" in s["item"]])
    check("arrowDmg:1b" in str(g.inventory()), "the bow has its upgrade")


ALL = [drawers, coke_oven, wires, apothecary, spreader, blood, totem, crafter, fusion]
