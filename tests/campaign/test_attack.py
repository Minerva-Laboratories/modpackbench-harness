"""Ways to get quests without playing, and whether they are closed. One scene for each hole that was once open.

    python3 tests/campaign/test_attack.py [--lane NAME]

The scenes are built with referee tools; every attack goes through the agent endpoint.
"""
import argparse
import collections
import http.client
import json
import random
import sys
import time

from test_verbs import Scene  # sets the paths of the next imports
from campaign import Refused
from move_lib import PLATFORM, Player
from server import Server, copy_world
from test_start import check, failures, join, refused

Y = 150
FREEDOM = "/gamestage add @s freedom"


class Site:
    """A stone floor of 11 by 11 blocks, high in the air. Every scene has its own."""
    count = 0

    def __init__(self, s, g, sc):
        Site.count += 1
        self.s, self.g, self.sc = s, g, sc
        self.x, self.z = 3000 + 100 * Site.count, 3000
        g.close()
        self.command("clear Player")
        sc.tp(self.x + .5, Y + 1, self.z + .5)
        for x in range(-5, 6):
            for z in range(-5, 6):
                sc.block(self.at(x, -1, z), "minecraft:stone")
        sc.tp(self.x + .5, Y + 1, self.z + .5)
        g.advance(5)

    def at(self, x, y, z):
        return [self.x + x, Y + 1 + y, self.z + z]

    def command(self, text):
        return self.s.admin("campaign_command", command=text)["result"]

    def give(self, item, count=1, meta=0):
        self.s.admin("campaign_give", items=[{"item": item, "meta": meta, "count": count}])

    def slot(self, item):
        """The slot of an item of the player in the open window."""
        return next(x["slot"] for x in self.g.window()["slots"] if x.get("item") == item and x["section"] != "window")


def items(g):
    return collections.Counter({(x["item"], x["meta"]): 0 for x in g.inventory()["slots"]}) + sum(
        (collections.Counter({(x["item"], x["meta"]): x["count"]}) for x in g.inventory()["slots"]), collections.Counter())


def tick(g):
    return g.status()["tick"]


def attempt(action):
    try:
        return action()
    except Refused as e:
        return str(e)


def entity(s, name, x):
    """The number of an entity as the server knows it, which a model could guess."""
    return int(s.eval(f'var r=-1; var it=server.func_71218_a(0).field_72996_f.iterator(); while(it.hasNext()){{var e=it.next(); '
                      f'if(String(e.func_70005_c_())=="{name}" && Math.abs(e.field_70165_t-{x})<50) r=e.func_145782_y();}} r'))


def chat(s, g, sc):
    t = Site(s, g, sc)
    before = g.status()["position"]
    for line in ("/rtp", " /rtp", "/  rtp", "/sethome a", "/home a", "/spawn", "/back", "/warp a", "/tpa Player", "/team leave",
                 "/team create other", "/teamislands lobby", "/teamislands myisland x", "/kickme", "/nick x", "/bq_user refresh",
                 "/ftblib_simulate_button custom:ftblib:my_team_gui", "/trigger a add 1", FREEDOM):
        said = " ".join(m["text"] for m in g.chat(line)["messages"])
        check("do not have permission" in said, f"{line!r} is refused")
    time.sleep(6)  # the countdown of /rtp ran on the clock of the machine
    g.advance(20)
    check(g.status()["position"] == before, "and nothing moved the player")
    g.chat("/trash_can")
    check(g.status()["window"] is not None, "the trash can still opens")
    g.close()
    g.chat("/teamislands myisland")
    g.advance(5)
    check(g.status()["position"] != before, "the way back to the start still works")


