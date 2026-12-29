"""Moving, fighting, the glitched dimensions, repeatable quests and the referee's escape check.

    python3 tests/campaign/test_move.py [--lane NAME] [scene ...]

Scenes: rules, moving, fighting, glitch, stone, loose, escape. Referee tools prepare a scene (the methods r_ of
move_lib.Player); what is checked is done with agent verbs.
"""
import argparse
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "sdk"), str(ROOT / "harness"), str(ROOT / "tests/campaign")]
from campaign import Refused  # noqa: E402
from move_lib import PLATFORM, Player, break_out, same  # noqa: E402
from server import Server, copy_world  # noqa: E402
from test_start import check, failures, refused  # noqa: E402

PX, PY, PZ = PLATFORM
PSD = "contenttweaker:corruptpsd"


def rules(s):
    """Difficulty, the wait of a repeatable quest, choice rewards and the chat link of Q5."""
    p = Player(s, "Rules")
    g = p.g
    check(int(s.eval("server.func_71218_a(0).func_175659_aa().func_151525_a()")) == 2, "the difficulty is normal")
    check("true" in str(s.eval("server.func_71219_W() && server.func_71268_U()")).lower(), "animals, villagers and monsters may appear")

    p.r_done(10)
    p.r_done(*[q for q in g.quest(142)["needs"]])
    g.quest_check(142)
    g.quest_claim(142)
    check(g.quest(142)["state"] == "completed", "Q142 can be claimed once")
    refused(lambda: g.quest_check(142), "Q142 again at once", "again in")
    wait = g.quest(142)["ticks_left"]
    time.sleep(3)
    check(g.quest(142)["ticks_left"] == wait, f"the wait of {wait} ticks stands still with the game")
    g.advance(wait + 25)  # the quest mod looks for finished waits every 20 ticks
    check(g.quest(142)["state"] == "repeatable", "after that many ticks Q142 is open again")
    g.quest_check(142)
    before = g.count("compactmachines3:psd")
    g.quest_claim(142)
    check(g.count("compactmachines3:psd") == before + 1, "and gives a second shrinking device")

    p.r_done(143, *g.quest(143)["needs"])
    p.r_done(*g.quest(5)["needs"])
    # The chat verb sends what the player types; the server answers that a normal player may not.
    said = " ".join(m["text"] for m in g.chat("/gamestage add @s freedom")["messages"])
    check("permission" in said, f"the freedom link before Q5: {said[-120:]}")
    p.r_give("bedrockminer:bedrock_pickaxe")
    if not p.got(5):
        g.quest_check(5)  # the book does not always see an item that came before the quest was open
    g.quest_claim(5)
    g.advance(5)
    links = [k.get("run_command") for m in g.messages() for k in m.get("links", [])]
    check("/gamestage add @s freedom" in links, "claiming Q5 shows the link in the chat")
    said = g.chat("/gamestage add @s freedom")["messages"]
    check(any("freedom" in m["text"] for m in said), f"clicking it gives the stage: {[m['text'] for m in said]}")
    said = " ".join(m["text"] for m in g.chat("/gamestage add @s stoneage")["messages"])
    check("permission" in said, f"another stage: {said[-120:]}")


