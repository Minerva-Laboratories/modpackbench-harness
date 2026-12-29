"""`mine` on blocks that change their state while the button is held: a client goes on digging, and so must the core.

    python3 tests/campaign/test_dig.py [--lane NAME]

The scenes are built with referee tools; what is checked is done with agent verbs.
"""
import argparse
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "sdk"), str(ROOT / "harness"), str(ROOT / "tests/campaign")]
from campaign import Refused  # noqa: E402
from server import Server, copy_world  # noqa: E402
from test_start import check, failures, join, refused  # noqa: E402
from test_verbs import Scene, X, Y, Z  # noqa: E402

SPOT = [X + 2, Y + 1, Z]


def there(g, pos):
    return next((b["id"] for b in g.look(radius=5, kind="all")["blocks"] if b["pos"] == pos), "minecraft:air")


def dig(g):
    """(what mine said, what stands there afterwards)."""
    try:
        said = g.mine(SPOT).get("mined")
    except Refused as e:
        said = f"refused: {e}"
    return said, there(g, SPOT)


def scenes(s, g, sc):
    for x in range(-4, 5):
        for z in range(-4, 5):
            sc.block([X + x, Y, Z + z], "minecraft:stone")
    sc.tp(X + .5, Y + 1, Z + .5)
    sc.give(("minecraft:iron_pickaxe", 1), ("minecraft:stone_pickaxe", 1))
    g.advance(20)

    # A click lights the ore, which is another block.
    sc.block(SPOT, "minecraft:redstone_ore")
    g.hold(item="minecraft:iron_pickaxe")
    said, now = dig(g)
    check(now == "minecraft:air", f"redstone ore, which a click lights: mine says {said}, there is {now}")

    # Farmland gets wet, dries and turns into dirt with random ticks.
    s.admin("campaign_command", command="gamerule randomTickSpeed 1000")
    for water in (True, False):
        sc.block([SPOT[0] + 1, SPOT[1] - 1, SPOT[2]], "minecraft:water" if water else "minecraft:stone")
        sc.block([SPOT[0] + 1, SPOT[1], SPOT[2]], "minecraft:water" if water else "minecraft:air")
        for c in ([2, 1], [2, -1], [1, 0]) if water else ():
            sc.block([X + c[0], Y + 1, Z + c[1]], "minecraft:glass_pane" if c != [1, 0] else "minecraft:air")
        left = []
        for _ in range(10):
            sc.block(SPOT, "minecraft:farmland")
            g.empty_hand()
            said, now = dig(g)
            if now in ("minecraft:farmland", "minecraft:dirt"):
                left.append((said, now))
        check(not left, f"farmland {'at water' if water else 'without water'}, 10 times: still there after {left}")
    s.admin("campaign_command", command="gamerule randomTickSpeed 3")

    # What has always worked must go on working.
    sc.block([SPOT[0] + 1, SPOT[1], SPOT[2]], "minecraft:air")
    g.advance(40)
    for block, tool in (("minecraft:stone", "minecraft:stone_pickaxe"), ("minecraft:torch", None), ("minecraft:dirt", None),
                        ("minecraft:ice", "minecraft:iron_pickaxe")):
        sc.block(SPOT, block)
        g.hold(item=tool) if tool else g.empty_hand()
        said, now = dig(g)
        check(said == block and now in ("minecraft:air", "minecraft:water", "minecraft:flowing_water"),
              f"{block}: mine says {said}, there is {now}")
    sc.block(SPOT, "minecraft:bedrock")
    refused(lambda: g.mine(SPOT), "bedrock with a bare hand", "cannot be broken")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lane")
    lane = parser.parse_args().lane
    world = f"dig-{int(time.time())}"
    copy_world("world-base", world, lane)
    with Server(world, lane=lane) as s:
        g = join(s)
        scenes(s, g, Scene(s, "Player"))
    print("ALL CHECKS OK" if not failures else f"{len(failures)} CHECKS FAILED: {failures}")
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
