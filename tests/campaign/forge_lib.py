"""Helpers of test_forge.py: rooms to work in, and building from layouts with agent verbs.

Referee work (giving items, opening quests, console commands) is in Lab methods marked "referee".
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "sdk"), str(ROOT / "harness"), str(ROOT / "tests/campaign")]
from campaign import Refused  # noqa: E402
from recipes import Recipes  # noqa: E402

IE = "immersiveengineering:"
PSD = "compactmachines3:psd"
STATION = "craftingstation:crafting_station"
SIDES = {"east": (1, 0, 0), "west": (-1, 0, 0), "south": (0, 0, 1), "north": (0, 0, -1), "up": (0, 1, 0), "down": (0, -1, 0)}
SIZES = {0: 3, 1: 5, 2: 7, 3: 9, 4: 11, 5: 13}


def add(p, d, n=1):
    return [p[0] + d[0] * n, p[1] + d[1] * n, p[2] + d[2] * n]


def near(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5


class Lab:
    def __init__(self, server, game, name="Player"):
        self.s, self.g, self.name = server, game, name
        self.rooms = 0
        self.recipes = Recipes()
        self.needs = {}
        for part in re.split(r"\n### ", (ROOT / "docs/quests.md").read_text())[1:]:
            line = re.search(r"^needs: ([^;\n]*)", part, re.M)
            self.needs[int(re.match(r"Q(\d+)", part)[1])] = [int(q) for q in re.findall(r"Q(\d+)", line[1])] if line else []

    # --- Referee ----------------------------------------------------------------------------------------------

    def cmd(self, command):
        """referee: a console command."""
        return self.s.admin("campaign_command", name=self.name, command=command)["result"]

    def give(self, *items):
        """referee: ("mod:name", count, meta, nbt), the last three optional. Split in stacks of 64."""
        out = []
        for item, *rest in (i if isinstance(i, tuple) else (i,) for i in items):
            count, meta, nbt = (list(rest) + [1, 0, None][len(rest):])
            while count > 0:
                out.append({"item": item, "meta": meta, "count": min(64, count), **({"nbt": nbt} if nbt else {})})
                count -= 64
        self.s.admin("campaign_give", name=self.name, items=out)

    def clear(self):
        """referee: empty the inventory, and heal and feed the player."""
        self.g.close()
        self.cmd(f"clear {self.name}")
        self.cmd(f"effect {self.name} clear")
        self.cmd(f"effect {self.name} minecraft:instant_health 1 5")
        self.cmd(f"effect {self.name} minecraft:saturation 1 20")
        self.g.advance(2)

    def unlock(self, *quests):
        """referee: complete what the quests need, so that they are open.

        Quests of the list itself are left to the scene, also when a later one needs them. One that the preparation of an
        earlier scene marked as done is reset: otherwise its check would pass without the player doing anything.
        """
        for n in sorted({n for q in quests for n in self.needs[q]} - set(quests)):
            if self.g.quest(n)["state"] not in ("completed", "unclaimed"):
                self.cmd(f"bq_admin complete {n} {self.name}")
        for q in quests:
            if self.g.quest(q)["state"] in ("completed", "unclaimed"):
                self.cmd(f"bq_admin reset {q} {self.name}")
                if self.g.quest(q)["state"] in ("completed", "unclaimed"):
                    raise RuntimeError(f"Q{q} is complete before the scene starts")

    def room(self, kind):
        """Referee: a floor in dimension 0 and the machine item. Player: places the machine and goes in.

        Returns the lowest inner corner and the inner size.
        """
        if self.g.status()["dimension"] != 0:
            self.leave()
        self.clear()
        x, y, z = 3000 + 6 * self.rooms, 230, 3100  # above the hills
        self.rooms += 1
        self.cmd(f"tp {self.name} {x} {y + 8} {z}")
        self.cmd(f"execute {self.name} ~ ~ ~ fill {x - 2} {y} {z - 2} {x + 2} {y} {z + 2} minecraft:stone")
        self.cmd(f"tp {self.name} {x} {y + 1} {z}")
        self.g.advance(10)
        self.give((PSD, 1), ("compactmachines3:machine", 1, kind))
        self.g.hold(item="compactmachines3:machine")
        self.g.right_click([x + 1, y, z + 1], face="up")
        self.g.hold(item=PSD)
        self.g.right_click([x + 1, y + 1, z + 1])
        self.g.advance(5)
        if self.g.status()["dimension"] != 144:
            raise RuntimeError("did not get into the room")
        walls = [b["pos"] for b in self.g.look(kind="walls", radius=16)["blocks"] if b["id"] == "compactmachines3:wall"]
        self.low = [min(w[i] for w in walls) + 1 for i in range(3)]
        self.size = max(w[0] for w in walls) - self.low[0]
        self.inner = self.size
        return self.low, self.size

    def leave(self):
        self.g.close()
        if not self.g.count(PSD):
            self.give(PSD)
        self.g.hold(item=PSD)
        out = self.g.use()
        self.g.advance(5)
        if self.g.status()["dimension"] != 0:
            raise RuntimeError(f"did not get out of the room: {out}, {self.g.messages()}")

    def reenter(self):
        """From outside: enter the machine of this room again."""
        x, y, z = self.g.status()["block"]
        machines = [b["pos"] for b in self.g.look()["blocks"] if b["id"] == "compactmachines3:machine"]
        self.g.hold(item=PSD)
        self.g.right_click(min(machines, key=lambda m: near(m, (x, y, z))))

    # --- Player -----------------------------------------------------------------------------------------------

    def goto(self, pos):
        self.g.move(pos)

    def cells(self, target, reach=4.4):
        """Cells of the room from which hands could reach the target, nearest to the player first."""
        me = self.g.status()["block"]
        lx, ly, lz = self.low
        out = []
        for x in range(lx, lx + self.size):
            for z in range(lz, lz + self.size):
                for y in range(ly, ly + self.size):
                    if [x, y, z] != list(target) and near([x, y + 1.12, z], target) <= reach:
                        out.append([x, y, z])
        return sorted(out, key=lambda c: near(c, me))

    def place(self, pos, item, meta=None, faces=None, stands=None):
        """Put a block at pos by clicking a neighbour. faces: the faces of neighbours that may be clicked."""
        g = self.g
        g.hold(item=item, meta=meta)
        had = g.count(item, meta)
        why = "no place to stand"
        tries = 0
        for stand in [None] + (stands or self.cells(pos)):
            if stand is not None:
                try:
                    g.move(stand)
                except Refused as e:
                    continue
                tries += 1
                if tries > 60:
                    break
            for face in faces or ("up", "north", "south", "east", "west", "down"):
                other = add(pos, SIDES[face], -1)
                try:
                    g.right_click(other, face=face, sneak=True)
                except Refused as e:
                    why = str(e)
                    continue
                if g.count(item, meta) < had:
                    return
        raise AssertionError(f"could not place {item}:{meta} at {pos}: {why}")

    def build(self, layers, key, low, order=None, skip=()):
        """Build a layout (layers from below, rows along z, letters along x) at its lowest corner."""
        for y, layer in enumerate(layers):
            cells = [(x, z) for z, row in enumerate(layer) for x, c in enumerate(row) if c != "." and c in key]
            for x, z in sorted(cells, key=order or (lambda c: (c[1], c[0]))):
                if (x, y, z) in skip:
                    continue
                item, _, meta = key[layer[z][x]].partition("{")[0].rpartition(":")
                self.place([low[0] + x, low[1] + y, low[2] + z], item, int(meta))

    def pick_up(self, wait=12):
        self.g.advance(wait)
        for i in self.g.look(kind="items", radius=16).get("items", []):
            for dy in (0, -1, 1):
                try:
                    self.g.move([int(i["at"][0] // 1), int(i["at"][1] // 1) + dy, int(i["at"][2] // 1)])
                    break
                except Refused:
                    pass
        self.g.advance(5)

    def pour_pit(self):
        """A pit in the corner of the room: two walls and two blocks of dirt. The player stands on one of them."""
        self.pit = list(self.low)
        self.edge = add(self.low, (1, 1, 0))
        for d in ((1, 0, 0), (0, 0, 1)):
            self.place(add(self.low, d), "minecraft:dirt")

    def pour(self, bucket="minecraft:water_bucket"):
        self.g.move(self.edge)
        self.g.hold(item=bucket)
        return self.g.right_click(add(self.pit, (0, -1, 0)), face="up")

    def throw(self, item, count=1, meta=None, wait=25):
        """Drop items into the pit from its edge."""
        self.g.move(self.edge)
        slot = next(s["slot"] for s in self.g.inventory()["slots"] if s["item"] == item and meta in (None, s["meta"]))
        self.g.turn(pos=self.pit)
        self.g.drop(slot=slot, count=count)
        return self.g.advance(wait)

    def sewage(self):
        self.pour()
        self.throw("cropdusting:poop")

    def from_pit(self):
        self.g.move(self.pit)
        self.g.advance(12)
        self.g.move(self.edge)

    def table(self, pos):
        """Open a crafting station that is already placed, with a hand that clicks through."""
        self.g.empty_hand()
        self.g.right_click(pos)

    def fill(self, slot_item, to, count=None, meta=None, nbt=""):
        """In the open window: move an item from the inventory to a slot."""
        for s in self.g.window()["slots"]:
            if s.get("item") == slot_item and (meta is None or s.get("meta") == meta) and nbt in s.get("nbt", "") \
                    and s.get("section") != "window":
                return self.g.transfer(s["slot"], to=to, count=count)
        raise AssertionError(f"no {slot_item} in the window")

    def make(self, table, *crafts):
        """Craft a list of (item, meta, count, tag) at the crafting station."""
        self.table(table)
        for c in crafts:
            item, meta, count, tag = (*c, None, 1, None)[:4] if len(c) == 1 else (*c, 1, None)[:4] if len(c) == 2 \
                else (*c, None)[:4] if len(c) == 3 else c
            made = self.g.craft(item, meta=meta, count=count, nbt=tag)["made"]
            if made < count:
                raise AssertionError(f"only {made} of {count} {item}:{meta}")
        self.g.close()

    def probe(self, pos):
        return self.g.inspect(pos)

    def generator(self, gen, hot, cold, *plugs, late=()):
        """A thermoelectric generator between uranium and water. Plugs keep the water in its cell."""
        self.place(hot, IE + "storage", 5)
        self.place(gen, IE + "metal_device1", 3)
        for p in plugs:
            self.place(p, "minecraft:cobblestone")
        self.pour_at(cold)
        for p in late:
            self.place(p, "minecraft:cobblestone")

    def pour_at(self, cell):
        """Empty a water bucket into a cell, clicking any neighbour of it."""
        g = self.g
        g.hold(item="minecraft:water_bucket")
        had = g.count("minecraft:water_bucket")
        for stand in self.cells(cell):
            try:
                g.move(stand)
            except Refused:
                continue
            for face, d in SIDES.items():
                try:
                    g.right_click(add(cell, d, -1), face=face, sneak=True)
                except Refused:
                    continue
                if g.count("minecraft:water_bucket") < had:
                    return
        raise AssertionError(f"could not pour water at {cell}")

    def hammer(self, pos, face):
        """Hit a block with the engineer's hammer from a place where that face is in sight."""
        self.g.hold(item=IE + "tool", meta=0)
        return self.click_face(pos, face)

    def click_face(self, pos, face=None):
        why = None
        for stand in self.cells(pos):
            try:
                self.g.move(stand)
                return self.g.right_click(pos, face=face)
            except Refused as e:
                why = e
        raise AssertionError(f"no way to click {pos} {face}: {why}")

    def click_mine(self, pos):
        """Mine a block and pick it up."""
        for stand in [None] + self.cells(pos):
            try:
                if stand:
                    self.g.move(stand)
                self.g.mine(pos)
                break
            except Refused as e:
                why = e
        else:
            raise AssertionError(f"could not mine {pos}: {why}")
        self.pick_up()

    def clean(self):
        """referee: empty the inventory except for the shrinking device, without touching the room."""
        self.g.close()
        self.cmd(f"clear {self.name}")
        self.give(PSD)

    # --- Miniaturization fields -----------------------------------------------------------------------------------

    def projectors(self):
        """Four projectors on the walls of a room of 9 or 13, looking at the middle, for recipes of 3 or 5 blocks."""
        self.width = 3 if self.size == 9 else 5
        half = self.size // 2
        middle = add(self.low, (half, 0, half))
        self.g.move(middle)
        self.projector = [add(middle, (dx * half, self.width // 2, dz * half)) for dx, dz in ((-1, 0), (1, 0), (0, -1), (0, 1))]
        for p, face in zip(self.projector, ("east", "west", "south", "north")):
            self.place(p, "compactmachines3:fieldprojector", faces=[face])
        self.corner = add(middle, (-(self.width // 2), 0, -(self.width // 2)))
        self.middle = middle

    def field_says(self):
        """What a projector answers to a right click."""
        self.g.empty_hand()
        self.g.messages()
        self.click_face(self.projector[0])
        self.g.advance(2)
        return [m["text"] for m in self.g.messages()]

    def field(self, layers, key, catalyst, ticks, meta=None):
        """Build the layout between the projectors with the help of stairs, throw the catalyst, pick up the result."""
        g, n, low = self.g, self.width, self.corner
        stairs = [add(low, (-1, y, z)) for z in range(n - 1) for y in range(z + 1)]
        for c in stairs:
            self.place(c, "minecraft:cobblestone")
        placed = set()
        for y, layer in enumerate(layers):
            todo = {(x, y, z): c for z, row in enumerate(layer) for x, c in enumerate(row) if c in key}
            while todo:
                held = [c for c in todo if y == 0 or any((c[0] + d[0], y + d[1], c[2] + d[2]) in placed for d in SIDES.values())]
                # From the far side to the stairs, so that no cell gets closed in.
                cell = max(held or todo, key=lambda c: (c[0], c[2]))
                pos = add(low, cell)
                stands = [s for s in self.cells(pos) if s[1] >= low[1] + y
                          or not all(low[i] <= s[i] < low[i] + n for i in (0, 2))]
                stands.sort(key=lambda s: (s[1] < low[1] + y, near(s, pos)))
                prop = add(pos, (0, -1, 0)) if not held else None
                if prop:
                    self.place(prop, "minecraft:cobblestone", stands=stands)
                item, _, m = key[todo.pop(cell)].rpartition(":")
                self.place(pos, item, 0 if m == "*" else int(m), stands=stands)
                if prop:
                    self.dig(prop, stands)
                placed.add(cell)
        g.move(add(low, (-2, 0, 0)))
        for c in sorted(stairs, key=lambda c: -c[1]):
            self.dig(c, self.cells(c))
        self.pick_up()
        said = self.field_says()
        g.move(add(self.middle, (-(n // 2) - 2, 0, 1)))
        slot = next(s["slot"] for s in g.inventory()["slots"] if s["item"] == catalyst and meta in (None, s["meta"]))
        g.turn(pos=add(self.middle, (0, 1, 1)))
        g.drop(slot=slot, count=1)
        g.advance(ticks + 40)
        self.pick_up()
        return said

    def dig(self, pos, stands):
        self.g.hold(item="minecraft:iron_pickaxe")
        why = None
        for stand in [None] + stands:
            try:
                if stand:
                    self.g.move(stand)
                return self.g.mine(pos)
            except Refused as e:
                why = e
        raise AssertionError(f"could not dig {pos}: {why}")