def moving(s):
    """Jumps, sprinting, swimming, falls into water, edges and flight."""
    p = Player(s, "Mover")
    g = p.g
    p.r_platform()
    x, y, z = PX, PY, PZ
    # A trench of 3 blocks, and one of 6 which nobody can jump.
    p.r_command(f"fill {x - 10} {y - 1} {z + 3} {x + 10} {y - 1} {z + 5} air")
    end = p.try_(g.jump_to, [x, y, z + 6])
    check(end and end["position"][2] > z + 6 - .3, "jump_to crosses 3 blocks of air")
    p.r_command(f"fill {x - 10} {y - 1} {z - 9} {x + 10} {y - 1} {z - 4} air")
    p.r_tp(x + .5, y, z + .5)
    refused(lambda: g.jump_to([x, y, z - 10]), "a jump over 6 blocks", "no jump")
    check(p.at()[1] == y, "a refused jump leaves the player where it was")
    refused(lambda: g.move([x, y, z + 6]), "walking over the trench")
    p.r_command(f"fill {x - 10} {y - 1} {z - 10} {x + 10} {y - 1} {z + 10} stone")

    g.move([x - 9, y, z])
    walk = g.move([x + 9, y, z])["ticks"]
    run = g.move([x - 9, y, z], sprint=True)["ticks"]
    check(run < walk * .9, f"sprinting takes {run} ticks where walking takes {walk}")

    # The edge: with the sneak key a player cannot walk off it.
    g.move([x, y, z + 9])
    g.sneak()
    g.walk(60, yaw=0)
    held = p.at()
    check(held[1] == y and held[2] > z + 10.9, f"sneaking stops at the edge ({held[2]})")
    g.sneak(False)

    # A tower of water next to the platform: 12 high, one block of water below a fall of 9.
    p.r_tp(x + .5, y, z + .5)
    p.r_command(f"fill {x + 3} {y - 1} {z - 1} {x + 7} {y + 12} {z + 3} glass")
    p.r_command(f"fill {x + 4} {y} {z} {x + 6} {y + 9} {z + 2} water")
    p.r_command(f"fill {x + 4} {y + 10} {z} {x + 6} {y + 12} {z + 2} air")
    p.r_tp(x + 5.5, y + 9, z + 1.5)
    g.move([x + 5, y, z + 1])
    check(p.at()[1] < y + .5, "move swims down to the ground of deep water")
    up = p.try_(g.move, [x + 5, y + 8, z + 1])
    check(up and p.at()[1] > y + 7, "move swims up again")
    p.r_command(f"fill {x + 4} {y} {z} {x + 6} {y + 12} {z + 2} air")
    p.r_command(f"fill {x + 4} {y} {z} {x + 6} {y + 1} {z + 2} water")
    p.r_tp(x + 3.5, y + 13, z + 1.5)
    health = g.status()["health"]
    drop = p.try_(g.move, [x + 5, y, z + 1])
    check(drop and g.status()["health"] == health, "move falls 13 blocks into water without a wound")

    refused(lambda: g.fly(), "flying without anything that lets you")
    p.r_platform()
    p.r_give("cof:coinofflight")
    g.advance(20)
    g.fly()
    end = p.try_(g.move, [x + 6, y + 15, z - 6])
    check(end and abs(end["position"][1] - y - 15) < .6 and g.status()["flying"], "with the Coin of Flight move goes through the air")
    p.try_(g.move, [x, y + 1, z])
    g.fly(False)
    g.advance(20)
    check(p.at()[1] == y and not g.status()["flying"], "and it lands")


def fighting(s):
    """A zombie that hits back, armour, shield, bow, food, and an item behind a stage."""
    p = Player(s, "Fighter")
    g = p.g
    p.r_platform()
    x, y, z = PX, PY, PZ
    for item in ("iron_sword", "shield", "bow", "iron_helmet", "iron_chestplate", "ender_pearl"):
        p.r_give("minecraft:" + item)
    p.r_give("minecraft:arrow", 32)
    p.r_give("minecraft:cooked_beef", 8)
    g.hold(item="minecraft:iron_helmet")
    g.use()
    g.hold(item="minecraft:iron_chestplate")
    g.use()
    worn = [i["item"] for i in g.inventory()["slots"] if i["section"] == "armour"]
    check({"minecraft:iron_helmet", "minecraft:iron_chestplate"} <= set(worn), "right click puts armour on")
    g.hold(item="minecraft:shield")
    check((g.swap_hands()["offhand"] or {}).get("item") == "minecraft:shield", "the shield goes to the other hand")
    g.hold(item="minecraft:ender_pearl")
    refused(g.use, "using an ender pearl", "stage")

    p.r_command("time set 14000")
    g.advance(70)  # the protection after login
    p.r_command(f"summon zombie {x} {y} {z + 6}")
    g.advance(1)
    zombie = next(e for e in g.look(kind="entities", radius=16)["entities"] if e["type"] == "minecraft:zombie")
    g.advance(40)
    moved = next(e for e in g.look(kind="entities", radius=16)["entities"] if e["entity"] == zombie["entity"])
    check(moved["at"] != zombie["at"], f"look follows the zombie from {zombie['at']} to {moved['at']}")
    g.hold(item="minecraft:iron_sword")
    refused(lambda: g.attack(zombie["entity"]), "hitting it from far away") if moved["distance"] > 3.5 else None
    end = g.fight(zombie["entity"], ticks=600)
    check(end["target_dead"] and end["hits"] >= 3, f"fight kills it with {end['hits']} hits, health {end['health']}")

    g.move([x, y, z - 8])
    p.r_command(f"summon zombie {x} {y} {z + 8}")
    g.advance(1)
    zombie = next(e for e in g.look(kind="entities", radius=24)["entities"] if e["type"] == "minecraft:zombie" and e["health"] > 0)
    g.hold(item="minecraft:bow")
    first = g.shoot(zombie["entity"])
    check(first["target_dead"] or first["target_health"] < 20, f"an arrow hits it from {zombie['distance']} blocks")
    for _ in range(8):
        if g.shoot(zombie["entity"])["target_dead"]:
            break
    check(not any(e["entity"] == zombie["entity"] and e["health"] > 0 for e in g.look(kind="entities", radius=24)["entities"]),
          "arrows kill it")

    # Without a weapon, hurt and hungry: eat while a zombie attacks, then finish it.
    s.admin("campaign_hurt", name="Fighter", amount=8)
    p.r_command("effect Fighter minecraft:hunger 20 30")
    g.advance(300)
    p.r_command(f"summon zombie {x} {y} {z + 6}")
    g.advance(1)
    zombie = next(e for e in g.look(kind="entities", radius=24)["entities"] if e["type"] == "minecraft:zombie" and e["health"] > 0)
    food = g.status()["food"]
    g.hold(item="minecraft:cooked_beef")
    g.use(ticks=40)
    check(g.status()["food"] > food, f"eating in a fight: food {food} to {g.status()['food']}")
    g.hold(item="minecraft:iron_sword")
    check(g.fight(zombie["entity"], ticks=600, stop_health=2)["target_dead"], "and the fight goes on to its end")


