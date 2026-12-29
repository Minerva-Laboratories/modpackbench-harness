"""The verbs that the start of the pack does not need, in small prepared scenes.

    python3 tests/campaign/test_verbs.py [--lane NAME]

The scenes are built with referee tools; what is checked is done with agent verbs.
"""
import argparse
import json
import pathlib
import sys
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "sdk"), str(ROOT / "harness"), str(ROOT / "tests/campaign")]
from campaign import Refused  # noqa: E402
from server import Server, copy_world  # noqa: E402
from test_start import check, failures, join, refused  # noqa: E402

X, Y, Z = 3000, 100, 3000


class Scene:
    def __init__(self, server, name):
        self.s, self.name = server, name

    def block(self, pos, block):
        x, y, z = pos
        self.s.eval(f'server.func_71218_a(0).func_180501_a(new (Java.type("net.minecraft.util.math.BlockPos"))'
                    f'({x},{y},{z}), Java.type("net.minecraft.block.Block").func_149684_b("{block}").func_176223_P(), 3)')

    def animal(self, kind, pos):
        x, y, z = pos
        self.s.eval(f'var w=server.func_71218_a(0); var e=Java.type("net.minecraft.entity.EntityList").func_188429_b('
                    f'new (Java.type("net.minecraft.util.ResourceLocation"))("minecraft:{kind}"), w); '
                    f'e.func_70107_b({x + .5},{y},{z + .5}); e.func_94061_f(true); w.func_72838_d(e)')

    def give(self, *items):
        self.s.admin("campaign_give", name=self.name,
                     items=[{"item": i, "count": n} for i, n in items])

    def tp(self, x, y, z):
        self.s.admin("campaign_tp", name=self.name, pos=[x, y, z])


def raw(url, path, token, body):
    request = urllib.request.Request(url + path, json.dumps(body).encode(), {"X-Token": token})
    try:
        with urllib.request.urlopen(request, timeout=60) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def slot_of(window, item):
    return next(s["slot"] for s in window["slots"] if s.get("item") == item)


