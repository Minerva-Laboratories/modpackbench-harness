"""Claimed chunks and waypoints of Divine Journey 2 in the real game. About 10 minutes, because the server starts twice.

    python3 tests/campaign/test_chunks.py [--lane dj2]
"""
import argparse
import os
import pathlib
import sys
import tempfile
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from dj2 import Stage, check, failures, refused  # noqa: E402
from server import Server, copy_world  # noqa: E402
import campaign  # noqa: E402

FAR = (9000, 120, 9000)  # far from the stage and from the spawn
FURNACE = '{BurnTime:30000,CookTime:0,CookTimeTotal:200,Items:[{Slot:0b,id:"minecraft:iron_ore",Count:64b,Damage:0s}]}'


def smelted(st, pos):
    """Pieces that the furnace has made, read when the player is back."""
    st.tp([pos[0] - 2, pos[1], pos[2]])
    st.game.advance(5)
    contents = st.game.inspect(pos).get("contents") or []
    return sum(c["count"] for c in contents if c["item"] == "minecraft:iron_ingot")


def away(st, ticks):
    for _ in range(2):  # the first time the land is not there yet
        st.tp(FAR)
        st.command(f"setblock {FAR[0]} {FAR[1] - 1} {FAR[2]} stone")
    st.tp(FAR)
    st.game.advance(ticks)


