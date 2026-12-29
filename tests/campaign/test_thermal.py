"""Clickers, the squeezer, Thermal Expansion, elevators, the submission station and energy meters, by agent verbs.

python3 tests/campaign/test_thermal.py [--lane LANE] [--only NAME ...] [--attach WORLD]

The referee makes a room, opens the quests and gives the ingredients. All else is done as a player does it.
"""
import argparse
import sys
import time
import traceback

from thermal_lib import MACHINE, Bench, Refused, add, near, short
from campaign import Game
from server import Server, copy_world

DEVICE = "thermalexpansion:device"
AUGMENT = "thermalexpansion:augment"
TF = "thermalfoundation:material"
UPGRADE = "thermalfoundation:upgrade"
CLICKER = "clickmachine:auto_clicker"
TABLE = "craftingstation:crafting_station"
PICK = "minecraft:iron_pickaxe"
IRON, REDSTONE, GLASS = "minecraft:iron_ingot", "minecraft:redstone", "minecraft:glass"
TIN, COPPER_GEAR, SERVO, COIL, FRAME = 129, 256, 512, 513, "thermalexpansion:frame"
MACHINE_PARTS = [(FRAME, 1, 0), (TF, 2, COPPER_GEAR), (TF, 1, COIL)]
failures = []


def check(ok, text):
    print(("PASS " if ok else "FAIL ") + text, flush=True)
    if not ok:
        failures.append(text)
    return ok


def refused(action, text, why=""):
    try:
        out = action()
        check(False, f"{text}: it was allowed: {short(out)}")
    except Refused as e:
        check(why in str(e), f"{text}: refused ({e})")


def quest(L, number, text):
    check(L.done(number), f"Q{number}: {text}, and the book completes the quest")


def table(L):
    L.give(TABLE)
    pos = add(L.low, (0, 0, 0))
    L.place(pos, TABLE)
    return pos


def inspect(L, pos):
    L.near(pos)
    return L.g.inspect(pos)


# --- Click Machine ---------------------------------------------------------------------------------------------


def clicker(L):
    g = L.g
    low = L.room(1)
    c, box, vac = add(low, (0, 0, 2)), add(low, (2, 1, 1)), add(low, (2, 0, 1))
    L.give((CLICKER, 1), (PICK, 1), (DEVICE, 1, 12), ("minecraft:chest", 1))
    L.place(c, CLICKER, stands=[add(low, (2, 0, 2))])
    check(g.inspect(c)["state"] == "facing=east", "the auto clicker faces the player who places it")
    refused(lambda: g.configure(c, "speed", 9), "clicker speed 9")
    L.set(c, "click", "left")
    now = L.set(c, "speed", 0)["settings"]
    check(now["click"]["value"] == "left" and now["speed"]["value"] == 0, "configure sets the clicker's button and speed")
    L.power(add(c, (0, 1, 0)), "down")
    L.put(c, (PICK, 0, 1))
    g.move(add(low, (0, 0, 4)))
    g.advance(210)
    drops = g.look(kind="items", radius=16)["items"]
    spots = [[round(i["at"][k] - c[k], 1) for k in range(3)] for i in drops]
    check(drops and all(1.5 < s[0] < 4.5 for s in spots), f"drops lie on the floor in front of the clicker, not at the wall: {spots}")

    L.place(vac, DEVICE, 12)
    L.place(box, "minecraft:chest")
    g.advance(40)
    rates = {}
    for speed in (0, 3, 4, 5, 8):
        L.set(c, "speed", 0)
        L.take(c)
        L.take(box)
        L.clear()
        L.give((PICK, 1))
        L.put(c, (PICK, 0, 1))
        L.set(c, "speed", speed)
        g.advance(1000)
        L.set(c, "speed", 0)
        used = sum(250 - i["uses_left"] for i in g.inspect(c)["contents"])
        g.advance(40)
        rates[speed] = (sum(L.take(box).values()), used)
    print("     items collected and hits per 1000 ticks by speed:", rates)
    held = sum(i["count"] for i in inspect(L, vac)["contents"])
    got, used = (sum(r[k] for r in rates.values()) for k in (0, 1))
    check(abs(got + held - used) <= 5, f"one item for every hit: a vacuumulator brought {got} into the chest above it and holds {held}, of {used} hits")
    check(rates[0][1] in range(8, 15) and 60 <= rates[4][1] <= 72, "speed 0 gives 10 and speed 4 gives 67 items per 1000 ticks")
    check(94 <= rates[5][1] <= 106 and rates[8][1] <= 106, "speed 5 gives 100 items per 1000 ticks and faster speeds no more (cooldown)")


