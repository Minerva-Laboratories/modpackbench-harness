"""Altars, arrays, circles and a reactor: what later chapters build in the world. The layouts come from the recipe index, as a player finds them there."""
import json

from dj2 import ROOT, Refused, Stage, check, show, slot_now
from dj2_mechanics import hold

STRUCTURES = json.loads((ROOT / "packs/divine-journey-2/generated/multiblocks.json").read_text())


def places(name: str) -> list[tuple[int, int, int, str]]:
    """The blocks of a layout, counted from the first corner."""
    m = STRUCTURES[name]
    return [(x, y, z, m["key"][c]) for y, layer in enumerate(m["layers"]) for z, row in enumerate(layer) for x, c in enumerate(row) if c != "."]


def array(st: Stage):
    """Blood Magic: ashes on the ground, a slate and a reagent on them, and after a while a sigil."""
    g = st.game
    hold(st, "bloodmagic:arcane_ashes")
    g.right_click(st.at(2, -1, 0), face="up")
    hold(st, "bloodmagic:slate")
    g.right_click(st.at(2, 0, 0))
    hold(st, "bloodmagic:component")
    g.right_click(st.at(2, 0, 0))
    g.advance(400)
    g.pick_up(radius=5)
    check(g.count("bloodmagic:sigil_water") == 1, "the array makes a sigil of water")


def ritual(st: Stage):
    """Blood Magic: the diviner chooses a ritual and puts its stones, and the crystal wakes it."""
    g = st.game
    st.tp(st.at(0, 0, 4))
    master = st.put(0, 0, 0, "bloodmagic:ritual_controller")
    st.give("64x bloodmagic:ritual_stone")
    hold(st, "bloodmagic:ritual_diviner", meta=1)
    g.turn(yaw=0, pitch=-60)
    g.sneak(True)
    for _ in range(80):
        if "Full Spring" in str(g.tooltip()["tooltip"]):
            break
        g.use()
    g.sneak(False)
    show(g.tooltip())
    for _ in range(20):
        g.right_click(master)
    stones = g.look(radius=8, block="ritual_stone", every=True)["blocks"]
    print("    stones", len(stones), sorted({b["name"] for b in stones}))
    hold(st, "bloodmagic:blood_orb", nbt='{orb:"bloodmagic:weak"}')
    for _ in range(12):
        st.command(f"effect {st.name} minecraft:instant_health 1 5")
        g.use()
        g.advance(3)
    show(g.tooltip())
    hold(st, "bloodmagic:activation_crystal")
    g.use()
    g.messages()
    g.right_click(master)
    show([m["text"] for m in g.messages()])
    g.advance(60)
    check(any("water" in b["id"] for b in g.look(radius=8, block="water", every=True)["blocks"]), "the ritual of the full spring makes water")


def pedestals(st: Stage):
    """AbyssalCraft: nine blocks of cobblestone become an altar, and a ritual makes a scroll."""
    g = st.game
    for x, y, z, _ in places("abyssalcraft:ritual_altar"):
        st.put(x - 3, y, z - 3, "minecraft:cobblestone")
    st.tp(st.at(1, 0, 1))
    hold(st, "abyssalcraft:necronomicon", nbt="{PotEnergy:4000f}")
    g.use()  # the book belongs to who opens it first
    g.close()
    show(g.right_click(st.at(0, 0, 0), sneak=True))
    around = sorted({b["id"] for b in g.look(radius=6, block="abyssalcraft", every=True)["blocks"]})
    check(any("altar" in b for b in around) and any("pedestal" in b for b in around), f"the altar stands: {around}")
    for x, z in ((3, 0), (-3, 0), (0, 3), (0, -3)):
        hold(st, "minecraft:book")
        g.move(st.at(x - (x > 0) + (x < 0), 0, z - (z > 0) + (z < 0)))
        g.right_click(st.at(x, 0, z))
    g.move(st.at(1, 0, 1))
    g.hold(item="abyssalcraft:necronomicon")
    show(g.right_click(st.at(0, 0, 0), sneak=True))
    show([m["text"] for m in g.messages()[-3:]])
    g.advance(400)
    g.empty_hand()
    g.right_click(st.at(0, 0, 0))  # the result lies on the altar
    check(g.count("abyssalcraft:scroll") == 1, "the ritual makes a scroll")


