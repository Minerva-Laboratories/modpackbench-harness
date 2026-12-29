"""More mechanics: what the recipe index says is what the player builds, conduits, transmutation, a rocket and portals."""
import json

from dj2 import ROOT, Stage, check, show
from dj2_mechanics import hold
from dj2_screens import spot

INDEX = ROOT / "packs/divine-journey-2/generated"


def big_table(st: Stage):
    """A recipe of 5 x 5 from the index, laid out slot by slot."""
    g = st.game
    recipe = next(r for r in map(json.loads, (INDEX / "recipes.jsonl").open()) if r["kind"] == "extendedcrafting_table_crafting_5x5" and "evilcraft:blood_infusion_core" in str(r["out"]))
    st.put(2, 0, 0, "extendedcrafting:table_advanced")
    names = [i.split("x ", 1)[1].rsplit(":", 1)[0] for i in recipe["in"]]
    st.give(*(i.rsplit(":", 1)[0] for i in recipe["in"]))
    w = st.open(st.at(2, 0, 0))
    first = min(s["slot"] for s in w["slots"] if s["section"] == "crafting grid")
    for r, row in enumerate(recipe["grid"]):
        for c, n in enumerate(row):
            if n:
                g.transfer(st.slot(names[n - 1]), to=first + 5 * r + c, count=1)
    g.transfer(next(s["slot"] for s in g.window()["slots"] if s["section"] == "crafting result"))
    check(g.count("evilcraft:blood_infusion_core") == 1, "a table of 5 x 5 makes the recipe of the index")


def modular_machine(st: Stage):
    """The layout of the index stands, and the controller with its blueprint knows it."""
    g = st.game
    m = json.loads((INDEX / "multiblocks.json").read_text())["modularmachinery:mass_inscriber"]
    controller = None
    for y, layer in enumerate(m["layers"]):
        for z, row in enumerate(layer):
            for x, letter in enumerate(row):
                if letter == ".":
                    continue
                what = m["key"][letter]
                name, meta = (what if isinstance(what, str) else what[0]).rsplit(":", 1)
                if "controller" in name:
                    controller = (x - 1, y, z)
                    continue
                st.put(x - 1, y, z, name, int(meta))
    st.tp(st.at(controller[0], 0, controller[2] - 2))
    hold(st, "modularmachinery:blockcontroller")
    g.right_click(st.at(controller[0], -1, controller[2]), face="up")
    st.give('modularmachinery:itemblueprint{dynamicmachine:"modularmachinery:mass_inscriber"}')
    g.empty_hand()
    g.right_click(st.at(*controller), face="north")
    g.transfer(st.slot("modularmachinery:itemblueprint"))
    g.advance(60)
    show(g.inspect(st.at(*controller)))
    look = g.gui()
    show(look)
    check("Mass Inscriber" in str(look), "the controller knows the structure of the index")


def mortar(st: Stage):
    g = st.game
    st.put(2, 0, 0, "roots:mortar")
    hold(st, "minecraft:blaze_rod")
    g.right_click(st.at(2, 0, 0))
    hold(st, "roots:pestle")
    for _ in range(12):
        g.right_click(st.at(2, 0, 0))
        g.advance(3)
    g.pick_up(radius=5)
    check(g.count("minecraft:blaze_powder") == 5, f"the mortar grinds a blaze rod: {g.count('minecraft:blaze_powder')}")


def conduits(st: Stage):
    """Ender IO: an item conduit between two chests, and the screen of its end."""
    g = st.game
    st.tp(st.at(3, 0, 2))
    st.put(2, 0, 0, "minecraft:chest")
    st.put(4, 0, 0, "minecraft:chest")
    hold(st, "enderio:item_item_conduit")
    g.right_click(st.at(3, -1, 0), face="up")
    st.give("10x minecraft:cobblestone")
    st.open(st.at(2, 0, 0))
    g.transfer(st.slot("minecraft:cobblestone"))
    g.close()
    g.empty_hand()
    g.right_click(st.at(3, 0, 0), hit=[0.05, 0.5, 0.5])
    look = g.gui()
    show(look, 2500)
    check(bool(look.get("buttons")), "the screen of the end of a conduit")
    g.close()
    g.configure(st.at(3, 0, 0), "west.item.extract_when", "ignore")
    g.configure(st.at(3, 0, 0), "east.item.mode", "insert")
    g.advance(200)
    check(any(s.get("item") == "minecraft:cobblestone" for s in st.open(st.at(4, 0, 0))["slots"]), "the conduit brings items to the other chest")


def transmutation(st: Stage):
    g = st.game
    st.put(2, 0, 0, "projecte:transmutation_table")
    st.give("8x minecraft:diamond", "minecraft:cobblestone")
    st.open(st.at(2, 0, 0))
    look = g.gui()
    g.transfer(st.slot("minecraft:diamond"))
    look = g.gui()
    show(look, 900)
    shown = [s for s in g.window()["slots"] if s["section"] == "window" and s.get("item")]
    show(shown)
    check(any(s["item"] == "minecraft:diamond" for s in shown), "the table learns what is burnt in it")
    g.gui_click(at=look["fields"][0]["at"])
    g.gui_type("stone")
    shown = [s for s in g.window()["slots"] if s["section"] == "window" and s.get("item")]
    show(shown)


ALL = [big_table, modular_machine, mortar, conduits, transmutation]
