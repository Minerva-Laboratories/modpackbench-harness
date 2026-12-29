"""The stages of route_early.py. Each stage is a function that plays with agent verbs only.

The first room is 3x3x3. The player stands in the middle and never needs to walk: everything is in reach, and
dropped items within one block are picked up. Cells are written relative to the feet of the player: (x, y, z).
"""
from campaign import Refused

DUST, GRAVELDUST = "contenttweaker:dirtdust", "contenttweaker:graveldust"
BONSAI = "arcadialbonsaitrees:bonsai_{}_sapling"
CUTTING = "arcadialbonsaitrees:bonsai_oak_cutting"
PSD, BOOK = "compactmachines3:psd", "questbook:itemquestbook"
PEBBLE = "exnihilocreatio:item_pebble"
POOP, HEMP_SEED, FIBER = "cropdusting:poop", "immersiveengineering:seed", "immersiveengineering:material"
WALL = (0, -1, 0)
OAK_A, OAK_B, HEMP, CROP = (0, 1, -1), (-1, 1, -1), (1, 1, 0), (-1, 1, 0)
# The corner columns stay for the whole route; the other cells are fields first and the small compactor later.
BENCH, FURNACE, CRUCIBLE = (1, 0, 1), (1, 1, 1), (1, 2, 1)
SIEVE, CHEST, BARREL = (-1, 0, 1), (-1, 1, 1), (-1, 2, 1)
WORK = (0, 0, 1)
HOLE = (1, 0, -1)
WHEAT, WHEAT_SEED, BREAD = "minecraft:wheat", "minecraft:wheat_seeds", "minecraft:bread"
WOOD_PICK, STONE_PICK, IRON_PICK = "minecraft:wooden_pickaxe", "minecraft:stone_pickaxe", "minecraft:iron_pickaxe"
SHOVEL, HAMMER = "minecraft:wooden_shovel", "exnihilocreatio:hammer_wood"
FACES = {(0, 1, 0): "up", (0, -1, 0): "down", (1, 0, 0): "east", (-1, 0, 0): "west", (0, 0, 1): "south",
         (0, 0, -1): "north"}


def log(text):
    print("      ", text, flush=True)