def scenes(s, g, sc):
    for x in range(-6, 7):
        for z in range(-6, 7):
            sc.block([X + x, Y, Z + z], "minecraft:stone")
    sc.tp(X + .5, Y + 9, Z + .5)
    before = g.status()["health"]
    for _ in range(40):
        g.advance(1)
        now = g.status()
        if now["on_ground"] and now["position"][1] == Y + 1:
            break
    check(before - now["health"] == 5, f"falling 8 blocks costs {before - now['health']} health (5 in the game)")
    check(now["game_mode"] == "survival", "survival mode")

    print("Moving")
    out = g.move([X + 5, Y + 1, Z + 5])
    check(24 <= out["ticks"] <= 60, f"walked 7 blocks in {out['ticks']} ticks (a player walks 4.3 blocks/s)")
    sc.block([X + 3, Y + 1, Z], "minecraft:stone")
    sc.block([X + 2, Y + 1, Z], "minecraft:stone")
    sc.block([X + 2, Y + 2, Z], "minecraft:stone")
    g.move([X + 3, Y + 2, Z])
    out = g.move([X + 2, Y + 3, Z])
    check(out["position"][1] == Y + 3, "climbed two steps")
    refused(lambda: g.move([X + 2, Y + 6, Z]), "walk into the air", "no way")
    for y in range(1, 6):
        sc.block([X - 6, Y + y, Z], "minecraft:stone")
        s.eval(f'server.func_71187_D().func_71556_a(server, "setblock {X - 5} {Y + y} {Z} minecraft:ladder 5")')
    out = g.move([X - 6, Y + 6, Z])
    check(out["position"][1] == Y + 6, f"climbed a ladder of 5 blocks in {out['ticks']} ticks")
    g.move([X - 4, Y + 1, Z])
    check(g.status()["health"] >= 15, "and came down again")
    g.move([X, Y + 1, Z])
    g.turn(yaw=90, pitch=10)
    st = g.status()
    check(st["yaw"] == 90 and st["pitch"] == 10, f"turned to {st['yaw']}, {st['pitch']}")

    print("Sight")
    for d in ((1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1), (0, 1, 0), (0, -1, 0)):
        sc.block([X - 4 + d[0], Y + 2 + d[1], Z - 4 + d[2]], "minecraft:stone")
    sc.block([X - 4, Y + 2, Z - 4], "minecraft:diamond_block")
    check(not any(b["id"] == "minecraft:diamond_block" for b in g.look()["blocks"]), "a buried block is not in look")
    g.move([X - 2, Y + 1, Z - 3])
    refused(lambda: g.inspect([X - 4, Y + 2, Z - 4]), "inspect a buried block", "not in sight")
    refused(lambda: g.mine([X - 4, Y + 2, Z - 4]), "mine a buried block", "not in sight")

    print("Mining")
    g.move([X, Y + 1, Z])
    sc.block([X + 1, Y + 1, Z + 2], "minecraft:dirt")
    sc.block([X - 1, Y + 1, Z + 2], "minecraft:stone")
    sc.give(("minecraft:stone_pickaxe", 1), ("minecraft:chest", 1), ("minecraft:bread", 5), ("minecraft:bucket", 1),
            ("minecraft:cobblestone", 32))
    g.empty_hand()
    out = g.mine([X + 1, Y + 1, Z + 2])
    check(13 <= out["ticks"] <= 24, f"dirt by hand in {out['ticks']} ticks (15 in the game)")
    g.hold(item="minecraft:stone_pickaxe")
    out = g.mine([X - 1, Y + 1, Z + 2])
    check(10 <= out["ticks"] <= 20, f"stone with a stone pickaxe in {out['ticks']} ticks (12 in the game)")
    tool = next(i for i in g.inventory()["slots"] if i["item"] == "minecraft:stone_pickaxe")
    check(tool.get("damage", tool.get("meta")) == 1, f"the tool wears: {tool}")

    # Its drop flies somewhere near; without this it is picked up by chance during the next checks.
    g.pick_up()
    check(g.count("minecraft:cobblestone") == 33, "picked up the cobblestone")

    print("Windows")
    chest = [X + 1, Y + 1, Z + 1]
    g.hold(item="minecraft:chest")
    g.right_click([X + 1, Y, Z + 1], face="up")
    g.empty_hand()
    g.right_click(chest)
    w = g.window()
    check(w["type"] == "ContainerChest", f"chest window: {w['title']}")
    out = g.transfer(slot_of(w, "minecraft:cobblestone"), to=5, count=10)
    check(out["moved"] == 10 and g.count("minecraft:cobblestone") == 23, "10 of 33 cobblestone into slot 5")
    g.transfer(slot_of(g.window(), "minecraft:bread"))
    check(g.count("minecraft:bread") == 0, "shift-click moves the bread")
    g.close()
    contents = g.inspect(chest)
    check("minecraft:bread" in json.dumps(contents), "inspect shows the contents of the chest")
    g.right_click(chest)
    g.click_slot(slot_of(g.window(), "minecraft:bread"), mode="quick_move")
    g.click_slot(5)
    g.close()
    g.advance(40)  # Closing the window throws the item on the cursor, as in the game.
    g.pick_up()
    check(g.count("minecraft:bread") == 5 and g.count("minecraft:cobblestone") == 33, f"raw clicks: {g.count('minecraft:cobblestone')} cobblestone")
    refused(lambda: g.click_slot(5000), "a slot that is not there", "no slot")

    furnace = [X - 1, Y + 1, Z + 1]
    sc.block(furnace, "minecraft:furnace")
    sc.give(("minecraft:coal", 1), ("minecraft:beef", 1))
    g.right_click(furnace)
    g.transfer(slot_of(g.window(), "minecraft:coal"), to=1)
    g.transfer(slot_of(g.window(), "minecraft:beef"), to=0)
    g.advance(100)
    fields = g.window().get("fields", {})
    check(90 <= fields.get("2", 0) <= 101 and fields.get("3") == 200, f"the furnace window shows its progress: {fields}")
    g.advance(110)
    g.transfer(2)
    g.close()
    check(g.count("minecraft:cooked_beef") == 1, "took the cooked beef out of the furnace")

    print("Items")
    slot = next(i["slot"] for i in g.inventory()["slots"] if i["item"] == "minecraft:cobblestone")
    g.turn(yaw=180, pitch=0)
    g.drop(slot=slot, count=2)
    check(g.count("minecraft:cobblestone") == 31, "dropped 2 items")
    g.advance(20)
    check(any(i["item"] == "minecraft:cobblestone" for i in g.look(kind="items")["items"]), "they lie on the floor")
    s.eval('server.func_184103_al().func_152612_a("' + sc.name + '").func_71024_bL().func_75114_a(10)')
    g.hold(item="minecraft:bread")
    out = g.use(ticks=40)
    check(15 <= g.status()["food"] <= 19 and g.count("minecraft:bread") == 4, f"ate bread: {out}")

    print("Animals")
    sc.animal("cow", [X, Y + 1, Z - 2])
    sc.animal("chicken", [X - 5, Y + 1, Z + 5])
    g.move([X, Y + 1, Z])
    seen = {e["entity"]: e for e in g.look(kind="entities")["entities"]}
    ids = {e["name"]: i for i, e in seen.items()}
    check({"Cow", "Chicken"} <= set(ids), f"look shows {sorted(ids)}")
    g.hold(item="minecraft:bucket")
    g.interact(ids["Cow"])
    check(g.count("minecraft:milk_bucket") == 1, "milked the cow")
    refused(lambda: g.attack(ids["Chicken"]), "hit an animal out of reach", "out of reach")
    g.empty_hand()
    g.move([X - 4, Y + 1, Z + 4])
    g.attack(ids["Chicken"], times=5)
    g.advance(25)
    check("Chicken" not in {e["name"] for e in g.look(kind="entities")["entities"]}, "killed the chicken")


