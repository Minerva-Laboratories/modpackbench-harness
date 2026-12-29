"""Immersive Engineering, in-world crafting, field crafting and living things, with agent verbs.

    python3 tests/campaign/test_forge.py [--lane NAME] [--attach WORLD] [scene ...]

Each scene works in its own compact machine. The referee gives items of earlier quests and opens the quests; what is
checked is done with agent verbs. Without scene names all of them run.
"""
import argparse
import json
import re
import sys
import time

from forge_lib import IE, PSD, ROOT, STATION, Lab, Refused, add  # noqa: F401
from campaign import Game  # noqa: E402
from server import Server, copy_world  # noqa: E402
from test_start import check, failures, join, state, wait_quest  # noqa: E402

TF = "thermalfoundation:material"
SCENES = {}


def scene(f):
    SCENES[f.__name__] = f
    return f


def quest(l, number, text):
    """The book sees new items by itself, except those that came before it noticed that the quest is open."""
    l.g.close()
    if not wait_quest(l.g, number):
        l.g.quest_check(number)
    check(state(l.g, number) in ("completed", "unclaimed"), f"Q{number} {text}")


@scene
def sewage(l):
    g = l.g
    l.room(1)
    l.unlock(43, 42, 80, 140, 91)
    l.give(("minecraft:dirt", 2), (STATION, 1), ("minecraft:reeds", 3), ("cropdusting:poop", 7), ("minecraft:planks", 17),
           ("minecraft:stick", 2), ("minecraft:crafting_table", 1), ("minecraft:bucket", 1), ("compactmachines3:machine", 1))
    for _ in range(7):
        l.give(("minecraft:water_bucket", 1))
    l.pour_pit()
    table = add(l.low, (3, 0, 3))
    l.place(table, STATION)
    l.table(table)
    g.craft("minecraft:paper", count=3)
    g.close()
    for _ in range(3):
        l.sewage()
        l.throw("minecraft:paper")
        l.from_pit()
    quest(l, 43, "paper in sewage gives prestoff")
    l.table(table)
    g.craft("minecraft:leather")
    quest(l, 42, "leather from three prestoff")
    l.sewage()
    l.throw("compactmachines3:psd")
    l.from_pit()
    quest(l, 140, "a shrinking device in sewage")
    l.sewage()
    l.throw("compactmachines3:machine")
    l.from_pit()
    quest(l, 91, "a tiny machine in sewage")
    for _ in range(2):
        l.sewage()
        g.move(l.edge)
        g.hold(item="minecraft:bucket")
        g.right_click(add(l.pit, (0, -1, 0)), face="up")
    check(g.count("forge:bucketfilled") == 2, "two buckets of sewage")
    l.table(table)
    g.craft("immersiveengineering:treated_wood", count=16)
    g.craft("immersiveengineering:material", meta=0, count=4)
    g.craft("immersiveengineering:wooden_decoration", meta=0)
    g.craft("immersiveengineering:wooden_device0", meta=2)
    quest(l, 80, "engineer's workbench from treated wood")


@scene
def blueprints(l):
    g = l.g
    l.room(1)
    l.unlock(62, 163)
    l.give((STATION, 1), ("immersiveengineering:wooden_device0", 1, 2), ("immersiveengineering:tool", 1, 0),
           ("immersiveengineering:tool", 1, 1), ("minecraft:dye", 6, 4), ("minecraft:reeds", 6),
           ("immersiveengineering:metal", 6, 8), ("immersiveengineering:metal", 4, 0), ("immersiveengineering:metal", 1, 1),
           ("immersiveengineering:metal", 1, 4), ("minecraft:iron_ingot", 9), ("minecraft:glass", 5),
           ("minecraft:redstone", 1), ("immersiveengineering:treated_wood", 2, 0))
    table = add(l.low, (4, 0, 4))
    l.place(table, STATION)
    l.place(add(l.low, (2, 0, 0)), "immersiveengineering:wooden_device0", 2)
    l.table(table)
    g.craft("minecraft:paper", count=6)
    g.craft("immersiveengineering:metal", meta=38, count=6)
    g.craft("immersiveengineering:blueprint", nbt="molds")
    g.craft("immersiveengineering:blueprint", nbt="components")
    g.craft("immersiveengineering:metal", meta=34)
    g.craft("immersiveengineering:metal", meta=30)
    g.craft("immersiveengineering:material", meta=20)
    g.craft("immersiveengineering:metal", meta=39, count=4)
    g.craft("immersiveengineering:material", meta=8)
    g.close()
    l.table(add(l.low, (2, 0, 0)))
    l.fill("immersiveengineering:blueprint", 0, nbt="molds")
    def work(inputs, product, meta):
        """Put the ingredients in the last six slots of the workbench and take the product from the slot that shows it."""
        first = max(x["slot"] for x in g.window()["slots"] if x["section"] == "window") - 5
        for n, (item, count, m) in enumerate(inputs):
            l.fill(item, first + n, count=count, meta=m)
        g.advance(2)
        out = next(x["slot"] for x in g.window()["slots"] if x["section"] == "window" and x.get("item") == product
                   and x["meta"] == meta)
        g.transfer(out)
        for n in range(len(inputs)):
            if next(x for x in g.window()["slots"] if x["slot"] == first + n).get("item"):
                g.transfer(first + n)
        g.transfer(0)

    work([("immersiveengineering:metal", 5, 38), ("immersiveengineering:tool", 1, 1)], "immersiveengineering:mold", 0)
    quest(l, 62, "blueprint and plate mold from the workbench")
    l.table(add(l.low, (2, 0, 0)))
    l.fill("immersiveengineering:blueprint", 0, nbt="components")
    work([("minecraft:glass", 1, None), ("immersiveengineering:metal", 1, 34), ("immersiveengineering:material", 1, 20),
          ("minecraft:redstone", 1, None)], "immersiveengineering:material", 26)
    l.table(table)
    g.craft("immersiveengineering:metal_device1", meta=13)
    quest(l, 163, "garden cloche with a vacuum tube from the workbench")


GENERATOR = [("minecraft:stick", 4), (IE + "tool", 1, 0), (IE + "tool", 1, 1)]


