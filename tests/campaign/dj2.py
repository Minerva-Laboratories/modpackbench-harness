"""What the tests of Divine Journey 2 share: a stage in the open world, and the referee's helpers.

A test prepares its scene with admin verbs and then does the actions with the agent's verbs only. The server needs minutes to start, so
the tests go on with one that runs (harness/serve_lane.py) when there is one.
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "sdk"), str(ROOT / "harness"), str(ROOT / "tests/campaign")]
from campaign import Game, Refused  # noqa: E402,F401
from test_start import check, failures, refused  # noqa: E402,F401


class Stage:
    """A stone floor of 25 x 25 blocks high above the land, new for every test."""

    def __init__(self, server, number, name="Player"):
        self.server, self.name = server, name
        self.x, self.y, self.z = 6000 + 64 * number, 100, 7000
        self.game = Game(url=server.url, token=server.admin("campaign_start", name=name)["token"], timeout=600)
        if self.game.status()["health"] <= 0:
            self.game.respawn()
        self.game.close()
        self.command(f"effect {name} minecraft:resistance 60 5 true")  # for the fall while the stage is made
        self.tp(self.at(0, 40, 0))
        x, y, z = self.x, self.y, self.z
        for low in range(0, 64, 8):  # up to the top of trees that grow on mountains
            area = f"{x - 16} {y + low} {z - 16} {x + 16} {y + low + 7} {z + 16}"
            for _ in range(20):  # until the land is there, and until nothing puts itself back
                self.game.advance(5)
                self.command(f"fill {area} air")
                if self.command(f"testforblocks {area} {x - 16} 180 {z - 16}")["result"]:
                    break
            else:
                raise AssertionError(f"the stage at {area} is not empty")
        self.command(f"fill {x - 12} {y - 1} {z - 12} {x + 12} {y - 1} {z + 12} stone")
        self.command("kill @e[type=item]")
        self.command("gamerule doMobSpawning false")
        self.command("time set 1000")
        self.command("weather clear 100000")  # snow fell into an open smeltery once, and it was no smeltery any more
        self.command(f"clear {name}")
        self.command(f"effect {name} clear")
        self.command(f"effect {name} minecraft:instant_health 1 5")
        self.command(f"effect {name} minecraft:saturation 1 20")
        self.tp(self.at(0, 0, 0))
        self.game.advance(5)

    def at(self, dx, dy, dz):
        return [self.x + dx, self.y + dy, self.z + dz]

    def tp(self, pos):
        self.server.admin("campaign_tp", name=self.name, pos=[pos[0] + .5, pos[1], pos[2] + .5], dimension=0)

    def command(self, text, **more):
        """as_player=True for a command that only a player can give."""
        return self.server.admin("campaign_command", name=self.name, command=text, **more)

    def put(self, dx, dy, dz, block, meta=0, nbt=None):
        """Set a block. The game does as if nobody had placed it."""
        x, y, z = self.at(dx, dy, dz)
        self.command(f"setblock {x} {y} {z} {block} {meta} replace {json.dumps(nbt) if isinstance(nbt, dict) else nbt or ''}".strip())
        return [x, y, z]

    def give(self, *items):
        """Texts such as "3x mod:name:1" or "mod:name{tag}"."""
        out = []
        for text in items:
            count, _, rest = text.partition("x ") if text.split("x ", 1)[0].isdigit() else ("1", "", text)
            rest, tag, nbt = rest.partition("{")
            parts = rest.split(":")
            left = int(count)
            while left > 0:
                n = min(left, 64)
                out.append({"item": ":".join(parts[:2]), "meta": int(parts[2]) if len(parts) > 2 else 0, "count": n, **({"nbt": "{" + nbt} if tag else {})})
                left -= n
        for i in range(0, len(out), 30):
            self.server.admin("campaign_give", name=self.name, items=out[i:i + 30])

    def slot(self, item, meta=None):
        """The number in the open window of the player's stack of this item."""
        for s in self.game.window()["slots"]:
            if s.get("item") == item and s["section"] in ("hotbar", "main") and (meta is None or s["meta"] == meta):
                return s["slot"]
        raise AssertionError(f"no {item} in {[s.get('item') for s in self.game.window()['slots']]}")

    def open(self, pos, face="up"):
        """Right click a block with an empty hand and return its window."""
        self.game.empty_hand()
        self.game.right_click(pos, face=face)
        return self.game.window()

    def throw_in(self, item, basin, count=1):
        """Throw items into a basin; those that land on the rim are picked up and thrown again."""
        g = self.game
        left = g.count(item) - count
        for _ in range(5):
            g.hold(item=item)
            g.drop(count=g.count(item) - left, into=basin)
            g.advance(60)
            g.pick_up(radius=6)
            if g.count(item) <= left:
                return
        raise AssertionError(f"{item} does not go into {basin}")


def slot_now(window, number):
    return next((s for s in window["slots"] if s["slot"] == number), {})


def show(value, size=700):
    print("   ", json.dumps(value)[:size], flush=True)