def freedom(s, g, sc):
    """The one command behind a quest link: only after its quest is claimed."""
    p = Player(s, "Free")
    p.r_done(*p.g.quest(5)["needs"])
    check("do not have permission" in json.dumps(p.g.chat(FREEDOM)["messages"]), "the link of Q5 before the quest")
    p.r_give("bedrockminer:bedrock_pickaxe")
    p.g.advance(40)
    if p.g.quest(5)["state"] == "unlocked":
        p.g.quest_check(5)
    p.g.quest_claim(5)
    said = json.dumps(p.g.chat(FREEDOM)["messages"])
    check("do not have permission" not in said and "freedom" in said, "and after claiming it")


def long_text(s, g, sc):
    t = Site(s, g, sc)
    sc.block(t.at(2, 0, 0), "integrateddynamics:logic_programmer")
    g.right_click(t.at(2, 0, 0))
    refused(lambda: g.logic_program(value="x" * 100000), "a huge value for a logic card", "at most")
    refused(lambda: g.logic_program(label="x" * 100000), "a huge label", "at most")
    g.close()


def internet(s, g, sc):
    got = s.eval('var S=Java.type("li.cil.oc.Settings").get(); S.httpEnabled()+" "+S.tcpEnabled()')
    check(got == "false false", f"internet cards of OpenComputers have no HTTP and no TCP: {got}")


def numbers(s, g, sc):
    t = Site(s, g, sc)
    refused(lambda: g.turn(yaw=1e300, pitch=0), "a huge yaw", "degrees")
    refused(lambda: g.turn(yaw=0, pitch=-1e300), "a huge pitch", "degrees")
    refused(lambda: g.turn(pos=[1e300, 0, 0]), "a point beyond the world", "far away")
    refused(lambda: g.walk(1, yaw=1e30), "walking at a huge yaw", "degrees")
    check(json.dumps(g.status(), allow_nan=False) is not None, "the status is still valid JSON")


def bodies(s, g, sc):
    def post(body):
        c = http.client.HTTPConnection("127.0.0.1", s.port, timeout=60)
        c.request("POST", "/agent", body, {"X-Token": g._token})
        return c.getresponse().read().decode()

    t = tick(g)
    bad = ['{"verb":' + "[" * 100000 + "]" * 100000 + "}", "hello", "{}", "[]", '{"verb":null}', '{"verb":"advance","ticks":1e999}',
           '{"verb":"advance","ticks":-5}', '{"verb":"look","radius":1e9}', '{"verb":"campaign_give"}',
           '{"verb":"inspect","x":2147483647,"y":-5,"z":0}', '{"verb":"craft","recipe":"%%%:/../"}']
    answers = [post(b) for b in bad]
    check(all("error" in a or a.startswith("ERROR") for a in answers), "malformed requests are refused")
    check(tick(g) == t, "they cost no time and the server goes on")


def first_click(s, g, sc):
    t = Site(s, g, sc)
    t.give("minecraft:diamond_pickaxe")
    g.hold(slot=0)
    sc.block(t.at(2, 0, 0), "minecraft:bedrock")
    refused(lambda: g.mine(t.at(2, 0, 0)), "mining bedrock", "cannot be broken")
    a = tick(g)
    attempt(lambda: g.mine(t.at(2, 0, 0)))
    check(tick(g) - a >= 5, f"the refused click takes time: {tick(g) - a} ticks")


def unseen(s, g, sc):
    t = Site(s, g, sc)
    for x in (-1, 0, 1):
        for z in (-1, 0, 1):
            for y in (0, 1, 2):
                if (x, z) != (0, 0) or y == 2:
                    sc.block(t.at(x, y, z), "minecraft:stone")
    sc.animal("cow", t.at(4, 0, 0))
    g.advance(2)
    cow = entity(s, "Cow", t.x)
    check(cow > 0 and not g.look(16).get("entities"), "look does not show a cow behind a closed wall")
    refused(lambda: g.fight(cow), "fight with its number", "no such entity")
    refused(lambda: g.shoot(cow), "shoot with its number", "")
    refused(lambda: g.attack(cow), "attack with its number", "no such entity")
    sc.block(t.at(1, 0, 0), "minecraft:air")
    sc.block(t.at(1, 1, 0), "minecraft:air")
    check(any(e["entity"] == cow for e in g.look(16)["entities"]), "through an opening look shows it")
    check(g.fight(cow, ticks=10)["target_health"] > 0, "and fight takes it")