@scene
def power(l):
    g = l.g
    l.room(0)
    l.unlock(61, 184)
    x = l.low
    table = add(x, (1, 0, 0))
    l.give((STATION, 1), *GENERATOR, ("minecraft:iron_ingot", 1), (IE + "metal", 8, 0), (IE + "metal", 5, 6), (IE + "metal", 3, 8),
           (IE + "metal", 9, 5), ("minecraft:water_bucket", 1))
    l.place(table, STATION)
    l.make(table, (IE + "metal", 30, 8), (IE + "material", 20, 8), (IE + "wirecoil", 0, 8), (IE + "metal_decoration0", 0), (IE + "metal", 36, 5),
           (IE + "metal_device1", 3), (IE + "storage", 5))
    quest(l, 61, "thermoelectric generator, block of uranium and water")
    l.room(0)
    x = l.low
    l.give((IE + "metal_device1", 12, 3), (IE + "storage", 4, 5), ("thermalexpansion:cell", 1), ("minecraft:cobblestone", 8),
           ("minecraft:iron_pickaxe", 1), ("minecraft:ladder", 3))
    l.give(*[("minecraft:water_bucket", 1)] * 4)
    corners = [(a, b, c) for a in (0, 2) for b in (0, 2) for c in (0, 2)]
    edges = [(a, b, c) for a in range(3) for b in range(3) for c in range(3) if (a, b, c).count(1) == 1]
    mid = add(x, (1, 0, 1))
    g.move(mid)
    # The corners first: later the edges hide them.
    for c in [e for e in corners if sum(e) % 4]:
        l.place(add(x, c), IE + "storage", 5)
    for c in [e for e in corners if sum(e) % 4 == 0]:
        l.pour_at(add(x, c))
    for c in sorted(edges, key=lambda e: e[1]):
        l.place(add(x, c), IE + "metal_device1", 3, stands=[mid])
    count = sum(b["id"] == IE + "metal_device1" for b in g.look()["blocks"])
    cell = add(x, (1, 1, 0))
    l.place(cell, "thermalexpansion:cell", stands=[mid])
    a = energy(g.inspect(cell))
    g.advance(100)
    b = energy(g.inspect(cell))
    check(count == 12 and b > a, f"Q184 layout: {count} generators around the player, four of them give {(b - a) / 100} RF/t to one cell")
    g.quest_check(184)
    quest(l, 184, "checkbox")


def energy(seen):
    """The first stored amount of energy in what inspect shows."""
    text = json.dumps(seen)
    m = re.search(r'"(?:energy|stored)"[^0-9]*(\d+)', text)
    if not m:
        raise AssertionError("no energy in " + text[:600])
    return int(m[1])


@scene
def press(l):
    g = l.g
    l.room(0)
    l.unlock(60)
    x = l.low
    table = add(x, (2, 0, 2))
    l.give((STATION, 1), (IE + "tool", 1, 0), (IE + "metal", 17, 8), (IE + "metal", 3, 0), (IE + "metal", 1, 7), ("minecraft:iron_ingot", 10),
           ("minecraft:redstone", 8), ("minecraft:planks", 9), ("minecraft:cobblestone", 12), ("minecraft:leather", 3))
    l.place(table, STATION)
    l.make(table, ("minecraft:piston", 0, 3), (IE + "metal", 38, 8), (IE + "material", 9, 2), (IE + "metal_decoration0", 5), (IE + "material", 2, 4),
           (IE + "metal_decoration1", 1, 6), (IE + "metal_decoration0", 3), (IE + "conveyor", 0, 2, 'conveyor"'))
    quest(l, 60, "metal press parts crafted from metal, leather and pistons")
    g.empty_hand()
    l.click_mine(table)
    formed = press_at(l, x)
    check(formed == IE + "metal_multiblock", f"the hammer forms the press in a tiny room: {formed}")
    smash(l, x)


def smash(l, x):
    """Power from one generator in the room, the mold, and four tiny machines on the belt."""
    g = l.g
    l.unlock(73, 65)
    l.give((IE + "metal_device1", 1, 3), (IE + "storage", 1, 5), ("minecraft:water_bucket", 1), ("minecraft:cobblestone", 1),
           ("thermaldynamics:duct_0", 3), (IE + "mold", 1, 0), ("compactmachines3:machine", 4, 0),
           ("compactmachines3:wallbreakable", 4), ("modularmachinery:blockcasing", 1))
    g.move(add(x, (1, 0, 1)))
    l.generator(add(x, (1, 0, 2)), add(x, (0, 0, 2)), add(x, (2, 0, 2)), add(x, (2, 0, 1)))
    for d in ((1, 1, 2), (1, 2, 2), (1, 2, 1)):
        l.place(add(x, d), "thermaldynamics:duct_0", 0)
    g.hold(item=IE + "mold")
    l.click_face(add(x, (1, 1, 0)), "south")
    check(g.count(IE + "mold") == 0, "the mold is in the press")
    for _ in range(4):
        g.move(add(x, (0, 0, 1)))
        slot = next(i["slot"] for i in g.inventory()["slots"] if i["item"] == "compactmachines3:machine")
        g.turn(pos=add(x, (0, 2, 0)))
        g.drop(slot=slot, count=1)
        g.advance(250)
    g.move(add(x, (1, 0, 1)))
    g.advance(20)
    quest(l, 73, "four tiny machines smashed, with the power of one thermoelectric generator")
    # The crafting station goes where the plug of the water was, after the water is taken away.
    g.empty_hand()
    l.click_mine(add(x, (1, 1, 2)))
    l.place(add(x, (1, 1, 2)), STATION)
    l.make(add(x, (1, 1, 2)), ("compactmachines3:machine", 1))
    quest(l, 65, "small machine from four smashed ones")


def turn_to(l, pos, state, face):
    for _ in range(6):
        if state in l.g.inspect(pos)["state"]:
            return
        l.hammer(pos, face)
    raise AssertionError(f"the hammer does not turn {pos} to {state}: {l.g.inspect(pos)['state']}")


