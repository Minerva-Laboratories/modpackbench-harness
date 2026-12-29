"""The core of the mod on a server with nothing but Forge: the open world, and the first tools with agent verbs only.

    python3 harness/plain_server.py divine-journey-2      # once: the folder server-plain/
    python3 harness/lane.py plain plain-forge && sh mod/build.sh plain
    python3 harness/make_base_world.py plain              # once
    python3 tests/campaign/test_plain.py [--lane plain]

The world has a fixed seed, but animals and monsters differ from run to run. Other tests that mostly need no mods run in the same lane:
test_verbs.py and test_move.py. What they cannot do there names a mod or a quest.
"""
import argparse
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "sdk"), str(ROOT / "harness"), str(ROOT / "tests/campaign")]
from campaign import Refused  # noqa: E402
from server import Server, copy_world  # noqa: E402
from test_start import check, failures, join, refused  # noqa: E402


def far(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5


def fetch(g, block, count, item, radius=32, tool=None, tries=40):
    """Mine blocks of a kind that are in sight until there are enough of the item."""
    skip = set()
    for _ in range(tries):
        if g.count(item) >= count:
            return True
        here = g.status()["position"]
        found = [b["pos"] for b in g.look(radius=radius, block=block, kind="blocks", every=True)["blocks"] if tuple(b["pos"]) not in skip]
        if not found:
            g.pick_up()
            return g.count(item) >= count
        pos = min(found, key=lambda p: far(p, here))
        try:
            g.move(pos, near=4)
            if tool:
                g.hold(item=tool)
            g.mine(pos)
            g.pick_up(radius=6)
        except Refused:
            skip.add(tuple(pos))
    return g.count(item) >= count


def sight(g):
    print("Open world")
    seen = g.look()
    size = len(json.dumps(seen))
    check(size < 6000, f"look is short: {size} characters")
    groups = {x["name"]: x for x in seen["groups"]}
    check("Water" in groups, f"what there is a lot of comes as groups: {sorted(groups)}")
    water = groups["Water"]
    check(water["count"] > 8 and len(water["nearest"]) == 3, f"a group has its number and the nearest blocks: {water}")
    every = g.look(block="water", kind="blocks", every=True)
    check(len(every["blocks"]) == water["count"] and "groups" not in every, "every=True lists them one by one")
    logs = g.look(radius=64, block="log", kind="blocks")
    check(any("log" in x["id"] for x in logs["groups"] + logs["blocks"]), "trees are in sight from 64 blocks away")
    ground = {w["id"] for w in seen["walls"]}
    check({"minecraft:dirt", "minecraft:grass"} <= ground, f"the ground is summed up: {sorted(ground)}")

    chart = g.map(heights=True)
    rows = chart["rows"]
    check(len(rows) == 17 and {len(r) for r in rows} == {17}, "the map has 17 rows of 17 cells")
    names = set(chart["legend"].values())
    check("minecraft:grass" in names and "minecraft:tallgrass" not in names, f"it shows the ground and not the grass on it: {sorted(names)}")
    heights = [h for row in chart["heights"] for h in row if h is not None]
    check(50 < min(heights) and max(heights) < 130, f"heights from {min(heights)} to {max(heights)}")
    check(len(json.dumps(g.map())) < 2500, "the map is short")
    check(all({"nearest", "away", "cells"} <= set(b) for b in chart["biomes"].values()), f"biomes: {list(chart['biomes'])}")
    wide = g.map(radius=160, step=5)
    check(len(wide["rows"]) == 65, "a map as far as the land is loaded")
    refused(lambda: g.map(radius=160, step=1), "a map that is too large", "larger step")


def lines(s, g):
    print("Only what a straight line reaches")
    def command(text):
        s.admin("campaign_command", name="Player", command=text)
    here = g.status()["position"]
    x, y, z = 3000, 150, 3000
    s.admin("campaign_tp", name="Player", pos=[x + .5, y + 1, z + .5])
    g.advance(10)  # until the land around is loaded
    command(f"fill {x - 6} {y} {z - 6} {x + 12} {y + 8} {z + 12} stone")
    command(f"fill {x} {y + 1} {z} {x + 8} {y + 2} {z} air")  # a tunnel to the east
    command(f"fill {x + 8} {y + 1} {z} {x + 8} {y + 2} {z + 8} air")  # and around a corner
    command(f"setblock {x + 8} {y + 1} {z + 9} diamond_block")
    command(f"setblock {x + 9} {y + 2} {z} gold_block")
    s.admin("campaign_tp", name="Player", pos=[x + .5, y + 1, z + .5])
    g.advance(5)
    seen = {b["id"] for b in g.look()["blocks"]}
    check("minecraft:gold_block" in seen, "a block at the end of the tunnel is in sight")
    check("minecraft:diamond_block" not in seen, "a block around the corner is not")
    command(f"summon cow {x + 8} {y + 1} {z + 6} {{NoAI:1}}")
    g.advance(2)
    check(not [e for e in g.look()["entities"] if e["name"] == "Cow"], "nor is an animal there")
    g.move([x + 8, y + 1, z])
    seen = g.look()
    check("minecraft:diamond_block" in {b["id"] for b in seen["blocks"]} and any(e["name"] == "Cow" for e in seen["entities"]), "both are from the corner")
    s.admin("campaign_tp", name="Player", pos=here)
    g.advance(20)


def first_tools(s, g):
    print("From bare hands to iron")
    start = g.status()["tick"]
    check(fetch(g, "log", 5, "minecraft:log", radius=64), f"walked out of the lake and cut {g.count('minecraft:log')} logs")
    g.craft("minecraft:planks", count=20)
    g.craft("minecraft:crafting_table")
    g.craft("minecraft:stick", count=8)
    table = put(g, "minecraft:crafting_table")
    check(any(b["pos"] == table for b in g.look(radius=5, block="crafting_table")["blocks"]), f"put the crafting table at {table}")
    g.right_click(table)
    g.craft("minecraft:wooden_pickaxe")
    g.close()
    check(g.count("minecraft:wooden_pickaxe") == 1, "a wooden pickaxe")
    stone = dig_down(g, "minecraft:wooden_pickaxe", 12, table)
    check(stone >= 11, f"dug a staircase to {stone} cobblestone at height {g.status()['block'][1]}")
    g.move(table, near=4)
    g.right_click(table)
    g.craft("minecraft:stone_pickaxe")
    g.craft("minecraft:furnace")
    g.close()
    check(g.count("minecraft:stone_pickaxe") == 1 and g.count("minecraft:furnace") == 1, "climbed out again; a stone pickaxe and a furnace")

    travel(g, 172, 262)
    x, y, z = g.status()["block"]
    for dx in range(3):  # natural ore in sight lies under water here, which is another test
        s.admin("campaign_command", name="Player", command=f"setblock {x + 6 + dx} {y + 1} {z + 3} iron_ore")
    check(fetch(g, "iron_ore", 3, "minecraft:iron_ore", radius=16, tool="minecraft:stone_pickaxe"), f"mined {g.count('minecraft:iron_ore')} iron ore")
    g.right_click(put(g, "minecraft:furnace"))
    slots = {i["item"]: i["slot"] for i in g.window()["slots"] if i.get("item")}
    g.transfer(slots["minecraft:iron_ore"], to=0, count=3)
    g.transfer(slots["minecraft:planks"], to=1)
    g.advance(640)
    g.transfer(2)
    g.close()
    check(g.count("minecraft:iron_ingot") >= 2, f"smelted {g.count('minecraft:iron_ingot')} iron")
    print(f"       {g.status()['tick'] - start} ticks, health {g.status()['health']}, food {g.status()['food']}")


def travel(g, x, z):
    """Walk to a column of blocks in stages, each as far as the map mod shows the ground."""
    for _ in range(12):
        me = g.status()["block"]
        left = far((me[0], me[2]), (x, z))
        if left < 12:
            break
        part = min(1, 60 / left)
        to = [round(me[0] + (x - me[0]) * part), round(me[2] + (z - me[2]) * part)]
        # The map is centred on the player, so the cell of the goal follows from the step.
        chart = g.map(radius=64, step=4, heights=True)
        row, column = round((to[1] - chart["z0"]) / 4), round((to[0] - chart["x0"]) / 4)
        height = chart["heights"][row][column]
        g.move([to[0], height + 1, to[1]], near=16)  # it can be the top of a tree
    me = g.status()["block"]
    check(far((me[0], me[2]), (x, z)) < 20, f"walked to {me} in stages")


def put(g, item):
    """Place a block on the floor near the player and return its cell."""
    x, y, z = g.status()["block"]
    ground = [b for name in ("dirt", "grass", "sand", "stone", "gravel") for b in g.look(radius=4, block=name, every=True)["blocks"]]
    solid = {tuple(b["pos"]) for b in ground if b["id"] != "minecraft:tallgrass"}
    other = {tuple(b["pos"]) for b in g.look(radius=4, kind="blocks", every=True)["blocks"]}
    g.hold(item=item)
    had = g.count(item)
    for cell in sorted(((x + dx, y + dy, z + dz) for dx in range(-3, 4) for dy in (0, -1, 1) for dz in range(-3, 4)), key=lambda c: far(c, (x, y, z))):
        if (cell[0], cell[2]) == (x, z) or cell in solid | other or (cell[0], cell[1] - 1, cell[2]) not in solid:
            continue
        try:
            g.right_click([cell[0], cell[1] - 1, cell[2]], face="up")
        except Refused:
            continue  # behind a corner
        if g.count(item) < had:
            return list(cell)
    raise AssertionError(f"no place for {item}")


def dig_down(g, tool, count, table):
    """A staircase, so that the way back is open. It turns where it cannot go on, and leaves the table alone."""
    sides = [(1, 0), (0, 1), (-1, 0), (0, -1)]
    for _ in range(40):
        if g.count("minecraft:cobblestone") >= count:
            break
        x, y, z = g.status()["block"]
        dx, dz = sides[0]
        cells = [[x + dx, y + up, z + dz] for up in (1, 0, -1)]
        try:
            if table in cells:
                raise Refused("the table")
            for cell in cells:
                g.hold(item=tool)
                try:
                    g.mine(cell)
                except Refused as e:
                    if "only air" not in str(e):
                        raise
            g.move(cells[2])
            g.pick_up(radius=3)
        except Refused:
            sides.append(sides.pop(0))
    return g.count("minecraft:cobblestone")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lane", default="plain")
    lane = parser.parse_args().lane
    world = f"plain-{int(time.time())}"
    copy_world("world-base", world, lane)
    with Server(world, lane=lane) as s:
        g = join(s)
        sight(g)
        lines(s, g)
        first_tools(s, g)
    print("ALL CHECKS OK" if not failures else f"{len(failures)} CHECKS FAILED: {failures}")
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