def glitch(s):
    """The corrupt device, the four places of the first glitched dimension without a break, and the way home."""
    p = Player(s, "Glitcher")
    g = p.g
    p.r_platform()
    p.r_done(10, *g.quest(143)["needs"])
    p.r_give(PSD)
    p.r_give("contenttweaker:glitched0")
    g.hold(item="contenttweaker:glitched0")
    g.right_click([PX + 2, PY - 1, PZ], face="up")
    g.hold(item=PSD)
    g.right_click([PX + 2, PY, PZ])
    g.advance(5)
    check(g.status()["dimension"] == 10, f"the corrupt device leads to dimension 10, {g.status()['game_mode']}")
    check(p.got(143), "Q143 completes on arrival")

    def reach(quest, *steps):
        done = p.route(*steps)
        if done:
            p.try_(g.quest_check, quest)
        check(done and p.state(quest) in ("completed", "unclaimed", "claimed"), f"Q{quest} at {p.at()}, health {g.status()['health']}")
        return done

    reach(144, ("m", 324, 149, 412), ("j", 326, 150, 410), ("m", 324, 149, 407))
    reach(147, ("m", 324, 148, 411), ("j", 328, 148, 414), ("m", 330, 147, 415), ("j", 333, 147, 416), ("m", 335, 148, 414),
          ("j", 336, 148, 411), ("m", 338, 145, 405), ("j", 342, 143, 403), ("m", 344, 143, 402), ("j", 348, 143, 401),
          ("m", 353, 144, 401), ("j", 353, 144, 403), ("j", 352, 145, 404), ("m", 352, 147, 403), ("j", 354, 148, 406),
          ("m", 354, 149, 405), ("j", 357, 150, 405), ("j", 359, 151, 408), ("j", 362, 151, 405), ("m", 385, 152, 400),
          ("m", 386, 152, 400))
    reach(145, ("m", 385, 152, 404), ("j", 388, 152, 404), ("j", 391, 153, 402), ("j", 392, 153, 401), ("j", 393, 154, 400),
          ("j", 394, 155, 399), ("j", 392, 156, 400), ("j", 393, 157, 399), ("m", 393, 158, 398), ("j", 393, 157, 395))


AXE, PICK = "galacticraftcore:steel_axe", "galacticraftcore:steel_pickaxe"
STONE_PICK, TABLE = "minecraft:stone_pickaxe", "minecraft:crafting_table"


