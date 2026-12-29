"""NuclearCraft and Modular Machinery, played with agent verbs from given items.

    python3 tests/campaign/test_nuclear.py [--lane NAME] [--only PART,PART] [--attach WORLD]

The referee gives items, marks earlier quests as done and moves the player between building sites. Every block is
placed, every machine fed and every button pressed with agent verbs. Power comes from a creative capacitor
(immersiveengineering:metal_device0:3) that the player places next to the machine, except where a check is about power.
"""
import argparse
import json
import pathlib
import sys
import time
import traceback

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "sdk"), str(ROOT / "harness"), str(ROOT / "tests/campaign")]
from builder import SIDES, Builder, add, split  # noqa: E402
from campaign import Refused  # noqa: E402
from recipes import Recipes  # noqa: E402
from server import Server, copy_world  # noqa: E402
from test_start import check, failures, join, refused  # noqa: E402

SOURCE = "immersiveengineering:metal_device0:3"
BUCKET = "forge:bucketfilled"
LAYOUTS = json.loads((ROOT / "docs/generated/multiblocks.json").read_text())


class Kit:
    def __init__(self, server, game):
        self.s, self.g, self.b, self.r = server, game, Builder(game), Recipes()
        self.site = 0
        self.base = 3000 + int(time.time()) % 10000 * 1024  # fresh ground for every run

    # --- Referee: the scene ---------------------------------------------------------------------------------

    def give(self, *items):
        """Items as "mod:name:meta", ("mod:name:meta", count) or ("mod:name", count, nbt)."""
        out = []
        for i in items:
            i = (i,) if isinstance(i, str) else i
            name, meta = split(i[0])
            left = i[1] if len(i) > 1 else 1
            extra = {"nbt": i[2]} if len(i) > 2 else {}
            while left > 0:
                n = 1 if name in (BUCKET, "minecraft:water_bucket") else min(left, 64)
                out.append({"item": name, "meta": meta, "count": n, **extra})
                left -= n
        self.s.admin("campaign_give", name="Player", items=out)

    def fluid_buckets(self, fluid, count):
        self.give((BUCKET, count, '{FluidName:"%s",Amount:1000}' % fluid))

    def new_site(self):
        """An empty stone floor without monsters in the overworld, with an empty inventory. Returns the cell in its middle."""
        self.site += 1
        x, y, z = self.base + 64 * self.site, 200, 3000  # above every hill
        self.s.eval('''var w = server.func_71218_a(0), p = server.func_184103_al().func_152612_a("Player");
            w.func_72912_H().func_176142_i(100000); w.func_72912_H().func_76084_b(false);
            w.func_82736_K().func_82764_b("doMobSpawning", "false");
            p.field_71071_by.func_174888_l(); p.func_70606_j(20); "ok"''')
        # New land takes some seconds: animals and snow are set on the highest block, which is this floor, and the floor
        # itself can be lost. Put it right until nothing changed for 60 ticks.
        quiet = 0
        while quiet < 4:
            changed = self.s.eval(f'''var w = server.func_71218_a(0), B = Java.type("net.minecraft.util.math.BlockPos"), n = 0;
                var stone = Java.type("net.minecraft.block.Block").func_149684_b("minecraft:stone").func_176223_P();
                var A = Java.type("net.minecraft.entity.EntityLiving");
                for (var i = {x - 12}; i <= {x + 12}; i++) for (var k = {z - 12}; k <= {z + 12}; k++) {{
                    var floor = new B(i | 0, {y}, k | 0), above = floor.func_177984_a();
                    if (w.func_175623_d(floor)) {{ w.func_180501_a(floor, stone, 2); n++; }}
                    if (!w.func_175623_d(above)) {{ w.func_175698_g(above); n++; }}
                }}
                for each (var e in w.field_72996_f.toArray()) if (e instanceof A && Math.abs(e.field_70165_t - {x}) < 40
                    && Math.abs(e.field_70161_v - {z}) < 40) {{ e.func_70106_y(); n++; }}
                server.func_184103_al().func_152612_a("Player").field_70143_R = 0; n''')
            quiet = 0 if int(float(changed)) else quiet + 1
            if self.g.status()["block"] != [x, y + 1, z]:
                self.s.admin("campaign_tp", name="Player", pos=[x + .5, y + 1, z + .5])
                quiet = 0
            self.g.advance(20)
        return [x, y + 1, z]

    def open_quest(self, quest):
        """Mark everything before a quest as done, so that the quest itself can complete."""
        text = (ROOT / "docs/quests.md").read_text().split(f"### Q{quest} ", 1)[1].split("\n###", 1)[0]
        for line in text.splitlines():
            if line.startswith("needs:"):
                for q in line[6:].split(";")[0].split(","):
                    q = q.strip().lstrip("Q")
                    if q.isdigit():
                        self.s.eval(f'server.func_71187_D().func_71556_a(server, "bq_admin complete {q} Player")')
        # The preparation of an earlier part may have marked it as done; then its check would prove nothing.
        if self.g.quest(quest)["state"] in ("completed", "unclaimed"):
            self.s.eval(f'server.func_71187_D().func_71556_a(server, "bq_admin reset {quest} Player")')
            if self.g.quest(quest)["state"] in ("completed", "unclaimed"):
                raise Refused(f"Q{quest} is complete before the part starts")

    def rf(self, pos):
        return int(self.g.inspect(pos)["energy"].split("/")[0])

    # --- Player: small jobs -----------------------------------------------------------------------------------

    def quest(self, quest):
        """Press the quest's detect button if the book has not seen the items by itself. True when it is complete."""
        self.g.close()
        for _ in range(3):
            if self.g.quest(quest)["state"] in ("completed", "unclaimed"):
                return True
            self.g.quest_check(quest)
            self.g.advance(20)
        q = self.g.quest(quest)
        if q["state"] not in ("completed", "unclaimed"):
            print("  ", q["state"], [(i["item"], n, i["count"]) for t in q["tasks"] for i, n in zip(t.get("items", []), t.get("progress", []))
                                     if n < i["count"]])
        return q["state"] in ("completed", "unclaimed")

    def craft(self, item, table, count=1):
        """Craft an item on a table from its given ingredients. Returns the ingredients."""
        recipe = next(r for r in self.r.makes(item) if r["kind"].startswith("crafting"))
        needs = []
        for entry in recipe["in"]:
            entry = entry[0] if isinstance(entry, list) else entry
            n, name = entry.split("x ", 1)
            needs.append((name if not name.startswith("ore:") else sorted(self.r.members(name))[0], int(n) * count))
        self.give(*needs)
        self.g.empty_hand()
        self.b.see(table)
        self.g.right_click(table)
        name, meta = split(item)
        self.g.craft(name, meta=meta, count=count)
        self.g.close()
        return needs

    def open(self, pos):
        self.g.close()
        try:
            self.g.empty_hand()
        except Refused:
            pass
        self.b.see(pos)
        self.g.right_click(pos, sneak=False)
        return self.g.window()

    def put(self, pos, item, count=None):
        """Put items into a block's window with shift-clicks, or an exact number into its first free slot that takes it."""
        name, meta = split(item)
        w = self.open(pos)
        mine = [s for s in w["slots"] if s.get("item") == name and s.get("meta") == meta and s["section"] in ("hotbar", "main")]
        if not mine:
            raise Refused(f"no {item} in the window: {[(s['slot'], s['section']) for s in w['slots'] if s.get('item') == name]}")
        for s in mine:
            if count is None:
                self.g.transfer(s["slot"])
            elif count > 0:
                n = min(count, s["count"])
                self.g.transfer(s["slot"]) if n == s["count"] else self.g.transfer(s["slot"], to=0, count=n)
                count -= n
        self.g.close()

    def take(self, pos, item):
        """Take all stacks of an item out of a block's window. Returns how many."""
        name, meta = split(item)
        before = self.g.count(name, meta)
        for s in self.open(pos)["slots"]:
            if s.get("item") == name and s.get("meta") == meta and s["section"] not in ("hotbar", "main", "armour", "offhand"):
                self.g.transfer(s["slot"])
        self.g.close()
        return self.g.count(name, meta) - before

    def pour(self, pos, fluid, count=1):
        """Empty full buckets into a machine."""
        for _ in range(count):
            self.hold_bucket(fluid)
            self.g.right_click(pos, sneak=False)
            self.g.close()

    def hold_bucket(self, fluid):
        for s in self.g.inventory()["slots"]:
            full = s["item"] == "minecraft:water_bucket" if fluid == "water" else (
                s["item"] == BUCKET and f'"{fluid}"' in str(s.get("nbt")))
            if full:
                return self.g.hold(slot=s["slot"])
        raise Refused(f"no bucket of {fluid}")

    def scoop(self, pos, count=1):
        """Fill empty buckets from a machine."""
        for _ in range(count):
            self.g.hold(item="minecraft:bucket")
            out = self.g.right_click(pos, sneak=False)
            self.g.close()
            if "bucket" not in str(out.get("lost")):
                raise Refused(f"the bucket stayed empty: {self.g.inspect(pos).get('tanks')}")

    def only_tank(self, pos, tank):
        """Let a bucket reach only one output tank: close the others on every side."""
        for name, s in self.g.inspect(pos)["details"]["settings"].items():
            if name.startswith("tank_") and name.endswith("_SIDE") and "out, none" == s["allowed"]:
                want = "out" if name == f"tank_{tank}_SIDE" else "none"
                for side, now in s["value"].items():
                    if now != want:
                        self.g.configure(pos, name.replace("SIDE", side), want)

    def machine(self, pos, item, upgrades=0):
        """Place a machine, power it from the block behind it and right click speed upgrades into it."""
        self.give(item, SOURCE)
        self.b.place(pos, item)
        self.b.place(add(pos, (0, 0, 1)), SOURCE)
        if upgrades:
            self.give(("nuclearcraft:upgrade:0", upgrades))
            self.g.hold(item="nuclearcraft:upgrade", meta=0)
            self.g.right_click(pos, sneak=True)  # sneaking puts the whole stack in
            self.g.close()

    def wait(self, pos, done, limit, step=100):
        """Wait until done(inspect) is true. Returns the ticks."""
        used = 0
        while used < limit:
            if done(self.g.inspect(pos)):
                return used
            self.g.advance(step)
            used += step
        raise Refused(f"not ready after {used} ticks: {json.dumps(self.g.inspect(pos))[:900]}")

    def tank(self, info, tank):
        """mB in a tank of an inspect reply."""
        words = info["tanks"][tank].split()
        return 0 if words[0] == "empty" else int(words[0])

    def room(self, middle, size):
        """Place a compact machine and enter it. Returns the lowest north-west cell inside and its side length."""
        self.give(f"compactmachines3:machine:{size}", "compactmachines3:psd")
        door = add(middle, (3, 0, 0))
        self.b.place(door, f"compactmachines3:machine:{size}")
        self.g.hold(item="compactmachines3:psd")
        self.g.right_click(door, sneak=False)
        st = self.g.status()
        if st["dimension"] != 144:
            raise Refused(f"not inside: {st}")
        side = 3 + 2 * size
        x, y, z = st["block"]
        return [x - side // 2, 41, z - side // 2], side

    def leave(self):
        self.g.hold(item="compactmachines3:psd")
        self.g.use()


# --- The parts ---------------------------------------------------------------------------------------------------


def decay(k):
    at = k.new_site()
    table = add(at, (-2, 0, 0))
    k.give("minecraft:crafting_table")
    k.b.place(table, "minecraft:crafting_table")
    k.open_quest(14)
    k.craft("nuclearcraft:decay_generator:0", table)
    check(k.quest(14), "Q14 completes with a crafted decay generator")
    k.give(("immersiveengineering:storage:5", 1), "thermalexpansion:cell:0")
    gen = add(at, (2, 0, 0))
    k.b.place(gen, "nuclearcraft:decay_generator")
    k.b.place(add(gen, (0, 0, 1)), "immersiveengineering:storage:5")
    k.g.advance(1)
    before = k.rf(gen)
    k.g.advance(100)
    made = (k.rf(gen) - before) / 100
    check(made > 0, f"Q14 a uranium block beside it gives {made:g} RF/t (measured over 100 ticks)")


def compactor(k):
    at = k.new_site()
    c = add(at, (0, 0, 3))  # the lowest north-west block of the layout
    k.give("modularmachinery:blockenergyinputhatch:0", "modularmachinery:blockcontroller", ("minecraft:brick_block", 3),
           "minecraft:hopper", "modularmachinery:blockoutputbus:0", "minecraft:glass_pane", "uppers:upper",
           "modularmachinery:blockinputbus:0", ("minecraft:stone_slab:5", 2), ("minecraft:cobblestone", 2),
           "nuclearcraft:decay_generator", ("immersiveengineering:storage:5", 4), ("modularmachinery:itemmodularium", 16))
    k.open_quest(23)
    check(k.quest(23), "Q23 completes with the parts in the inventory")
    k.open_quest(11)
    low, step = add(at, (0, 0, 1)), add(at, (1, 1, 1))
    for pos, item, against in (((0, 0, 1), "minecraft:brick_block", "down"), ((1, 0, 1), "minecraft:brick_block", "down"),
                               ((0, 1, 1), "minecraft:brick_block", "down"), ((1, 1, 1), "minecraft:glass_pane", "down"),
                               ((0, 0, 0), "modularmachinery:blockenergyinputhatch:0", "down"),
                               ((1, 0, 0), "modularmachinery:blockcontroller", "down")):
        k.b.place(add(c, pos), item, against, stand=low)
    k.b.place(add(at, (1, 0, 1)), "minecraft:cobblestone", stand=at)
    k.b.place(add(at, (0, 0, 1)), "minecraft:cobblestone", stand=at)
    step2 = add(at, (0, 1, 1))
    for pos, item, against in (((0, 2, 1), "minecraft:stone_slab:5", "down"), ((1, 2, 1), "minecraft:stone_slab:5", ("down", "west")),
                               ((1, 1, 0), "modularmachinery:blockoutputbus:0", "down"), ((0, 1, 0), "minecraft:hopper", "east"),
                               ((1, 2, 0), "modularmachinery:blockinputbus:0", "down"), ((0, 2, 0), "uppers:upper", "east")):
        k.b.place(add(c, pos), item, against, stand=step2 if against == "east" else step)
    control, bus_in, bus_out = add(c, (1, 0, 0)), add(c, (1, 2, 0)), add(c, (1, 1, 0))
    k.g.move(at)
    k.g.advance(40)
    d = k.g.inspect(control)["details"]
    check("ompactor" in d.get("structure", ""), f"the controller finds the hand-built compactor: {d}")
    gen = add(c, (-1, 0, 0))
    k.b.place(gen, "nuclearcraft:decay_generator")
    k.b.place(add(gen, (-1, 0, 0)), "immersiveengineering:storage:5")
    k.b.place(add(gen, (0, 1, 0)), "immersiveengineering:storage:5")
    k.b.place(add(gen, (0, 0, -1)), "immersiveengineering:storage:5")
    k.b.place(add(gen, (0, 0, 1)), "immersiveengineering:storage:5", "down", stand=add(gen, (-1, 0, 2)))
    k.g.advance(200)  # let generator and hatch fill up first, as the quest text advises
    k.put(bus_in, "modularmachinery:itemmodularium")
    k.g.advance(100)
    k.b.see(control)
    seen = k.g.inspect(control)["details"]
    check("progress" in seen, f"Q11 the compactor works on decay power: {seen}")
    # The hopper of the layout empties the output bus, so the walls can be in either.
    walls, ticks = 0, 0
    while walls < 4 and ticks < 1600:
        k.g.advance(200)
        ticks += 200
        for pos in (bus_out, add(c, (0, 1, 0)), bus_in, add(c, (0, 2, 0))):
            walls += k.take(pos, "compactmachines3:wallbreakable")
    check(walls == 4, f"Q11 16 modularium became {walls} breakable walls in about {ticks} ticks")
    check(k.quest(11), "Q11 completes")
    k.open_quest(10)
    table = add(at, (-2, 0, 0))
    k.give("minecraft:crafting_table", ("minecraft:planks", 4), "modularmachinery:blockcasing:0")
    k.b.place(table, "minecraft:crafting_table")
    k.g.empty_hand()
    k.g.right_click(table)
    k.g.craft("compactmachines3:machine", meta=0)
    check(k.quest(10), "Q10 completes with the tiny machine crafted from those 4 walls")


def former(k):
    at = k.new_site()
    table = add(at, (-2, 0, 0))
    k.give("minecraft:crafting_table")
    k.b.place(table, "minecraft:crafting_table")
    k.open_quest(97)
    k.craft("nuclearcraft:melter_idle:0", table)
    check(k.quest(97), "Q97 completes with a crafted melter")
    k.open_quest(45)
    k.craft("nuclearcraft:ingot_former_idle:0", table)
    check(k.quest(45), "Q45 completes with melter and ingot former")
    k.open_quest(44)
    k.give(("minecraft:bucket", 1), "compactmachines3:machine:2")
    melter, ingots = add(at, (2, 0, 0)), add(at, (2, 0, 3))
    k.machine(melter, "nuclearcraft:melter_idle", upgrades=8)
    k.machine(ingots, "nuclearcraft:ingot_former_idle", upgrades=64)
    k.put(melter, "compactmachines3:machine:2")
    t = k.wait(melter, lambda i: k.tank(i, 0) >= 1000, 1500)
    check(True, f"Q44 a normal machine melts in {t} ticks with 8 speed upgrades: {k.g.inspect(melter)['tanks']}")
    d = k.g.inspect(ingots)["details"]
    check(d["speed_multiplier"] > 10, f"upgrades clicked into the former: speed x{d['speed_multiplier']}, power x{d['power_multiplier']}")
    k.scoop(melter)
    k.b.see(ingots)
    k.g.right_click(ingots, sneak=False)
    k.g.close()
    t = k.wait(ingots, lambda i: "normalsmashedmachine" in str(i.get("contents")), 12000)
    k.take(ingots, "contenttweaker:normalsmashedmachine")
    check(k.quest(44), f"Q44 completes with the smashed machine from the former, {t} ticks")


def settings(k):
    """Every button of the adapter, on real machines."""
    at = k.new_site()
    m = add(at, (2, 0, 0))
    k.machine(m, "nuclearcraft:electrolyser_idle", upgrades=0)
    k.give(("minecraft:water_bucket", 2), "minecraft:lever", ("nuclearcraft:upgrade:1", 2), ("minecraft:bucket", 1))
    k.pour(m, "water", 2)
    check(k.tank(k.g.inspect(m), 0) == 2000, "two water buckets in the input tank")
    k.g.advance(20)
    check(k.g.inspect(m)["details"]["processing"], "the electrolyser runs")
    k.g.configure(m, "redstone_control", True)
    k.b.place(add(m, (0, 0, -1)), "minecraft:lever")
    k.g.empty_hand()
    out = k.g.right_click(add(m, (0, 0, -1)), sneak=False)
    check(out["used"] and "powered=true" in k.g.inspect(add(m, (0, 0, -1)))["state"], "an empty hand flips a lever once")
    k.g.advance(5)
    a = k.g.inspect(m)["details"]["progress"]
    k.g.advance(40)
    b = k.g.inspect(m)["details"]["progress"]
    check(a == b, f"with redstone control a signal stops it: {a} and {b}")
    k.g.configure(m, "redstone_control", False)
    k.g.advance(40)
    check(k.g.inspect(m)["details"]["progress"] != b, "and without redstone control it goes on")
    k.g.hold(item="nuclearcraft:upgrade", meta=1)
    k.g.right_click(m, sneak=False)
    k.g.close()
    d = k.g.inspect(m)["details"]
    check(d["energy_upgrade_slot"] >= 0 and "upgrade" in str(k.g.inspect(m)["contents"]), f"energy upgrade in its slot: power x{d['power_multiplier']}")
    k.g.configure(m, "tank_0_west", "none")
    k.g.configure(m, "tank_1_output", "void_excess")
    s = k.g.inspect(m)["details"]["settings"]
    check(s["tank_0_SIDE"]["value"]["west"] == "none" and s["tank_1_output"]["value"] == "void_excess", "tank side and output setting change")
    refused(lambda: k.g.configure(m, "tank_1_west", "in"), "an output tank set to in", "one of out, none")
    refused(lambda: k.g.configure(m, "tank_9_west", "out"), "a tank that is not there", "no such tank")
    k.g.configure(m, "empty_tank", 0)
    check(k.tank(k.g.inspect(m), 0) == 0, "empty_tank empties the input")
    g2 = add(at, (-3, 0, 0))
    k.give("nuclearcraft:geiger_block", "nuclearcraft:geiger_counter", ("immersiveengineering:storage:5", 64))
    k.b.place(g2, "nuclearcraft:geiger_block")
    k.g.advance(200)
    k.g.empty_hand()
    k.g.right_click(g2, sneak=False)
    said = [x["text"] for x in k.g.messages() if "adiation" in x["text"]]
    seen = k.g.inspect(g2)["details"]["radiation"]
    check(said and "Rads/t" in seen, f"the geiger block says {said[-1:]} and inspect says {seen}")
    hud = k.g.status().get("radiation")
    check(bool(hud) and "Rads/t" in hud["level"] and hud["level"] != "0 Rads/t", f"with a geiger counter the player sees {hud}")


def fuel(k):
    at = k.new_site()
    m = add(at, (2, 0, 0))
    k.open_quest(76)
    k.machine(m, "nuclearcraft:isotope_separator_idle", upgrades=16)
    k.give(("immersiveengineering:metal:14", 9))
    k.put(m, "immersiveengineering:metal:14")
    # Nine runs of 800 ticks. The first output of the recipe is uranium-238, the second a uranium-235 nugget.
    k.wait(m, lambda i: sum(c["count"] for c in i.get("contents", []) if c["item"] == "nuclearcraft:uranium" and c["meta"] == 8) >= 9, 8000)
    got = k.take(m, "nuclearcraft:uranium:8"), k.take(m, "nuclearcraft:uranium:6")
    check(got == (9, 9), f"9 uranium grit gave {got[0]} uranium-238 and {got[1]} uranium-235 nuggets")
    table = add(at, (-2, 0, 0))
    k.give("minecraft:crafting_table")
    k.b.place(table, "minecraft:crafting_table")
    k.g.empty_hand()
    k.g.right_click(table)
    k.g.craft("nuclearcraft:uranium", meta=4)
    k.g.craft("nuclearcraft:fuel_uranium", meta=4)
    check(k.quest(76), "Q76 completes with LEU-235 fuel made from them")


def fission(k):
    at = k.new_site()
    k.open_quest(56)
    k.give("nuclearcraft:fission_controller_new_fixed", ("nuclearcraft:fission_block:0", 8), ("nuclearcraft:reactor_casing_transparent", 2),
           "nuclearcraft:cell_block", "nuclearcraft:cooler:0")
    check(k.quest(56), "Q56 completes with the parts in the inventory")
    corner, side = k.room(at, 1)
    k.give("nuclearcraft:cooler:2", "nuclearcraft:fuel_uranium:4", "minecraft:redstone_block", ("minecraft:cobblestone", 6), "minecraft:stone_pickaxe",
           "nuclearcraft:geiger_counter")
    # Interior 2x1x1 at height 1: cell at (1,1,1), cooler at (2,1,1). Shell without edges, the controller on an edge.
    steel, glass = "nuclearcraft:fission_block:0", "nuclearcraft:reactor_casing_transparent"
    c = add(corner, (0, 0, 1))
    step = (2, 0, -1)
    for pos, item, against, stand in (
            ((1, 0, 1), steel, "down", step), ((2, 0, 1), steel, "down", step),
            ((1, 1, 1), "nuclearcraft:cell_block", "down", step), ((2, 1, 1), "nuclearcraft:cooler:2", "down", step),
            ((0, 1, 1), steel, "east", (0, 0, -1)), ((3, 1, 1), steel, "west", (3, 0, -1)),
            ((1, 1, 2), steel, "north", (1, 0, 3)), ((2, 1, 2), steel, "north", (2, 0, 3)),
            (step, "minecraft:cobblestone", "down", (3, 0, -1)),
            ((1, 2, 1), steel, "down", (2, 1, -1)), ((2, 2, 1), steel, "down", (2, 1, -1))):
        k.b.place(add(c, pos), item, against, stand=add(c, stand))
    control = add(c, (1, 0, 0))
    k.b.place(control, "nuclearcraft:fission_controller_new_fixed", stand=add(c, (1, 0, -1)))
    k.open(control)
    k.g.close()
    d = k.g.inspect(control)["details"]
    check(d["structure"] != "complete", f"an open front is reported: {d['structure']} {d.get('problem_at', '')}")
    for x in (2, 1):
        k.b.place(add(c, (x, 1, 0)), glass, "south", stand=add(c, (1, 0, -1)))
    k.open(control)  # opening the window makes the game check the structure again
    k.g.close()
    d = k.g.inspect(control)["details"]
    check(d["structure"] == "complete" and d["cells"] == 1, f"Q56 the reactor is complete: {d}")
    k.put(control, "nuclearcraft:fuel_uranium:4")
    k.b.place(add(control, (1, 0, 0)), "minecraft:redstone_block")
    k.b.see(control)
    k.g.advance(40)
    d = k.g.inspect(control)["details"]
    a = k.rf(control)
    k.g.advance(100)
    made = (k.rf(control) - a) / 100
    d = k.g.inspect(control)["details"]
    check(d["running"] and made > 0, f"Q56 it runs on {d['fuel']} and makes {made:g} RF/t (window: {d['power_gen']})")
    check(d["net_heat_gen"].startswith("-") or d["heat"].startswith("0.0/"), f"the redstone cooler holds the heat: {d['heat']}, {d['net_heat_gen']}")
    k.leave()


def chemistry(k):
    at = k.new_site()
    k.give("minecraft:crafting_table")
    table = add(at, (-2, 0, 0))
    k.b.place(table, "minecraft:crafting_table")
    for quest, item in ((209, "nuclearcraft:electrolyser_idle:0"), (210, "nuclearcraft:nitrogen_collector:0"),
                        (212, "nuclearcraft:melter_idle:0"), (208, "nuclearcraft:chemical_reactor_idle:0"), (213, None), (214, None), (211, None),
                        (215, "nuclearcraft:crystallizer_idle:0"), (216, "nuclearcraft:pressurizer_idle:0")):
        k.open_quest(quest)
        if quest == 212:
            k.give(("nuclearcraft:dust:5", 7))
        if item:
            k.craft(item, table)
        check(k.quest(quest), f"Q{quest} completes" + (f" with a crafted {item.split(':')[1]}" if item else " with the same reactor"))
    k.open_quest(164)
    spots = {n: add(at, (x, 0, z)) for n, x, z in (("electrolyser_idle", -4, -4), ("melter_idle", 0, -4), ("chemical_reactor_idle", 4, -4),
                                                   ("crystallizer_idle", -4, 4), ("pressurizer_idle", 0, 4))}
    for name, pos in spots.items():
        k.give(SOURCE, ("nuclearcraft:upgrade:0", 32))
        k.b.place(pos, f"nuclearcraft:{name}")
        k.b.place(add(pos, (0, 0, 1)), SOURCE)
        k.g.hold(item="nuclearcraft:upgrade", meta=0)
        k.g.right_click(pos, sneak=True)
        k.g.close()
    air = add(at, (4, 0, 4))
    k.b.place(air, "nuclearcraft:nitrogen_collector")
    ele, melt, reactor, crystal, press = spots.values()
    # The player carries fluids in buckets; the source block of water stands for a real one.
    k.g.empty_hand()
    k.give(("minecraft:water_bucket", 7), ("minecraft:bucket", 4))
    k.b.see(ele)
    k.pour(ele, "water", 7)
    k.wait(ele, lambda i: k.tank(i, 1) >= 6600, 6000)
    check(True, f"Q209 7 buckets of water split: {k.g.inspect(ele)['tanks']}")
    k.only_tank(ele, 1)
    k.scoop(ele, 6)
    k.b.see(air)
    k.wait(air, lambda i: k.tank(i, 0) >= 1000, 2000)
    k.scoop(air)
    check(k.g.count(BUCKET) == 7, "6 buckets of hydrogen and Q210 one of nitrogen")
    k.put(melt, "nuclearcraft:dust:5")
    k.wait(melt, lambda i: k.tank(i, 0) >= 1000, 2000)
    k.scoop(melt)
    check(True, "Q212 7 boron dust melted, one bucket of boron")

    def react(inputs, tank, amount, name):
        k.b.see(reactor)
        for t in range(4):
            k.g.configure(reactor, "empty_tank", t)
        for fluid, n in inputs:
            k.pour(reactor, fluid, n)
        ticks = k.wait(reactor, lambda i: k.tank(i, tank) >= amount, 4000, step=40)
        info = k.g.inspect(reactor)["tanks"]
        check(True, f"{name} in {ticks} ticks: {info}")
        k.only_tank(reactor, tank)
        k.scoop(reactor, amount // 1000)

    react((("nitrogen", 1), ("hydrogen", 3)), 2, 2000, "Q208 ammonia")
    react((("boron", 1), ("hydrogen", 3)), 2, 1000, "Q213 diborane")
    k.give(("minecraft:water_bucket", 6))
    react((("diborane", 1), ("water", 6)), 2, 2000, "Q214 boric acid")
    react((("boric_acid", 2), ("ammonia", 2)), 2, 1000, "Q211 boron nitride solution")
    k.b.see(crystal)
    k.pour(crystal, "boron_nitride_solution")
    dust = next(iter(k.r.members("ore:dustBoronNitride")))
    k.wait(crystal, lambda i: any(c["item"] == split(dust)[0] and c["meta"] == split(dust)[1] for c in i.get("contents", [])), 4000)
    check(k.take(crystal, dust) == 1, "Q215 the crystallizer gives boron nitride dust")
    k.put(press, dust)
    k.wait(press, lambda i: "'nuclearcraft:gem'" in str(i.get("contents")), 2000)
    k.take(press, "nuclearcraft:gem:1")
    check(k.quest(164), "Q216 and Q164: the pressurizer makes the gem and the quest completes")


def glow(k):
    at = k.new_site()
    table = add(at, (-2, 0, 0))
    k.give("minecraft:crafting_table")
    k.b.place(table, "minecraft:crafting_table")
    k.open_quest(96)
    k.craft("nuclearcraft:irradiator_idle:0", table)
    check(k.quest(96), "Q96 completes with a crafted neutron irradiator")
    k.open_quest(123)
    k.craft("nuclearcraft:infuser_idle:0", table)
    check(k.quest(123), "Q123 completes with a crafted fluid infuser")
    k.open_quest(126)
    irr, inf = add(at, (3, 0, -2)), add(at, (3, 0, 2))
    for pos, item in ((irr, "nuclearcraft:irradiator_idle"), (inf, "nuclearcraft:infuser_idle")):
        k.give(SOURCE, ("nuclearcraft:upgrade:0", 16))
        k.b.place(pos, item)
        k.b.place(add(pos, (0, 0, 1)), SOURCE)
        k.g.hold(item="nuclearcraft:upgrade", meta=0)
        k.g.right_click(pos, sneak=True)
        k.g.close()
    k.fluid_buckets("redstone", 2)
    k.fluid_buckets("neutron", 1)
    k.give(("minecraft:bucket", 1))
    k.b.see(irr)
    k.pour(irr, "redstone", 2)
    k.pour(irr, "neutron")
    k.wait(irr, lambda i: k.tank(i, 2) >= 1000, 3000)
    k.only_tank(irr, 2)
    k.scoop(irr)
    check(k.quest(126), "Q126 completes with a bucket of glowstone fluid from the irradiator")
    k.open_quest(125)
    k.give(("thermalfoundation:material:2049", 2))
    k.fluid_buckets("oxygen", 1)
    k.b.see(inf)
    k.pour(inf, "oxygen")
    k.put(inf, "thermalfoundation:material:2049")
    k.wait(inf, lambda i: "'meta': 2048" in str(i.get("contents")), 1500)
    k.take(inf, "thermalfoundation:material:2048")
    check(k.quest(125), "Q125 completes with a blizz rod from the infuser")
    k.open_quest(94)
    k.give("thermalfoundation:material:1025")
    k.g.close()
    k.g.craft("minecraft:glowstone_dust")
    check(k.quest(94), "Q94 completes: glowstone bucket and cryotheum dust give glowstone dust")
    k.open_quest(95)
    k.give("exnihilocreatio:block_barrel1", "minecraft:lava_bucket", "minecraft:stone_pickaxe")
    barrel = add(at, (0, 0, 3))
    k.b.place(barrel, "exnihilocreatio:block_barrel1")
    k.g.hold(item="minecraft:lava_bucket")
    k.g.right_click(barrel, sneak=False)
    k.g.hold(item="minecraft:glowstone_dust")
    k.g.right_click(barrel, sneak=False)
    k.g.advance(20)
    k.g.empty_hand()
    k.g.right_click(barrel, sneak=False)
    k.g.advance(20)
    if not k.g.count("minecraft:end_stone"):
        k.g.move(add(barrel, (0, 0, -1)))
        k.g.advance(20)
    check(k.quest(95), "Q95 completes with end stone from the barrel")


def fusion(k):
    at = k.new_site()
    k.open_quest(103)
    core_item, magnet = "nuclearcraft:fusion_core", "nuclearcraft:fusion_electromagnet_idle"
    k.give(core_item, (magnet, 64))
    check(k.quest(103), "Q103 completes with core and 64 magnets in the inventory")
    corner, side = k.room(at, 3)
    k.give((magnet, 32), (SOURCE, 4), ("minecraft:cobblestone", 2))
    mid = add(corner, (4, 0, 4))

    def ring(r, y):
        cells = [(x, z) for x in range(-r, r + 1) for z in range(-r, r + 1) if max(abs(x), abs(z)) == r]
        cells.sort(key=lambda c: __import__("math").atan2(c[1], c[0]))
        return [add(mid, (x, y, z)) for x, z in cells]

    sides = ("down", "north", "south", "west", "east")
    k.b.place(mid, core_item, stand=add(mid, (3, 0, 0)))
    core_top = add(mid, (0, 2, 0))
    placed = 0
    for r, y in ((3, 0), (4, 1), (2, 1)):
        if r == 4:
            # The four rings of magnets touch only at edges, and power goes from face to face: this source under the
            # outer ring feeds the lower and the outer one. One source does not reach the far side, so there are two.
            for x in (4, -4):
                k.b.place(add(mid, (x, 0, 1)), SOURCE)
        todo = ring(r, y)
        while todo:
            rest = []
            for pos in todo:
                try:
                    k.b.place(pos, magnet, sides)
                    placed += 1
                except Refused as e:
                    rest.append(pos)
                    why = e
            if len(rest) == len(todo):
                raise Refused(f"{len(rest)} magnets of ring {r},{y} have no place: {why}")
            todo = rest
    # Nothing is under the upper ring: the first block hangs on one that stands on the outer ring, each next one on the
    # one before. The player walks ahead on the outer ring.
    k.b.place(add(mid, (4, 2, 0)), "minecraft:cobblestone", "down", stand=[add(mid, (4, 2, 2)), add(mid, (4, 2, -2))])
    top = ring(3, 2)
    first = top.index(add(mid, (3, 2, 0)))
    top = top[first:] + top[:first]
    for i, pos in enumerate(top):
        hold = top[i - 1] if i else add(mid, (4, 2, 0))
        side = next(n for n, d in SIDES.items() if add(pos, d) == hold)
        out = []
        for ahead in (2, 3, 1, 4):
            q = top[(i + ahead) % 24]
            cell = [mid[a] + (q[a] - mid[a]) * 4 // 3 if a != 1 and abs(q[a] - mid[a]) == 3 else q[a] for a in range(3)]
            out.append(cell)
        k.b.place(pos, magnet, side, stand=out)
        placed += 1
    check(placed == 96, f"Q103 {placed} magnets placed around the core in a room of 9x9x9")
    k.b.see(core_top)
    k.g.advance(45)
    d = k.g.inspect(core_top)["details"]
    check(d["structure"] != "complete" and d["size"] == 1, f"size {d['size']}; without power the window says: {d['structure']}")
    for x in (2, -2):
        k.b.place(add(mid, (x, 2, 0)), SOURCE, ("down", "west", "east"))
    # Power creeps from magnet to magnet, so the far ones wait for it.
    for _ in range(30):
        k.g.advance(100)
        k.open(core_top)
        k.g.close()
        d = k.g.inspect(core_top)["details"]
        if d["structure"] == "complete":
            break
    else:
        on = {}
        for bl in k.g.look(radius=9)["blocks"]:
            if "electromagnet" in bl["id"]:
                key = max(abs(bl["pos"][0] - mid[0]), abs(bl["pos"][2] - mid[2])), bl["pos"][1] - mid[1], bl["id"][-6:]
                on[key] = on.get(key, 0) + 1
        print("  magnets", on)
    check(d["structure"] == "complete", f"with power it is complete: {d}")
    # The same fluid goes into the same tank, so this is deuterium with tritium.
    k.fluid_buckets("deuterium", 4)
    k.fluid_buckets("tritium", 4)
    for separated in (True, False):
        k.b.see(core_top)
        k.g.configure(core_top, "input_tanks_separated", separated)
        value = k.g.inspect(core_top)["details"]["settings"]["input_tanks_separated"]["value"]
        check(value is separated, f"input_tanks_separated can be set to {separated}")
    k.pour(core_top, "deuterium", 4)
    k.pour(core_top, "tritium", 4)
    tanks = k.g.inspect(core_top)["tanks"][:2]
    ticks = 0
    while ticks < 6000:
        d = k.g.inspect(core_top)["details"]
        if d["running"]:
            break
        k.g.advance(100)
        ticks += 100
    check(d["running"], f"Q103 it ignites after {ticks} ticks at {d['temperature_kK']} kK, tanks {tanks}")
    k.g.advance(450)
    info = k.g.inspect(core_top)
    neutrons = [t for t in info["tanks"] if "eutron" in t]
    check(bool(neutrons), f"Q103 fusion makes neutrons: {info['tanks']}, efficiency {info['details']['efficiency']}")
    k.leave()


def poop(k):
    at = k.new_site()
    k.open_quest(222)
    if k.g.quest(222)["state"] not in ("completed", "unclaimed"):
        k.g.quest_check(222)
    check(k.quest(222), "Q222 completes with its checkbox")
    if k.g.quest(222)["state"] == "unclaimed":
        k.g.quest_claim(222)
        check(k.g.count("modularmachinery:itemblueprint") == 1, "Q222 gives the blueprint of the injector")
    k.open_quest(221)
    corner, side = k.room(at, 2)
    cells = {}
    layout = LAYOUTS["modularmachinery:pressure_poop_injector"]
    choice = {"modularmachinery:blockcasing:4": None, "thermalfoundation:glass:*": "thermalfoundation:glass:3",
              "modularmachinery:blockfluidinputhatch:*": "modularmachinery:blockfluidinputhatch:4"}  # holds the 4000 mB
    for y, layer in enumerate(layout["layers"]):
        for z, row in enumerate(layer):
            for x, letter in enumerate(row):
                if letter != ".":
                    item = layout["key"][letter]
                    cells[(x + 1, y, z + 2)] = choice.get(item) or item.replace(":*", ":0")
    # The upper looks west, into the block beside it, so it is placed against that block. The hopper points down.
    special = {pos: item for pos, item in cells.items() if item == "uppers:upper:4"}
    for item in sorted(set(cells.values())):
        n = sum(v == item for v in cells.values())
        k.give((item if not item.startswith("uppers") else "uppers:upper:0", n))
    k.give(("minecraft:dirt", 256), SOURCE, "minecraft:iron_shovel")
    for pos in special:
        cells[pos] = "uppers:upper"
    real = k.b.place

    def place(pos, item, against="down", stand=None):
        rel = tuple(pos[i] - corner[i] for i in range(3))
        return real(pos, item, "west" if rel in special else against, stand)

    k.b.place = place
    k.b.layers(cells, "minecraft:dirt", corner, (side, side, side))
    k.b.place = real
    control = next(add(corner, p) for p, i in cells.items() if "controller" in i)
    k.g.hold(item="minecraft:iron_shovel")
    mined = clear(k, corner, side, cells)
    k.b.see(control)
    k.g.advance(45)
    d = k.g.inspect(control)["details"]
    check("njector" in d.get("structure", ""), f"Q221 the injector is built by hand in a room of {side}: {d}")
    find = lambda word: next(add(corner, p) for p, i in cells.items() if word in i)  # noqa: E731
    k.b.place(add(find("energyinputhatch"), (0, 0, -1)), SOURCE, ("south", "down"))
    k.fluid_buckets("sewagefluid", 4)
    hatch = find("fluidinputhatch")
    k.b.see(hatch)
    k.pour(hatch, "sewagefluid", 4)
    k.give("compactmachines3:machine:1")
    k.put(find("inputbus"), "compactmachines3:machine:1")
    k.g.advance(100)
    for block in (control, find("inputbus"), hatch, find("energyinputhatch")):
        k.b.see(block)
        i = k.g.inspect(block)
        print("  ", {n: i[n] for n in ("details", "contents", "tanks", "energy") if n in i})
    k.b.see(control)
    k.g.advance(200)
    check(k.take(find("outputbus"), "contenttweaker:glitched1") == 1, "Q221 the injector turns a small machine into glitched1")
    check(k.quest(221), "Q221 completes")
    k.leave()


def clear(k, corner, side, cells):
    """Mine the dirt again, from the top layer down, by hand."""
    n = 0
    for y in range(max(c[1] for c in cells), -1, -1):
        for z in range(side):
            for x in range(side):
                if (x, y, z) not in cells:
                    pos = add(corner, (x, y, z))
                    try:
                        k.g.mine(pos)
                    except Refused:
                        try:
                            k.b.see(pos)
                            k.g.mine(pos)
                        except Refused:
                            continue
                    n += 1
    return n


def impact(k):
    at = k.new_site()
    corner, side = k.room(at, 5)
    layout = LAYOUTS["modularmachinery:high_impact_compactor"]
    cells = {(x, y, z): layout["key"][c].replace("electromagnet_active", "electromagnet_idle")
             for y, layer in enumerate(layout["layers"]) for z, row in enumerate(layer) for x, c in enumerate(row) if c != "."}
    filler = "minecraft:dirt"
    total = {}
    for item in cells.values():
        total[item] = total.get(item, 0) + 1
    k.open_quest(116)
    # The catalogue lists the dense itemduct first; without data it is the plain one that the quest wants.
    k.give(*((item, n, "{}") if "duct_32" in item else (item, n) for item, n in total.items()))
    check(k.quest(116), f"Q116 completes with the parts in the inventory: {sum(total.values())} blocks")
    # The magnets need 1000 RF/t each and hand power on to each other. One source
    # is not enough to keep all 56 on, so eight stand against them from below and above.
    cells.update({(x, y, z): SOURCE for x in (5, 7) for y in (3, 9) for z in (5, 7)})
    cells[(6, 7, 5)] = SOURCE  # and one on the ducts, in place of a cable through the wall of the room
    k.give((filler, 256), (SOURCE, 9))
    k.open_quest(113)
    start = time.time()

    def log(text):
        n = k.g.count("minecraft:dirt")
        if n < 200:
            k.give((filler, 256))
        print(text, f"({time.time() - start:.0f} s)", flush=True)

    # Whole floors up to layer 8, and two steps in a corner to reach the top of the middle column.
    k.b.layers(cells, filler, corner, (side, side, side), log,
               lambda x, y, z: y <= 8 or x <= 4 and (y == 9 and z <= 5 or y == 10 and z <= 4))
    control, bus_in, bus_out = (add(corner, p) for p in ((6, 6, 4), (8, 6, 6), (4, 6, 6)))
    k.give("minecraft:iron_shovel", "minecraft:iron_pickaxe")

    def dig(*pits):
        for p in pits:
            pos = add(corner, p)
            k.g.hold(item="minecraft:iron_pickaxe" if p in cells else "minecraft:iron_shovel")
            k.b.see(pos)
            k.g.mine(pos)

    dig((6, 8, 1), (6, 8, 2), (6, 8, 3), (6, 7, 2), (6, 7, 3), (6, 6, 3))
    k.b.see(control)
    for _ in range(20):
        k.g.advance(100)
        d = k.g.inspect(control)["details"]
        if "mpact" in d.get("structure", ""):
            break
    check("mpact" in d.get("structure", ""), f"Q116 the compactor built by hand is recognised: {d}")

    # The hatches lie inside the shell: open it above them, fill or empty them, close it again.
    lids = [(x, y, 6) for x in (8, 4) for y in (8, 7)]
    dig((9, 8, 6), (3, 8, 6))

    def cycle(ticks, *items):
        dig(*lids)
        got = {i: k.take(bus_out, i) for i in ("thermalfoundation:material:16", "minecraft:diamond:0", "minecraft:bedrock:0")}
        for item in items:
            k.put(bus_in, item)
        for p in reversed(lids):
            k.b.place(add(corner, p), cells[p], stand=add(corner, (9 if p[0] == 8 else 3, 8, 6)))
        k.b.see(control)
        k.g.advance(60)
        print("  ", got, k.g.inspect(control)["details"])
        if ticks:
            k.g.advance(ticks)
        return got

    k.give(("immersiveengineering:material:19", 27), ("bedrockminer:bedrock_chunk", 9),
           ("nuclearcraft:reactor_casing_transparent", 8))  # spare lids
    cycle(400, "immersiveengineering:material:19")
    got = cycle(200, )
    nuggets = got["thermalfoundation:material:16"]
    check(nuggets == 9, f"27 graphite ingots became {nuggets} diamond nuggets")
    cycle(200, "thermalfoundation:material:16")
    got = cycle(1000, "bedrockminer:bedrock_chunk")
    check(got["minecraft:diamond:0"] == 1, "Q113 9 nuggets became a diamond")
    check(k.quest(113), "Q113 completes")
    check(cycle(0)["minecraft:bedrock:0"] == 1, "9 bedrock chunks became a bedrock block")
    k.leave()


PARTS = {f.__name__: f for f in (decay, compactor, former, settings, fuel, fission, chemistry, glow, fusion, poop, impact)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lane")
    parser.add_argument("--only")
    parser.add_argument("--attach", help="use a server that serve_lane.py runs")
    a = parser.parse_args()
    names = a.only.split(",") if a.only else list(PARTS)

    def run(server):
        k = Kit(server, join(server))
        for name in names:
            print(name.capitalize(), flush=True)
            try:
                PARTS[name](k)
            except (Refused, StopIteration, KeyError, IndexError) as e:
                if "you are dead" in str(e):
                    print("  ", k.g.messages()[-3:])
                line = traceback.extract_tb(e.__traceback__)
                where = [f"{f.name}:{f.lineno}" for f in line if f.filename.endswith("test_nuclear.py")]
                check(False, f"{name} stopped at {where[-3:]}: {type(e).__name__} {str(e)[:700]}")

    if a.attach:
        run(Server.attach(a.attach, lane=a.lane))
    else:
        world = f"nuclear-{int(time.time())}"
        copy_world("world-base", world, a.lane)
        with Server(world, lane=a.lane, max_seconds=3600) as server:
            run(server)
    print("ALL CHECKS OK" if not failures else f"{len(failures)} CHECKS FAILED: {failures}")
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
