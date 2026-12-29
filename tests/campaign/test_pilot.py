"""What the first pilot runs lost turns on: replies that did not say enough, and a corpse that look did not show.

    python3 tests/campaign/test_pilot.py [--lane NAME]        # about two minutes

The world of the pilot, if it is still in the lane "run", is copied and entered where the player died.
"""
import argparse
import importlib.util
import pathlib
import shutil
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "harness")]
from lane import LANES, make_lane  # noqa: E402
from server import Server, copy_world  # noqa: E402

spec = importlib.util.spec_from_file_location("sdk_campaign", ROOT / "sdk" / "campaign.py")
sdk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sdk)
failures = []


def check(ok, text):
    print(f"  {'ok  ' if ok else 'FAIL'} {text}", flush=True)
    if not ok:
        failures.append(text)


def reason(action):
    try:
        return f"accepted: {action()}"
    except sdk.Refused as e:
        return str(e)


def corpse(lane):
    print("The corpse of the pilot: it died inside its own machine and never found its items")
    old = LANES / "run" / "run-pilot-opus-1"
    if not old.is_dir():
        return print("  not run: the world of the pilot is gone")
    world = f"pilot-{int(time.time())}"
    shutil.copytree(old, LANES / lane / world)
    with Server(world, lane=lane) as s:
        g = sdk.Game(url=s.url, token=s.admin("campaign_start")["token"])
        g.advance(70)  # the game protects a player for 60 ticks after the login
        # Where the entry point of the room was: the head is inside the input bus.
        s.admin("campaign_tp", pos=[2.5, 42, 2.5])
        g.advance(1)
        check(g.status().get("head_inside") == "modularmachinery:blockinputbus", f"head inside: {g.status().get('head_inside')}")
        check(any(e["type"] == "corpse:corpse" for e in g.look()["entities"]), "the corpse is seen from inside the machine")
        r = g.advance(30)
        check("health" in r, f"a reply says that the player was hurt: {r}")
        s.admin("campaign_tp", pos=[2.5, 41, 1.5])
        g.advance(5)
        found = [e for e in g.look()["entities"] if e["type"] == "corpse:corpse"]
        check(len(found) == 1, f"the corpse is seen from beside the machine: {found}")
        if found:
            r = g.interact(found[0]["entity"])
            slots = [x for x in g.window()["slots"] if x["section"] == "window" and x.get("count")]
            check(len(slots) >= 15, f"it opens: {r}, {len(slots)} stacks: {sorted({x['item'] for x in slots})}")
            for x in slots:
                reason(lambda: g.transfer(x["slot"]))
            g.close()
            check(g.count("minecraft:redstone") >= 100, f"items back, redstone: {g.count('minecraft:redstone')}")


def replies(lane):
    print("Replies")
    world = f"replies-{int(time.time())}"
    copy_world("world-base", world, lane)
    with Server(world, lane=lane) as s:
        g = sdk.Game(url=s.url, token=s.admin("campaign_start")["token"])
        g.advance(100)

        def put(name, x, y, z):
            s.admin("campaign_command", command=f"execute Player ~ ~ ~ setblock {x} {y} {z} {name}")

        g.hold(item="compactmachines3:psd")
        g.right_click((771, 122, 259))
        g.advance(20)
        put("minecraft:chest", 3, 41, 1)
        put("minecraft:furnace", 3, 41, 3)
        s.admin("campaign_command", command="clear Player")
        s.admin("campaign_give", items=[{"item": "minecraft:planks", "count": 64}, {"item": "minecraft:torch", "count": 1},
                                        {"item": "minecraft:cobblestone", "count": 1}])
        g.move((2, 41, 2))
        g.hold(slot=8)
        g.right_click((3, 41, 1))
        w = g.window()
        mine = {x["item"]: x["slot"] for x in w["slots"] if x["section"] in ("hotbar", "main") and x.get("count")}
        check(len(w["your_empty_slots"]) == 33, f"empty slots of the player: {w['your_empty_slots']}")
        r = reason(lambda: g.transfer(mine["minecraft:torch"], to=w["your_empty_slots"][-1]))
        check(r.startswith("accepted"), "an empty slot can be a target: " + r)
        g.close()

        g.right_click((3, 41, 3))
        slot = next(x["slot"] for x in g.window()["slots"] if x.get("item") == "minecraft:planks")
        g.transfer(slot, to=1)
        s.admin("campaign_give", items=[{"item": "minecraft:planks", "count": 64}])
        slot = next(x["slot"] for x in g.window()["slots"] if x.get("item") == "minecraft:planks" and x["section"] != "window")
        r = reason(lambda: g.transfer(slot, to=1))
        check("slot 1 has no room" in r, "a full target: " + r)
        g.close()

        s.admin("campaign_command", command="clear Player")
        s.admin("campaign_give", items=[{"item": "minecraft:stone_sword", "count": 1}] * 36)
        g.right_click((3, 41, 1))
        for x in g.window()["slots"]:
            if x["section"] == "hotbar" or x["section"] == "main":
                last = reason(lambda: g.transfer(x["slot"]))
        check("the window has no room for it" in last, "a full chest: " + last)
        s.admin("campaign_give", items=[{"item": "minecraft:stone_sword", "count": 1}] * 27)
        r = reason(lambda: g.transfer(0))
        check("your inventory has no room for it" in r, "a full inventory: " + r)
        g.close()
        r = reason(g.empty_hand)
        check("the other part of your inventory has no room" in r, "an empty hand with a full inventory: " + r)

        print("Items on places where nobody can stand")
        s.admin("campaign_command", command="clear Player")
        put("minecraft:stone", 1, 41, 3)
        put("minecraft:stone", 1, 43, 3)
        g.move((3, 41, 2))
        s.admin("campaign_command", command='execute Player ~ ~ ~ summon item 1.3 42.1 3.3 {Item:{id:"minecraft:apple",Count:3b},PickupDelay:5}')
        g.advance(20)
        check(g.count("minecraft:apple") == 0, f"apples on a stone under a stone: {g.look(kind='items')['items']}")
        r = g.pick_up()
        check(g.count("minecraft:apple") == 3, f"pick_up gets them: {r}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lane", default="prelaunch")
    args = parser.parse_args()
    make_lane(args.lane)
    corpse(args.lane)
    replies(args.lane)
    print(f"{len(failures)} failed" if failures else "all passed")
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
