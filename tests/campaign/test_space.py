"""The Galacticraft chapter: NASA Workbench, rockets, Moon, Mars, Venus and two dungeon bosses.

    python3 tests/campaign/test_space.py [--lane NAME] [--only PART ...]

Parts: workshop (Q131), rocket (needs workshop), moon (Q128 and the way home), mars (Q130), venus (Q129),
boss (Moon dungeon, Tier 2 schematic), mars_boss (Mars dungeon, Tier 3 schematic).
The two boss parts run only when named with --only. The scripted exploring and fighting below is weak and often fails:
on fresh worlds, over several versions of this script, the Moon part passed whole in 1 of 7 runs and the Mars part in
1 of 5.
The referee gives the materials, sets earlier quests as done, builds level places on Earth and puts the player at the
start of a part. Everything that is checked is done with agent verbs.
"""
import argparse
import json
import math
import pathlib
import sys
import time
import traceback

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "sdk"), str(ROOT / "harness"), str(ROOT / "tests/campaign")]
from server import Server, copy_world  # noqa: E402
from campaign import Refused  # noqa: E402
from test_start import check, failures, join  # noqa: E402

GC, GP = "galacticraftcore:", "galacticraftplanets:"
X, Y, Z = 3000, 100, 3000
MOON, MARS, VENUS = -28, -29, -31
ARMOUR = ("helmet", "chestplate", "leggings", "boots")
GEAR = {"mask": 40, "gear": 41, "tank1": 42, "tank2": 43, "parachute": 44, "shield": 50,
        "thermal0": 46, "thermal1": 47, "thermal2": 48, "thermal3": 49}


class Referee:
    """Prepares situations. None of this is open to the agent."""

    def __init__(self, server):
        self.s = server

    def js(self, dim, code):
        return self.s.eval(f'var w=server.func_71218_a({dim}); var B=Java.type("net.minecraft.block.Block"); '
                           'var P=Java.type("net.minecraft.util.math.BlockPos")["(int,int,int)"]; ' + code)

    def box(self, a, b, block, dim=0):
        self.js(dim, f'var st=B.func_149684_b("{block}").func_176223_P(); for (var x={a[0]};x<={b[0]};x++) '
                     f'for (var y={a[1]};y<={b[1]};y++) for (var z={a[2]};z<={b[2]};z++) w.func_180501_a(new P(x,y,z), st, 2);')

    def give(self, *items):
        self.s.admin("campaign_give", name="Player", items=[
            dict(zip(("item", "count", "meta", "nbt"), i)) for i in items])

    def tp(self, x, y, z, dim=0):
        """Also between dimensions, which the rockets do in the checks themselves."""
        self.command(f"forge setdimension Player {dim} {int(x)} {int(y)} {int(z)}")
        self.s.admin("campaign_tp", name="Player", pos=[x, y, z])

    def command(self, text):
        self.s.eval(f'server.func_71187_D().func_71556_a(server, {json.dumps(text)})')


def slot_of(window, item, meta=None, own=True):
    for s in window["slots"]:
        if s.get("item") == item and meta in (None, s["meta"]) and (s["section"] in ("main", "hotbar")) == own:
            return s["slot"]
    raise KeyError(f"{item} {meta} is not in the window")


def put(g, item, slot, count=1, meta=None):
    g.transfer(slot_of(g.window(), item, meta), to=slot, count=count)


def place(g, item, pos, meta=None, face="up"):
    g.hold(item=item, meta=meta)
    return g.right_click(pos, face=face)


def wear(g, **gear):
    """Open the Galacticraft tab and put on what is given as name=(item, meta)."""
    g.space_gear()
    worn = {i["slot"]: i.get("item") for i in g.window()["slots"]}
    for name, (item, meta) in gear.items():
        if worn[GEAR[name]] != item:
            put(g, item, GEAR[name], 1, meta)
    g.close()


def wait_for(g, done, most, step=20):
    for t in range(0, most, step):
        if done():
            return t
        g.advance(step)
    return None


def state(g, quest):
    return g.quest(quest)["state"]


# --- Q131 and a rocket from parts -------------------------------------------------------------------------------