def press_at(l, x):
    """Build the press along x with the belts to the east, and form it with the hammer."""
    g = l.g
    l.place(add(x, (0, 0, 0)), IE + "metal_decoration1", 1)
    l.place(add(x, (1, 0, 0)), IE + "metal_decoration0", 3)
    l.place(add(x, (2, 0, 0)), IE + "metal_decoration1", 1)
    l.place(add(x, (1, 1, 0)), "minecraft:piston")
    # The piston must point down. The hammer turns it around the axis of the side that is hit.
    turn_to(l, add(x, (1, 1, 0)), "facing=down", "west")
    l.place(add(x, (1, 2, 0)), IE + "metal_decoration0", 5)
    for d in (0, 2):
        belt = add(x, (d, 1, 0))
        l.place(belt, IE + "conveyor")
        turn_to(l, belt, "facing=east", "up")
    return l.hammer(add(x, (1, 1, 0)), "south")["block_now"]


def ignite(l, pos, face=None):
    l.g.hold(item="minecraft:flint_and_steel")
    return l.click_face(pos, face)


def return_to_room(l):
    """Leave through the shrinking device, wait, and enter the same machine again."""
    g = l.g
    l.leave()
    g.advance(120)
    l.reenter()
    g.advance(5)


@scene
def explosions(l):
    g = l.g
    l.room(0)
    l.unlock(51, 50, 35)
    x = l.low
    mid = add(x, (1, 0, 1))
    l.give((STATION, 1), (TF, 24, 772), (TF, 6, 771), (TF, 6, 800), ("minecraft:sand", 8), ("minecraft:iron_ingot", 63),
           ("minecraft:flint_and_steel", 1), ("minecraft:iron_pickaxe", 1))
    table = add(x, (0, 0, 0))
    l.place(table, STATION)
    l.make(table, ("minecraft:gunpowder", 0, 11))
    quest(l, 51, "gunpowder")
    l.make(table, ("minecraft:tnt", 0, 2), ("minecraft:iron_block", 0, 7))
    quest(l, 50, "TNT")
    l.click_mine(table)
    g.move(add(x, (1, 0, 2)))
    blocks = [(0, 0, 0), (1, 0, 0), (2, 0, 0), (0, 0, 1), (2, 0, 1), (0, 0, 2), (2, 0, 2)]
    for b in blocks:
        l.place(add(x, b), "minecraft:iron_block")
    l.place(mid, "minecraft:tnt")
    ignite(l, mid)
    return_to_room(l)
    left = sum(b["id"] == "minecraft:iron_block" for b in g.look()["blocks"])
    l.pick_up()
    grit = sum(i["count"] for i in g.inventory()["slots"] if "Steel" in i["name"])
    check(left < 7 and grit > 0, f"one TNT in a tiny room, player outside: {7 - left} of 7 iron blocks gone, {grit} steel grit")
    quest(l, 35, "steel from exploded iron blocks")

    # The same TNT with the player in the room, at different distances.
    l.room(2)
    x = l.low
    for far, start in ((1, 20), (5, 20)):
        l.cmd("effect Player minecraft:instant_health 1 5")
        l.give(("minecraft:tnt", 1), ("minecraft:flint_and_steel", 1))
        tnt = add(x, (0, 0, 3))
        l.place(tnt, "minecraft:tnt")
        ignite(l, tnt)
        g.move(add(tnt, (far, 0, 0)))
        out = g.advance(100)
        s = g.status()
        print(f"   TNT {far} blocks away: health {s['health']}, {out.get('dead', 'alive')}")
        if far == 5:
            check(0 < s["health"] < 20, f"TNT 5 blocks away on NORMAL takes {20 - s['health']} of 20 health")
        else:
            check(s["health"] <= 0, f"TNT {far} block away kills a player without armour")
            g.respawn()
            check(g.status()["dimension"] == 0, "respawn outside")
            l.room(2)
            x = l.low


@scene
def nanodiamonds(l):
    g = l.g
    l.room(0)
    l.unlock(54)
    x = l.low
    l.give(("minecraft:tnt", 1), ("minecraft:flint_and_steel", 1), (IE + "material", 40, 19))
    l.place(x, "minecraft:tnt")
    slot = next(i["slot"] for i in g.inventory()["slots"] if i["item"] == IE + "material")
    g.move(add(x, (2, 0, 2)))
    g.turn(pos=add(x, (1, 0, 1)))
    g.drop(slot=slot, count=40)
    ignite(l, x)
    return_to_room(l)
    l.pick_up()
    n = g.count(TF, 16)
    check(n > 0 and g.count(IE + "material") == 0, f"{n} diamond nuggets from 40 HOP ingots, the other ingots are lost")
    quest(l, 54, "diamond nugget from a detonated HOP ingot")


@scene
def fire(l):
    g = l.g
    l.room(0)
    l.unlock(41)
    x = l.low
    l.give((IE + "metal", 2, 8), ("minecraft:flint_and_steel", 1))
    g.craft(IE + "material", meta=2, count=4)
    g.move(add(x, (2, 0, 2)))
    tries = 0
    while not g.count("minecraft:blaze_rod") and tries < 12:
        tries += 1
        g.move(add(x, (2, 0, 2)))
        g.hold(item="minecraft:flint_and_steel")
        g.right_click(add(x, (0, -1, 0)), face="up")
        if g.count(IE + "material"):
            slot = next(i["slot"] for i in g.inventory()["slots"] if i["item"] == IE + "material")
            g.turn(pos=x)
            g.drop(slot=slot, count=4)
        for _ in range(40):
            g.advance(20)
            if not any(b["id"] == "minecraft:fire" for b in g.look()["blocks"]):
                break
        l.pick_up()
    s = g.status()
    check(g.count("minecraft:blaze_rod") == 4, f"4 steel rods became blaze rods after lighting the fire {tries} times, health {s['health']}")
    quest(l, 41, "blaze rod")


