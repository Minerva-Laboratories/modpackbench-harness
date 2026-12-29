"""Helpers for tests/campaign/test_move.py: a platform high in the air, and work in the stone age with agent verbs."""
import collections
import math

from campaign import Refused
from test_start import check

PLATFORM = (771, 200, 300)


class Player:
    """One player of a scene. Referee tools have the prefix r_; everything else is an agent verb."""

    def __init__(self, server, name):
        from campaign import Game
        self.s, self.name = server, name
        self.g = Game(url=server.url, token=server.admin("campaign_start", name=name)["token"])

    # --- Referee: preparing a scene ------------------------------------------------------------------------

    def r_command(self, command):
        done = self.s.admin("campaign_command", name=self.name, command=command)["result"]
        if not done:
            print(f"       the referee command did nothing: {command}", flush=True)
        return done

    def r_give(self, item, count=1, meta=0, **more):
        self.s.admin("campaign_give", name=self.name, items=[{"item": item, "count": count, "meta": meta, **more}])

    def r_tp(self, x, y, z):
        self.s.admin("campaign_tp", name=self.name, pos=[x, y, z])
        self.g.advance(2)

    def r_done(self, *quests):
        self.s.admin("campaign_complete", name=self.name, quests=list(quests))

    def r_platform(self):
        """A floor of 21 by 21 blocks, 130 blocks above the ground, by day."""
        x, y, z = PLATFORM
        self.r_command("time set 500")
        self.r_tp(x + .5, y, z + .5)
        self.g.advance(20)  # until the chunks around are there
        self.r_tp(x + .5, y, z + .5)
        self.r_command(f"fill {x - 10} {y - 1} {z - 10} {x + 10} {y - 1} {z + 10} stone")
        self.r_command(f"fill {x - 10} {y} {z - 10} {x + 10} {y + 6} {z + 10} air")
        self.r_tp(x + .5, y, z + .5)
        self.g.advance(5)

    # --- Agent ------------------------------------------------------------------------------------------------

    def at(self):
        return self.g.status()["position"]

    def try_(self, action, *args, **more):
        """The reply, or None with the reason printed."""
        try:
            return action(*args, **more)
        except Refused as e:
            print(f"       refused: {e}", flush=True)
            return None

    def route(self, *steps):
        """("m", x, y, z) walks, ("j", x, y, z) jumps. Stops at the first step that fails."""
        for kind, *pos in steps:
            verb = self.g.move if kind == "m" else self.g.jump_to
            # Mobs push the player off its way and blazes set the grass on fire, so walking gets more tries.
            for _ in range(8 if kind == "m" else 1):
                if self.try_(verb, pos) is not None:
                    break
                self.g.advance(100)
            else:
                print(f"       at step {kind} {pos} from {self.at()}", flush=True)
                return False
        return True

    def items(self):
        """What the player carries, with slot, count and name, to compare two moments."""
        return sorted([i["slot"], i["item"], i["meta"], i["count"], i["name"]] for i in self.g.inventory()["slots"])

    def state(self, quest):
        return self.g.quest(quest)["state"]

    def got(self, quest):
        """The quest book looks for finished quests every few seconds."""
        for _ in range(8):
            if self.state(quest) in ("completed", "unclaimed"):
                return True
            self.g.advance(40)
        return False

    def hostile(self, radius):
        return [e for e in self.g.look(kind="entities", radius=radius)["entities"] if e.get("hostile")]

    # --- The stone age --------------------------------------------------------------------------------------

    def rest(self, home, enough=14):
        """Go back to a safe place and wait there until the wounds have healed."""
        if self.g.status()["health"] >= enough:
            return
        self.try_(self.g.move, home)
        for _ in range(20):
            if self.g.status()["health"] >= enough + 3:
                return
            self.g.advance(50)

    def gather(self, block, tool, item, want, wait, home, meta=0, radius=64, ids=None, limit=250):
        """Right click blocks of a kind until there are enough of the item."""
        g = self.g
        skip, clicks = set(), 0
        while g.count(item, meta) < want and clicks < limit:
            self.rest(home, 9)
            cells = [b for b in g.look(radius=radius, kind="blocks", block=block).get("blocks", [])
                     if tuple(b["pos"]) not in skip and (ids is None or b["id"] in ids)]
            foes = [e["at"] for e in self.hostile(48)]
            cells = [b for b in cells if all(math.dist(b["pos"], f) > 14 for f in foes)]
            if not cells:
                break
            pos = cells[0]["pos"]
            try:
                g.move(pos, near=3.5)
                health = g.status()["health"]
                while g.count(item, meta) < want and g.status()["health"] >= health - 1:
                    if tool:
                        g.hold(item=tool)
                    else:
                        g.empty_hand()
                    g.right_click(pos)
                    clicks += 1
                    g.advance(wait)
                    if pos not in [b["pos"] for b in g.look(radius=6, kind="blocks", block=block).get("blocks", [])]:
                        break
            except Refused as e:
                if "do not have" in str(e) or "dead" in str(e):
                    print(f"       {e}", flush=True)
                    break
                skip.add(tuple(pos))
            self.pick_up()
        return g.count(item, meta) >= want

    def pick_up(self):
        for i in self.g.look(kind="items", radius=6)["items"]:
            try:
                self.g.move([math.floor(c) for c in i["at"]])
            except Refused:
                pass
        self.g.advance(3)

    def craft(self, item, count=1, **more):
        return self.try_(self.g.craft, item, count, **more) is not None


def same(before, after, text):
    """Compare two lists of Player.items(); the pack gives a quest book at every arrival, so that one does not count."""
    count = [collections.Counter(tuple(i[1:]) for i in side if i[1] != "questbook:itemquestbook")
             for side in (before, after)]
    check(count[0] == count[1], f"{text}: {sum(count[0].values())} items"
          + ("" if count[0] == count[1] else f"; missing {count[0] - count[1]}, new {count[1] - count[0]}"))


def break_out(p):
    """From the hole of the meteor through its north wall and down a stream of water to the ground."""
    g = p.g
    x, y, z = (math.floor(c) for c in p.at())
    for step in range(1, 8):
        for c in ([x, y + 1, z - step], [x, y, z - step]):
            g.hold(item="bedrockminer:bedrock_pickaxe")
            p.try_(g.mine, c)  # refused where there is only air
        if p.try_(g.move, [x, y, z - step]) is None:
            break  # nothing to stand on: this is the edge
    g.hold(item="minecraft:water_bucket")
    g.right_click([x, y - 1, math.floor(p.at()[2])], face="up")
    edge = math.floor(p.at()[2])
    g.move([x, y, z + 1])  # to the back of the hole: the current pushes over the edge
    g.advance(300)  # until the stream reaches the ground
    g.move([x, y, z])
    stream = [b["pos"][1] for b in g.look(radius=64, kind="blocks", block="water")["blocks"]
              if b["pos"][0] == x and b["pos"][2] == edge - 1]
    print(f"       a stream of water from {max(stream, default=None)} down to {min(stream, default=None)}", flush=True)
    g.move([x, min(stream), edge - 1])
    dry(p)
    return p.at()


def dry(p):
    """Out of the water onto the nearest grass."""
    g = p.g
    wet = [b["pos"] for b in g.look(radius=12, kind="blocks", block="water")["blocks"]]
    for b in g.look(radius=12, kind="blocks", block="minecraft:grass")["blocks"]:
        x, y, z = b["pos"]
        if [x, y + 1, z] not in wet and p.try_(g.move, [x, y + 1, z]):
            return