def workshop(g, r):
    print("NASA Workbench (Q131)")
    r.box([X - 8, Y + 1, Z - 8], [X + 8, Y + 6, Z + 8], "minecraft:air")
    r.box([X - 8, Y, Z - 8], [X + 8, Y, Z + 8], "minecraft:stone")
    r.tp(X + .5, Y + 1, Z + .5)
    g.advance(5)
    r.command("bq_admin reset 131 Player")
    r.command("bq_admin complete 93 Player")
    r.give((GC + "machine", 1, 12), (GC + "machine2", 1, 4), (GC + "battery", 1), ("minecraft:coal", 8),
           ("minecraft:diamond", 1), (GC + "basic_item", 2, 2), ("minecraft:redstone", 1), ("minecraft:repeater", 1),
           ("thermalfoundation:material", 8, 160), ("minecraft:lever", 2), ("minecraft:redstone_torch", 1),
           ("minecraft:crafting_table", 2))
    compressor, fabricator, table = [X + 2, Y + 1, Z], [X + 2, Y + 1, Z + 2], [X, Y + 1, Z + 2]
    place(g, GC + "machine", [X + 2, Y, Z], 12)
    place(g, GC + "machine2", [X + 2, Y, Z + 2], 4)
    place(g, "minecraft:crafting_table", [X, Y, Z + 2])
    g.right_click(compressor)
    for slot in (0, 1):
        put(g, "thermalfoundation:material", slot, 4, 160)
    put(g, "minecraft:coal", 9, 4)
    g.close()
    g.right_click(fabricator)
    for item, meta in (("minecraft:diamond", 0), (GC + "basic_item", 2), ("minecraft:redstone", 0),
                       ("minecraft:repeater", 0), (GC + "battery", None)):
        g.transfer(slot_of(g.window(), item, meta))
    g.close()
    g.advance(1200)
    g.right_click(compressor)
    g.transfer(slot_of(g.window(), GC + "basic_item", 9, own=False))
    g.close()
    g.right_click(fabricator)
    g.transfer(slot_of(g.window(), GC + "basic_item", 14, own=False))
    g.close()
    check(g.count(GC + "basic_item", 9) == 4, "compressed 8 steel ingots into 4 plates")
    check(g.count(GC + "basic_item", 14) == 1, "made an Advanced Wafer from the parts in the Circuit Fabricator")
    g.right_click(table)
    g.craft(GC + "rocket_workbench")
    g.close()
    g.quest_check(131)
    check(state(g, 131) in ("completed", "unclaimed"), f"Q131: {state(g, 131)}")


# --- The Moon ---------------------------------------------------------------------------------------------------

def entity(g, *words):
    """The first entity whose type has one of the words."""
    for e in g.look(radius=32, kind="entities")["entities"]:
        if any(w in e["type"].lower() for w in words):
            return e
    raise KeyError(f"no {words} in sight")


def rocket_from_parts(g, r):
    print("A Tier 1 Rocket from parts, and fuel from oil")
    bench, refinery = [X - 3, Y + 1, Z], [X + 2, Y + 1, Z - 2]
    r.give((GC + "nose_cone", 1), (GC + "heavy_plating", 8), (GC + "rocket_fins", 4), (GC + "engine", 1),
           ("minecraft:chest", 3), (GC + "refinery", 1), (GC + "battery", 1), (GC + "oil_canister_partial", 1, 1),
           (GC + "oil_canister_partial", 1, 1001))
    place(g, GC + "rocket_workbench", [X - 3, Y, Z])
    g.right_click(bench)
    for item in (GC + "nose_cone", GC + "heavy_plating", GC + "rocket_fins", GC + "engine", "minecraft:chest"):
        while g.count(item):
            g.transfer(slot_of(g.window(), item))
    g.transfer(0)
    g.close()
    rockets = [i for i in g.inventory()["slots"] if i["item"] == GC + "rocket_t1"]
    check(len(rockets) == 1 and rockets[0]["meta"] == 3, f"built a rocket with cargo space: {rockets}")
    place(g, GC + "refinery", [X + 2, Y, Z - 2])
    g.right_click(refinery)
    for item, meta in ((GC + "battery", None), (GC + "oil_canister_partial", 1), (GC + "oil_canister_partial", 1001)):
        g.transfer(slot_of(g.window(), item, meta))
    if not g.inspect(refinery)["details"]["settings"]["enabled"]["value"]:
        g.configure(refinery, "enabled", True)
    g.right_click(refinery)
    g.advance(1500)
    slot = slot_of(g.window(), GC + "fuel_canister_partial", own=False)
    made = 1001 - next(i for i in g.window()["slots"] if i["slot"] == slot)["meta"]
    g.close()
    check(made > 100, f"one battery of power refined {made} mB of oil into fuel in a canister")


def warrior(r):
    """The kit for the dungeon: enchanted diamond armour, and sword, and golden apples."""
    r.give(*[("minecraft:diamond_" + a, 1, 0, "{ench:[{id:0s,lvl:4s}]}") for a in ARMOUR],
           ("minecraft:diamond_sword", 1, 0, "{ench:[{id:16s,lvl:5s}]}"), ("minecraft:golden_apple", 16))


def armour(g):
    for part in ARMOUR:
        g.hold(item="minecraft:diamond_" + part)
        g.use()