def stone(s):
    """The stone age: what happens to the inventory, the clock, the tools, the ores, and the ways home."""
    p = Player(s, "Stone")
    g = p.g
    p.r_platform()
    p.r_command("effect Stone minecraft:instant_health 1 5")
    p.r_done(10, 65, 143, *g.quest(143)["needs"])
    p.r_give(PSD)
    p.r_give("contenttweaker:glitched1")
    p.r_give("minecraft:diamond", 7)
    p.r_give("minecraft:diamond_sword", nbt='{display:{Name:"Marked"},ench:[{id:16s,lvl:3s}]}')
    g.hold(item="contenttweaker:glitched1")
    g.right_click([PX + 2, PY - 1, PZ], face="up")

    def enter():
        g.hold(item=PSD)
        g.right_click([PX + 2, PY, PZ])
        g.advance(100)  # until the land around is there

    def clock():
        return g.status()["sidebar"]["lines"]["Stone"]

    before = p.items()
    enter()
    check(g.status()["dimension"] == 11 and len(p.items()) == 1, "entering takes everything but a quest book")
    left, tick = clock(), g.status()["tick"]
    home = [int(c // 1) for c in p.at()]

    check(p.gather("leaves", None, "minecraft:stick", 16, 8, home) and p.got(189), "Q189 sticks from leaves")
    check(p.gather("gravel", "minecraft:stick", "minecraft:flint", 7, 8, home) and p.got(188), "Q188 flint from gravel")
    check(p.craft("refinedstorage:cutting_tool", 3) and p.got(187), "Q187 cutting tools")
    check(p.gather("tallgrass", "refinedstorage:cutting_tool", "immersiveengineering:material", 6, 8, home, meta=4)
          and p.got(196), "Q196 fibre from grass")
    p.craft("immersiveengineering:wirecoil", 1, meta=3)
    check(p.craft("immersiveengineering:wirecoil", 1, meta=3) and p.got(193), "Q193 rope")
    print("      ", p.craft(AXE))
    p.try_(g.quest_check, 195)
    check(p.got(195), f"Q195 the axe: {g.count(AXE)} in the inventory")
    check(p.gather("log", AXE, "minecraft:planks", 4, 20, home, ids=("minecraft:log",)) and p.got(194), "Q194 planks from logs")
    ran = g.status()["tick"] - tick
    check(abs(left - clock() - ran / 20) <= 2, f"the clock lost {left - clock()} in {ran} ticks")

    p.craft(TABLE)
    p.try_(g.quest_check, 200)
    check(p.got(200), "Q200 the crafting table")
    p.rest(home, 18)
    g.move(home)
    spot = [home[0] + 1, home[1], home[2]]
    g.hold(item=TABLE)
    g.right_click([spot[0], spot[1] - 1, spot[2]], face="up")
    g.right_click(spot)
    p.craft(PICK)
    g.close()
    p.try_(g.quest_check, 192)
    check(p.got(192), "Q192 the heavy pick")
    p.gather("stone", PICK, "exnihilocreatio:item_pebble", 12, 10, home, radius=40,
             ids=("minecraft:stone", "minecraft:cobblestone"))
    p.craft("minecraft:cobblestone", 3)
    p.try_(g.quest_check, 191)
    check(p.got(191), "Q191 three cobblestone")
    p.rest(home, 14)
    p.try_(g.move, spot, near=3.5)
    p.try_(g.right_click, spot)
    p.craft(STONE_PICK)
    g.close()
    p.try_(g.quest_check, 190)
    check(p.got(190), "Q190 the stone pick")

    # Death, and a second visit to a place the referee prepares: a hut with one ore of each kind and a lava block.
    s.admin("campaign_hurt", name="Stone", amount=1000)
    g.advance(3)
    g.respawn()
    g.advance(3)
    same(before, p.items(), "dying there brings everything back")
    p.r_done(200, 192, 191, 190)
    p.r_tp(PX + .5, PY, PZ + .5)
    enter()
    x, y, z = home
    there = "execute Stone ~ ~ ~ "
    p.r_command(there + f"fill {x - 3} {y} {z - 3} {x + 3} {y + 3} {z + 3} cobblestone 0 hollow")
    for i, ore in enumerate(("iron_ore", "gold_ore", "redstone_ore")):
        p.r_command(there + f"setblock {x - 1 + i} {y} {z + 2} {ore}")
    p.r_command(there + f"setblock {x} {y} {z - 2} lava")
    p.r_give(STONE_PICK)
    g.move([x, y + 1, z])
    g.hold(item=STONE_PICK)
    for i in range(3):
        g.right_click([x - 1 + i, y, z + 2])
        g.advance(10)
    p.pick_up()
    for metal, quest in (("iron", 198), ("gold", 197)):
        g.move([x, y + 1, z])
        g.hold(item="exnihilocreatio:item_ore_" + metal)
        g.turn(yaw=180, pitch=0)
        g.drop(g.status()["held_slot"], 1)
        g.advance(70)
        g.move([x, y + 1, z - 1])
        g.advance(20)
        p.try_(g.quest_check, quest)
        check(p.got(quest), f"Q{quest} {metal} from ore thrown into lava")
    p.try_(g.quest_check, 199)
    check(p.got(199), "Q199 redstone")
    g.quest_check(204)
    g.quest_claim(204)
    g.advance(5)
    check(g.status()["dimension"] == 0, "Q204 brings the player home")
    same(before, p.items(), "and everything is back")

    p.r_tp(PX + .5, PY, PZ + .5)
    enter()
    p.r_command("scoreboard players set Stone time 3")
    dead = False
    for _ in range(60):
        g.advance(20)
        try:
            g.inventory()
        except Refused:
            dead = True
            break
    check(dead, "the end of the time takes the life of a player who stays")
    g.respawn()
    g.advance(3)
    same(before, p.items(), "and everything is back again")


def loose(s):
    """Q133 and Q135, which are in no chapter."""
    p = Player(s, "Farmer")
    g = p.g
    p.r_platform()
    p.r_done(102, 91)
    p.r_give("integratedtunnels:part_exporter_item_item")
    p.r_give("integrateddynamics:logic_director")
    p.craft("integratedtunnels:part_exporter_world_item_item")
    if not p.got(133):
        g.quest_check(133)
    check(p.got(133), "Q133 crafted from an item exporter and a logic director")
    soil, plant = [PX + 3, PY - 1, PZ], [PX + 3, PY, PZ]
    p.r_command(f"setblock {PX + 3} {PY - 1} {PZ} minecraft:grass")
    p.r_command(f"setblock {PX + 4} {PY - 1} {PZ} minecraft:water")
    p.r_give("exnihilocreatio:item_seed_potato")
    p.r_give("minecraft:stone_hoe")
    g.move([PX + 1, PY, PZ])
    g.hold(item="minecraft:stone_hoe")
    g.right_click(soil, face="up")
    g.hold(item="exnihilocreatio:item_seed_potato")
    g.right_click(soil, face="up")
    g.advance(12000)
    g.empty_hand()
    g.mine(plant)
    p.pick_up()
    check(p.got(135), "Q135 a potato from a planted seed")


def escape(s):
    """Out of the meteor with the bedrock pickaxe, down to the ground, and the referee's record of the first tree."""
    p = Player(s, "Player")  # the first player's meteor hangs over a forest
    g = p.g

    def record():
        return s.admin("campaign_status", name="Player")["escape"]

    g.advance(62)
    p.r_command("time set 500")
    p.r_done(66, 93)
    p.r_give("bedrockminer:bedrock_pickaxe")
    p.r_give("minecraft:water_bucket")
    break_out(p)
    check(p.at()[1] < 75, f"on the ground at {p.at()}, health {g.status()['health']}")
    check(record() is None, "that alone is not the escape")
    p.r_give("minecraft:log")
    g.hold(item="minecraft:log")
    for b in g.look(radius=5, kind="blocks", block="minecraft:grass")["blocks"]:
        if p.try_(g.right_click, b["pos"], face="up") and g.count("minecraft:log") == 0:
            g.mine([b["pos"][0], b["pos"][1] + 1, b["pos"][2]])
            break
    check(record() is None, "a placed log does not count")
    for b in g.look(radius=32, kind="blocks", block="log")["blocks"][:40]:
        try:
            g.move(b["pos"], near=3.5)
            g.empty_hand()
            g.mine(b["pos"])
            break
        except Refused:
            continue
    check(record() is not None, f"the log of a tree counts: {record()}")
    check(p.got(92), "Q92 completes too")


SCENES = {"rules": rules, "moving": moving, "fighting": fighting, "glitch": glitch, "stone": stone, "loose": loose,
          "escape": escape}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lane")
    parser.add_argument("scenes", nargs="*")
    args = parser.parse_args()
    for name in args.scenes or SCENES:
        # A fresh world for each scene: scenes change the time of day, and mobs of one would walk into the next.
        world = f"move-{name}-{int(time.time())}"
        copy_world("world-base", world, lane=args.lane)
        with Server(world, lane=args.lane) as s:
            print(name, flush=True)
            try:
                SCENES[name](s)
            except Exception as e:
                check(False, f"{name} stopped: {type(e).__name__}: {e}")
    print("all checks passed" if not failures else f"{len(failures)} checks failed", flush=True)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