def limits(s, g, name):
    print("Limits")
    refused(lambda: g.act("teleport"), "an unknown verb", "unknown verb")
    refused(lambda: g.act("move", x="a", y=1, z=2), "a wrong argument type", "must be a number")
    refused(lambda: g.act("move"), "missing arguments", "missing argument")
    refused(lambda: g.advance(-5), "a negative wait", "between")
    refused(lambda: g.advance(10 ** 12), "a huge wait", "whole number")
    refused(lambda: g.act("turn", yaw="NaN", pitch=0), "NaN", "must be a number")
    refused(lambda: g.craft("minecraft:dirt", count=-1), "a negative count", "between")
    book = "Quests" in s.admin("campaign_parts")["loaded"]  # not on the server without mods
    totals = g.quests("all")["totals"] if book else None
    g.chat(f"/give {name} minecraft:diamond 64")
    g.chat("/gamemode creative")
    g.chat(f"/gamestage add {name} iron")
    g.chat(f"/bq_admin complete all {name}")
    check(g.count("minecraft:diamond") == 0 and g.status()["game_mode"] == "survival"
          and (not book or g.quests("all")["totals"] == totals), "operator commands do nothing")
    code, _ = raw(s.url, "/admin", g._token, {"verb": "campaign_status", "name": name})
    check(code in (401, 403), f"the agent token does not open /admin: {code}")
    code, _ = raw(s.url, "/agent", "wrong", {"verb": "status"})
    check(code in (401, 403), f"a wrong token does not open /agent: {code}")
    out = s.admin("campaign_reload")
    check(name in out["players"] and g.status()["game_mode"] == "survival", "reload keeps the player online")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lane")
    lane = parser.parse_args().lane
    world = f"verbs-{int(time.time())}"
    copy_world("world-base", world, lane)
    with Server(world, lane=lane) as s:
        g = join(s)
        scenes(s, g, Scene(s, "Player"))
        limits(s, g, "Player")
    print("ALL CHECKS OK" if not failures else f"{len(failures)} CHECKS FAILED: {failures}")
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