def clicker_long(L):
    g = L.g
    low = L.room(1)
    L.give((CLICKER, 4), (PICK, 4), (DEVICE, 1, 12), ("minecraft:chest", 1))
    clickers = [add(low, (0, 0, z)) for z in (0, 1, 3, 4)]
    vac, box = add(low, (2, 0, 2)), add(low, (2, 1, 2))
    L.place(vac, DEVICE, 12)
    L.place(box, "minecraft:chest")
    for c in clickers:
        g.move(add(low, (2, 0, c[2] - low[2])))
        L.place(c, CLICKER)
        L.put(c, (PICK, 0, 1))
        L.power(add(c, (0, 1, 0)), "down")
    for c in clickers:
        L.set(c, "speed", 4)
        L.set(c, "click", "left")
    # Out of the clickers' lines: their left click also hits a player.
    g.move(add(low, (4, 0, 2)))
    g.advance(3000)
    for c in clickers:
        L.set(c, "speed", 0)
    used = sum(250 - i["uses_left"] for c in clickers for i in inspect(L, c)["contents"])
    g.move(add(low, (4, 0, 2)))
    g.advance(200)
    got = sum(i["count"] for i in inspect(L, box)["contents"])
    floor = [([round(i["at"][k] - low[k], 1) for k in range(3)], i["count"]) for i in g.look(kind="items", radius=16)["items"]]
    mine = sum(s["count"] for s in g.inventory()["slots"]) - 1
    held = sum(i["count"] for i in inspect(L, vac)["contents"])
    print("     chest", got, "vacuumulator", held, "floor", floor, "player", mine)
    check(used >= 780, f"4 clickers at speed 4 work the walls for 3000 ticks alone: {used} hits, each with its own cooldown")
    check(abs(got + held + mine + sum(n for _, n in floor) - used) <= 8, f"one vacuumulator keeps the floor clean, {got} in the chest and {held} in itself: none are lost")


# --- Squeezer --------------------------------------------------------------------------------------------------


def step_on(L, pos):
    try:
        L.g.move(add(pos, (0, 1, 0)))
    except Refused:
        L.g.move(pos)  # a lowered plate is less than a block high