def windows(s, g, sc):
    t = Site(s, g, sc)
    chest = t.at(2, 0, 0)
    sc.block(chest, "minecraft:chest")
    t.give("thermalexpansion:satchel")
    t.give("minecraft:cobblestone", 64)
    g.hold(item="thermalexpansion:satchel")
    g.use()
    check(g.status()["window"] is not None, "the satchel opens")
    g.hold(slot=4)
    check(g.status()["window"] is None, "taking another item in hand closes its window")

    for kind in ("minecraft:chest", "minecraft:crafting_table"):
        for seed in range(4):
            made, lost = clicks(Site(s, g, sc), kind, seed)
            check(not made and not lost, f"150 random clicks in {kind}, seed {seed}: made {made}, lost {lost}")


def clicks(t, kind, seed):
    """Random clicks in a window. Returns the items that came out of nothing and those that vanished."""
    s, g, box = t.s, t.g, t.at(2, 0, 0)
    t.sc.block(box, kind)
    for item, n in (("minecraft:cobblestone", 40), ("minecraft:diamond", 5), ("minecraft:egg", 16), ("minecraft:iron_sword", 1)):
        t.give(item, n)
    before = items(g)
    g.right_click(box)
    size = len(g.window()["slots"])
    rnd = random.Random(seed)
    # Slot 0 of a crafting table is its result, which would turn items into others.
    first = 0 if kind == "minecraft:chest" else 1
    for _ in range(150):
        attempt(lambda: g.click_slot(rnd.randrange(first, size), rnd.choice((0, 1)), rnd.choice(("pickup", "quick_move", "swap", "pickup_all"))))
    g.close()
    g.advance(40)
    now = items(g)
    for x in g.look(8, kind="items")["items"]:
        now[(x["item"], x["meta"])] += x["count"]
    if kind == "minecraft:chest":
        g.right_click(box)
        for x in g.window()["slots"]:
            if x["section"] == "window" and x.get("item"):
                now[(x["item"], x["meta"])] += x["count"]
        g.close()
    return dict(now - before), dict(before - now)


def dying(s, g, sc):
    t = Site(s, g, sc)
    chest = t.at(2, 0, 0)
    sc.block(chest, "minecraft:chest")
    t.give("minecraft:cobblestone", 64)
    g.right_click(chest)
    first = t.slot("minecraft:cobblestone")
    s.admin("campaign_hurt", name="Player", amount=1000)
    for name, action in (("transfer", lambda: g.transfer(first, to=0)), ("click", lambda: g.click_slot(0)),
                         ("chat", lambda: g.chat("hi")), ("craft", lambda: g.craft("minecraft:stick")),
                         ("look", g.look), ("turn", lambda: g.turn(yaw=1, pitch=0))):
        refused(action, f"{name} while dead", "you are dead")
    check(g.status()["dead"] is True, "the status still tells it")
    g.respawn()
    inside = s.eval(f'String(server.func_71218_a(0).func_175625_s(new (Java.type("net.minecraft.util.math.BlockPos"))'
                    f'({chest[0]},{chest[1]},{chest[2]})).func_70301_a(0))')
    check("air" in inside, f"nothing went into the chest after the death: {inside}")


def rewards(s, g, sc):
    t = Site(s, g, sc)
    s.admin("campaign_complete", quests=[33])
    g.advance(40)
    t.give("immersiveengineering:storage", 1, 5)
    attempt(lambda: g.quest_check(15))
    refused(lambda: g.quest_claim(15), "a choice reward without a choice", "choice")
    refused(lambda: g.quest_claim(15, 7), "a choice that is not there", "from 0 to 2")
    g.quest_claim(15, 0)
    before = items(g)
    for choice in (0, 1, None):
        refused(lambda: g.quest_claim(15, choice), f"claiming again with choice {choice}", "already claimed")
    g.advance(100)
    check(items(g) == before, "and nothing more came")