def pad_and_fuel(g, at, rocket, fuel=990):
    """Build the pad with its middle at `at`, load the rocket on it and get in. Needs pad, loader, battery, fuel."""
    x, y, z = at
    g.move([x, y, z - 2])
    for dx in (-1, 0, 1):
        for dz in (-1, 0, 1):
            if not solid(g, [x + dx, y, z + dz]):
                place(g, GC + "landing_pad", [x + dx, y - 1, z + dz], 0)
    g.hold(item=rocket)
    g.right_click([x, y, z], face="up")
    loader = [x + 2, y, z]
    if not solid(g, loader):
        place(g, GC + "fuel_loader", [x + 2, y - 1, z])
    g.right_click(loader)
    g.transfer(slot_of(g.window(), GC + "battery"))
    g.transfer(slot_of(g.window(), GC + "fuel_canister_partial"))
    g.close()
    if not g.inspect(loader)["details"]["settings"]["enabled"]["value"]:
        g.configure(loader, "enabled", True)
    g.interact(entity(g, "rocket")["entity"])
    wait_for(g, lambda: g.space()["vehicle"]["fuel"] >= fuel, 2000)
    return g.space()["vehicle"]


def fly(g, to):
    """Launch, choose the planet, and arrive in the lander or with the parachute."""
    g.launch()
    if g.space()["vehicle"]["phase"] == "on the ground":
        g.launch()  # without a parachute the first press only warns
    up = wait_for(g, lambda: "destinations" in g.space(), 4000)
    names = g.space().get("destinations")
    name = next((n for n in names or [] if to in n.lower()), None)
    check(name is not None, f"the map opened {up} ticks after the launch and offers {names}")
    return g.travel(name)


def leave_lander(g):
    g.sneak()
    g.advance(2)
    g.sneak(False)
    g.advance(20)


def open_lander(g, lander):
    """Go within reach of the lander and open its cargo window."""
    at = next(e["at"] for e in g.look(radius=24, kind="entities")["entities"] if e["entity"] == lander)
    for near in (None, 4, 3.5, 3, 2.5, 2):
        try:
            if near:
                g.move([math.floor(v) for v in at], near=near)
            return g.interact(lander)
        except Refused:
            pass
    raise RuntimeError("cannot get to the lander")


def empty_lander(g):
    """Take the rocket, the pads and everything else out of the lander or parachest in front of you."""
    before = len(g.inventory()["slots"])
    for slot in [i["slot"] for i in g.window()["slots"] if i["section"] == "window" and i.get("item")]:
        g.transfer(slot)
    return before


def solid(g, pos):
    try:
        g.inspect(pos)
        return True
    except Refused as e:
        return "only air" not in str(e)


def walk(g, pos):
    """Move, and fight what stands in the way."""
    for _ in range(12):
        try:
            return g.move(pos)
        except Refused as e:
            if "in the way" not in str(e):
                raise
        g.hold(item="minecraft:diamond_sword")
        for mob in g.look(radius=5, kind="entities")["entities"]:
            if "health" in mob:
                try:
                    g.attack(mob["entity"], times=6)
                except Refused:
                    pass
        g.advance(10)
    return g.move(pos)


def dig_stairs(g, enough, most=60):
    """Dig a staircase, eastwards where the ground allows it, until enough() is true. Returns the way back."""
    way = [g.status()["block"]]
    turns = [(1, 0), (0, 1), (0, -1), (-1, 0)]
    while not enough() and len(way) < most:
        x, y, z = way[-1]
        for (dx, dz), down in [(t, d) for d in (1, 0) for t in turns]:
            feet = [x + dx, y - down, z + dz]
            if feet in way or not solid(g, [feet[0], feet[1] - 1, feet[2]]):
                continue
            try:
                for up in (2, 1, 0) if down else (1, 0):
                    if solid(g, [feet[0], feet[1] + up, feet[2]]):
                        g.hold(item="minecraft:diamond_pickaxe")
                        g.mine([feet[0], feet[1] + up, feet[2]])
                walk(g, feet)
            except Refused:
                continue
            way.append(g.status()["block"])
            g.advance(10)
            break
        else:
            break
    return way


def tunnel(g, feet, up=2):
    """Mine the way for the next step to `feet`, and walk there."""
    for dy in range(up, -1, -1):
        if solid(g, [feet[0], feet[1] + dy, feet[2]]):
            g.hold(item="minecraft:diamond_pickaxe")
            g.mine([feet[0], feet[1] + dy, feet[2]])
    walk(g, feet)