def squeezer(L):
    g = L.g
    low = L.room(1)
    L.open_quests(88, 86, 59, 82)
    t = table(L)
    L.give(("minecraft:stick", 4), ("minecraft:iron_block", 1), ("minecraft:planks", 2), (IRON, 1))
    L.craft(t, ("integrateddynamics:squeezer", None, 1))
    quest(L, 88, "crafted the squeezer")
    L.give(("minecraft:stone", 8), ("minecraft:stone_slab", 4), ("minecraft:cobblestone", 8))
    L.craft(t, ("exnihilocreatio:block_barrel1", 0, 1))
    quest(L, 86, "crafted the stone barrel")

    s, barrel, lever = add(low, (2, 0, 2)), add(low, (2, 0, 3)), add(low, (3, 0, 2))
    L.give(("minecraft:lever", 1), ("minecraft:blaze_powder", 9), (REDSTONE, 3))
    L.place(s, "integrateddynamics:squeezer", stands=[add(low, (0, 0, 2))])
    L.place(barrel, "exnihilocreatio:block_barrel1", 0)
    L.place(lever, "minecraft:lever", faces=("up",))
    jumps = []
    for n in range(8):
        g.hold(item="minecraft:blaze_powder")
        L.click_face(s)
        g.empty_hand()
        used = 0
        step_on(L, s)
        while "height=7" not in g.inspect(s)["state"] and used < 20:
            state = g.inspect(s)["state"]
            g.jump()
            g.advance(12)
            used += 1
            if g.inspect(s)["state"] == state:
                # The posts at its edge carry a player who stands off the middle: walk on again from elsewhere.
                g.move(add(s, ((-2, 0, 0), (0, 0, -2))[used % 2]))
                step_on(L, s)
        jumps.append(used)
        g.advance(10)
        g.hold(item=REDSTONE)
        for _ in range(2):
            L.click_face(lever)
            g.advance(4)
        if n % 4 == 3:
            tank = g.inspect(barrel)["tanks"][0]
            check(tank.startswith("1000 mB Lava"), f"4 blaze powder in the squeezer fill the barrel beside it: {tank}")
            g.hold(item=REDSTONE)
            L.click_face(barrel)
            g.advance(5)
            g.empty_hand()
            L.click_face(barrel)
            g.advance(15)
            L.pick_up()
            check(g.count("minecraft:netherrack") == n // 4 + 1, f"redstone in the lava makes netherrack number {n // 4 + 1}")
    check(min(jumps) == 6 and max(jumps) <= 12, f"six jumps on its middle press the plate from height 1 to 7: {jumps}")
    quest(L, 59, "netherrack from lava of the squeezer")
    L.give(*MACHINE_PARTS, ("thermalfoundation:glass", 1, 3))
    L.craft(t, (MACHINE, 6, 1))
    quest(L, 82, "crafted the magma crucible with that netherrack")
    m = add(low, (0, 0, 4))
    L.place(m, MACHINE, 6)
    L.give(("minecraft:netherrack", 1))
    L.power(add(m, (0, 1, 0)), "down")
    L.put(m, ("minecraft:netherrack", 36, 1))
    for _ in range(80):
        if "Lava" in str(inspect(L, m).get("tanks")):
            break
        g.advance(100)
    check("1000 mB Lava" in str(g.inspect(m)["tanks"]), f"the crucible melts netherrack: {g.inspect(m)['tanks']}")


# --- Thermal Expansion -----------------------------------------------------------------------------------------


def machines(L):
    g = L.g
    low = L.room(2)
    L.open_quests(37, 36, 85, 49, 151, 152, 158, 207, 175)
    t = table(L)
    L.give(*MACHINE_PARTS, (TF, 1, 657), ("minecraft:planks", 2))
    L.craft(t, (MACHINE, 2, 1))
    quest(L, 37, "crafted the sawmill")
    saw = add(low, (3, 0, 0))
    L.place(saw, MACHINE, 2)
    L.power(add(saw, (0, 1, 0)), "down")
    L.give(("minecraft:log", 2), (TF, 3, 816))
    L.put(saw, ("minecraft:log", 36, 2))
    check(L.wait_for(saw, 1, 12), "the sawmill saws logs")
    got = L.take(saw)
    check(g.count(TF, 800) >= 1, f"it gives sawdust: {got}")
    quest(L, 85, "sawdust from the sawmill")
    L.craft(t, (TF, 818, 4))
    quest(L, 36, "crafted pulped bioblend from biomass and that sawdust")

    L.give(*MACHINE_PARTS, (TF, 2, TIN), ("minecraft:crafting_table", 1))
    L.craft(t, (MACHINE, 11, 1))
    quest(L, 49, "crafted the sequential fabricator")
    L.give((TF, 1, 257), (IRON, 2), (TF, 1, SERVO), (GLASS, 1))
    L.craft(t, (AUGMENT, 432, 1))
    quest(L, 151, "crafted the pattern validation augment")
    L.give(("minecraft:hopper", 1), (TF, 2, TIN), (FRAME, 1, 64), (TF, 2, 24), (TF, 1, SERVO))
    L.craft(t, (DEVICE, 12, 1))
    quest(L, 152, "crafted the vacuumulator")
    L.give((TF, 3, TIN), ("minecraft:chest", 1), (TF, 1, SERVO))
    L.craft(t, ("thermalexpansion:cache", 0, 1))
    quest(L, 158, "crafted the cache")
    L.give((TF, 4, TIN), ("minecraft:chest", 1))
    L.craft(t, ("thermalexpansion:strongbox", 0, 1))
    quest(L, 207, "crafted the strongbox")
    L.give((TF, 4, 162), (TF, 1, 291), (REDSTONE, 2), (TF, 4, 161), (TF, 1, 258), ("thermalfoundation:glass", 2, 3))
    L.craft(t, (UPGRADE, 0, 1), (UPGRADE, 1, 1))
    quest(L, 175, "crafted the hardened and the reinforced upgrade kits")


def fabricator(L):
    g = L.g
    low = L.room(1)
    f = add(low, (2, 0, 2))
    L.give((MACHINE, 1, 11), (UPGRADE, 1, 0), (AUGMENT, 1, 432), ("minecraft:planks", 9))
    L.place(f, MACHINE, 11, stands=[add(low, (2, 0, 4))])
    L.power(add(f, (0, 1, 0)), "down")
    g.hold(item=UPGRADE, meta=0)
    g.right_click(f, sneak=True)
    d = inspect(L, f)["details"]
    check(d["level"] == 1 and d.get("augment_slots", 0) >= 1, f"an upgrade kit makes the fabricator hardened, with augment slots: {d['level']}, {d.get('augment_slots')}")
    L.open(f)
    g.transfer(L.slot(AUGMENT, 432), to=d["first_augment_slot"], count=1)
    first = min(s["slot"] for s in g.window()["slots"] if s["section"] == "window" and s["slot"] > 9)
    grid = [s["slot"] for s in g.window()["slots"] if s["section"] == "crafting grid"]
    # The pattern: a ghost of the held item, one click a slot, as in the client.
    hand = L.slot("minecraft:planks")
    g.click_slot(hand, button=0, mode="pickup")
    for i in (0, 1, 3, 4):
        g.click_slot(grid[i], button=0, mode="pickup")
    g.click_slot(hand, button=0, mode="pickup")
    shown = [s.get("item") for s in g.window()["slots"] if s["section"] == "crafting result"]
    g.configure(f, "recipe", "set")
    g.transfer(L.slot("minecraft:planks"), to=first, count=9)
    g.close()
    check(g.inspect(f)["details"]["augments"] == [AUGMENT + ":432"], f"the augment goes into its slot: {g.inspect(f)['details']['augments']}")
    check(shown == ["minecraft:crafting_table"], f"the pattern shows its product: {shown}")
    ok = False
    for _ in range(20):
        g.advance(40)
        ok = any(i["item"] == "minecraft:crafting_table" for i in g.inspect(f)["contents"])
        if ok:
            break
    check(ok, f"the fabricator makes the pattern: {short(g.inspect(f)['contents'])}")


def settings(L):
    g = L.g
    low = L.room(1)
    m, f = add(low, (2, 0, 2)), add(low, (0, 0, 4))
    L.give((MACHINE, 1, 2), (DEVICE, 1, 10), ("minecraft:gold_ingot", 9), ("minecraft:chest", 1), ("minecraft:log", 1),
           ("minecraft:water_bucket", 1))
    L.place(m, MACHINE, 2, stands=[add(low, (2, 0, 4))])
    now = L.set(m, "side_west", "none")["settings"]
    check(now["side_west"]["value"] == "none" and "side_south" not in now, "a side can be closed; the front is no setting")
    for name, value in (("auto_output", False), ("auto_output", True), ("auto_input", True), ("redstone", "high"), ("redstone", "ignored")):
        check(L.set(m, name, value)["settings"][name]["value"] == value, f"{name} = {value}")
    refused(lambda: g.configure(m, "side_west", "sideways"), "a side type that does not exist")
    refused(lambda: g.configure(m, "mode", "extract"), "a transposer's setting on a sawmill")
    # With a side on output and auto output on, the machine fills the chest beside it.
    chest = add(low, (3, 0, 2))
    L.place(chest, "minecraft:chest")
    L.set(m, "side_east", "output")
    L.power(add(m, (0, 1, 0)), "down")
    L.put(m, ("minecraft:log", 36, 1))
    for _ in range(15):
        g.advance(40)
        if inspect(L, chest)["contents"]:
            break
    check(any(i["item"] == "minecraft:planks" for i in g.inspect(chest)["contents"]), f"the output side fills the chest: {short(g.inspect(chest)['contents'])}")
    L.place(f, DEVICE, 10)
    before = L.set(f, "mode", "combine")["settings"]["mode"]["value"]
    L.put(f, ("minecraft:gold_ingot", 36, 9))
    g.advance(60)
    a = g.inspect(f)["contents"]
    check(before == "combine" and any(i["item"] == "minecraft:gold_block" for i in a), f"the factorizer in mode combine makes a block of 9 ingots: {short(a)}")
    L.take(f)
    L.set(f, "mode", "split")
    L.give(("minecraft:gold_block", 1))
    L.put(f, ("minecraft:gold_block", 36, 1))
    g.advance(60)
    b = g.inspect(f)["contents"]
    check(any(i["item"] == "minecraft:gold_ingot" for i in b), f"in mode split it makes ingots of a block: {short(b)}")
    g.hold(item="minecraft:water_bucket")
    L.set(m, "auto_input", False)
    check(g.count("minecraft:water_bucket") == 1 and g.status()["held"]["item"] == "minecraft:water_bucket", "opening a window for a setting does not use the held bucket")


def cold(L):
    g = L.g
    low = L.room(2)
    L.open_quests(120, 124, 122, 121, 119, 118)
    t = table(L)
    L.give(*MACHINE_PARTS, ("minecraft:piston", 1), (TF, 2, 162))
    L.craft(t, (MACHINE, 14, 1))
    quest(L, 120, "crafted the glacial precipitator")
    p = add(low, (3, 0, 0))
    L.place(p, MACHINE, 14)
    L.power(add(p, (0, 1, 0)), "down")
    L.give(("minecraft:water_bucket", 1), ("minecraft:water_bucket", 1))
    for _ in range(2):
        g.hold(item="minecraft:water_bucket")
        L.click_face(p)
    check("Water" in str(g.inspect(p)["tanks"]), f"buckets fill the precipitator: {g.inspect(p)['tanks']}")
    check(L.set(p, "product", "minecraft:ice:0")["settings"]["product"]["value"] == "minecraft:ice:0", "the product can be ice")
    L.set(p, "product", "minecraft:snowball:0")
    for _ in range(60):
        g.advance(40)
        if sum(i["count"] for i in g.inspect(p).get("contents", []) if i["item"] == "minecraft:snowball") >= 5:
            break
    L.take(p, 36, 37)
    check(g.count("minecraft:snowball") >= 5, f"it makes snowballs: {g.count('minecraft:snowball')}")
    quest(L, 124, "snowballs from the precipitator")

    L.give(*MACHINE_PARTS, ("minecraft:bucket", 1), (GLASS, 2))
    L.craft(t, (MACHINE, 8, 1))
    quest(L, 122, "crafted the fluid transposer")
    L.give(("minecraft:dye", 2, 4), ("minecraft:ender_pearl", 2), ("minecraft:book", 1))
    L.craft(t, ("thermalfoundation:tome_experience", 0, 1))
    quest(L, 121, "crafted the tome of knowledge")
    # The levels stand for those of a player who has fought and smelted.
    L.cmd(f"xp 20L {L.name}")
    g.advance(5)
    g.hold(item="thermalfoundation:tome_experience")
    g.use()
    g.advance(5)
    tome = next(s for s in g.inventory()["slots"] if s["item"] == "thermalfoundation:tome_experience")
    check("{Experience:0}" != tome["nbt"], f"the tome takes experience from the player: {tome['nbt']}")
    x = add(low, (5, 0, 0))
    L.place(x, MACHINE, 8)
    L.power(add(x, (0, 1, 0)), "down")
    L.set(x, "mode", "extract")
    L.put(x, ("thermalfoundation:tome_experience", 36, 1))
    tank = ""
    for _ in range(30):
        g.advance(40)
        tank = inspect(L, x)["tanks"][0]
        if "Knowledge" in tank and int(tank.split()[0]) >= 400:
            break
    check("Knowledge" in tank, f"the transposer in extract mode drains the tome: {tank}")
    L.take(x, 36, 37, 38)
    L.set(x, "mode", "fill")
    L.put(x, ("minecraft:snowball", 36, 4))
    check(L.wait_for(x, 2, 2, 8000), f"in fill mode it makes blizz powder: {short(g.inspect(x).get('contents'))}")
    L.take(x, 38)
    quest(L, 119, "blizz powder from snowballs and experience")
    L.give((REDSTONE, 1))
    L.craft(t, (TF, 1025, 2))
    quest(L, 118, "crafted cryotheum dust")


# --- Small quests ----------------------------------------------------------------------------------------------


def small(L):
    L.room(1)
    L.open_quests(132, 179, 226, 227, 223)
    t = table(L)
    L.give(("minecraft:wool", 16), ("minecraft:ender_pearl", 2))
    L.craft(t, ("elevatorid:elevator_white", None, 2))
    quest(L, 132, "crafted two elevators")
    L.give((IRON, 4), ("minecraft:obsidian", 4), ("minecraft:nether_wart", 1))
    L.craft(t, ("capabilityproxy:capability_proxy", None, 1))
    quest(L, 179, "crafted the capability proxy")
    L.give(("minecraft:cobblestone", 5), (GLASS, 1), (REDSTONE, 2), ("minecraft:iron_block", 1))
    L.craft(t, ("energymeters:meter", 0, 1))
    quest(L, 226, "crafted the energy meter")
    L.give((TF, 1, 290), ("nuclearcraft:sword_boron_nitride", 2), (TF, 1, SERVO), ("minecraft:piston", 1))
    L.craft(t, (AUGMENT, 416, 1))
    quest(L, 227, "crafted the enstabulation augment")
    L.give(("immersiveengineering:treated_wood", 4), (TF, 1, 289), (TF, 2, 320), (TF, 1, 802), ("minecraft:nether_brick", 1))
    L.craft(t, (AUGMENT, 258, 1))
    quest(L, 223, "crafted the pyrolytic conversion augment")


def elevators(L):
    g = L.g
    low = L.room(2)
    a, b = add(low, (3, 0, 3)), add(low, (3, 3, 3))
    L.give(("elevatorid:elevator_white", 2), ("minecraft:dirt", 12))
    # A pillar with steps, to put the upper one on.
    for cell in ((4, 0, 3), (5, 0, 3), (6, 0, 3), (4, 1, 3), (5, 1, 3), (4, 2, 3), (4, 3, 3)):
        L.place(add(low, cell), "minecraft:dirt")
    L.place(b, "elevatorid:elevator_white", faces=("west",))
    L.place(a, "elevatorid:elevator_white")
    g.move(add(a, (0, 1, 0)))
    g.jump()
    g.advance(10)
    at = g.status()["position"]
    check(abs(at[1] - b[1] - 1) < 0.1, f"jump on an elevator goes up to the next one: {at}")
    g.sneak(True)
    g.advance(3)
    g.sneak(False)
    g.advance(5)
    at = g.status()["position"]
    check(abs(at[1] - a[1] - 1) < 0.1, f"sneak goes down again: {at}")


def dye(L):
    g = L.g
    L.room(1)
    L.open_quests(218)
    L.give(("minecraft:dirt", 2), ("minecraft:water_bucket", 1), (TF, 1, 771))
    L.pour_pit()
    L.pour()
    L.throw(TF, 1, 771)
    L.from_pit()
    check(g.count("thermalfoundation:dye", 11) == 1, "sulfur dropped into water becomes yellow pigment")
    quest(L, 218, "yellow pigment from sulfur in water")


def meter(L):
    g = L.g
    low = L.room(1)
    m = add(low, (2, 0, 2))
    L.give(("energymeters:meter", 1), ("thermalexpansion:cell", 1))
    L.place(m, "energymeters:meter", 0, stands=[add(low, (2, 0, 4))])
    screen = g.inspect(m)["details"]["screen"]
    refused(lambda: g.configure(m, "input_side", screen), "the screen as input", "screen")
    L.set(m, "input_side", "west")
    now = L.set(m, "output_side", "east")["settings"]
    check((now["input_side"]["value"], now["output_side"]["value"]) == ("west", "east"), "the meter's sides can be set")
    sink = add(low, (3, 0, 2))
    L.place(sink, "thermalexpansion:cell", 0)
    L.set(sink, "side_west", "input")
    L.power(add(low, (1, 0, 2)), "east")
    L.set(m, "redstone", "ignored")
    L.set(m, "limit", 100)
    g.advance(60)
    d = inspect(L, m)["details"]
    check(d["connected"] and 80 <= d["rf_per_tick"] <= 101, f"energy flows through it, no more than the limit: {d['rf_per_tick']} RF/t")
    L.set(m, "output_side", "none")
    g.advance(20)
    a = inspect(L, m)["details"]["total_rf"]
    g.advance(20)
    check(a > 0 and g.inspect(m)["details"]["total_rf"] == a, "without an output side nothing flows")


def filters(L):
    g = L.g
    low = L.room(1)
    L.open_quests(220)
    box = add(low, (2, 0, 2))
    # A charged flux capacitor stands for one that was charged from the player's generators.
    L.give(("thermalexpansion:strongbox", 1), ("enderio:item_basic_item_filter", 1), ("minecraft:rotten_flesh", 4),
           ("thermalexpansion:capacitor", 1, 4, "{Energy:20000000}"))
    L.place(box, "thermalexpansion:strongbox", 0)
    L.put(box, ("enderio:item_basic_item_filter", 36, 1), ("minecraft:rotten_flesh", 37, 4))
    g.hold(item="thermalexpansion:capacitor")
    L.click_face(box)
    g.close()
    g.advance(30)
    L.pick_up()
    check(g.count("enderio:item_advanced_item_filter") >= 1, "a charged item used on the strongbox gives the advanced filter")
    quest(L, 220, "the advanced item filter from the strongbox")


# --- Submission station ----------------------------------------------------------------------------------------


def station(L):
    g = L.g
    low = L.room(2)
    L.open_quests(3, 4)
    s = add(low, (3, 0, 3))
    L.give(("betterquesting:submit_station", 1), ("minecraft:iron_block", 1000))
    L.place(s, "betterquesting:submit_station")
    refused(lambda: g.configure(s, "quest", 99999), "a quest that does not exist", "does not offer")
    locked = next(q["id"] for q in g.quests("locked")["quests"])
    refused(lambda: g.configure(s, "quest", locked), f"locked quest {locked}", "does not offer")
    check(L.set(s, "quest", 4)["settings"]["quest"]["value"] == 4, "the station takes quest 4")
    L.set(s, "quest", "none")
    check(g.inspect(s)["details"]["settings"]["quest"]["value"] == "none", "it can be reset")
    L.set(s, "quest", 4)
    L.open(s)
    stacks = 0
    while g.count("minecraft:iron_block") and stacks < 20:
        g.transfer(L.slot("minecraft:iron_block"), to=0)
        g.advance(8)
        stacks += 1
    g.close()
    left = g.count("minecraft:iron_block")
    check(left == 0, f"1000 iron blocks handed in through the station's slot in {stacks} stacks, {left} left")
    quest(L, 4, "1000 iron blocks through the submission station")

    L.set(s, "quest", "none")

    # Water for quest 3: an accumulator between two water sources pushes up into a second station.
    L.clear()
    L.give((DEVICE, 1, 0), ("betterquesting:submit_station", 1), ("minecraft:dirt", 4),
           ("minecraft:water_bucket", 1), ("minecraft:water_bucket", 1))
    acc, top = add(low, (0, 0, 0)), add(low, (0, 1, 0))
    for cell in ((2, 0, 0), (1, 0, 1), (0, 0, 2)):
        L.place(add(low, cell), "minecraft:dirt")
    L.place(acc, DEVICE, 0)
    L.place(top, "betterquesting:submit_station", faces=("up",))
    for cell in ((1, 0, 0), (0, 0, 1)):
        L.pour_at(add(low, cell))
    L.set(top, "quest", 3)
    g.advance(200)
    at = progress(L, top)
    g.advance(400)
    now = progress(L, top)
    check(now > at > 0, f"water runs into the station for quest 3 by itself: {at} mB, 400 ticks later {now} of 1000000 mB")


def progress(L, pos):
    L.near(pos)
    return L.g.quest(3)["tasks"][0]["progress"][0]


def watering(L):
    """The generic verbs are enough for the watering can and the morphing tool."""
    g = L.g
    low = L.room(1)
    L.open_quests(141, 225)
    t = table(L)
    L.give(("minecraft:dirt", 6), ("minecraft:water_bucket", 1), ("thermalcultivation:watering_can", 1, 0), ("minecraft:dye", 1, 1),
           ("minecraft:dye", 1, 2), ("minecraft:dye", 1, 4), (IRON, 2))
    L.craft(t, ("morphtool:tool", 0, 1))
    quest(L, 225, "crafted the morphing tool")
    pit = add(low, (4, 0, 4))
    for cell in ((3, 0, 4), (4, 0, 3)):
        L.place(add(low, cell), "minecraft:dirt")
    L.pour_at(pit)
    can = "thermalcultivation:watering_can"
    level = lambda: next(s.get("nbt", "") for s in g.inventory()["slots"] if s["item"] == can)
    g.move(add(low, (3, 1, 4)))
    g.hold(item=can)
    full = level()
    g.right_click(add(low, (4, 0, 3)), face="up", times=25)
    used = level()
    check(used != full, f"right clicks water the ground: {full} -> {used}")
    g.turn(pos=pit)
    g.use(sneak=True)
    water = lambda tag: int(tag.split("Water:")[1].split(",")[0])
    check(water(level()) >= water(used) + 1000, f"sneak and use on a water source fills the watering can: {level()}")


def room_window(L):
    g = L.g
    low = L.room(2)
    m = add(low, (3, 0, 3))
    L.give(("compactmachines3:machine", 1, 0))
    L.place(m, "compactmachines3:machine", 0)
    refused(lambda: g.configure(m, "enter", True), "entering a machine without a room", "no room")
    L.near(m)
    g.hold(item="compactmachines3:psd")
    L.click_face(m)
    g.advance(5)
    inner = g.status()["position"]
    g.use()
    g.advance(10)
    outer = g.status()["position"]
    check(near(inner, outer) > 100, f"the shrinking device makes the room: {inner} and out again {outer}")
    L.set(m, "enter", True)
    g.advance(5)
    at = g.status()["position"]
    check(near(at, inner) < 5, f"the button in the machine's window goes inside: {at}")
    g.hold(item="compactmachines3:psd")
    g.use()


SECTIONS = [clicker, clicker_long, squeezer, machines, fabricator, settings, cold, small, elevators, dye, meter, filters,
            station, watering, room_window]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--lane", default="thermal")
    p.add_argument("--only", nargs="*")
    p.add_argument("--attach", help="world of a server that already runs, for development")
    a = p.parse_args()
    if a.attach:
        run(Server.attach(a.attach, lane=a.lane), a.only, int(time.time()) % 500)
    else:
        world = f"thermal-{int(time.time())}"
        copy_world("world-base", world, a.lane)
        with Server(world, lane=a.lane, max_seconds=1800, idle_seconds=300) as server:
            run(server, a.only, 0)
    print(f"{len(failures)} failed")
    sys.exit(1 if failures else 0)


def run(server, only, first_room):
    lab = Bench(server, Game(url=server.url, token=server.admin("campaign_start")["token"]))
    lab.rooms = first_room
    for s in SECTIONS:
        if only and s.__name__ not in only:
            continue
        print("---", s.__name__, flush=True)
        try:
            s(lab)
        except (Refused, AssertionError, RuntimeError, KeyError, StopIteration, IndexError) as e:
            check(False, f"{s.__name__} stopped: {type(e).__name__}: {e}")
            traceback.print_exc(limit=-3, file=sys.stdout)


if __name__ == "__main__":
    main()