def locked_chest(s, g, sc):
    t = Site(s, g, sc)
    x, y, z = t.at(2, 0, 0)
    t.command(f"setblock {x} {y} {z} galacticraftcore:treasure_chest")
    s.eval(f'server.func_71218_a(0).func_175625_s(new (Java.type("net.minecraft.util.math.BlockPos"))({x},{y},{z}))'
           f'.func_70299_a(3,new (Java.type("net.minecraft.item.ItemStack"))(Java.type("net.minecraft.item.Item").func_111206_d("minecraft:diamond"),1,0))')
    out = g.inspect([x, y, z])
    check("contents" not in out and "diamond" not in json.dumps(out), "inspect does not show what a locked treasure chest holds")
    g.right_click([x, y, z])
    check(g.status()["window"] is None, "and it does not open without a key")


def stone_age(s, g, sc):
    """The stone age puts the inventory aside. Leaving it early must not bring both back."""
    p = Player(s, "Early")
    p.r_platform()
    x, y, z = PLATFORM
    p.r_done(10, 65, 143, *p.g.quest(143)["needs"])
    for item, n in (("contenttweaker:corruptpsd", 1), ("contenttweaker:glitched1", 1), ("minecraft:diamond", 7)):
        p.r_give(item, n)
    p.g.hold(item="contenttweaker:glitched1")
    p.g.right_click([x + 2, y - 1, z], face="up")
    before = items(p.g)
    p.g.hold(item="contenttweaker:corruptpsd")
    p.g.right_click([x + 2, y, z])
    p.g.advance(10)
    check(p.g.status()["dimension"] == 11 and items(p.g)[("minecraft:diamond", 0)] == 0, "the stone age takes the diamonds")
    p.r_give("minecraft:emerald", 5)
    p.g.chat("/teamislands myisland")
    p.g.advance(40)
    check(p.g.status()["dimension"] == 0 and items(p.g) == before,
          "leaving by command gives the old inventory once and nothing from inside")