class Route:
    def __init__(self, game, notes):
        self.g = game
        self.notes = notes

    # --- Places ---------------------------------------------------------------------------------------------

    def at(self, cell):
        return [h + c for h, c in zip(self.notes["home"], cell)]

    def block(self, cell):
        """Id of the block in a cell, "minecraft:air" when it is empty."""
        pos = self.at(cell)
        for b in self.g.look(radius=4, kind="all")["blocks"]:
            if b["pos"] == pos:
                return b["id"]
        return "minecraft:air"

    def place(self, item, cell, on=None, meta=None, sneak=None, hit=None):
        """Place a block into a cell by clicking the neighbour in direction `on`, or any neighbour that is in sight."""
        if self.block(cell) == item:
            return item  # a stage that is played again after a stop
        self.g.hold(item=item, meta=meta)
        why = []
        for d in [on] if on else [(0, -1, 0), (-1, 0, 0), (1, 0, 0), (0, 0, 1), (0, 0, -1), (0, 1, 0)]:
            support = tuple(c + o for c, o in zip(cell, d))
            face = FACES[tuple(-o for o in d)]
            try:
                # Sneaking keeps the click from opening the block that is clicked.
                why.append(self.g.right_click(self.at(support), face=face, sneak=sneak if on else True, hit=hit))
            except Refused as e:
                why.append(str(e))
                continue
            now = self.block(cell)
            if now != "minecraft:air":
                return now
        raise AssertionError(f"{item} was not placed at {cell}: {why}")

    def take(self, cell, tool=None):
        """Break a block and pick up what falls out."""
        if tool:
            self.g.hold(item=tool)
        else:
            self.g.empty_hand()
        self.g.mine(self.at(cell))
        self.g.advance(25)

    # --- Items ----------------------------------------------------------------------------------------------

    def count(self, item, meta=None):
        return self.g.count(item, meta)

    def make(self, item, total=1, meta=None, recipe=None):
        """Craft until there are `total` of the item in the inventory. Uses the bench for 3x3 recipes."""
        lack = total - self.count(item, meta)
        if lack <= 0:
            return
        if "bench" in self.notes:
            self.home()
            if self.block(WORK) not in ("minecraft:air", BOX) and self.block(self.notes["bench"]) == "minecraft:air":
                self.take(WORK)  # it hides the bench
            self.free_hand()
            self.g.right_click(self.at(self.notes["bench"]))
        try:
            out = self.g.craft(item, count=lack, meta=meta, recipe=recipe)
            assert out["made"] >= lack, f"only {out['made']} of {lack} {item}: {out}"
        finally:
            self.g.close()
        if self.count(item, meta) < total:
            self.unload()

    def unload(self):
        """The crafting station also uses the furnace above it: results can land in it. Take them out."""
        window, _ = self.open(FURNACE)
        for s in window:
            if "item" in s:
                self.g.transfer(s["slot"])
        self.g.close()

    def free_hand(self):
        """To open something: with a full inventory the shrinking device in the hand does no harm."""
        try:
            self.g.empty_hand()
        except Refused:
            self.g.hold(item=PSD)

    def quest(self, number, choice=None):
        """Wait until the quest book has noticed that a quest is done, and claim its reward."""
        for _ in range(9):
            state = self.g.quest(number)["state"]
            if state in ("completed", "unclaimed"):
                break
            self.g.advance(40)
        else:
            raise AssertionError(f"Q{number} is {state}")
        if state == "unclaimed":
            self.g.quest_claim(number, choice=choice)
        tick = self.g.status()["tick"]
        self.notes.setdefault("quests", {}).setdefault(str(number), tick)
        log(f"Q{number} at tick {tick}")

    def craft_for(self, number, item, total=1, meta=None):
        """Craft what a quest asks for, unless the quest is done already."""
        if str(number) not in self.notes.get("quests", {}):
            self.make(item, total, meta)
            self.quest(number)

    def pick_up(self):
        self.g.advance(12)

    # --- Work -----------------------------------------------------------------------------------------------

    def hit(self, item, total, tool=None, meta=None, limit=3000):
        """Hit the floor until there are `total` of the item."""
        hits = 0
        ticks = {None: 8, "minecraft:wooden_shovel": 8, "minecraft:wooden_pickaxe": 15,
                 "minecraft:stone_pickaxe": 12}.get(tool, 10)
        while self.count(item, meta) < total:
            self.care()
            assert hits < limit, f"no {item} after {hits} hits"
            if tool:
                if self.count(tool) == 0:
                    self.new_tool(tool)
                self.g.hold(item=tool)
                n = 10
            else:
                self.g.empty_hand()
                health = self.g.status()["health"]
                if health < 6:
                    self.g.advance(200)
                n = max(1, min(5, int(health) - 2))
            self.g.left_click(self.at(WALL), times=n, ticks=ticks)
            hits += n
            self.pick_up()
        return hits

    def care(self):
        """Eat before the hunger hurts, if there is something to eat."""
        s = self.g.status()
        if s["food"] <= 13 or s["health"] < 15 and s["food"] < 18:
            for item in ("minecraft:cooked_beef", BREAD, "minecraft:beetroot", "minecraft:apple"):
                if self.count(item):
                    self.g.hold(item=item)
                    self.g.use()
                    log(f"ate {item} at food {s['food']}, health {s['health']}: now {self.g.status()['food']}")
                    return

    def crops(self):
        """Pick ripe wheat and beetroot and plant again. Returns True if something is growing."""
        growing = False
        for c, seed in self.notes.get("fields", {}).items():
            cell = tuple(int(v) for v in c.split())
            now = self.block(cell)
            if now == "minecraft:air":
                if not self.fetch(seed, 1):
                    continue
                self.plant(seed, cell)
            elif self.ripe(cell):
                self.g.empty_hand()
                self.g.mine(self.at(cell))
                self.pick_up()
                if self.count(seed):
                    self.plant(seed, cell)
            growing = True
        return growing

    def ripe(self, cell):
        try:
            info = self.g.inspect(self.at(cell))
        except Refused:
            return False  # a tall crop stands in front of it
        return any(w in str(info.get("probe")) for w in ("Fully grown", "100%"))

    def bread(self, total):
        """Grow wheat in the fields until there are so many breads."""
        for _ in range(300):
            while self.count(WHEAT) >= 3 and self.count(BREAD) < total:
                self.make(BREAD, self.count(BREAD) + self.count(WHEAT) // 3)
            if self.count(BREAD) >= total:
                return
            assert self.crops(), "nothing to grow"
            self.grow()
        raise AssertionError("no bread")

    def metal(self, *wanted):
        """Have so many ingots in the inventory or chests: (grit, total). Hits the wall and smelts what is missing."""
        lack = {}
        for grit, total in wanted:
            n = total - self.fetch(*SMELTED[grit][:1], total, SMELTED[grit][1])
            if n > 0:
                lack[grit] = n
        self.tidy()
        for tool, kinds in ((STONE_PICK, (IRON, TIN, COPPER, LEAD, NICKEL)), (IRON_PICK, (GOLD, SILVER, URANIUM))):
            needs = {k: n - self.stored(*k) for k, n in lack.items() if k in kinds}
            if needs:
                self.gather(tool, needs)
        for (item, meta), n in lack.items():
            out, out_meta = SMELTED[(item, meta)]
            self.smelt(item, n, out, meta=meta, out_meta=out_meta)
        self.tidy()

    def gather(self, tool, needs, limit=1500):
        """Hit the floor with a pick until there is enough of everything in needs: {(item, meta): number}."""
        hits = 0
        while any(self.count(i, m) < n for (i, m), n in needs.items()):
            self.care()
            assert hits < limit, f"missing after {hits} hits: { {k: self.count(*k) for k in needs} }"
            if self.count(tool) == 0:
                self.new_tool(tool)
            self.g.hold(item=tool)
            hits += self.g.left_click(self.at(WALL), times=20, ticks=12 if tool == STONE_PICK else 10)["clicks"]
            self.pick_up()
        return hits

    def get(self, *wanted):
        """Fetch several things from the chest: (item, number) or (item, number, meta)."""
        for item, n, *meta in wanted:
            have = self.fetch(item, n, *meta)
            assert have >= n, f"only {have} of {n} {item} {meta}"

    def fuel(self, items):
        """Poop and wheat make a fuel for 32 items; planks are the second choice."""
        fuel = "contenttweaker:poopfuel"
        n = (items + 31) // 32
        if self.fetch(fuel, n) < n and self.fetch(POOP, n) and self.fetch(WHEAT, n):
            have = self.count(fuel)
            for _ in range(min(n - have, self.count(POOP), self.count(WHEAT))):
                self.make(fuel, self.count(fuel) + 1)
        if self.count(fuel) >= n:
            return fuel, n
        n = (items * 2 + 2) // 3
        self.planks(n)
        return "minecraft:planks", n

    def smelt(self, item, n, out, meta=None, out_meta=None):
        """Smelt n items in the furnace and wait for them, sneaking near the plants."""
        self.tidy()
        for start in range(0, n, 64):
            part = min(64, n - start)
            self.get((item, part, meta))
            fuel, pieces = self.fuel(part)
            window, _ = self.open(FURNACE)
            slots = [s["slot"] for s in window]
            for s in window:
                if "item" in s:
                    self.g.transfer(s["slot"])  # what an earlier batch left
            for what, m, to, left in ((item, meta, slots[0], part), (fuel, None, slots[1], pieces)):
                for s in self.g.window()["slots"]:
                    if left and s["section"] in ("hotbar", "main") and s.get("item") == what and m in (None, s["meta"]):
                        k = min(left, s["count"])
                        self.g.transfer(s["slot"], to=to, count=k)
                        left -= k
            self.g.close()
            before = self.count(out, out_meta)
            for _ in range(0, part * 200 + 20, 400):
                self.tend(400)
            window, _ = self.open(FURNACE)
            self.g.transfer(window[2]["slot"])
            self.g.close()
            got = self.count(out, out_meta) - before
            assert got >= part, f"{got} of {part} {out}"

    def tend(self, ticks):
        """Wait and use the time: crops, bonsais, food."""
        self.crops()
        self.care()
        self.grow(ticks)
        self.pick_up()

    def sticks(self, total):
        lack = total - self.fetch("minecraft:stick", total)
        if lack > 0:
            self.planks((lack + 3) // 4 * 2)
            self.make("minecraft:stick", total)

    def new_tool(self, tool, spare=False):
        """The last one is worn out: make another."""
        if self.fetch(tool, 1) and not spare:
            return
        if tool == STONE_PICK:
            self.cobble(3)
        if tool == IRON_PICK:
            self.fetch("minecraft:iron_ingot", 3)
        self.sticks(2)
        if tool in (WOOD_PICK, SHOVEL, HAMMER):
            self.planks(3)
        self.make(tool, self.count(tool) + 1)

    def cobble(self, total):
        if self.fetch("minecraft:cobblestone", total) < total:
            self.hit(PEBBLE, 4 * (total - self.count("minecraft:cobblestone")), WOOD_PICK, meta=0)
            self.make("minecraft:cobblestone", total)

    def hemp(self, total):
        """Grow hemp and pick it until there is enough fiber."""
        top = (HEMP[0], HEMP[1] + 1, HEMP[2])
        for _ in range(400):
            if self.count(FIBER, 4) >= total:
                return
            self.plant(HEMP_SEED, HEMP)
            if self.block(top) != "minecraft:air":
                self.take(top)
            self.tend(100)
        raise AssertionError("no fiber")

    def sieve(self, item, n, meta=None):
        """Sieve n blocks. The mesh must be in the sieve. The drops go into the chest on top of it, if it has room."""
        self.get((item, n, meta))
        for _ in range(n):
            self.g.hold(item=item, meta=meta)
            self.g.right_click(self.at(SIEVE))
            self.g.empty_hand()  # sneaking or a full hand would change the sieve instead of shaking it
            self.g.right_click(self.at(SIEVE), times=11, ticks=5)
        self.pick_up()

    def dust(self, item, total):
        """Blocks from cobblestone with the hammer, with the cobblestone they need."""
        lack = total - self.fetch(item, total)
        if lack > 0:
            self.tidy()
            self.cobble(lack)
            self.hammer(item, total)

    def water(self):
        """A bucket of water from seeds and saplings in the wooden crucible."""
        if self.fetch("minecraft:water_bucket", 1):
            return
        self.home()
        self.get(("minecraft:bucket", 1))
        solid, liquid = self.crucible()
        for item in ("minecraft:pumpkin_seeds", *(BONSAI.format(t) for t in ("acacia", "birch", "spruce", "darkoak", "oak")),
                     WHEAT_SEED, "minecraft:beetroot_seeds"):
            keep = 0 if "pumpkin" in item else 2
            while solid + liquid < 2000 and self.fetch(item, keep + 1) > keep:
                self.g.hold(item=item)
                before = self.count(item)
                self.g.right_click(self.at(CRUCIBLE))
                if self.count(item) == before:
                    break
                solid += 250
        assert solid + liquid >= 1000, "more seeds for the crucible"
        for _ in range(60):
            if self.crucible()[1] >= 1000:
                self.g.hold(item="minecraft:bucket")
                self.g.right_click(self.at(CRUCIBLE))
                assert self.count("minecraft:water_bucket"), self.g.inspect(self.at(CRUCIBLE))
                return
            self.tend(100)
        raise AssertionError(f"no water: {self.g.inspect(self.at(CRUCIBLE))}")

    def crucible(self):
        """What the tooltip of the crucible shows: solid and liquid in mB."""
        probe = self.g.inspect(self.at(CRUCIBLE))["probe"]
        return [int(next(p for p in probe if p.startswith(w)).split(":")[1]) for w in ("Solid", "Liquid")]

    def step_up(self):
        """Stand on the soil next to the hole: from there the hole is in sight."""
        self.g.move(self.at(OAK_A))

    def home(self):
        """Back to the working place of the room."""
        place = self.notes.get("stand") or self.notes["home"]
        for _ in range(4):
            at = self.g.status()["position"]
            if abs(at[0] - place[0] - 0.5) < 0.2 and abs(at[2] - place[2] - 0.5) < 0.2 and int(at[1]) == place[1]:
                return
            self.g.move(place)  # off the middle, the player is in the way of blocks

    def fluid(self):
        return self.block(HOLE)

    def flood(self):
        """Water into the hole in the corner. The cell next to it must be free to stand in."""
        if self.fluid() != "minecraft:water":
            self.water()
            self.step_up()
            self.g.hold(item="minecraft:water_bucket")
            self.g.right_click(self.at((HOLE[0], HOLE[1] - 1, HOLE[2])), face="up")
            self.g.advance(10)
            assert self.fluid() == "minecraft:water", f"the hole holds {self.fluid()}"

    def scoop(self):
        """Fill the empty bucket from the hole."""
        self.step_up()
        self.g.hold(item="minecraft:bucket")
        self.g.turn(pos=self.at(HOLE))
        self.g.use()

    def throw(self, item, out=None, total=1, meta=None, out_meta=None):
        """Throw one item into the fluid in the hole and wait for what comes out."""
        self.home()
        self.get((item, 1, meta))
        self.step_up()
        before = self.count(out, out_meta) if out else 0
        fluid = self.fluid()
        have = self.count(item, meta)

        def drop():
            slot = next(s["slot"] for s in self.g.inventory()["slots"] if s["item"] == item and meta in (None, s["meta"]))
            self.g.turn(pos=self.at(HOLE))
            self.g.drop(slot, 1)

        drop()
        for i in range(12):
            self.g.advance(20)
            if i < 5 and self.count(item, meta) == have and self.fluid() == fluid:
                # The game throws with some chance: it can stay on the edge of the hole, and the player picks it up again.
                log(f"{item} did not fall into the hole, once more")
                drop()
                continue
            if out is None and self.fluid() != fluid or out and self.count(out, out_meta) >= before + total:
                return
            if i == 5:
                self.g.move(self.at((HOLE[0], HOLE[1], HOLE[2])))  # wade in for what floats out of reach
        raise AssertionError(f"{item} in {self.fluid()} gave no {out}; lying here: {self.g.look(kind='items')['items']}")

    def sewage(self):
        """Poop in water."""
        self.tidy()
        if "sewage" not in self.fluid():
            self.home()
            self.fetch(POOP, 1)
            self.poop(1)
            self.flood()
            self.throw(POOP)
            assert "sewage" in self.fluid(), self.fluid()

    def rummage(self, wanted, limit=600, coarse=False):
        """Right click dirt with an empty hand until wanted() is true. The dirt becomes farmland: dig and repeat."""
        clicks = 0
        if self.block(WORK) == "minecraft:air":
            self.place("minecraft:dirt", WORK, meta=0)
        while not wanted():
            self.care()
            assert clicks < limit, f"not found after {clicks} clicks"
            for _ in range(40):
                clicks += 1
                self.g.empty_hand()
                if self.g.right_click(self.at(WORK), face="up", ticks=9)["block_now"] == "minecraft:farmland":
                    break
            self.take(WORK)
            coarse = coarse and self.count("minecraft:dirt", 1) > 0
            self.place("minecraft:dirt", WORK, meta=1 if coarse else 0)
        return clicks

    def farmland(self, cell):
        """Dirt that was rummaged until it is ready for planting."""
        if self.block(cell) == "minecraft:air":
            self.fetch("minecraft:dirt", 1, 0)
            self.place("minecraft:dirt", cell, meta=0)
        for _ in range(80):
            self.g.empty_hand()  # what falls out may land in the hand
            if self.g.right_click(self.at(cell), face="up", ticks=9)["block_now"] == "minecraft:farmland":
                return
        raise AssertionError("no farmland")

    def plant(self, item, cell):
        if self.block(cell) != "minecraft:air":
            return
        soil = (cell[0], cell[1] - 1, cell[2])
        for _ in range(4):
            if self.block(soil) != "minecraft:farmland":
                self.farmland(soil)
            try:
                return self.place(item, cell, meta=None)
            except AssertionError:
                # Dry farmland without a crop can turn back into dirt at any tick, also just before the click.
                if self.block(soil) == "minecraft:farmland":
                    raise
                log(f"the farmland at {soil} dried out before {item} was planted")
        raise AssertionError(f"the farmland at {soil} dried out four times")

    def grow(self, ticks=200):
        self.g.sneak()
        self.g.advance(ticks)
        self.g.sneak(False)

    def hammer(self, item, total):
        """Cobblestone to gravel to sand to dust, one block at a time with the hammer."""
        source = {"minecraft:gravel": "minecraft:cobblestone", "minecraft:sand": "minecraft:gravel",
                  "exnihilocreatio:block_dust": "minecraft:sand"}[item]
        while self.count(item) < total:
            if source != "minecraft:cobblestone" and self.count(source) == 0:
                self.hammer(source, 1)
            if source == "minecraft:cobblestone":
                self.cobble(1)
            else:
                self.fetch(source, 1)
            self.home()
            if self.block(WORK) != "minecraft:air":
                self.take(WORK)
            if self.count(HAMMER) == 0:
                self.new_tool(HAMMER)
                self.home()
            self.place(source, WORK)
            self.take(WORK, HAMMER)

    # --- Chests and machines --------------------------------------------------------------------------------

    def open(self, cell):
        """Open a block and return its window: slots of the block, slots of the player."""
        self.free_hand()
        out = self.g.right_click(self.at(cell))
        assert "window" in out, f"no window at {cell}: {out}"
        w = self.g.window()["slots"]
        return [s for s in w if s["section"] == "window"], [s for s in w if s["section"] in ("hotbar", "main")]

    def second_chest(self):
        """In place of the hemp, when that is done."""
        if len(self.notes["chest"]) == 1:
            self.planks(8)
            self.make("minecraft:chest")
            self.notes.get("fields", {}).pop(" ".join(map(str, HEMP)), None)
            if self.block(HEMP) != "minecraft:air":
                self.take(HEMP)
            self.place("minecraft:chest", HEMP)
            self.notes["chest"].append(HEMP)

    def leave(self):
        self.g.hold(item=PSD)
        self.g.use()
        assert self.g.status()["dimension"] == 0, "still inside"

    def enter(self):
        self.g.hold(item=PSD)
        self.g.right_click(self.notes["entrance"])
        assert self.g.status()["dimension"] == 144, "still outside"
        self.home()

    def dump(self):
        """Throw what is too much out of the machine, into the bedrock hole. Keeps one stack of what is useful."""
        spare = {GRAVELDUST, DUST, WHEAT_SEED, HEMP_SEED, BONSAI.format("oak"), POOP, PEBBLE}
        junk = {"exnihilocreatio:item_material", "minecraft:pumpkin_seeds", BOOK,
                *(BONSAI.format(t) for t in ("acacia", "birch", "spruce", "darkoak")),
                *(SEED.format(t) for t in ("oak", "acacia", "birch", "spruce", "darkoak"))}
        for cell in map(tuple, self.notes["chest"]):
            kept = set()
            for s in self.open(cell)[0]:
                if s.get("item") in junk or s.get("item") in kept:
                    try:
                        self.g.transfer(s["slot"])
                    except Refused:
                        break
                elif s.get("item") in spare and s["item"] != PEBBLE:
                    kept.add(s["item"])
            self.g.close()
        self.leave()
        kept, thrown = set(), 0
        for s in self.g.inventory()["slots"]:
            key = s["item"], s["meta"]
            if s["item"] in junk or key in kept:
                self.g.drop(s["slot"])  # whole stacks: that is quick enough to be gone before they can be picked up
                thrown += 1
            elif s["item"] in spare:
                kept.add(key)
        self.enter()
        log(f"threw {thrown} stacks into the bedrock hole")

    def strongbox(self):
        """The tin box of an earlier quest takes the place of the barrel."""
        if list(BARREL) not in [list(c) for c in self.notes["chest"]]:
            self.get(("thermalexpansion:strongbox", 1))
            self.take(BARREL)
            self.place("thermalexpansion:strongbox", BARREL)
            self.notes["chest"].append(BARREL)

    def more_boxes(self):
        """Two more tin boxes under the ceiling."""
        for cell in ((0, 2, 1), (1, 2, 0)):
            if list(cell) not in [list(c) for c in self.notes["chest"]]:
                self.metal((TIN, 4))
                self.get((TIN_INGOT[0], 4, 129))
                self.planks(8)
                self.make("minecraft:chest")
                self.make("thermalexpansion:strongbox")
                self.place("thermalexpansion:strongbox", cell)
                self.notes["chest"].append(cell)

    def tidy(self):
        """Before a longer job: room in the inventory."""
        if self.g.inventory()["free_slots"] < 8:
            self.home()
            self.stow()

    def compress(self):
        """Pebbles to stone: less room."""
        for pebble, item, meta in ((0, "minecraft:cobblestone", 0), (1, "minecraft:stone", 1),
                                   (2, "minecraft:stone", 3), (3, "minecraft:stone", 5)):
            n = self.count(PEBBLE, pebble) // 4
            if n:
                try:
                    self.make(item, self.count(item, meta) + n, meta)
                except Refused as e:
                    log(f"no {item} from pebbles: {e}")

    def stow(self, keep=(), again=False):
        """Put everything into the chests, except tools, dirt, food and what is named in keep."""
        keep = {PSD, SHOVEL, HAMMER, WOOD_PICK, STONE_PICK, IRON_PICK, "minecraft:dirt", "minecraft:bread",
                "minecraft:torch", "minecraft:cooked_beef", *keep}
        self.compress()
        free = 0
        for cell in map(tuple, self.notes["chest"]):
            _, mine = self.open(cell)
            for s in mine:
                if s["item"] not in keep:
                    try:
                        self.g.transfer(s["slot"])
                    except Refused:
                        pass  # full
            free += sum(1 for s in self.g.window()["slots"] if s["section"] == "window" and "item" not in s)
            self.g.close()
        if free < 6 and not again:
            self.dump()
            self.stow(keep, True)

    def stored(self, item, meta=None):
        n = 0
        for cell in self.notes.get("chest", []):
            for s in self.open(cell)[0]:
                if s.get("item") == item and meta in (None, s["meta"]):
                    n += s["count"]
            self.g.close()
        return n

    def fetch(self, item, total=1, meta=None):
        """Have at least `total` of an item in the inventory, from the chests if needed. Returns what there is."""
        for cell in self.notes.get("chest", []):
            lack = total - self.count(item, meta)
            if lack <= 0:
                break
            try:
                inside = self.open(tuple(cell))[0]
            except Refused:
                continue  # out of sight from the side of the compactor
            for s in inside:
                if lack > 0 and s.get("item") == item and meta in (None, s["meta"]):
                    self.g.transfer(s["slot"])
                    lack -= s["count"]
            self.g.close()
        return self.count(item, meta)

    def bonsais(self):
        return [c for c in (OAK_A, OAK_B) if self.block(c) != "minecraft:air"]

    def cuttings(self, total):
        """Grow the bonsais by sneaking and pick them. A picked bonsai stays."""
        for _ in range(200):
            if self.count(CUTTING) >= total:
                return
            self.tend(200)
            for c in self.bonsais():
                if self.ripe(c):
                    self.g.empty_hand()
                    self.g.right_click(self.at(c))
            self.pick_up()
        raise AssertionError("the bonsais give no cuttings")

    def poop(self, total):
        """It falls now and then while the player sneaks near plants."""
        self.fetch(POOP, total)
        for _ in range(200):
            if self.count(POOP) >= total:
                return
            self.grow()
            self.pick_up()
        raise AssertionError("no poop")

    def planks(self, total):
        have = self.fetch("minecraft:planks", total)
        self.fetch("minecraft:stick", 8)
        if have < total:
            need = (total - have + 3) // 4 * 4
            self.cuttings(need)
            self.make("minecraft:planks", have + need)


# --- Stages ---------------------------------------------------------------------------------------------------

def hands(r):
    """From the bedrock hole to the first bonsais."""
    g = r.g
    g.quest_check(142)
    g.quest_claim(142)
    r.quest(142)
    machine = next(b for b in g.look()["blocks"] if b["id"] == "compactmachines3:machine")
    r.notes["entrance"] = machine["pos"]
    g.hold(item=PSD)
    g.right_click(machine["pos"])
    s = g.status()
    assert s["dimension"] == 144, s
    r.notes["home"] = s["block"]
    log(f"in the room at {s['block']}")
    r.quest(68)
    g.quest_check(159)
    r.quest(159)
    r.hit(DUST, 4)
    r.quest(13)
    r.make("minecraft:dirt")
    r.quest(20)
    r.hit(DUST, 8)
    r.make("minecraft:dirt", 3)
    n = r.rummage(lambda: r.count(BONSAI.format("oak")) >= 1)
    log(f"an oak sapling after {n} clicks")
    r.quest(32)
    r.plant(BONSAI.format("oak"), OAK_A)


def wood(r):
    """Bonsai planks, the crafting station and the wooden things."""
    g = r.g
    if "bench" not in r.notes:
        r.planks(4)
        r.make("minecraft:crafting_table")
        r.craft_for(9, "craftingstation:crafting_station")
    if r.block(WORK) != "minecraft:air":
        r.take(WORK)
    r.place("craftingstation:crafting_station", BENCH)
    r.notes["bench"] = BENCH
    r.poop(1)
    r.quest(29)
    r.planks(6)
    r.make("minecraft:stick", 4)
    r.craft_for(154, SHOVEL)
    r.hit(DUST, 20, SHOVEL)
    r.make(BOOK, 5)
    r.quest(137)
    r.make("minecraft:dirt", 6)
    n = r.rummage(lambda: r.count(BONSAI.format("oak")) and r.count(WHEAT_SEED) >= 2)
    log(f"wheat seeds and a second oak after {n} clicks")
    r.take(WORK)
    r.plant(BONSAI.format("oak"), OAK_B)
    r.notes["fields"] = {" ".join(map(str, c)): WHEAT_SEED for c in (CROP, HEMP)}
    r.crops()
    r.craft_for(8, WOOD_PICK)
    r.hit(PEBBLE, 24, WOOD_PICK, meta=0)
    r.make("minecraft:cobblestone", 6)
    r.quest(25)
    r.planks(8)
    r.make("minecraft:stick", 6)
    r.craft_for(22, HAMMER)
    r.craft_for(28, STONE_PICK)
    r.hammer("minecraft:gravel", 1)
    r.hammer("minecraft:sand", 1)
    r.hammer("exnihilocreatio:block_dust", 1)
    r.quest(21)


def workshop(r):
    """Sieve, crucible, barrel, chest and furnace on their places."""
    g = r.g
    r.planks(4 + 4 + 6 + 3 + 4)
    r.make("minecraft:wooden_slab", 3)
    r.make("minecraft:stick", 4)
    r.craft_for(77, "exnihilocreatio:block_sieve")
    r.craft_for(27, "exnihilocreatio:block_crucible_wood")
    r.craft_for(12, "exnihilocreatio:block_barrel0")
    r.place("exnihilocreatio:block_sieve", SIEVE)
    r.place("exnihilocreatio:block_crucible_wood", CRUCIBLE)
    r.place("exnihilocreatio:block_barrel0", BARREL)
    r.planks(8)
    r.make("minecraft:chest")
    r.place("minecraft:chest", CHEST)
    r.notes["chest"] = [CHEST]
    r.hit(PEBBLE, 32, WOOD_PICK, meta=0)
    r.make("minecraft:cobblestone", 8)
    r.make("minecraft:furnace")
    r.place("minecraft:furnace", FURNACE)
    r.stow()


def fields(r):
    """Hemp for string, wheat for bread, beetroot and sugar cane from coarse dirt."""
    r.get((BREAD, 0))
    r.bread(3)
    n = r.rummage(lambda: r.count(HEMP_SEED) >= 1 or "72" in r.notes["quests"])
    log(f"hemp seed after {n} clicks")
    r.quest(72)
    if r.notes["fields"].pop(" ".join(map(str, HEMP)), None) and r.block(HEMP) != "minecraft:air":
        r.take(HEMP)
    r.plant(HEMP_SEED, HEMP)
    r.fetch(POOP, 1)
    r.poop(1)
    if r.count(WHEAT) == 0:
        while r.count(WHEAT) == 0:
            r.tend(200)
    r.craft_for(30, "contenttweaker:poopfuel")
    r.hemp(1)
    r.quest(71)
    r.hemp(3)
    r.craft_for(78, "minecraft:string")
    n = 0

    def found():
        return r.count("minecraft:beetroot_seeds") and r.count("exnihilocreatio:item_seed_sugarcane")

    while not found():
        assert n < 3000, f"no beetroot and sugar cane seeds after {n} clicks"
        r.bread(4)
        r.hit(GRAVELDUST, 8, SHOVEL)
        r.hit(DUST, 8, SHOVEL)
        r.make("minecraft:gravel", 2)
        r.make("minecraft:dirt", r.count("minecraft:dirt", 0) + 2, meta=0)
        r.make("minecraft:dirt", 4, meta=1)
        n += r.rummage(lambda: found() or r.count("minecraft:dirt", 1) == 0, coarse=True)
        r.take(WORK)
    log(f"beetroot and sugar cane seeds after {n} clicks")
    r.quest(53)
    r.stow()


GRIT, INGOT = "immersiveengineering:metal", "immersiveengineering:metal"
IRON, COPPER, LEAD, NICKEL, SILVER, GOLD, URANIUM = [(GRIT, m) for m in (18, 9, 11, 13, 12, 19, 14)]
TIN, REDSTONE = ("nuclearcraft:dust", 1), ("minecraft:redstone", 0)
IRON_INGOT, GOLD_INGOT, TIN_INGOT = "minecraft:iron_ingot", "minecraft:gold_ingot", ("thermalfoundation:material", 129)
SMELTED = {IRON: (IRON_INGOT, 0), GOLD: (GOLD_INGOT, 0), TIN: TIN_INGOT, COPPER: (INGOT, 0), LEAD: (INGOT, 2),
           NICKEL: (INGOT, 4), SILVER: (INGOT, 3), URANIUM: (INGOT, 5)}
MESH, SULFUR = "exnihilocreatio:item_mesh", ("thermalfoundation:material", 771)
SEED = "exnihilocreatio:item_seed_{}"


def mesh(r):
    """27 fibers for the string mesh, then sulfur and bone meal from dust."""
    r.bread(6)
    r.care()
    g = r.g
    if "70" not in r.notes["quests"]:
        r.fetch(FIBER, 27, 4)
        r.hemp(27)
        r.make("minecraft:string", 9)
        r.craft_for(70, MESH, meta=1)
        g.hold(item=MESH, meta=1)
        g.right_click(r.at(SIEVE))
        assert r.count(MESH, 1) == 0, "the mesh is not in the sieve"
    for _ in range(30):
        # What falls from the sieve goes into the chest above it while that has room.
        if r.fetch(SULFUR[0], 1, SULFUR[1]) and r.fetch("minecraft:dye", 1, 15):
            break
        r.dust("exnihilocreatio:block_dust", 4)
        r.sieve("exnihilocreatio:block_dust", 4)
    r.quest(69)
    r.second_chest()
    r.stow()


def iron(r):
    """The stone pick, the furnace and the first iron things."""
    r.bread(6)
    r.care()
    r.gather(STONE_PICK, {IRON: 5, TIN: 1})
    r.smelt(IRON[0], 5, IRON_INGOT, meta=IRON[1])
    r.quest(17)
    r.sticks(2)
    r.craft_for(33, IRON_PICK)
    r.gather(STONE_PICK, {IRON: 40, TIN: 24, COPPER: 24, LEAD: 8, NICKEL: 8})
    r.smelt(IRON[0], 40, IRON_INGOT, meta=IRON[1])
    r.smelt(TIN[0], 24, TIN_INGOT[0], meta=1, out_meta=129)
    r.smelt(COPPER[0], 24, INGOT, meta=9, out_meta=0)
    r.smelt(LEAD[0], 8, INGOT, meta=11, out_meta=2)
    r.stow()


def goods(r):
    """Tools and boxes from iron, tin and copper."""
    r.bread(6)
    r.care()
    r.get((IRON_INGOT, 25), (TIN_INGOT[0], 8, 129), (INGOT, 4, 0))
    r.sticks(4)
    r.planks(24)
    r.craft_for(205, "exnihilocreatio:hammer_iron")
    r.craft_for(26, "thermalfoundation:wrench")
    r.make("minecraft:chest", 2)
    r.craft_for(16, "minecraft:hopper")
    r.craft_for(207, "thermalexpansion:strongbox")
    r.make("minecraft:bucket", 2)
    r.craft_for(141, "thermalcultivation:watering_can")
    r.gather(IRON_PICK, {REDSTONE: 3})
    r.planks(8)
    r.make("minecraft:chest")
    r.make("thermalfoundation:material", 1, 512)
    r.craft_for(158, "thermalexpansion:cache")
    r.stow()


def dirt(r):
    """Sieve dirt: it gives seeds of everything."""
    r.bread(6)
    r.care()
    seeds = [SEED.format(k) for k in ("jungle", "carrot", "potato", "cactus")] + ["minecraft:pumpkin_seeds"]
    for _ in range(40):
        if all(r.fetch(k, 1) for k in (*seeds, SEED.format("sugarcane"))):
            break
        r.hit(DUST, 32, SHOVEL)
        r.make("minecraft:dirt", 8, meta=0)
        r.sieve("minecraft:dirt", 8, meta=0)
        r.make("minecraft:cobblestone", r.count("minecraft:cobblestone") + r.count(PEBBLE, 0) // 4)
    log({k: r.count(k) for k in seeds})
    r.stow()


def water(r):
    """Water from the crucible: clay, dyes, a jungle tree and sugar cane."""
    r.bread(6)
    r.care()
    g = r.g
    if "19" not in r.notes["quests"]:
        r.water()
        r.quest(19)
    if "48" not in r.notes["quests"]:
        for n in range(3):
            r.home()
            r.water()
            r.dust("exnihilocreatio:block_dust", 1)
            g.hold(item="minecraft:water_bucket")
            g.right_click(r.at(BARREL))
            g.hold(item="exnihilocreatio:block_dust")
            g.right_click(r.at(BARREL))
            g.advance(40)
            g.empty_hand()
            g.right_click(r.at(BARREL))
            r.pick_up()
            assert r.count("minecraft:clay") == n + 1, r.g.inspect(r.at(BARREL))
        r.quest(18)
        r.make("minecraft:clay_ball", 12)
        r.smelt("minecraft:clay_ball", 12, "minecraft:brick")
        r.quest(48)
    # The bonsai next to the hole makes room for sugar cane on plain dirt.
    if r.block(OAK_A) != "minecraft:air":
        r.take(OAK_A)
    soil = (OAK_A[0], 0, OAK_A[2])
    if r.block(soil) != "minecraft:dirt":
        r.take(soil)
        r.place("minecraft:dirt", soil, meta=0)
    if r.block(HOLE) not in ("minecraft:air", "minecraft:water"):
        r.step_up()
        r.take(HOLE)
    r.flood()
    if "218" not in r.notes["quests"]:
        r.throw(SULFUR[0], "thermalfoundation:dye", meta=SULFUR[1], out_meta=11)
        r.quest(218)
    jungle = BONSAI.format("jungle")
    r.home()
    if not r.fetch(jungle):
        n = 0
        r.bread(4)
        while not r.count(jungle):  # one click in 200 gives it
            r.stow()
            if r.count("minecraft:dirt", 0) < 1:
                r.dust(DUST, 4)
                r.make("minecraft:dirt", 1, meta=0)
            n += r.rummage(lambda: r.count(jungle) or r.g.inventory()["free_slots"] < 4, limit=2000)
        log(f"a jungle sapling after {n} clicks")
        r.take(WORK)
        r.stow(keep=[jungle])
    r.throw(jungle, "minecraft:sapling", out_meta=3)
    r.quest(100)
    r.home()
    r.stow()


def cane(r):
    """Sugar cane next to the water, glass, cocoa from sand, and food crops."""
    if r.block(WORK) != "minecraft:air":
        r.take(WORK)
    r.bread(6)
    r.care()
    g = r.g
    r.flood()  # the sapling drank it
    r.home()
    if r.block(OAK_A) != "minecraft:reeds":
        r.get((SEED.format("sugarcane"), 1))
        r.place(SEED.format("sugarcane"), OAK_A)
    top = (OAK_A[0], 2, OAK_A[2])
    while r.count("minecraft:reeds") < 6:
        r.tend(400)
        if r.block(top) == "minecraft:reeds":
            r.take(top)
    r.make("minecraft:paper", 6)
    r.poop(1)
    r.sticks(1)
    r.planks(2)
    r.make("minecraft:wooden_pressure_plate")
    r.craft_for(176, "clipboard:clipboard")
    r.dust("minecraft:sand", 16)
    r.smelt("minecraft:sand", 16, "minecraft:glass")
    r.craft_for(31, "minecraft:glass_pane", 16)
    r.stow()
    for seed, crop, quest in ((("minecraft:beetroot_seeds"), "minecraft:beetroot", 127),
                              (SEED.format("potato"), "minecraft:potato", None)):
        spot = " ".join(map(str, CROP))
        r.notes["fields"] = {}
        if r.block(CROP) != "minecraft:air":
            r.take(CROP)
        r.get((seed, 1))
        r.plant(seed, CROP)
        for _ in range(60):
            if r.ripe(CROP):
                break
            r.tend(200)
        r.take(CROP)
        assert r.count(crop), f"no {crop}"
        if quest:
            r.quest(quest)
        r.notes["fields"] = {spot: WHEAT_SEED}
    for _ in range(40):
        if r.fetch("minecraft:dye", 1, 3):
            break
        r.dust("minecraft:sand", 8)
        r.sieve("minecraft:sand", 8)
    r.quest(99)
    r.stow()


def stench(r):
    """Sewage: prestoff, leather, niter and treated wood."""
    if r.block(WORK) != "minecraft:air":
        r.take(WORK)
    r.bread(6)
    r.care()
    g = r.g
    r.home()
    r.stow()
    r.strongbox()
    r.stow()
    if r.block(OAK_A) != "minecraft:air":
        r.take(OAK_A)
    for n in range(0 if "43" in r.notes["quests"] else 3):
        r.sewage()
        r.throw("minecraft:paper", "contenttweaker:prestoff")
    r.quest(43)
    r.craft_for(42, "minecraft:leather")
    for n in range(0 if "80" in r.notes["quests"] else 2):
        r.sewage()
        r.get(("minecraft:bucket", 1))
        r.scoop()
        r.quest(67)
        r.home()
        r.planks(8)
        r.make("immersiveengineering:treated_wood", 8 * (n + 1), 0)
    if "80" not in r.notes["quests"]:
        r.make("immersiveengineering:material", 2, 0)
        r.make("immersiveengineering:wooden_decoration", 1, 0)
        r.planks(4)
        r.make("minecraft:crafting_table")
    r.craft_for(80, "immersiveengineering:wooden_device0", meta=2)
    while r.count("thermalfoundation:material", 772) < 8:
        r.home()
        r.dust("exnihilocreatio:block_dust", 1)
        r.sewage()
        r.throw("exnihilocreatio:block_dust", "thermalfoundation:material", total=2, out_meta=772)
    r.quest(89)
    r.home()
    r.stow()


def metals(r):
    """The big harvest with stone and iron picks, and what can be made before the compactor."""
    if r.block(WORK) != "minecraft:air":
        r.take(WORK)
    r.bread(6)
    r.care()
    if "15" not in r.notes["quests"]:
        r.gather(IRON_PICK, {URANIUM: 9, REDSTONE: 14, GOLD: 3})
        r.smelt(URANIUM[0], 9, INGOT, meta=URANIUM[1], out_meta=5)
        r.make("immersiveengineering:storage", 1, 5)
        r.quest(15, choice=1)  # radaway_slow, which a later quest asks for
    if "14" not in r.notes["quests"]:
        r.cobble(4)
        r.get((INGOT, 4, 2), (REDSTONE[0], 1))
        r.craft_for(14, "nuclearcraft:decay_generator")
    r.stow()
    r.metal((IRON, 62), (TIN, 16), (COPPER, 16), (GOLD, 2))


def boxes(r):
    """Fabricator, augment, vacuumulator, squeezer and stone barrel."""
    r.stow()
    r.get((IRON_INGOT, 30), (TIN_INGOT[0], 16, 129), (INGOT, 12, 0), ("minecraft:glass", 9), (GOLD_INGOT, 1),
          ("minecraft:redstone", 6))
    r.make("thermalfoundation:material", 1, 257)
    r.make("thermalexpansion:frame", 1, 0)
    r.make("thermalfoundation:material", 2, 256)
    r.make("thermalfoundation:material", 1, 513)
    r.planks(4)
    r.make("minecraft:crafting_table")
    r.craft_for(49, "thermalexpansion:machine", meta=11)
    r.make("thermalfoundation:material", 1, 257)
    r.make("thermalfoundation:material", 2, 512)
    r.craft_for(151, "thermalexpansion:augment", meta=432)
    r.make("thermalfoundation:material", 1, 256)
    r.make("thermalexpansion:frame", 1, 64)
    r.make("thermalfoundation:material", 2, 24)
    r.fetch("minecraft:hopper", 1)
    r.craft_for(152, "thermalexpansion:device", meta=12)
    r.sticks(4)
    r.planks(2)
    r.make("minecraft:iron_block")
    r.craft_for(88, "integrateddynamics:squeezer")
    r.g.quest_check(136)
    r.quest(136)
    r.stow()
    r.cobble(15)
    r.smelt("minecraft:cobblestone", 15, "minecraft:stone", out_meta=0)
    r.make("minecraft:stone_slab", 1, 0)
    r.fetch("minecraft:stone", 6, 1)
    r.craft_for(86, "exnihilocreatio:block_barrel1")
    r.stow()


CASING, MODULARIUM = "modularmachinery:blockcasing", "modularmachinery:itemmodularium"
PARTS = [("minecraft:brick_block", 3, 0), ("modularmachinery:blockcontroller", 1, 0),
         ("modularmachinery:blockoutputbus", 1, 0), ("modularmachinery:blockinputbus", 1, 0),
         ("modularmachinery:blockenergyinputhatch", 1, 0), ("minecraft:glass_pane", 1, 0), ("minecraft:hopper", 1, 0),
         ("uppers:upper", 1, 0), ("minecraft:stone_slab", 2, 5)]


def modularium(r):
    """48 modularium: 16 for eight casings, 32 for eight walls."""
    r.bread(8)
    r.care()
    if r.block(OAK_A) == "minecraft:air":
        r.get((BONSAI.format("oak"), 1))
        r.plant(BONSAI.format("oak"), OAK_A)
        r.home()
    r.stow()
    r.more_boxes()
    while r.fetch(MODULARIUM, 48) < 48:
        r.tidy()
        n = min(16, 48 - r.count(MODULARIUM))
        for tool, needs in ((STONE_PICK, {IRON: 4 * n}), (IRON_PICK, {URANIUM: 4 * n, REDSTONE: n})):
            r.stow()
            r.gather(tool, {k: v - r.stored(*k) for k, v in needs.items()})
        r.stow()
        r.get((IRON[0], 4 * n, IRON[1]), (URANIUM[0], 4 * n, URANIUM[1]), (REDSTONE[0], n))
        r.make("contenttweaker:modulariumblend", n)
        r.smelt("contenttweaker:modulariumblend", n, MODULARIUM)
    r.stow()


def parts(r):
    """Everything for the small compactor, and the auto clicker."""
    r.bread(8)
    r.care()
    r.fetch("minecraft:redstone", 60)
    r.gather(IRON_PICK, {REDSTONE: 60})
    r.metal((IRON, 24), (COPPER, 4), (GOLD, 1))
    if "24" not in r.notes["quests"]:
        r.cobble(14)
        r.smelt("minecraft:cobblestone", 14, "minecraft:stone", out_meta=0)
        r.make("minecraft:stonebrick", 4)
        r.make("minecraft:stone_slab", 6, 5)
        r.stow()
        r.get((MODULARIUM, 16), ("minecraft:redstone", 45))
        r.make("minecraft:redstone_block", 5)
        r.make(CASING, 8)
        r.get(("minecraft:stone", 7, 1), ("minecraft:redstone", 1))
        r.craft_for(24, "clickmachine:auto_clicker")
        r.stow()
    if r.fetch("minecraft:stone", 6, 0) < 6:
        r.cobble(6)
        r.smelt("minecraft:cobblestone", 6, "minecraft:stone", out_meta=0)
        r.stow()

    def have(item, total=1, meta=0, **ingredients):
        """Take it from a box, or craft it."""
        if r.fetch(item, total, meta) < total:
            r.get(*ingredients.get("of", ()))
            r.make(item, total, meta)

    dust, iron_ = "minecraft:redstone", IRON_INGOT
    have("minecraft:brick_block", 3, of=[("minecraft:brick", 12)])
    if r.fetch("modularmachinery:blockcontroller") < 1:
        have("nuclearcraft:part", 2, 4, of=[(INGOT, 4, 0), (iron_, 2)])
        have("thermalfoundation:material", 1, 513, of=[(GOLD_INGOT, 1), (dust, 2)])
        have("modularmachinery:blockcontroller", of=[(CASING, 1), (dust, 2)])
    if r.fetch("modularmachinery:blockenergyinputhatch") < 1:
        r.sticks(4)
        have("minecraft:redstone_torch", 4, of=[(dust, 4)])
        have("minecraft:repeater", 2, of=[("minecraft:stone", 6, 0), (dust, 2)])
        have("modularmachinery:blockenergyinputhatch", of=[(CASING, 1), (dust, 3), ("minecraft:redstone_block", 1)])
    for bus in ("modularmachinery:blockoutputbus", "modularmachinery:blockinputbus", "uppers:upper", "minecraft:hopper"):
        if r.fetch(bus) < 1 or bus == "minecraft:hopper" and r.count(bus) < 1:
            for box in range(1 if bus == "minecraft:hopper" else 2):
                r.planks(8)
                r.make("minecraft:chest", box + 1)
            have("minecraft:hopper", of=[(iron_, 5)])
            if "bus" in bus:
                r.get((CASING, 1))
            r.make(bus)
    r.get(*PARTS)
    r.quest(23)
    r.stow()


BOX = "thermalexpansion:strongbox"
SIDE, SIDE_UP = (1, 0, 0), (1, 1, 0)
# The compactor stands in the corner north-west of the middle and looks east.
CONTROLLER, OUTPUT, INPUT, HATCH, FUNNEL, LIFT = (0, 0, 0), (0, 1, 0), (0, 2, 0), (0, 0, -1), (0, 1, -1), (0, 2, -1)
PANE, BRICKS, SLABS = (-1, 1, 0), [(-1, 0, 0), (-1, 0, -1), (-1, 1, -1)], [(-1, 2, 0), (-1, 2, -1)]
GENERATOR = HOLE


def clear(r):
    """Room for the compactor: move the store to the south wall, dig up the fields."""
    r.home()
    r.stow()
    lacking = [c for c in ((0, 1, 1), (0, 0, 1)) if r.block(c) != BOX]
    if lacking:
        r.metal((TIN, 4 * len(lacking)))
        for n, cell in enumerate(lacking):
            r.get((TIN_INGOT[0], 4, 129))
            r.planks(8)
            r.make("minecraft:chest")
            r.make(BOX)
            r.place(BOX, cell)
            r.notes["chest"].append(cell)
    for cell in (SIDE_UP, (1, 2, 0)):
        r.notes["chest"] = [c for c in r.notes["chest"] if tuple(c) != cell]
        while r.block(cell) != "minecraft:air":
            moved = left = 0
            for s in r.open(cell)[0]:
                if "item" in s:
                    try:
                        r.g.transfer(s["slot"])
                        moved += 1
                    except Refused:
                        left += 1
            r.g.close()
            r.stow()
            assert moved or not left, "no room left to move the store"
            if not left:
                r.take(cell)
    r.notes["fields"] = {}
    if r.block(OAK_A) != "minecraft:air":
        r.take(OAK_A)
    if r.fluid() != "minecraft:air":
        r.get(("minecraft:bucket", 1))
        r.scoop()
        r.home()
    for n in range(2 - r.count(IRON_PICK)):
        r.new_tool(IRON_PICK, spare=True)
    for cell in (CROP, OAK_B, SIDE, (0, 0, -1), (-1, 0, 0), (-1, 0, -1)):
        if r.block(cell) != "minecraft:air":
            r.take(cell)
    r.pick_up()
    r.stow()


def compactor(r):
    """Build it, feed it with 32 modularium, take out eight walls."""
    g = r.g
    standing = {b["id"] for b in g.look(radius=3, kind="all")["blocks"]}  # after a stop part of it is there
    r.get(*[p for p in PARTS if p[0] not in standing and p[0] != "minecraft:stone_slab"], ("minecraft:stone_slab", 1, 5))
    r.get(*[p for p in ((MODULARIUM, 32), ("nuclearcraft:decay_generator", 1), ("immersiveengineering:storage", 1, 5))
            if p[0] not in standing and (p[0] != MODULARIUM or PARTS[3][0] not in standing)])
    r.notes["stand"] = r.at(SIDE)
    r.home()
    down, south, west = (0, -1, 0), (0, 0, 1), (-1, 0, 0)
    if "modularmachinery:blockcontroller" not in standing:
        for cell in BRICKS:
            r.place("minecraft:brick_block", cell, on=down)
        r.place("minecraft:glass_pane", PANE, on=down)
        for cell in SLABS:
            r.place("minecraft:stone_slab", cell, on=west, meta=5, hit=[1.0, 0.45, 0.5])
    r.place("modularmachinery:blockenergyinputhatch", HATCH, on=down)
    r.place("modularmachinery:blockcontroller", CONTROLLER, on=down)
    r.place("modularmachinery:blockoutputbus", OUTPUT, on=down, sneak=True)
    r.place("modularmachinery:blockinputbus", INPUT, on=(0, 1, 0))
    if r.block(GENERATOR) == "minecraft:air":
        r.notes["stand"] = r.at(GENERATOR)
        r.home()
    r.place("minecraft:hopper", FUNNEL, on=south, sneak=True)
    r.place("uppers:upper", LIFT, on=south, sneak=True)
    r.notes["stand"] = r.at(SIDE)
    r.home()
    r.place("nuclearcraft:decay_generator", GENERATOR, on=down)
    r.place("immersiveengineering:storage", (1, 1, -1), on=down, meta=5)
    # One uranium block gives 80 RF every 20 ticks and a wall takes 16 RF each tick for 180 ticks. The machine starts as
    # soon as there is power, even without modularium, and loses its progress when the power runs out. So the
    # controller is taken away until generator and hatch are full. (A redstone signal here would stop the generator too.)
    window, mine = r.open(INPUT)
    for s in mine:
        if s["item"] == MODULARIUM:
            g.transfer(s["slot"])
    g.close()
    for _ in range(14):
        if r.count("compactmachines3:wallbreakable") >= 8:
            break
        r.take(CONTROLLER, IRON_PICK)
        for _ in range(60):
            if g.inspect(r.at(GENERATOR))["energy"].startswith("1600/"):
                break
            g.advance(40)
        else:
            raise AssertionError("the generator does not fill up")
        r.place("modularmachinery:blockcontroller", CONTROLLER, on=down)
        g.advance(240)
        for s in r.open(OUTPUT)[0]:
            if "item" in s:
                g.transfer(s["slot"])
        g.close()
    log(f"walls: {r.count('compactmachines3:wallbreakable')}")
    assert r.count("compactmachines3:wallbreakable") >= 8, r.count("compactmachines3:wallbreakable")
    r.quest(11)
    r.quest(75)


TINY = "compactmachines3:machine"


def machine(r):
    """Take the compactor down, craft two tiny machines and visit the first."""
    g = r.g
    if r.block(CONTROLLER) != "minecraft:air":
        r.notes["stand"] = r.at(SIDE)
        r.home()
        if not r.count(IRON_PICK):
            r.new_tool(IRON_PICK)
        for cell in ((1, 1, -1), GENERATOR, INPUT, LIFT, OUTPUT, FUNNEL, CONTROLLER, HATCH, PANE, *SLABS, BRICKS[2],
                     *BRICKS[:2]):
            r.take(cell, IRON_PICK)
    r.notes["stand"] = None
    for cell in (GENERATOR, (0, 0, -1), (0, 0, 0)):
        if r.block(cell) == "minecraft:air":
            g.move(r.at(cell))
            r.pick_up()
    for cell in ((0, 0, -1), SIDE, (-1, 0, -1), (-1, 0, 0)):
        r.place("minecraft:dirt", cell)
    r.stow(keep=["compactmachines3:wallbreakable"])
    if r.block(OAK_A) == "minecraft:air":
        r.get((BONSAI.format("oak"), 1))
        r.plant(BONSAI.format("oak"), OAK_A)
        r.home()
    r.get((CASING, 2))
    r.planks(8)
    r.make(TINY, 2, 0)
    r.quest(10)
    g.quest_check(184)
    r.quest(184)
    g.sneak(True)
    g.hold(item=PSD)
    g.use()  # the place where one arrives from now on
    g.sneak(False)
    g.quest_check(149)
    r.quest(149)
    cell = CROP
    r.place(TINY, cell, on=(0, -1, 0), meta=0)
    g.hold(item=PSD)
    g.right_click(r.at(cell))
    inside = g.status()
    assert inside["dimension"] == 144 and abs(inside["block"][0] - r.notes["home"][0]) > 100, inside
    log(f"in the own tiny machine at {inside['block']}")
    g.use()
    now = g.status()
    assert now["dimension"] == 144 and abs(now["block"][0] - r.notes["home"][0]) < 3, now
    r.home()
    r.take(cell, IRON_PICK)
    r.stow()


def glitch(r):
    """Two bad ideas with sewage, and the potato."""
    if r.block(OAK_A) != "minecraft:air":
        r.take(OAK_A)
    if "140" not in r.notes["quests"]:
        assert r.fetch(PSD, 2) >= 2, "the only PSD must not go into the sewage"
        r.sewage()
        r.throw(PSD, "contenttweaker:corruptpsd")
        r.quest(140)
    r.home()
    if "91" not in r.notes["quests"]:
        r.sewage()
        r.throw(TINY, "contenttweaker:glitched0", meta=0)
        r.quest(91)
    r.home()
    r.stow()
    r.get(("minecraft:potato", 1))
    r.quest(135)


STAGES = {f.__name__: f for f in (hands, wood, workshop, fields, mesh, iron, goods, dirt, water, cane, stench, metals, boxes,
                                  modularium, parts, clear, compactor, machine, glitch)}