def cauldron(st: Stage):
    """Bewitchment: water and fire, then the things that the recipe names."""
    g = st.game
    st.put(2, -1, 0, "minecraft:netherrack")
    st.put(2, 0, 0, "minecraft:fire")
    pot = st.put(2, 1, 0, "bewitchment:witches_cauldron")
    st.give("minecraft:water_bucket")
    g.hold(item="minecraft:water_bucket")
    g.right_click(pot)
    g.advance(200)
    show(g.inspect(pot))
    hold(st, "bewitchment:blue_ink_cap")
    st.put(0, 0, 0, "minecraft:stone")
    st.tp(st.at(0, 1, 0))
    st.throw_in("bewitchment:blue_ink_cap", pot)
    show(g.inspect(pot))
    st.tp(st.at(0, 0, 0))
    hold(st, "minecraft:glass_bottle")
    g.right_click(pot)
    g.advance(60)
    g.pick_up(radius=5)
    show([(s["item"], s["count"]) for s in g.inventory()["slots"]])
    check(g.count("bewitchment:ink_cap_dye") == 4, "the cauldron makes dye")


def circles(st: Stage):
    """Bewitchment: chalk on the ground gives the ring of the index."""
    g = st.game
    ring = [(x - 7, z - 7) for x, _, z, what in places("bewitchment:ritual_circles") if "small" in what]
    check(len(ring) == 16, f"the small ring has {len(ring)} glyphs")
    hold(st, "bewitchment:focal_chalk")
    g.right_click(st.at(0, -1, 1), face="up")
    middle = st.at(0, 0, 1)
    hold(st, "bewitchment:ritual_chalk")
    for x, z in ring:
        g.move(st.at(x, 0, z), near=3)
        g.right_click([middle[0] + x, middle[1] - 1, middle[2] + z], face="up")
    glyphs = g.look(radius=8, block="glyph", every=True)["blocks"]
    check(len(glyphs) == 17, f"{len(glyphs)} glyphs")


def starlight(st: Stage):
    """Astral Sorcery: the crafting table under the stars, a recipe in its window, and the wand."""
    g = st.game
    st.command("time set 18000")
    table = st.put(2, 0, 0, "astralsorcery:blockaltar")
    st.give("astralsorcery:blockinfusedwood")
    st.open(table)
    look = g.gui()
    check([len(row) for row in look["slot_rows"]] == [3, 3, 3], f"the slots as they stand in the window: {look['slot_rows']}")
    g.transfer(st.slot("astralsorcery:blockinfusedwood"), to=look["slot_rows"][1][1])
    g.close()
    g.advance(400)
    show(g.inspect(table))
    hold(st, "astralsorcery:itemwand")
    g.right_click(table)
    g.advance(200)
    g.pick_up(radius=5)
    show([(s["item"], s["meta"], s["count"]) for s in g.inventory()["slots"]])
    check(g.count("astralsorcery:blockinfusedwood", 1) == 4, "the table makes planks of infused wood")


def reactor(st: Stage):
    """Extreme Reactors: the smallest reactor, fuel through its port, and the switch in the controller."""
    g = st.game
    for x in range(3):
        for y in range(3):
            for z in range(3):
                st.put(x + 2, y, z - 1, "bigreactors:reactorcasing")
    st.put(3, 1, 0, "bigreactors:reactorfuelrod")
    st.put(3, 2, 0, "bigreactors:reactorcontrolrod")
    controller = st.put(2, 1, 0, "bigreactors:reactorcontroller")
    port = st.put(3, 1, 1, "bigreactors:reactoraccessport")
    st.put(3, 1, -1, "bigreactors:reactorpowertaprf")
    g.advance(40)
    show(g.inspect(controller))
    st.give("16x bigreactors:ingotyellorium")
    st.tp(st.at(3, 0, 3))
    st.open(port, face="south")
    show(g.gui())
    g.transfer(st.slot("bigreactors:ingotyellorium"))
    g.close()
    g.advance(40)
    st.tp(st.at(0, 0, 0))
    st.open(controller, face="west")
    show(g.gui(), 2500)
    g.gui_click("Activate Reactor")
    g.advance(100)
    texts = [t["text"] for t in g.gui()["texts"]]
    print("   ", texts)
    check("Status: Online" in texts and any(t.endswith("RF/t") and not t.startswith("0.00") for t in texts), "the reactor runs and makes power")
    g.gui_click("Deactivate Reactor")


ALL = [array, ritual, pedestals, cauldron, circles, starlight, reactor]