@scene
def shulker(l):
    g = l.g
    l.unlock(40)
    chests, worst, shells = 0, 20, 0
    l.room(0)
    x = l.low
    l.give(("minecraft:trapped_chest", 12), ("minecraft:blaze_powder", 12), (IE + "sword_steel", 1), ("minecraft:bread", 16))
    wear(l, "iron")
    retreats = 0
    while not shells and chests < 12:
        chests += 1
        # Its bullets lift the player for ten seconds.
        g.advance(20)
        for _ in range(30):
            if g.status()["on_ground"]:
                break
            g.advance(20)
        full = [b["pos"] for b in g.look()["blocks"]]
        spot = next(c for c in (add(x, (a, 0, b)) for a in (0, 2) for b in (0, 2)) if c not in full and c != g.status()["block"])
        l.place(spot, "minecraft:trapped_chest")
        g.hold(item="minecraft:blaze_powder")
        l.click_face(spot)
        g.advance(2)
        for _ in range(200):
            foes = [e for e in g.look(kind="entities")["entities"] if "hest" in e["name"] or "hulker" in e["name"]]
            if not foes:
                break
            g.hold(item=IE + "sword_steel")
            try:
                g.attack(foes[0]["entity"], times=1)
            except Refused:
                g.advance(5)
                try:
                    at = [int(c // 1) for c in foes[0]["at"]]
                    g.move(at, near=2.5)
                except Refused:
                    pass
            h = g.status()["health"]
            worst = min(worst, h)
            if h <= 0:
                check(False, f"the shulker killed the player after {chests} chests")
                g.respawn()
                return
            if h < 10:
                # Go out, eat and heal, and come back.
                retreats += 1
                l.leave()
                for _ in range(40):
                    st = g.status()
                    if st["health"] > 18:
                        break
                    if st["food"] < 18:
                        g.hold(item="minecraft:bread")
                        g.use()
                    g.advance(100)
                g.hold(item=PSD)
                l.reenter()
        else:
            check(False, f"the shulker is still alive: {foes}")
            return
        g.advance(120)
        l.pick_up()
        shells = g.count("minecraft:shulker_shell")
        if g.status()["health"] < 12:
            g.advance(400)
    check(shells > 0, f"{shells} shell after {chests} chests, lowest health {worst} in iron armour, {retreats} retreats")
    quest(l, 40, "shulker shell from a trapped chest")


@scene
def quartz(l):
    g = l.g
    l.room(0)
    l.unlock(38)
    x = l.low
    l.give((IE + "pickaxe_steel", 1))
    g.hold(item=IE + "pickaxe_steel")
    hits = 0
    while not g.count("minecraft:quartz") and hits < 200:
        hits += g.left_click(add(g.status()["block"], (0, -1, 0)), times=10, ticks=11)["clicks"]
        l.pick_up(5)
    check(g.count("minecraft:quartz") > 0, f"quartz after {hits} hits with the steel pickaxe")
    quest(l, 38, "quartz")


@scene
def tree(l):
    g = l.g
    l.room(2)
    l.unlock(64, 63, 217)
    x = l.low
    l.give(("minecraft:dirt", 3), ("minecraft:water_bucket", 1), ("arcadialbonsaitrees:bonsai_oak_sapling", 1), ("minecraft:torch", 8),
           ("minecraft:dye", 64, 15), (IE + "metal", 3, 8), (IE + "material", 2, 0), (STATION, 1))
    l.pour_pit()
    l.pour()
    l.throw("arcadialbonsaitrees:bonsai_oak_sapling")
    l.from_pit()
    quest(l, 64, "oak sapling from a bonsai sapling in water")
    bed = add(x, (3, 0, 3))
    l.place(bed, "minecraft:dirt")
    for d in ((0, 0, 6), (6, 0, 6), (6, 0, 0), (3, 0, 6)):
        l.place(add(x, d), "minecraft:torch", faces=["up"])
    l.place(add(bed, (0, 1, 0)), "minecraft:sapling", faces=["up"])
    used = grow_tree(l, add(bed, (0, 1, 0)), "minecraft:sapling")
    trunk = [b["pos"] for b in g.look(radius=12)["blocks"] if b["id"] == "minecraft:log"]
    leaves = sum(b["id"] == "minecraft:leaves" for b in g.look(radius=12)["blocks"])
    check(trunk != [] and leaves > 20, f"an oak with {leaves} visible leaves in a normal room after {used} bone meal")
    g.empty_hand()
    l.click_mine(add(bed, (0, 1, 0)))
    quest(l, 63, "log from the tree, by hand")
    table = add(x, (6, 0, 3))
    l.place(table, STATION)
    l.make(table, (IE + "axe_steel",))
    quest(l, 217, "steel axe")


def grow_tree(l, pos, sapling):
    g = l.g
    used = 0
    for _ in range(60):
        g.hold(item="minecraft:dye", meta=15)
        l.click_face(pos)
        used += 1
        if not any(b["id"] == sapling and b["pos"] == pos for b in g.look()["blocks"]):
            break
    return used


def cube(l, low, item, meta):
    """27 blocks, from the far side to the near one."""
    l.build([["AAA"] * 3] * 3, {"A": f"{item}:{meta}"}, low)


@scene
def coke_oven(l):
    g = l.g
    l.room(1)
    l.unlock(83)
    x = l.low
    table = add(x, (4, 0, 4))
    l.give((STATION, 1), ("minecraft:clay_ball", 72), ("minecraft:brick", 72), ("minecraft:sandstone", 18), ("minecraft:coal", 2, 1), (IE + "tool", 1, 0))
    l.place(table, STATION)
    l.make(table, (IE + "stone_decoration", 0, 54))
    cube(l, x, IE + "stone_decoration", 0)
    mid = add(x, (1, 1, 2))
    formed = l.hammer(mid, "south")["block_now"]
    check(formed == IE + "stone_device", f"the coke oven forms: {formed}")
    g.empty_hand()
    l.click_face(mid, "south")
    l.fill("minecraft:coal", 0, count=1)
    g.advance(2100)
    got = [i for i in g.window()["slots"] if i["section"] == "window" and i.get("item") == IE + "material"]
    check(got != [], f"charcoal became coke in 2100 ticks: {got}")
    g.transfer(got[0]["slot"])
    quest(l, 83, "27 coke bricks and one coke")


@scene
def blast_furnace(l):
    g = l.g
    l.room(1)
    l.unlock(87)
    x = l.low
    table = add(x, (4, 0, 4))
    l.give((STATION, 1), ("minecraft:netherbrick", 36), ("minecraft:brick", 36), ("minecraft:blaze_powder", 9), ("minecraft:coal", 2, 1),
           ("minecraft:iron_ingot", 1), (IE + "tool", 1, 0))
    l.place(table, STATION)
    l.make(table, (IE + "stone_decoration", 1, 27))
    quest(l, 87, "27 blast bricks")
    cube(l, x, IE + "stone_decoration", 1)
    mid = add(x, (1, 1, 2))
    formed = l.hammer(mid, "south")["block_now"]
    check(formed == IE + "stone_device", f"the blast furnace forms: {formed}")
    g.empty_hand()
    l.click_face(mid, "south")
    l.fill("minecraft:iron_ingot", 0)
    l.fill("minecraft:coal", 1)
    g.advance(170)
    got = [i for i in g.window()["slots"] if i["section"] == "window" and i.get("item") == IE + "metal"]
    check(got != [] and got[0]["meta"] == 8, f"steel from iron in 170 ticks: {got}")


STEEL_PARTS = [("minecraft:planks", 15), ("minecraft:cobblestone", 40)]


@scene
def crusher(l):
    """The crusher in a small room, power from one generator that stands on its power port."""
    g = l.g
    l.room(1)
    l.unlock(47, 46, 57)
    x = l.low
    table = add(x, (0, 0, 4))
    l.give((STATION, 1), (IE + "tool", 1, 0), (IE + "metal", 25, 8), ("minecraft:iron_ingot", 128), ("minecraft:chest", 9),
           (IE + "metal", 27, 0), ("minecraft:redstone", 4))
    l.place(table, STATION)
    l.make(table, (IE + "material", 2, 12), (IE + "metal_decoration1", 0, 9), (IE + "metal_decoration1", 1, 12), ("minecraft:hopper", 0, 9),
           (IE + "metal_decoration0", 3), (IE + "metal", 39, 40), (IE + "material", 8, 10), (IE + "metal_decoration0", 4, 10))
    quest(l, 47, "crusher parts from steel, iron, copper and redstone")
    low = add(x, (0, 0, 0))
    m = l.recipes.multiblocks["IE:Crusher"]
    # Row 0 is the front. It looks south, to the player.
    layers = [list(reversed(layer)) for layer in m["layers"]]
    l.build(layers, m["key"], low, order=lambda c: (c[1], c[0]))
    g.empty_hand()
    l.click_mine(table)
    l.clean()
    l.give((IE + "tool", 1, 0), (IE + "metal_device1", 1, 3), (IE + "storage", 1, 5), ("minecraft:water_bucket", 1), ("minecraft:cobblestone", 10),
           ("compactmachines3:machine", 4, 1), ("compactmachines3:wallbreakable", 4), ("modularmachinery:blockcasing", 1), (STATION, 1))
    for c in ((4, 0, 3), (3, 0, 3), (3, 1, 3)):
        l.place(add(x, c), "minecraft:cobblestone")
    # Power port: second layer, middle row, west end. The cells above it are free.
    l.generator(add(x, (0, 2, 1)), add(x, (0, 2, 0)), add(x, (0, 2, 2)), add(x, (0, 0, 3)), add(x, (0, 1, 3)), add(x, (0, 2, 3)))
    front = add(x, (2, 1, 2))
    formed = l.hammer(front, "south")["block_now"]
    check(formed == IE + "metal_multiblock", f"the crusher forms: {formed}")
    g.advance(100)
    for _ in range(4):
        g.move(add(x, (3, 2, 3)))
        slot = next(i["slot"] for i in g.inventory()["slots"] if i["item"] == "compactmachines3:machine")
        g.turn(pos=add(x, (2, 3, 1)))
        g.drop(slot=slot, count=1)
        g.advance(250)
    g.move(add(x, (2, 0, 4)))
    l.pick_up()
    quest(l, 46, "small machine in the crusher")
    l.give((IE + "material", 8, 6))
    g.move(add(x, (3, 2, 3)))
    slot = next(i["slot"] for i in g.inventory()["slots"] if i["item"] == IE + "material")
    g.turn(pos=add(x, (2, 3, 1)))
    g.drop(slot=slot, count=8)
    g.advance(1600)
    g.move(add(x, (2, 0, 4)))
    l.pick_up()
    check(g.count(IE + "material", 17) == 8, f"{g.count(IE + 'material', 17)} coke dust from 8 coke")
    l.place(add(x, (1, 0, 4)), STATION)
    l.make(add(x, (1, 0, 4)), ("compactmachines3:machine", 2))
    quest(l, 57, "normal machine")


@scene
def squeezer(l):
    g = l.g
    l.room(1)
    l.unlock(81, 55)
    x = l.low
    l.give((IE + "tool", 1, 0), (IE + "metal_decoration1", 6, 1), (IE + "metal_device1", 2, 6), (IE + "metal_decoration0", 1, 3),
           (IE + "metal_decoration0", 2, 4), (IE + "wooden_device0", 4, 1), ("minecraft:piston", 1), (IE + "metal_decoration1", 3, 0),
           (IE + "metal_device1", 1, 3), (IE + "storage", 1, 5), ("minecraft:water_bucket", 1), ("minecraft:cobblestone", 8),
           (IE + "material", 8, 17), ("minecraft:furnace", 1), ("minecraft:coal", 1))
    m = l.recipes.multiblocks["IE:Squeezer"]
    low = add(x, (1, 0, 0))
    layers = [list(reversed(layer)) for layer in m["layers"]]
    # The piston is part of the layout and must point down.
    l.build(layers, m["key"], low)
    piston = next(add(low, (i, y, z)) for y, layer in enumerate(layers) for z, row in enumerate(layer) for i, c in enumerate(row) if c == "G")
    # The power port is the front left block of the second layer. Water west of the generator, uranium east.
    l.generator(add(x, (1, 2, 2)), add(x, (2, 2, 2)), add(x, (0, 2, 2)), add(x, (0, 0, 2)), add(x, (0, 1, 2)), add(x, (0, 0, 1)),
                add(x, (0, 1, 1)), add(x, (0, 2, 1)), late=[add(x, (0, 2, 3))])
    formed = None
    for c in ((1, 1, 2), (1, 1, 1), (0, 1, 1)):
        for face in ("south", "west", "east"):
            try:
                formed = l.hammer(add(low, c), face)["block_now"]
            except AssertionError:
                continue
            if formed == IE + "metal_multiblock":
                trigger = add(low, c)
                break
        if formed == IE + "metal_multiblock":
            break
    check(formed == IE + "metal_multiblock", f"the squeezer forms: {formed}")
    g.empty_hand()
    l.click_face(trigger, "south")
    l.fill(IE + "material", 0, meta=17)
    g.close()
    g.advance(1500)
    l.click_face(trigger, "south")
    dust = [w for w in g.window()["slots"] if w["section"] == "window" and w.get("meta") == 18]
    check(dust != [], f"HOP dust from 8 coke dust: {dust}")
    g.transfer(dust[0]["slot"])
    quest(l, 81, "HOP graphite dust")
    oven = add(x, (4, 0, 4))
    l.place(oven, "minecraft:furnace")
    g.empty_hand()
    l.click_face(oven)
    l.fill(IE + "material", 0, meta=18)
    l.fill("minecraft:coal", 1)
    g.advance(210)
    g.transfer(2)
    quest(l, 55, "HOP graphite ingot")


FIELD = "miniaturization"


def recipe(l, result):
    """The field recipe with this name in the exported index: layers, key, catalyst, ticks."""
    r = next(r for r in l.recipes.recipes if r["kind"] == FIELD and r["name"] == "compactmachines3:" + result)
    return r["layout"]["layers"], r["layout"]["key"], r["catalyst"], r["ticks"]


def minimize(l, name, extra=()):
    """Give the blocks and the catalyst of a field recipe, and do it."""
    layers, key, catalyst, ticks = recipe(l, name)
    for letter, block in key.items():
        item, _, meta = block.rpartition(":")
        l.give((item, sum(row.count(letter) for layer in layers for row in layer), int(meta)))
    item, _, meta = catalyst.rpartition(":")
    if (item, int(meta)) not in extra:
        l.give((item, 1, int(meta)))
    said = l.field(layers, key, item, ticks, int(meta))
    print("   ", name, said[-3:])


def field_tools(l):
    l.give(("compactmachines3:fieldprojector", 4), ("minecraft:cobblestone", 16), ("minecraft:iron_pickaxe", 1))


@scene
def small_fields(l):
    g = l.g
    l.room(3)
    l.unlock(105, 102, 101, 148, 111)
    table = add(l.low, (0, 0, 0))
    l.give((STATION, 1), (PSD, 1), ("minecraft:redstone_torch", 1), (TF, 2, 16), ("compactmachines3:wallbreakable", 1))
    l.place(table, STATION)
    l.make(table, ("compactmachines3:fieldprojector", 0, 4))
    quest(l, 105, "four field projectors")
    l.clean()
    field_tools(l)
    l.projectors()
    print("   ", l.field_says())
    minimize(l, "enderpearl")
    quest(l, 102, "ender pearl from 26 obsidian and a block of redstone")
    minimize(l, "giantcompact")
    quest(l, 101, "giant machine from the 3x3x3 field recipe")
    minimize(l, "emerald")
    quest(l, 148, "emerald block from slime blocks, graphite and a diamond nugget")
    minimize(l, "maximumcompact")
    quest(l, 111, "maximum machine from the 3x3x3 field recipe")


def fight(l, names, rounds, weapon, eat_below=11, near_by=2.2):
    """Hit the nearest of these entities until none is left. Eats golden apples when health is low."""
    g = l.g
    lowest = 20
    for _ in range(rounds):
        s = g.status()
        lowest = min(lowest, s["health"])
        if s["health"] <= 0:
            return False, 0
        foes = [e for e in g.look(kind="entities", radius=16)["entities"] if e["name"] in names]
        if not foes:
            return True, lowest
        if s["health"] < eat_below and g.count("minecraft:golden_apple"):
            g.hold(item="minecraft:golden_apple")
            g.use()
            continue
        me = s["position"]
        foe = min(foes, key=lambda e: sum((a - b) ** 2 for a, b in zip(e["at"], me)))
        g.hold(item=weapon)
        try:
            g.attack(foe["entity"])
        except Refused:
            try:
                g.move([int(foe["at"][0] // 1), int(me[1]), int(foe["at"][2] // 1)], near=near_by)
            except Refused:
                g.advance(4)
    return False, lowest


ARMOUR = ("boots", "leggings", "chestplate", "helmet")


def wear(l, kind):
    """Put on a set of armour with a right click in the air, as a player does."""
    for part in ARMOUR:
        l.give((f"minecraft:{kind}_{part}", 1))
        l.g.hold(item=f"minecraft:{kind}_{part}")
        l.g.turn(yaw=0, pitch=0)
        l.g.use()


@scene
def animals(l):
    """The 5x5x5 fields in the largest room, and what comes out of the eggs."""
    g = l.g
    l.room(5)
    l.unlock(112, 110, 109, 107, 106, 181)
    field_tools(l)
    l.projectors()
    minimize(l, "chicken")
    quest(l, 112, "chicken spawn egg from 74 wool and an ender pearl")
    corner = l.low
    g.move(add(corner, (1, 0, 1)))
    g.hold(item="minecraft:spawn_egg")
    g.right_click(add(corner, (2, -1, 2)), face="up")
    waited = 0
    while not g.count("minecraft:egg") and waited < 14000:
        g.advance(400)
        waited += 400
        if any(i["item"] == "minecraft:egg" for i in g.look(kind="items", radius=16)["items"]):
            l.pick_up()
    check(g.count("minecraft:egg") > 0, f"the chicken laid an egg within {waited} ticks")
    quest(l, 110, "egg")
    # It would stand in the way of the blocks.
    g.empty_hand()
    fight(l, ("Chicken",), 100, PSD)
    l.pick_up()
    minimize(l, "cow", extra=[("minecraft:egg", 0)])
    quest(l, 109, "cow spawn egg from 84 wool and an egg")
    minimize(l, "witherskull")
    check(g.count("minecraft:skull", 1) == 1, "a wither skeleton skull from coal blocks, enderium and glowstone")
    l.give(("minecraft:skull", 2, 1))
    quest(l, 181, "three skulls, one of them made here")

    l.clean()
    l.give(("minecraft:spawn_egg", 1, 0, '{EntityTag:{id:"minecraft:cow"}}'), ("minecraft:bucket", 1), ("exnihilocreatio:block_barrel1", 1),
           ("minecraft:brown_mushroom", 12), ("minecraft:diamond_sword", 1), ("minecraft:bread", 16))
    wear(l, "iron")
    g.move(add(corner, (1, 0, 1)))
    g.hold(item="minecraft:spawn_egg")
    g.right_click(add(corner, (2, -1, 2)), face="up")
    barrel = add(corner, (0, 0, 6))
    l.place(barrel, "exnihilocreatio:block_barrel1")
    cow = next(e for e in g.look(kind="entities", radius=16)["entities"] if e["name"] == "Cow")
    g.move([int(c // 1) for c in cow["at"]], near=2.5)
    g.hold(item="minecraft:bucket")
    g.interact(cow["entity"])
    quest(l, 107, "milk from the cow")
    g.hold(item="minecraft:milk_bucket")
    l.click_face(barrel)
    g.hold(item="minecraft:brown_mushroom")
    l.click_face(barrel)
    g.advance(60)
    slimes = sum(e["name"] == "Slime" for e in g.look(kind="entities", radius=16)["entities"])
    won, lowest = fight(l, ("Slime",), 300, "minecraft:diamond_sword")
    l.pick_up()
    print(f"    a mushroom in milk makes {slimes} slimes, {g.count('minecraft:slime_ball')} balls, lowest health {lowest}")
    # The barrel also holds a whole slime block.
    g.empty_hand()
    l.click_face(barrel)
    l.pick_up()
    quest(l, 106, "slime block out of the barrel")


@scene
def wither(l):
    g = l.g
    l.room(2)
    l.unlock(182)
    x = l.low
    l.give(("minecraft:soul_sand", 4), ("minecraft:skull", 3, 1), ("minecraft:diamond_sword", 1), ("minecraft:golden_apple", 16),
           ("minecraft:cooked_beef", 16))
    wear(l, "diamond")
    l.give(("minecraft:cobblestone", 1))
    l.place(add(x, (3, 0, 5)), "minecraft:cobblestone")
    for c in ((3, 0, 3), (3, 1, 3), (2, 1, 3), (4, 1, 3)):
        l.place(add(x, c), "minecraft:soul_sand")
    for c in ((2, 2, 3), (4, 2, 3), (3, 2, 3)):
        l.place(add(x, c), "minecraft:skull", 1, faces=["up"])
    g.advance(5)
    woke = [e["name"] for e in g.look(kind="entities")["entities"]]
    check("Wither" in woke, f"the wither appears on NORMAL: {woke}")
    # It cannot be hurt for 220 ticks and then explodes. Wait outside.
    l.leave()
    g.advance(230)
    l.reenter()
    t = g.status()["tick"]
    won, lowest = fight(l, ("Wither",), 1500, "minecraft:diamond_sword", eat_below=13)
    s = g.status()
    check(won, f"killed the wither in {s['tick'] - t} ticks with a plain diamond sword and armour, {16 - g.count('minecraft:golden_apple')} "
               f"golden apples, lowest health {lowest}")
    l.pick_up()
    quest(l, 182, "nether star")
    check(wait_quest(g, 183), "Q183 completes by itself after Q182")


@scene
def arc_furnace(l):
    g = l.g
    l.room(3)
    l.unlock(166)
    x = l.low
    table = add(x, (8, 0, 8))
    l.give((STATION, 1), (IE + "tool", 1, 0), (IE + "tool", 1, 0), (IE + "metal", 142, 8), (IE + "metal", 33, 0), (IE + "metal", 3, 7),
           ("minecraft:iron_ingot", 78), ("minecraft:redstone", 10), ("minecraft:planks", 18), ("minecraft:cobblestone", 24),
           (IE + "stone_decoration", 27, 1))
    l.place(table, STATION)
    l.make(table, (IE + "metal", 38, 71), (IE + "stone_decoration", 2, 27), (IE + "sheetmetal", 8, 20), (IE + "sheetmetal_slab", 8, 18),
           (IE + "storage", 8, 6), (IE + "material", 2, 4), (IE + "metal_decoration1", 1, 6), ("minecraft:piston", 0, 6),
           (IE + "material", 9, 6), (IE + "metal_decoration0", 5, 6), (IE + "metal", 39, 40), (IE + "material", 8, 10),
           (IE + "metal_decoration0", 4, 10), (IE + "metal_decoration0", 3), ("minecraft:cauldron",))
    quest(l, 166, "arc furnace parts from 142 steel and 27 blast bricks")
    m = l.recipes.multiblocks["IE:ArcFurnace"]
    layers = [list(reversed(layer)) for layer in m["layers"]]
    l.give(("minecraft:cobblestone", 1))
    l.place(add(x, (1, 0, 2)), "minecraft:cobblestone")
    l.build(layers, m["key"], add(x, (2, 0, 1)))
    formed = l.hammer(add(x, (4, 0, 5)), "south")["block_now"]
    check(formed == IE + "metal_multiblock", f"the arc furnace forms in a large room: {formed}")


ENDER = '{FluidName:"ender",Amount:1000}'


@scene
def menril(l):
    g = l.g
    l.room(4)
    l.unlock(114, 98)
    x = l.low
    l.give(("minecraft:dirt", 3), ("minecraft:sapling", 1), ("minecraft:melon_block", 1), ("minecraft:dye", 64, 15), (STATION, 1),
           ("integrateddynamics:crystalized_chorus_chunk", 6), ("integrateddynamics:crystalized_menril_chunk", 2), (TF, 1, 16))
    l.give(("forge:bucketfilled", 1, 0, ENDER))
    l.give(("forge:bucketfilled", 1, 0, ENDER))
    l.pour_pit()
    l.pour("forge:bucketfilled")
    l.throw("minecraft:sapling")
    l.from_pit()
    quest(l, 114, "menril sapling from an oak sapling in liquid ender")
    l.pour("forge:bucketfilled")
    l.throw("minecraft:melon_block")
    l.from_pit()
    check(g.count("minecraft:chorus_flower") == 1, "chorus flower from a melon in liquid ender")
    bed = add(x, (5, 0, 5))
    l.place(bed, "minecraft:dirt")
    spot = add(bed, (0, 1, 0))
    l.place(spot, "integrateddynamics:menril_sapling", faces=["up"])
    used = grow_tree(l, spot, "integrateddynamics:menril_sapling")
    g.empty_hand()
    logs = sum(b["id"].startswith("integrateddynamics:menril_log") for b in g.look(radius=12)["blocks"])
    check(logs > 0, f"a menril tree with {logs} visible logs in a giant room after {used} bone meal")
    table = add(x, (9, 0, 9))
    l.place(table, STATION)
    l.make(table, ("integrateddynamics:logic_director",))
    quest(l, 98, "logic director from given chunks")


@scene
def bedrock(l):
    g = l.g
    l.room(0)
    l.unlock(104, 5)
    wall = add(g.status()["block"], (0, -1, 0))
    hits = 0
    for _ in range(12):
        l.give(("minecraft:diamond_pickaxe", 1))
        g.hold(item="minecraft:diamond_pickaxe")
        for _ in range(6):
            hits += g.left_click(wall, times=250, ticks=10)["clicks"]
            g.advance(15)
            if g.count("contenttweaker:bedrockchunk") or g.count("contenttweaker:bedrock_chunk"):
                break
            for s in g.inventory()["slots"]:
                if "coal" in s["item"]:
                    l.cmd(f"clear Player {s['item']} {s['meta']}")
        items = {f"{i['item']}:{i['meta']}": i["count"] for i in g.inventory()["slots"]}
        if any("bedrock" in i for i in items):
            break
        l.cmd("clear Player minecraft:diamond_pickaxe")
    check(any("bedrock" in i for i in items), f"after {hits} hits with diamond pickaxes: {items}")
    quest(l, 104, "bedrock chunk from the wall")
    table = add(l.low, (0, 0, 0))
    l.give((STATION, 1), ("minecraft:bedrock", 3), ("minecraft:diamond", 2))
    l.place(table, STATION)
    l.make(table, ("bedrockminer:bedrock_pickaxe",))
    quest(l, 5, "bedrock pickaxe from given bedrock")


@scene
def wood_farm(l):
    """The parts of Q206, and the two clickers that plant and fertilize."""
    g = l.g
    l.room(2)
    l.unlock(206)
    x = l.low
    table = add(x, (6, 0, 6))
    l.give((STATION, 1), ("nuclearcraft:ingot", 44, 5), ("minecraft:stick", 36), ("minecraft:iron_ingot", 11), ("minecraft:redstone", 64),
           ("projectred-core:resource_item", 19, 0), ("minecraft:redstone_torch", 6), ("minecraft:stone", 42), ("minecraft:furnace", 1),
           ("minecraft:coal", 1), ("modularmachinery:itemmodularium", 12), (TF, 4, 769), (TF, 4, 772), (TF, 4, 864))
    l.place(table, STATION)
    tools = [("nuclearcraft:" + t + "_boron", None, 4) for t in ("axe", "shovel", "pickaxe", "hoe", "sword")]
    l.make(table, *tools, ("nuclearcraft:spaxelhoe_boron", None, 4), ("projectred-core:resource_item", 11, 6),
           ("projectred-core:resource_item", 10, 3), ("projectred-core:resource_item", 1, 2), ("projectred-integration:gate", 2, 2),
           ("projectred-core:resource_item", 251, 3), ("minecraft:redstone_block", 0, 3), ("modularmachinery:blockcasing", 0, 6),
           ("clickmachine:auto_clicker", None, 6), ("thermalfoundation:fertilizer", 0, 64))
    oven = add(x, (6, 0, 4))
    l.place(oven, "minecraft:furnace")
    g.empty_hand()
    l.click_face(oven)
    l.fill("projectred-core:resource_item", 0, meta=251)
    l.fill("minecraft:coal", 1)
    g.advance(620)
    g.transfer(2)
    l.make(table, ("projectred-transmission:wire", 0, 12))
    l.give(("minecraft:sapling", 12), ("minecraft:dirt", 1), ("minecraft:cobblestone", 4))
    quest(l, 206, "clickers, gates, wire, boron spaxelhoes and fertilizer crafted; saplings, dirt and cobblestone given")
    mid = add(x, (3, 0, 3))
    l.place(mid, "minecraft:dirt")
    west, east = add(mid, (-1, 1, 0)), add(mid, (1, 1, 0))
    for c in (west, east):
        l.place(add(c, (0, -1, 0)), "minecraft:cobblestone")
    for c, stand, item, count, sneak in ((west, add(mid, (-3, 0, 0)), "minecraft:sapling", 6, True),
                                         (east, add(mid, (3, 0, 0)), "thermalfoundation:fertilizer", 64, False)):
        # It looks at the player who places it.
        g.move(add(mid, (0, 1, 0)))
        l.place(c, "clickmachine:auto_clicker")
        print("   ", json.dumps(g.inspect(c))[:420])
        g.empty_hand()
        l.click_face(c)
        l.fill(item, 0, count=min(count, g.count(item)))
        g.close()
        g.configure(c, "click", "right")
        g.configure(c, "sneak", sneak)
    g.move(add(x, (0, 0, 0)))
    g.advance(6000)
    seen = [b["id"] for b in g.look(radius=12)["blocks"]]
    # Not solved: in three tries nothing was planted. No quest needs it, so it is shown and not counted as a check.
    print(f"  OPEN two free clickers planted and grew an oak in 6000 ticks: {'minecraft:log' in seen}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lane")
    parser.add_argument("--attach")
    parser.add_argument("--first", type=int, default=0, help="number of the first room, for a world that has some")
    parser.add_argument("scenes", nargs="*")
    a = parser.parse_args()
    names = a.scenes or list(SCENES)
    if a.attach:
        s = Server.attach(a.attach, lane=a.lane)
        run(Lab(s, Game(url=s.url, token=s.admin("campaign_start")["token"])), names, a.first)
    else:
        world = f"forge-{int(time.time())}"
        copy_world("world-base", world, a.lane)
        with Server(world, lane=a.lane, max_seconds=3000) as s:
            run(Lab(s, join(s)), names, 0)
    print("ALL CHECKS OK" if not failures else f"{len(failures)} CHECKS FAILED: {failures}")
    sys.exit(bool(failures))


def run(l, names, first):
    l.rooms = first
    for name in names:
        print(name, flush=True)
        t = time.time()
        if l.g.status()["health"] <= 0:
            l.g.respawn()
        try:
            SCENES[name](l)
        except (AssertionError, Refused, RuntimeError, StopIteration) as e:
            where = [f"{f.name}:{f.lineno}" for f in __import__("traceback").extract_tb(e.__traceback__)][-5:]
            check(False, f"{name} stopped: {type(e).__name__} {str(e)[:400]} at {where}")
        print(f"  {time.time() - t:.0f} s, next room {l.rooms}", flush=True)


if __name__ == "__main__":
    main()
