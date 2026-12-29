"""The start of the pack with agent verbs only, then restart, death and the old rooms.

    python3 tests/campaign/test_start.py [--lane NAME]

The agent part uses nothing but sdk/campaign.py. The referee (admin verbs) only starts the player, reads the quest
states and causes one death.
"""
import argparse
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "sdk"), str(ROOT / "harness")]
from campaign import Game, Refused  # noqa: E402
from server import Server, copy_world  # noqa: E402

DUST, GRAVEL = "contenttweaker:dirtdust", "contenttweaker:graveldust"
SAPLING, CUTTING = "arcadialbonsaitrees:bonsai_oak_sapling", "arcadialbonsaitrees:bonsai_oak_cutting"
STATION, PSD = "craftingstation:crafting_station", "compactmachines3:psd"
failures = []


def check(ok, text):
    print(f"  {'ok  ' if ok else 'FAIL'} {text}", flush=True)
    if not ok:
        failures.append(text)


def refused(action, text, why=""):
    """The action must fail, with these words in the reason."""
    try:
        check(False, f"{text}: accepted with {json.dumps(action())[:200]}")
    except Refused as e:
        check(why in str(e), f"{text}: {e}")


def state(g, quest):
    return g.quest(quest)["state"]


def wait_quest(g, quest):
    """The quest book looks for finished quests every few seconds."""
    for _ in range(8):
        if state(g, quest) in ("completed", "unclaimed"):
            return True
        g.advance(40)
    return False


def hit_walls(g, wall, item, count, tool=None):
    """Hit the wall until there are enough of the item. Bare hands cost health, so rest in between."""
    for _ in range(80):
        if g.count(item) >= count:
            return True
        if tool:
            g.hold(item=tool)
        else:
            g.empty_hand()
            if g.status()["health"] < 8:
                g.advance(200)
        g.left_click(wall, times=5)
        g.advance(45)
        pick_up(g)
    return False