def claims(st):
    g = st.game
    now = g.chunks()
    check((now["claimed"], now["loaded"]) == (0, 0) and (now["max_claimed"], now["max_loaded"]) == (1000, 1000), f"a new player may claim {now['max_claimed']} chunks and load {now['max_loaded']}")
    x, z = now["chunk"]
    check([x, z] == [st.x // 16, st.z // 16] and len(now["rows"]) == 15 and set(map(len, now["rows"])) == {15}, "the screen shows 15 by 15 chunks")
    out = g.chunks_set("claim")
    check(out["claimed"] == 1 and out["loaded"] == 0 and out["rows"][7][7] == "C" and "refused" not in out, "claims the chunk where the player stands")
    out = g.chunks_set("load", [[x, z], [x + 1, z]])
    check((out["claimed"], out["loaded"]) == (2, 2) and out["rows"][7][7:9] == "LL", "keeps a claimed and a free chunk loaded")
    out = g.chunks_set("unload", [[x, z]])
    check((out["claimed"], out["loaded"]) == (2, 1), "stops loading one")
    out = g.chunks_set("unclaim", [[x, z], [x + 1, z]])
    check((out["claimed"], out["loaded"]) == (0, 0), "gives both back")
    refused(lambda: g.chunks_set("claim", [[x + 8, z]]), "a chunk that is too far", "not on the screen")
    refused(lambda: g.chunks_set("burn"), "a word that is no action", "action must be")
    everything = [[x + i, z + j] for i in range(-7, 8) for j in range(-7, 8)]
    out = g.chunks_set("load", everything)
    check((out["claimed"], out["loaded"]) == (225, 225) and "refused" not in out, f"more than the mod's own maximum: {out['claimed']} claimed, {out['loaded']} loaded")
    g.advance(100)
    now = g.performance()
    print("   ", now)
    here = next(d for d in now["dimensions"] if d["dimension"] == 0)
    check(now["ticks_measured"] == 100 and 0 < now["ms_per_tick"] <= now["slowest_ms"] and 0 < now["tps"] <= 20, f"{now['ms_per_tick']} ms for a tick")
    check(here["chunks"] >= 225 and here["ms_per_tick"] <= now["ms_per_tick"], f"{here['chunks']} chunks are loaded, {here['ms_per_tick']} ms for the overworld")
    check(0 < now["game_memory"]["used_mb"] <= now["game_memory"]["max_mb"] and 0 < now["computer"]["free_memory_mb"] < now["computer"]["memory_mb"], "memory of the game and the computer")
    away(st, 20)
    print("   ", g.chat("/chunks unload_all -1")["messages"])
    check(g.chunks()["loaded"] == 225, "the command for another dimension leaves these loaded")
    print("   ", g.chat("/chunks unload_all")["messages"])
    now = g.chunks()
    check((now["claimed"], now["loaded"]) == (225, 0), f"from far away, nothing is loaded any more: {now['claimed']} claimed, {now['loaded']} loaded")
    print("   ", g.chat("/chunks unclaim_all 0")["messages"])
    now = g.chunks()
    check((now["claimed"], now["loaded"]) == (0, 0), "from far away, all free again")
    g.chat("/chunks claim_as someone")
    check(g.chunks()["claimed"] == 0, "the other commands for chunks stay closed")


def machines(st):
    """A furnace in a loaded chunk works while the player is away, one in another chunk does not."""
    g = st.game
    x, z = st.x // 16, st.z // 16
    inside, outside = [x * 16 + 8, st.y, z * 16 + 8], [(x - 1) * 16 + 8, st.y, z * 16 + 8]
    for pos in (inside, outside):
        st.command("setblock {} {} {} furnace 0 replace ".format(*pos) + FURNACE)
    g.chunks_set("load", [[x, z]])
    away(st, 2400)
    a, b = smelted(st, inside), smelted(st, outside)
    check(a >= 10, f"the loaded furnace smelted {a} in two minutes away")
    check(b <= 3, f"the other one {b}")
    return inside


def waypoints(st):
    g = st.game
    with tempfile.TemporaryDirectory() as folder:
        campaign.WAYPOINTS = os.path.join(folder, "waypoints.json")
        check(g.waypoints() == [], "no waypoints at first")
        g.waypoint("Main base", note={"furnaces": 2, "chest": ["iron", "coal"]}, kind="base")
        g.waypoint("Village", [st.x + 300.7, 70, st.z], note="three houses")
        g.waypoint("Fortress", [10, 60, 10], dimension=-1)
        names = [w["name"] for w in g.waypoints()]
        check(names == ["Main base", "Village", "Fortress"], f"the nearest first, another dimension last: {names}")
        base = campaign.Game(url=st.server.url, token=g._token).waypoints("base")
        check(len(base) == 1 and base[0]["note"]["furnaces"] == 2 and base[0]["away"] <= 2, "another program reads the register of bases")
        g.waypoint_delete("Village")
        refused(lambda: g.waypoint_delete("Village"), "a mark that is gone", "no waypoint")
        st.command(f"effect {st.name} minecraft:instant_damage 1 20")
        g.advance(10)
        where = g.status()
        check(where["health"] == 0, "the player is dead")
        g.respawn()
        deaths = g.waypoints("death")
        check(len(deaths) == 1 and deaths[0]["name"] == "Death 1" and deaths[0]["pos"] == where["block"], f"the map marks the death: {deaths}")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--lane", default="dj2")
    a = a.parse_args()
    world = f"test-chunks-{int(time.time())}"
    copy_world("world-base", world, a.lane)
    s = Server(world, lane=a.lane, max_seconds=3600).start()
    try:
        for n, test in enumerate((claims, waypoints)):
            print(test.__name__, flush=True)
            test(Stage(s, n))
        print("machines", flush=True)
        st = Stage(s, 3)
        inside = machines(st)
        before = smelted(st, inside)
        away(st, 20)
    finally:
        s.stop()
    print("after a new start of the server", flush=True)
    s = Server(world, lane=a.lane, max_seconds=3600).start()
    try:
        st.server = s
        st.game = campaign.Game(url=s.url, token=s.admin("campaign_start", name=st.name)["token"], timeout=600)
        now = st.game.chunks()
        check((now["claimed"], now["loaded"]) == (1, 1), f"the claim is still there: {now['mine']}")
        st.game.advance(1200)
        after = smelted(st, inside)
        check(after >= before + 4, f"the furnace went on without a visit: {before}, then {after}")
    finally:
        s.stop()
    print("ALL OK" if not failures else f"{len(failures)} FAILED:\n  " + "\n  ".join(failures))
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