def spiral_down(g, bottom):
    """A winding staircase in a square of four by four, down to the height `bottom`."""
    turns = [(1, 0), (0, 1), (-1, 0), (0, -1)]
    x, y, z = g.status()["block"]
    step = 0
    while y > bottom:
        for turn in range(4):
            dx, dz = turns[(step // 3 + turn) % 4]
            try:
                tunnel(g, [x + dx, y - 1, z + dz])
                break
            except Refused as e:
                why = e
        else:
            raise why
        x, y, z = g.status()["block"]
        step += 1


def step_aside(g):
    """Walk six blocks or more away from the lander, to the east if possible."""
    seen = g.survey(radius=12, step=1)
    x, _, z = g.status()["block"]
    for dx, dz in sorted(((a, b) for a in range(-11, 12) for b in range(-11, 12) if max(abs(a), abs(b)) >= 5),
                         key=lambda d: abs(d[0]) + abs(d[1]) + (0 if d[0] > 0 else 20)):
        top = seen["highest"][z + dz - seen["z0"]][x + dx - seen["x0"]]
        if top is None:
            continue
        try:
            return g.move([x + dx, top + 1, z + dz])
        except Refused:
            pass
    raise RuntimeError("no way to walk away from the lander")


def smelt(g, item, meta, count):
    """Smelt in a furnace put down next to the player, with coal."""
    seen = g.survey(radius=8, step=1)
    x, y, z = g.status()["block"]
    for dx, dz in ((2, 0), (-2, 0), (0, 2), (0, -2), (2, 1), (-2, 1), (1, 2), (1, -2), (3, 0), (0, 3)):
        top = seen["highest"][z + dz - seen["z0"]][x + dx - seen["x0"]]
        if top is not None and abs(top + 1 - y) <= 1:
            try:
                place(g, "minecraft:furnace", [x + dx, top, z + dz])
                if solid(g, [x + dx, top + 1, z + dz]):
                    break
            except Refused:
                pass
    furnace = [x + dx, top + 1, z + dz]
    g.right_click(furnace)
    put(g, item, 0, count, meta)
    put(g, "minecraft:coal", 1, 2)
    g.advance(200 * count + 40)
    g.transfer(2)
    g.close()


def rocks(g, quest, item, meta, count=10, smelted_from=None):
    step_aside(g)
    g.hold(item="minecraft:diamond_pickaxe")
    dug = meta if smelted_from is None else smelted_from
    way = dig_stairs(g, lambda: g.count(item, dug) >= count)
    for step in reversed(way):
        walk(g, step)
    if smelted_from is not None:
        smelt(g, item, dug, count)
    if state(g, quest) == "unlocked":
        g.quest_check(quest)
    check(g.count(item, meta) >= count and state(g, quest) == "completed",
          f"Q{quest}: {state(g, quest)} with {g.count(item, meta)} {item}:{meta}, {g.status()['health']} health left")


def flat(g, radius=12):
    """The middle, one above the ground, of the nearest level place of 5x5 in sight."""
    seen = g.survey(radius=radius, step=1)
    x, _, z = g.status()["block"]
    best = None
    for j in range(2, len(seen["highest"]) - 2):
        for i in range(2, len(seen["highest"][0]) - 2):
            cells = {seen["highest"][j + b][i + a] for a in range(-2, 3) for b in range(-2, 3)}
            at = [seen["x0"] + i, seen["highest"][j][i], seen["z0"] + j]
            far = max(abs(at[0] - x), abs(at[2] - z))
            if len(cells) == 1 and None not in cells and far > 5 and (best is None or far < best[0]):
                best = far, [at[0], at[1] + 1, at[2]]
    return best[1]


def home(g, lander, rocket, r):
    """Get the fuel left in the lander into the rocket, fly to Earth and pick up the rocket there."""
    open_lander(g, lander)
    put(g, GC + "oil_canister_partial", 56, 1, 1001)
    g.advance(400)
    slot = next(i for i in g.window()["slots"] if i["slot"] == 56)
    check(slot["item"] == GC + "fuel_canister_partial", f"the lander gave back {1001 - slot['meta']} mB of fuel")
    g.transfer(56)
    g.close()
    ready = pad_and_fuel(g, flat(g), rocket, 400)
    check(ready["fuel"] >= 400, f"the rocket is ready to go home: {ready}")
    fly_home(g, rocket, r)


def fly_home(g, rocket, r):
    x, _, z = g.status()["block"]
    r.box([x - 7, Y + 1, z - 7], [x + 7, Y + 60, z + 7], "minecraft:air")
    r.box([x - 7, Y, z - 7], [x + 7, Y, z + 7], "minecraft:stone")
    fly(g, "overworld")
    check(g.status()["dimension"] == 0, f"over Earth: {g.status()['position']}, {g.space()}")
    down = wait_for(g, lambda: g.status()["on_ground"], 2000)
    check(down is not None and g.status()["health"] == 20, f"the parachute landed the player after {down} ticks")
    g.advance(400)
    show = g.look(radius=16)
    chest = next((b["pos"] for b in show["blocks"] if "parachest" in b["id"]), None)
    check(chest is not None, f"the parachest came down at {chest}")
    x, y, z = chest
    g.move([x, y, z], near=2)
    g.right_click(chest)
    empty_lander(g)
    g.close()
    check(g.count(rocket) == 1, "took the rocket out of the parachest")


# Venus is entered over low land: the mountains at x 3300 have only hard rock within the depth dug here.
SITE = {"moon": (3100, Z), "mars": (3200, Z), "venus": (22068, Z)}


def start(g, r, site):
    """Everything the referee gives for a trip, on a level place of its own on Earth. Returns the middle of the pad."""
    X, Z = SITE[site]
    if g.status()["health"] <= 0:
        g.respawn()
    g.close()
    r.command("clear Player")
    r.s.eval('var p=server.func_184103_al().func_152612_a("Player"); p.func_70606_j(20); p.func_71024_bL().func_75122_a(20, 1);')
    r.command("bq_admin complete 131 Player")
    for quest in (128, 129, 130):
        r.command(f"bq_admin reset {quest} Player")
    r.box([X - 8, Y + 1, Z - 8], [X + 8, Y + 6, Z + 8], "minecraft:air")
    r.box([X - 8, Y, Z - 8], [X + 8, Y, Z + 8], "minecraft:stone")
    r.tp(X + .5, Y + 1, Z + .5)
    r.give((GC + "landing_pad", 9, 0), (GC + "fuel_loader", 1), (GC + "battery", 1), (GC + "fuel_canister_partial", 1, 1),
           (GC + "oxygen_mask", 1), (GC + "oxygen_gear", 1), (GC + "oxygen_tank_heavy_full", 2), (GC + "parachute", 1),
           ("minecraft:diamond_pickaxe", 1), ("minecraft:bread", 16))
    warrior(r)
    return [X - 4, Y + 1, Z + 5]


def trip(g, pad, rocket, planet, dim, quest, stone, **gear):
    """Fly there, land, leave the lander, empty it, dig the stone of the quest. Returns the lander."""
    wear(g, mask=(GC + "oxygen_mask", 0), gear=(GC + "oxygen_gear", 0), tank1=(GC + "oxygen_tank_heavy_full", 0),
         tank2=(GC + "oxygen_tank_heavy_full", 0), parachute=(GC + "parachute", 0), **gear)
    armour(g)
    ready = pad_and_fuel(g, pad, rocket)
    check(ready["fuel"] >= 990, f"in the fuelled rocket: {ready}")
    out = fly(g, planet)
    check(g.status()["dimension"] == dim, f"on the way down to {planet}: {out.get('vehicle')}")
    down = g.land()
    lander = down["vehicle"]
    check(lander["on_ground"] and g.status()["health"] == 20, f"landed after {down['ticks']} ticks unhurt: {lander}")
    leave_lander(g)
    open_lander(g, lander["entity"])
    empty_lander(g)
    g.close()
    check(g.count(rocket) == 1 and g.count(GC + "landing_pad") == 9, "took the rocket and the pads out of the lander")
    rocks(g, quest, *stone)
    return lander["entity"]


def moon(g, r):
    print("To the Moon (Q128) and back home")
    pad = start(g, r, "moon")
    r.give((GC + "rocket_t1", 1, 3), (GC + "fuel_loader", 1), (GC + "battery", 2), (GC + "oil_canister_partial", 1, 1001))
    lander = trip(g, pad, GC + "rocket_t1", "moon", MOON, 128, (GC + "basic_block_moon", 4))
    home(g, lander, GC + "rocket_t1", r)
    check(g.count(GC + "basic_block_moon", 4) >= 10, "home with the Moon Rock")


def mars(g, r):
    print("To Mars (Q130)")
    pad = start(g, r, "mars")
    r.give((GP + "rocket_t2", 1, 3), ("minecraft:furnace", 1), ("minecraft:coal", 2), *[(GP + "thermal_padding", 1, i) for i in range(4)])
    trip(g, pad, GP + "rocket_t2", "mars", MARS, 130, (GP + "mars", 9, 10, 4), **thermal("thermal_padding"))


def venus(g, r):
    print("To Venus (Q129)")
    pad = start(g, r, "venus")
    r.give((GP + "rocket_t3", 1, 3), (GP + "basic_item_venus", 1, 0), *[(GP + "thermal_padding_t2", 1, i) for i in range(4)])
    trip(g, pad, GP + "rocket_t3", "venus", VENUS, 129, (GP + "venus", 0), shield=(GP + "basic_item_venus", 0),
         **thermal("thermal_padding_t2"))


def thermal(item):
    return {f"thermal{i}": (GP + item, i) for i in range(4)}


# --- The boss of a Moon dungeon ---------------------------------------------------------------------------------

HOSTILE = ("skeleton", "zombie", "creeper", "spider", "enderman", "boss", "slime", "witch")


def eat(g):
    """A golden apple when hurt."""
    if g.status()["health"] < 11 and g.count("minecraft:golden_apple"):
        g.hold(item="minecraft:golden_apple")
        g.use(ticks=34)


def fight(g, reach=9, seconds=40, name=None):
    """Follow and strike the nearest hostile creature within `reach` blocks until none is left. Returns the hits."""
    hits = 0
    for _ in range(seconds):
        here = g.status()["position"]
        mobs = [m for m in g.look(radius=16, kind="entities")["entities"] if m.get("health", 0) > 0
                and any(h in m["type"] for h in HOSTILE) and (name is None or name in m["type"])
                and math.dist(m["at"], here) < reach]
        if not mobs:
            break
        mob = min(mobs, key=lambda m: math.dist(m["at"], here))
        eat(g)
        g.hold(item="minecraft:diamond_sword")
        try:
            hits += g.attack(mob["entity"], times=2)["hits"]
        except Refused:
            try:
                g.move([math.floor(mob["at"][0]), math.floor(mob["at"][1]), math.floor(mob["at"][2])], near=2)
            except Refused as e:
                if "no way" in str(e):
                    break_out(g, here[1] - mob["at"][1] > 1.5, mob["at"])
                g.advance(5)
    return hits


def duel(g, name="boss", rounds=1200):
    """Beat a boss that grabs and throws whoever touches it: strike at arm's length, and step back when it is close.

    Returns the hits and what ended the fight."""
    hits = 0
    refused = {}
    room, missing = None, 0
    for _ in range(rounds):
        state_now = g.status()
        if state_now["health"] <= 0:
            return hits, f"dead at {state_now['position']}, boss room at {room}, refused: {refused}"
        boss = boss_in_sight(g, name)
        if boss is None:
            missing += 1
            if room is None or missing > 60:
                return hits, f"out of sight, refused: {refused}"
            try:  # behind the bars after a throw, or thrown out of the room, where it starts again
                g.move([math.floor(v) for v in room], near=4)
            except Refused:
                break_out(g, state_now["position"][1] - room[1] > 1.5, room)
            g.advance(3)
            continue
        room, missing = room or boss["at"], 0
        if boss["health"] <= 0:
            return hits, "beaten"
        eat(g)
        here, at = state_now["position"], boss["at"]
        far = math.dist(here[::2], at[::2])
        try:
            if far < 2.5:
                away = [math.floor(at[i] + (here[i] - at[i]) / max(far, .1) * 4) for i in (0, 2)]
                g.move([away[0], math.floor(at[1]), away[1]], near=1)
            elif far > 3.6 or abs(here[1] - at[1]) > 1.5:
                g.move([math.floor(at[0]), math.floor(at[1]), math.floor(at[2])], near=3)
            else:
                g.hold(item="minecraft:diamond_sword")
                hits += g.attack(boss["entity"])["hits"]
        except Refused as e:
            why = str(e)[:40]
            refused[why] = refused.get(why, 0) + 1
            if "no way" in str(e) or "in the way" in str(e):
                break_out(g, here[1] - at[1] > 1.5, at)
                if far > 3:
                    g.walk(6, yaw=math.degrees(math.atan2(here[0] - at[0], at[2] - here[2])), forward=1, jump=True)
            g.advance(3)
    return hits, f"time is over, refused: {refused}"


def volley(g, name="creeper_boss", ticks=9000):
    """Beat the Mars boss, which only its own TNT hurts: keep a distance and hit each charge back at it."""
    returned, start_tick = 0, g.status()["tick"]
    while True:
        now = g.status()
        if now["health"] <= 0:
            return returned, "dead"
        near = g.look(radius=32, kind="entities")["entities"]
        boss = next((e for e in near if name in e["type"]), None)
        if boss is None:
            return returned, "out of sight"
        if boss["health"] <= 0:
            return returned, "beaten"
        if now["tick"] - start_tick > ticks:
            return returned, "time is over"
        here = now["position"]
        charge = next((e for e in near if "tnt" in e["type"] and math.dist(e["at"], [here[0], here[1] + 1.6, here[2]]) < 4.5), None)
        try:
            if charge:
                returned += g.attack(charge["entity"])["hits"]
                continue
            far = math.dist(here[::2], boss["at"][::2])
            if not any("tnt" in e["type"] for e in near):
                eat(g)
                g.hold(item="minecraft:diamond_sword")
                if far < 5:
                    away = [math.floor(boss["at"][i] + (here[i] - boss["at"][i]) / max(far, .1) * 8) for i in (0, 2)]
                    g.move([away[0], math.floor(boss["at"][1]), away[1]], near=2)
        except Refused as e:
            if "no way" in str(e) and here[1] - boss["at"][1] > 1.5:
                break_out(g, True, boss["at"])
        g.advance(1)


def break_out(g, above, at):
    """The boss throws a player into the iron bars of its room: mine the bar below, or the one towards the boss.

    There is lava behind the other bars."""
    x, y, z = g.status()["block"]
    dx, dz = at[0] - x, at[2] - z
    side = (int(math.copysign(1, dx)), 0) if abs(dx) > abs(dz) else (0, int(math.copysign(1, dz)))
    g.hold(item="minecraft:diamond_pickaxe")
    for pos in ([[x, y - 1, z]] if above else [[x + side[0], y + dy, z + side[1]] for dy in (1, 0)]):
        try:
            if g.inspect(pos)["id"] == "minecraft:iron_bars":
                g.mine(pos)
        except Refused:
            pass


def break_spawners(g):
    for block in [b["pos"] for b in g.look(radius=16)["blocks"] if b["id"] == "minecraft:mob_spawner"]:
        try:
            g.move(block, near=3)
            g.hold(item="minecraft:diamond_pickaxe")
            g.mine(block)
        except Refused:
            fight(g, reach=4, seconds=6)


def explore(g, found, most=60, times=3):
    """Look for something in a dungeon; start over if a round ends without it, as mobs can block a door."""
    for _ in range(times):
        got = explore_once(g, found, most)
        if got:
            return got
    return None


def explore_once(g, found, most):
    """Walk to what was seen and not visited yet, the nearest first, until found() gives something."""
    floor, seen, visited = set(), set(), []
    level = g.status()["block"][1]  # the rooms of a dungeon lie on one level; caves cut into them
    for _ in range(most):
        break_spawners(g)
        fight(g)
        here = g.status()["block"]
        visited.append(here)
        cells = {tuple(b["pos"]) for b in g.look(radius=24)["blocks"]}
        seen |= cells
        floor |= {(x, y + 1, z) for x, y, z in cells if abs(y + 1 - level) <= 2}
        got = found()
        if got:
            return got
        goals = sorted((c for c in floor if (c[0], c[1], c[2]) not in seen and (c[0], c[1] + 1, c[2]) not in seen
                        and all(math.dist(c, v) > 5 for v in visited)), key=lambda c: math.dist(c, here))
        for goal in goals[:40]:
            try:
                walk(g, list(goal))
                break
            except Refused:
                visited.append(list(goal))
    return None


def boss_in_sight(g, name="boss"):
    return next((e for e in g.look(radius=32, kind="entities")["entities"] if name in e["type"]), None)


def out_of_bars(g, at, near):
    """Move there; if the last throw left the player among the iron bars, cut the way first."""
    for _ in range(4):
        try:
            return g.move([math.floor(v) for v in at], near=near)
        except Refused:
            break_out(g, g.status()["position"][1] - at[1] > 1.5, at)
    return g.move([math.floor(v) for v in at], near=near)


def loot(g):
    """Wait for the key of a beaten boss, find the treasure chest behind the room and empty it. Returns the loot."""
    g.advance(260)
    keys = [i for i in g.look(radius=24, kind="items")["items"] if "key" in i["item"]]
    for key in keys:
        out_of_bars(g, key["at"], 1.5)
        g.advance(20)
    key = next((i for i in g.inventory()["slots"] if "key" in i["item"]), None)
    check(key is not None, f"the boss left its key: {key and key['name']}")
    chest = explore(g, lambda: next((b["pos"] for b in g.look(radius=24)["blocks"] if "treasure" in b["id"]), None), 40)
    check(chest is not None, f"found the treasure chest at {chest}")
    g.move(chest, near=2)
    g.hold(item=key["item"])
    g.right_click(chest)
    g.empty_hand()
    g.right_click(chest)
    found = [i["item"] + ":" + str(i["meta"]) for i in g.window()["slots"] if i["section"] == "window" and i.get("item")]
    empty_lander(g)
    g.close()
    return found


def dungeon_near(r, dim, x, z):
    """Where the game puts the dungeon of the cell around x, z. Only used to choose the launch site and to
    check what the agent verbs found."""
    packed = int(r.js(dim, f"""var I=Java.type("java.lang.Integer"); var T=I.TYPE;
        Java.type("java.lang.Long").toString(Java.type("micdoodle8.mods.galacticraft.core.world.gen.dungeon.MapGenDungeon").class
            .getMethod("getDungeonPosForCoords", Java.type("net.minecraft.world.World").class, T, T, T)
            .invoke(null, w, I.valueOf({x // 16}), I.valueOf({z // 16}), I.valueOf(704)))"""))
    return (packed >> 32) * 16 + 2, (packed & 0xffffffff) * 16 + 2


def pit(seen):
    """The middle and the bottom of a hole more than 20 deep in a survey, or None."""
    cells = [(seen["x0"] + i * seen["step"], seen["z0"] + j * seen["step"], low)
             for j, row in enumerate(seen["lowest"]) for i, low in enumerate(row) if low is not None]
    normal = sorted(c[2] for c in cells)[len(cells) // 2]
    deep = [c for c in cells if c[2] < normal - 20]
    if not deep:
        return None
    first = min(deep, key=lambda c: c[2])
    group = [c for c in deep if math.dist(c[:2], first[:2]) < 20]
    half = seen["step"] / 2
    return (int(sum(c[0] for c in group) / len(group) + half), int(sum(c[1] for c in group) / len(group) + half), first[2])


def boss(g, r, planet="moon", dim=MOON, rocket=GC + "rocket_t1", fall=500, gear=None):
    print(f"The boss of a dungeon on {planet} and its schematic")
    r.tp(X + .5, 200, Z + .5, dim)  # the game knows the dungeons of a loaded planet only
    dungeon = dungeon_near(r, dim, *BOSS_CELL)
    SITE["boss"] = dungeon[0] + 74, dungeon[1] + 45
    pad = start(g, r, "boss")
    r.give((rocket, 1, 3), *[(i, 1, m) for i, m in (gear or {}).values()])
    wear(g, mask=(GC + "oxygen_mask", 0), gear=(GC + "oxygen_gear", 0), tank1=(GC + "oxygen_tank_heavy_full", 0),
         tank2=(GC + "oxygen_tank_heavy_full", 0), **(gear or {}))
    armour(g)
    pad_and_fuel(g, pad, rocket)
    fly(g, planet)
    g.land(ticks=fall)
    height = g.space()["vehicle"]["position"][1]
    hole = pit(g.survey(radius=160, step=4))
    check(hole is not None and math.dist(hole[:2], dungeon) < 12,
          f"survey from the lander at y {height} shows the pit {hole} of the dungeon at {dungeon}")
    x, z, floor = hole
    lander = (g.land(x=x + 16, z=z) if dim == MOON else g.land())["vehicle"]
    leave_lander(g)
    open_lander(g, lander["entity"])
    empty_lander(g)
    g.close()
    dungeon_fight(g, r, x, z, floor)


def dungeon_fight(g, r, x, z, floor):
    step_aside(g)
    spiral_down(g, floor + 1)
    here = tuple(g.status()["block"][::2])
    tried = {here}
    while here != (x, z) and len(tried) < 400:
        for step in sorted(((here[0] + a, here[1] + b) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))),
                           key=lambda c: math.dist(c, (x, z))):
            if step in tried:
                continue
            tried.add(step)
            try:
                tunnel(g, [step[0], floor + 1, step[1]], 1)
                here = step
                break
            except Refused:
                pass  # a cave without a floor: go round it
        else:
            break
    check(g.status()["health"] > 15, f"dug down into the dungeon: {g.status()['block']}")
    found = explore(g, lambda: boss_in_sight(g))
    check(found is not None, f"found the boss: {found}")
    before = g.status()["tick"]
    hits, end = volley(g) if "creeper" in found["type"] else duel(g)
    check(end == "beaten", f"{end} after {hits} hits and {g.status()['tick'] - before} ticks, {g.status()['health']} health left")
    got = loot(g)
    schematic = [i for i in got if "schematic" in i]
    check(len(schematic) > 0, f"the treasure chest held {got}")
    out_of_bars(g, found["at"], 5)  # the workbench needs three by three blocks of room
    unlock(g, r, schematic[0].rsplit(":", 1)[0])


def mars_boss(g, r):
    boss(g, r, "mars", MARS, GP + "rocket_t2", 60, thermal("thermal_padding"))


def unlock(g, r, schematic):
    """Teach the player a schematic at a NASA Workbench."""
    r.give((GC + "rocket_workbench", 1))
    x, y, z = g.status()["block"]
    bench = None
    for dx, dz in ((3, 0), (-3, 0), (0, 3), (0, -3)):
        try:
            place(g, GC + "rocket_workbench", [x + dx, y - 1, z + dz])
            if "details" in g.inspect([x + dx, y, z + dz]):
                bench = [x + dx, y, z + dz]
                break
        except Refused:
            pass
    before = g.inspect(bench)["details"]["settings"]["page"]["allowed"]
    g.right_click(bench)
    g.configure(bench, "page", "Add")
    put(g, schematic, 0)
    g.configure(bench, "unlock", True)
    g.close()
    after = g.inspect(bench)["details"]["settings"]["page"]["allowed"]
    check(len(after) == len(before) + 1, f"{schematic} unlocked a page of the workbench: {before} -> {after}")


BOSS_CELL = 3700, 3282

PARTS = {"workshop": workshop, "rocket": rocket_from_parts, "moon": moon, "mars": mars, "venus": venus, "boss": boss, "mars_boss": mars_boss}


UNRELIABLE = ("boss", "mars_boss")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lane")
    parser.add_argument("--only", nargs="*")
    args = parser.parse_args()
    world = f"space-{int(time.time())}"
    copy_world("world-base", world, args.lane)
    with Server(world, lane=args.lane, max_seconds=1800) as s:
        g = join(s)
        r = Referee(s)
        g.advance(61)
        for name, part in PARTS.items():
            if name in args.only if args.only else name not in UNRELIABLE:
                try:
                    part(g, r)
                except Exception as e:  # the next parts start afresh
                    traceback.print_exc()
                    check(False, f"{name} stopped: {e!r}")
    print("ALL CHECKS OK" if not failures else f"{len(failures)} CHECKS FAILED: {failures}")
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
