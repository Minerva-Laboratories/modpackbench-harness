"""Helpers of test_computers.py: a floor to work on, and crafting whole trees of recipes with agent verbs.

Methods marked "referee" prepare the situation; everything else uses what a player can do.
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "sdk"), str(ROOT / "harness"), str(ROOT / "tests/campaign")]
from campaign import Refused  # noqa: E402
from recipes import Recipes  # noqa: E402

# The first name of an ore entry in a refusal, and what these tests make for it.
ALIAS = {("nuclearcraft:gem", 6): ("refinedstorage:silicon", 0)}
STATION = "craftingstation:crafting_station"
SIDES = {"up": (0, 1, 0), "north": (0, 0, -1), "south": (0, 0, 1), "west": (-1, 0, 0), "east": (1, 0, 0),
         "down": (0, -1, 0)}


def add(a, b, n=1):
    return [a[i] + b[i] * n for i in range(3)]


class Bench:
    def __init__(self, server, game, name="Player"):
        self.s, self.g, self.name = server, game, name
        self.recipes = Recipes(ROOT / "docs/generated")
        self.floors = 0
        self.table = self.furnace = None

    # --- Referee ----------------------------------------------------------------------------------------------

    def cmd(self, command):
        """referee: a console command."""
        return self.s.admin("campaign_command", name=self.name, command=command)["result"]

    def give(self, *items):
        """referee: ("mod:name", count, meta, nbt), the last three optional."""
        out = []
        for item in items:
            item, count, meta, nbt = (*item, *(1, 0, None)[len(item) - 1:]) if isinstance(item, tuple) else (item, 1, 0, None)
            while count > 0:
                out.append({"item": item, "meta": meta, "count": min(64, count), **({"nbt": nbt} if nbt else {})})
                count -= 64
        self.s.admin("campaign_give", name=self.name, items=out)

    def floor(self, half=6):
        """referee: a new stone floor under the sky, with the player in the middle and an empty inventory."""
        self.g.close()
        x, y, z = 3000 + 64 * self.floors, 230, 3000  # above the hills
        self.floors += 1
        self.cmd(f"clear {self.name}")
        if self.g.status()["dimension"] != 0:
            self.leave()
        self.cmd(f"gamemode 0 {self.name}")
        self.cmd(f"tp {self.name} {x} {y + 8} {z}")
        self.g.advance(5)  # the new land gets its trees and the like first
        self.cmd(f"execute {self.name} ~ ~ ~ fill {x - half} {y} {z - half} {x + half} {y} {z + half} minecraft:stone")
        self.cmd(f"execute {self.name} ~ ~ ~ fill {x - half} {y + 7} {z - half} {x + half} {y + 7} {z + half} minecraft:glass")
        self.cmd(f"execute {self.name} ~ ~ ~ fill {x - half} {y + 1} {z - half} {x + half} {y + 6} {z + half} minecraft:air")
        self.cmd(f"tp {self.name} {x} {y + 1} {z}")
        self.g.advance(10)
        self.origin = [x, y + 1, z]
        return self.origin

    def leave(self):
        """Out of a room; the referee gives the device."""
        self.give("compactmachines3:psd")
        self.g.hold(item="compactmachines3:psd")
        self.g.use()
        self.g.advance(5)

    def at(self, dx, dy, dz):
        return add(self.origin, (dx, dy, dz))

    # --- Player -----------------------------------------------------------------------------------------------

    def place(self, pos, item, face="up", meta=None, sneak=True):
        """Place a block at pos by clicking the neighbour behind the given face."""
        other = add(pos, SIDES[face], -1)
        why = None
        for d in ((0, 0), (0, -2), (0, 2), (-2, 0), (2, 0), (-1, -2), (1, -2), (-1, 2), (1, 2)):
            try:
                self.g.move(add(pos, (d[0], self.origin[1] - pos[1], d[1])), near=1 if d == (0, 0) else 0)
                if self.g.status()["block"] == list(pos):
                    continue
                self.g.hold(item=item, meta=meta)
                return self.g.right_click(other, face=face, sneak=sneak)
            except Refused as e:
                why = e
        raise AssertionError(f"cannot place {item} at {pos}: {why}")

    def near(self, pos):
        self.g.move(pos, near=4)

    def open(self, pos, face=None):
        self.g.close()
        self.near(pos)
        try:
            self.g.empty_hand()
        except Refused:
            pass  # a full inventory
        out = self.g.right_click(pos, face=face)
        if "window" not in out:
            raise AssertionError(f"no window opened at {pos}: {out}")
        return self.g.window()

    def slot(self, item, meta=None, section=("hotbar", "main"), nbt=""):
        """The number of a slot of the open window with this item."""
        for s in self.g.window()["slots"]:
            if s.get("item") == item and (meta is None or s.get("meta") == meta) and s["section"] in section \
                    and nbt in s.get("nbt", ""):
                return s["slot"]
        raise AssertionError(f"no {item} in {section}")

    def workshop(self, table, furnace):
        self.give(STATION, "minecraft:furnace", ("minecraft:coal", 32))
        self.place(table, STATION)
        self.place(furnace, "minecraft:furnace")
        self.open(furnace)
        self.g.transfer(self.slot("minecraft:coal"), to=1)
        self.g.close()
        self.table, self.furnace = table, furnace

    def smelt(self, item, meta, count):
        self.open(self.furnace)
        self.g.transfer(self.slot(item, meta), to=0, count=count)
        self.g.advance(200 * count + 10)
        self.g.transfer(2)
        self.g.close()

    def make(self, item, count=1, meta=0, depth=0, recipe=None):
        """Craft an item from what is carried; whatever the crafting table misses is made first."""
        if depth > 12:
            raise AssertionError(f"too deep at {item}:{meta}")
        for _ in range(40):
            if self.g.window()["type"] == "ContainerPlayer":
                self.open(self.table)
            try:
                count -= self.g.craft(item, meta=meta, count=count, recipe=recipe)["made"]
                if count <= 0:
                    return
            except Refused as e:
                lacks = re.findall(r"(\d+)x [^(]*(?:\([^)]*\) )*\(([a-z0-9_]+:[a-zA-Z0-9_.]+):(\d+)", str(e))
                if "no crafting recipe" in str(e):
                    for r in self.recipes.makes(f"{item}:{meta}", kind="furnace"):
                        source = r["in"][0] if isinstance(r["in"][0], str) else r["in"][0][0]
                        name, _, m = source.split(" ")[-1].rpartition(":")
                        m = 0 if m == "*" else int(m)
                        self.g.close()
                        if self.g.count(name, m) < count:
                            self.make(name, count, m, depth + 1)
                            self.g.close()
                        self.smelt(name, m, count)
                        return None
                if not lacks:
                    raise AssertionError(f"cannot make {item}:{meta}: {e}")
                n, name, m = lacks[0]
                try:
                    name, m = ALIAS.get((name, int(m)), (name, int(m)))
                    self.make(name, int(n), m, depth + 1)
                except AssertionError as deep:
                    raise AssertionError(f"{item}:{meta} < {deep}") from None
        raise AssertionError(f"cannot make {item}:{meta}")