def pick_up(g):
    for i in g.look(kind="items")["items"]:
        try:
            g.move([int(c // 1) for c in i["at"]])
        except Refused:
            pass  # lies on something too low or too high to stand on; it is close enough from the next cell
    g.advance(5)


def rummage(g, dirt):
    """Right click the dirt with an empty hand: it gives seeds and turns into farmland."""
    for _ in range(60):
        g.empty_hand()
        block = g.right_click(dirt, ticks=9)["block_now"]
        if block == "minecraft:farmland":
            return True
    return False


def grow(g, plant):
    g.sneak()
    for _ in range(40):
        g.advance(200)
        if "Fully grown" in g.inspect(plant)["probe"]:
            break
    g.sneak(False)


def harvest(g, plants, home, count):
    """Grow and pick the bonsais until there are enough cuttings. A picked bonsai stays and grows again."""
    for _ in range(12):
        if g.count(CUTTING) >= count:
            return
        for p in plants:
            grow(g, p)
        for p in plants:
            g.empty_hand()
            g.right_click(p)
        g.advance(45)
        pick_up(g)
        g.move(home)


def start(g):
    print("Joining")
    s = g.status()
    items = {i["item"] for i in g.inventory()["slots"]}
    check(s["dimension"] == 0 and s["health"] == 20 and s["game_mode"] in ("survival", "adventure"), f"online: {s['position']}")
    check({PSD, "questbook:itemquestbook", "minecraft:torch"} <= items, f"starting gear: {sorted(items)}")
    check(state(g, 142) == "unlocked", "the first quest is open")
    refused(lambda: g.quest_claim(142), "claim before the quest is done", "not complete")
    refused(lambda: g.quest_check(13), "check a locked quest", "locked")
    g.quest_check(142)
    out = g.quest_claim(142)
    check(state(g, 142) == "completed" and out["gained"].get(PSD + ":0") == 1, "Q142 claimed, the reward arrived")


def enter(g):
    print("The first room")
    machine = next(b for b in g.look()["blocks"] if b["id"] == "compactmachines3:machine")
    g.hold(item=PSD)
    g.right_click(machine["pos"])
    s = g.status()
    check(s["dimension"] == 144, f"inside a compact machine: {s['position']}")
    check(wait_quest(g, 68), "Q68 The beginning?")


def first_room(g):
    x, y, z = g.status()["block"]
    floor = [x, y - 1, z]
    refused(lambda: g.mine(floor), "mine the wall", "cannot be broken")
    refused(lambda: g.left_click([x + 100, y, z]), "hit a block far away", "too far")
    refused(lambda: g.move([x + 100, y, z]), "walk through the wall", "no way")
    refused(lambda: g.craft("minecraft:dirt"), "craft without the items", "you lack")
    check(hit_walls(g, floor, DUST, 4), f"{g.count(DUST)} dirt dust from the walls")
    check(wait_quest(g, 13), "Q13 The real beginning")
    made = g.craft("minecraft:dirt")
    check(made["made"] == 1, f"crafted dirt in the 2x2 grid with {made['recipe']}")
    check(wait_quest(g, 20), "Q20 Getting your hands dirty")

    hit_walls(g, floor, DUST, 13)
    g.craft("questbook:itemquestbook", count=4)
    check(wait_quest(g, 137), "Q137 Another quest?")
    g.craft("minecraft:dirt", count=2)

    print("Growing")
    # Two dirt blocks along the north wall; the player stands in the middle of the room.
    beds = [[x, y, z - 1], [x - 1, y, z - 1]]
    g.move([x, y, z])
    for bed in beds:
        g.hold(item="minecraft:dirt")
        g.right_click([bed[0], y - 1, bed[2]], face="up")
    for _ in range(12):
        rummage(g, beds[0])
        if g.count(SAPLING) >= 1:
            break
        # Farmland without a sapling: dig it out and use it again as dirt.
        g.mine(beds[0])
        g.advance(30)
        pick_up(g)
        g.move([x, y, z])
        g.hold(item="minecraft:dirt")
        g.right_click([beds[0][0], y - 1, beds[0][2]], face="up")
    check(g.count(SAPLING) >= 1, "an oak bonsai sapling from the dirt")
    check(wait_quest(g, 32), "Q32 Home grown wood")
    rummage(g, beds[1])
    g.move([x, y, z])
    plants = []
    for bed in beds:
        if g.count(SAPLING):
            g.hold(item=SAPLING)
            if g.right_click(bed, face="up")["used"]:
                plants.append([bed[0], y + 1, bed[2]])
    check(plants != [], f"planted {len(plants)} saplings")
    harvest(g, plants, [x, y, z], 16)
    cuttings = g.count(CUTTING)
    check(cuttings >= 16, f"harvested {cuttings} cuttings")
    g.craft("minecraft:planks", count=16)

    print("Wooden tools")
    g.craft("minecraft:stick", count=4)
    g.craft("minecraft:crafting_table")
    g.craft(STATION)
    check(wait_quest(g, 9), "Q9 Wood's Good")
    refused(lambda: g.craft("minecraft:wooden_pickaxe"), "a 3x3 recipe in the 2x2 grid", "2x2")
    table = [x + 1, y, z]
    g.hold(item=STATION)
    g.right_click([table[0], y - 1, table[2]], face="up")
    g.empty_hand()
    check("window" in g.right_click(table), f"opened the {g.window()['title']}")
    g.craft("minecraft:wooden_pickaxe")
    g.close()
    check(wait_quest(g, 8), "Q8 Soft Pick")
    check(hit_walls(g, floor, "exnihilocreatio:item_pebble", 1, "minecraft:wooden_pickaxe"), "pebbles with the wooden pickaxe")
    workshop(g, plants, [x, y, z], table, floor)


def workshop(g, plants, home, table, wall):
    print("More of the first chapter")
    # Poop comes by chance while sneaking near a plant, on average after 1400 ticks.
    g.sneak(True)
    for _ in range(60):
        if g.count("cropdusting:poop") or g.quest(29)["state"] in ("completed", "unclaimed"):
            break
        g.advance(200)
    g.sneak(False)
    check(wait_quest(g, 29), "Q29 Eat poop and DON'T die")
    harvest(g, plants, home, 24)
    pebble = "exnihilocreatio:item_pebble"
    check(hit_walls(g, wall, pebble, 12, "minecraft:wooden_pickaxe"), f"{g.count(pebble)} pebbles")
    g.move(home)
    g.empty_hand()
    g.right_click(table)
    g.craft("minecraft:planks", count=24)
    g.craft("minecraft:stick", count=8)
    quests = (
            (154, "minecraft:wooden_shovel", "Q154 Better this than my hands"),
            (22, "exnihilocreatio:hammer_wood", "Q22 Hammer Time"),
            (27, "exnihilocreatio:block_crucible_wood", "Q27 Home Brewed"),
            (12, "exnihilocreatio:block_barrel0", "Q12 Old Tubby"),
            (25, "minecraft:cobblestone", "Q25 All Cobbled Together"))
    for _, item, _ in quests:
        try:
            if item in ("exnihilocreatio:block_crucible_wood", "exnihilocreatio:block_barrel0"):
                g.craft("minecraft:wooden_slab")
            g.craft(item)
        except Refused as e:
            print(f"       {item}: {e}")
    # The quest book only sees new items while no other window is open.
    g.close()
    for quest, _, text in quests:
        check(wait_quest(g, quest), text)


def snapshot(g):
    s = g.status()
    return {"dimension": s["dimension"], "block": s["block"], "food": s["food"],
            "inventory": sorted((i["slot"], i["item"], i["meta"], i["count"]) for i in g.inventory()["slots"]),
            "quests": g.quests("all")["totals"]}


def same(g, before):
    after = snapshot(g)
    for key in before:
        check(after[key] == before[key], f"{key} kept" if after[key] == before[key]
              else f"{key}: {before[key]} -> {after[key]}")


STAGES = """
var p = server.func_184103_al().func_152612_a("Player");
p.func_110124_au() + " " + Java.type("net.darkhax.gamestages.GameStageHelper").getPlayerData(p).getStages()
"""


def join(server, name="Player"):
    out = server.admin("campaign_start", name=name)
    return Game(url=server.url, token=out["token"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lane")
    parser.add_argument("--first-only", action="store_true", help="stop after the agent part")
    args = parser.parse_args()
    lane = args.lane
    world = f"start-{int(time.time())}"
    copy_world("world-base", world, lane)
    t0 = time.time()
    with Server(world, lane=lane) as s:
        g = join(s)
        start(g)
        enter(g)
        first_room(g)
        before = snapshot(g)
        states = s.admin("campaign_status", name="Player")["quests"]
        done = sorted(int(q) for q, v in states.items() if v in ("completed", "unclaimed"))
        print(f"  done after {g.status()['tick']} ticks and {time.time() - t0:.0f} s: quests {done}")
        if args.first_only:
            sys.exit(bool(failures))
        reload = s.admin("campaign_reload")
        check(reload["players"] == ["Player"] and snapshot(g) == before, "the same token and state after a code reload")
        s.eval('server.func_71187_D().func_71556_a(server, "gamestage add Player core_test")')
        identity = s.eval(STAGES)
        check("core_test" in identity, "gave the player a game stage")
        s.admin("campaign_save")
        copy_world(world, world + "-copy", lane)
    print("A copy of the running world")
    with Server(world + "-copy", lane=lane) as s:
        same(join(s), before)
        check(s.eval(STAGES) == identity, "the same UUID and game stages")
    print("Restart")
    with Server(world, lane=lane) as s:
        g = join(s)
        same(g, before)
        check(s.eval(STAGES) == identity, "the same UUID and game stages")
        print("Death")
        g.advance(61)  # the game protects a player for 60 ticks after login
        s.admin("campaign_hurt", name="Player", amount=1000)
        g.advance(2)
        check(g.status().get("dead") is True, "dead")
        refused(lambda: g.move([0, 0, 0]), "walk while dead", "you are dead")
        out = g.respawn()
        check(out["health"] == 20 and out["dimension"] == 0, f"respawned at {out['position']} in dimension {out['dimension']}")
        items = {i["item"] for i in g.inventory()["slots"]}
        check("questbook:itemquestbook" in items, f"items after respawn: {sorted(items)}")
        g.advance(20)
        g.jump()
        check(g.quests("all")["totals"] == before["quests"], "quest progress survives death")
    print("ALL CHECKS OK" if not failures else f"{len(failures)} CHECKS FAILED: {failures}")
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