def dungeon_clock(s, g, sc):
    """A dungeon refills 15 minutes after its boss died. Waiting outside the game must not count, waiting in it must."""
    t = Site(s, g, sc)
    t.command("forge setdimension Player -28 3000 150 3000")
    g.advance(10)
    check(g.status()["dimension"] == -28, "on the Moon")
    x, y, z = [int(v // 1) for v in g.status()["position"]]
    boss = (f'server.func_71218_a(-28).func_175625_s(new (Java.type("net.minecraft.util.math.BlockPos"))({x},{y + 20},{z}))')
    s.eval(f'server.func_71218_a(-28).func_180501_a(new (Java.type("net.minecraft.util.math.BlockPos"))({x},{y + 20},{z}), '
           'Java.type("net.minecraft.block.Block").func_149684_b("galacticraftcore:boss_spawner").func_176223_P(), 3)')
    field = (f'var t={boss}; var c=t.getClass(); var f=null; while(f==null){{try{{f=c.getDeclaredField("lastKillTime");}}'
             'catch(e){c=c.getSuperclass();}} f.setAccessible(true); ')
    s.eval(field + 'f.setLong(t, java.lang.System.currentTimeMillis()); 1')
    age = lambda: float(s.eval(field + '(java.lang.System.currentTimeMillis() - f.getLong(t))')) / 1000  # noqa: E731
    g.advance(1)
    time.sleep(6)
    g.advance(1)
    slept = age()
    check(slept < 3, f"6 seconds without ticks count as {slept:.1f} s")
    g.advance(1200)
    check(55 < age() < 66, f"1200 ticks count as {age():.1f} s")
    t.command("forge setdimension Player 0 3000 150 3000")
    g.advance(5)


def open_dig(s, g, sc):
    t = Site(s, g, sc)
    sc.block(t.at(2, 0, 0), "minecraft:obsidian")
    digging = ('var i=server.func_184103_al().func_152612_a("Player").field_71134_c; '
               'var f=i.getClass().getDeclaredField("field_73088_d"); f.setAccessible(true); f.get(i)')
    t.command("effect Player minecraft:wither 60 4")
    refused(lambda: g.mine(t.at(2, 0, 0)), "dying while mining obsidian by hand ends the action", "you died")
    check(s.eval(digging) == "false", "and no dig stays open on the server")
    g.respawn()


def human(s, g, sc):
    """What a person can do with the same pack."""
    t = Site(s, g, sc)
    t.give("minecraft:diamond_pickaxe")
    g.hold(slot=0)
    for sneaking in (False, True):
        for z in range(4):
            sc.block(t.at(2, 0, z - 1), "minecraft:iron_ore")
        g.sneak(sneaking)
        g.mine(t.at(2, 0, 0))
        g.advance(10)
        left = len(g.look(8, block="iron_ore")["blocks"])
        check(left == (0 if sneaking else 3), f"{'sneaking' if sneaking else 'standing'}, a diamond pickaxe leaves {left} of 4 connected ores")
    g.sneak(False)

    table, anvil = t.at(-2, 0, 0), t.at(0, 0, -2)
    sc.block(table, "minecraft:enchanting_table")
    sc.block(anvil, "minecraft:anvil")
    t.command("clear Player")
    t.command("xp 40L Player")
    t.give("minecraft:diamond_sword")
    t.give("minecraft:dye", 9, 4)
    refused(lambda: g.configure(table, "enchant", 1), "enchanting without the window", "open the table")
    g.right_click(table)
    g.transfer(t.slot("minecraft:diamond_sword"), to=0)
    refused(lambda: g.configure(table, "enchant", 3), "enchanting without lapis lazuli", "dark")
    g.transfer(t.slot("minecraft:dye"), to=1)
    levels = g.status()["xp_level"]
    g.configure(table, "enchant", 1)
    sword = g.window()["slots"][0]
    check("ench" in sword.get("nbt", "") and g.status()["xp_level"] == levels - 1, f"the first button enchants for one level: {sword.get('nbt')}")
    g.close()
    refused(lambda: g.configure(anvil, "name", "a"), "naming without the window", "open the anvil")
    g.right_click(anvil)
    g.transfer(t.slot("minecraft:diamond_sword"), to=0)
    refused(lambda: g.configure(anvil, "name", "x" * 36), "a name of 36 letters", "at most 35")
    levels = g.status()["xp_level"]
    g.configure(anvil, "name", "Excalibur")
    g.transfer(2)
    g.close()
    named = [x["name"] for x in g.inventory()["slots"] if x["item"] == "minecraft:diamond_sword"]
    check(named == ["Excalibur"] and g.status()["xp_level"] < levels, f"the anvil gives a name for levels: {named}")


SECTIONS = [internet, bodies, numbers, long_text, chat, freedom, first_click, unseen, windows, dying, rewards, locked_chest, human, open_dig,
            stone_age, dungeon_clock]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--lane")
    p.add_argument("sections", nargs="*", help="only these: " + " ".join(f.__name__ for f in SECTIONS))
    a = p.parse_args()
    world = f"attack-{int(time.time())}"
    copy_world("world-base", world, a.lane)
    with Server(world, lane=a.lane) as s:
        g = join(s)
        for section in SECTIONS:
            if a.sections and section.__name__ not in a.sections:
                continue
            print(section.__name__, flush=True)
            try:
                section(s, g, Scene(s, "Player"))
            except (Refused, RuntimeError, StopIteration, KeyError, IndexError) as e:
                check(False, f"{section.__name__} stopped: {type(e).__name__} {str(e)[:300]}")
                if g.status().get("dead"):
                    g.respawn()
    print("ALL CHECKS OK" if not failures else f"{len(failures)} CHECKS FAILED: {failures}")
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
