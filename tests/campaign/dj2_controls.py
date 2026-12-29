"""scan and step: what moves is seen with its speed, and several keys are down in the same tick. Without mods too (--lane plain), but for the bosses."""
import math
import time

from dj2 import Refused, Stage, check, show
from dj2_mechanics import hold


def only(seen, name):
    """The nearest one that lives."""
    return next((e for e in seen["entities"] if name in e["name"].lower() and e.get("health", 1) > 0), None)


def moving(st: Stage):
    """A zombie that walks up: speed, distance, nothing behind a wall, no game time."""
    g = st.game
    st.command("time set 14000")
    x, y, z = st.at(10, 0, 0)
    st.command(f"summon minecraft:zombie {x} {y} {z} {{HandItems:[{{}},{{}}],ArmorItems:[{{}},{{}},{{}},{{}}]}}")
    for _ in range(100):  # until it has seen the player
        g.advance(2)
        if (only(g.scan(), "zombie") or {"speed": [0]})["speed"][0] < -0.05:
            break
    a = g.scan()
    began = time.time()
    for _ in range(50):
        g.scan()
    each = (time.time() - began) / 50
    b = g.scan()
    check(b["tick"] == a["tick"] and each < 0.05, f"a scan takes no game time and {each * 1000:.1f} ms")
    zombie = only(b, "zombie")
    show(zombie)
    check(zombie["speed"][0] < -0.05 and zombie["hostile"] and zombie["max_health"] == 20, "it walks towards the player, and that is seen")
    before = zombie["distance"]
    g.step(ticks=10, look=zombie["entity"])
    after = only(g.scan(), "zombie")
    check(after["distance"] < before - 0.5, f"nearer: {before} then {after['distance']}")
    for dy in range(3):
        for dz in range(-3, 4):
            st.put(2, dy, dz, "minecraft:stone")
    check(only(g.scan(), "zombie") is None, "behind a wall it is not listed")
    st.command("kill @e[type=zombie]")


def shooting(st: Stage):
    """A skeleton draws, an arrow flies, and the step ends when it hits. With the shield up nothing happens."""
    g = st.game
    st.command("time set 14000")
    x, y, z = st.at(9, 0, 0)
    st.command(f"summon minecraft:skeleton {x} {y} {z} {{HandItems:[{{id:bow,Count:1}},{{}}],ArmorItems:[{{}},{{}},{{}},{{id:leather_helmet,Count:1}}]}}")
    signs, arrows = set(), []
    for _ in range(300):
        seen = g.scan()
        archer = only(seen, "skeleton")
        if archer:
            signs |= set(archer.get("signs", [])) | ({"draws"} if "uses" in archer else set())
        arrows += [p for p in seen["projectiles"] if not p.get("yours")]
        if arrows and "draws" in signs:
            break
        g.step(ticks=1)
    show({"signs": sorted(signs), "arrow": arrows[:1]})
    check("draws" in signs and "aims" in signs, "the skeleton is seen to aim and to draw its bow")
    check(arrows and arrows[0]["speed"][0] < -0.5, "the arrow is seen in the air, with its speed")
    r = g.step(ticks=200, stop_on_hit=True)
    show(r)
    check(r["ticks"] < 200 and "stopped" in r and r["hurt_by"][0]["by"] == "Skeleton", "the step ends when an arrow hits")
    st.command(f"effect {st.name} minecraft:instant_health 1 5")
    st.command(f"replaceitem entity {st.name} slot.weapon.offhand minecraft:shield")
    g.step(look=archer["entity"], use=True, ticks=10)
    r = g.step(look=archer["entity"], use=True, stop_on_hit=True, ticks=200)
    show(r)
    check(r["ticks"] == 200 and r["health"] == 20 and r["uses"]["ticks"] > 200, "the shield stays up from one step to the next and stops the arrows")
    st.command("kill @e[type=skeleton]")


def creeper(st: Stage):
    """It swells, which is the time to run."""
    g = st.game
    st.command("time set 14000")
    x, y, z = st.at(6, 0, 0)
    st.command(f"summon minecraft:creeper {x} {y} {z}")
    swollen = False
    for _ in range(300):
        c = only(g.scan(), "creeper")
        if c and "swells" in c.get("signs", []):
            swollen = True
            break
        g.step(ticks=1)
    check(swollen, "the creeper is seen to swell")
    r = g.step(ticks=25, yaw=90, pitch=0, forward=1, sprint=True, jump=True)
    show(r)
    check(r["health"] == 20 and not r.get("dead"), "the player runs away in time")
    st.command("kill @e[type=creeper]")


def together(st: Stage):
    """Together and not faster than a client."""
    g = st.game
    st.tp(st.at(-10, 0, 0))
    a = g.scan()["me"]["at"]
    r = g.step(ticks=40, yaw=-90, pitch=0, forward=1, sprint=True, jump=True)
    way = r["at"][0] - a[0]
    check(12 < way < 15.5, f"40 ticks of sprinting and jumping: {way:.2f} blocks, a client makes about 14")
    g.step(ticks=10)
    st.tp(st.at(0, 0, 0))
    g.step(ticks=10)
    a = g.scan()["me"]["at"]
    r = g.step(ticks=20, yaw=-90, forward=1, strafe=1)
    dx, dz = r["at"][0] - a[0], r["at"][2] - a[2]
    check(dx > 2 and dz < -2 and math.hypot(dx, dz) < 4.6, f"forward and to the left at once: {dx:.2f}, {dz:.2f}")
    st.tp(st.at(11, 0, 0))
    r = g.step(ticks=60, yaw=-90, forward=1, sneak=True)
    check(r["at"][1] == st.y and r["on_ground"], "sneaking stops at the edge")
    g.step(sneak=False)
    for wrong in ({"forward": 2}, {"ticks": 0}, {"ticks": 500}, {"look": 99999999}):
        try:
            g.step(**wrong)
            check(False, f"{wrong} is refused")
        except Refused as e:
            check(True, f"{wrong}: {e}")


def striking(st: Stage):
    """One click for each step, on what the crosshair is on."""
    g = st.game
    x, y, z = st.at(2, 0, 0)
    st.command(f"summon minecraft:pig {x} {y} {z} {{NoAI:1,Attributes:[{{Name:generic.maxHealth,Base:100}}],Health:100f}}")
    hold(st, "minecraft:diamond_sword")
    g.step(ticks=20)
    pig = only(g.scan(), "pig")
    full = g.step(look=pig["entity"], attack=True)
    show(full)
    check(full["lost_health"][0]["damage"] == 7 and full["struck"][0].startswith("Pig") and full["weapon"] < 0.3, "a full strike of a diamond sword, and the weapon has to recover")
    g.step(ticks=9)
    weak = g.step(look=pig["entity"], attack=True)
    check(weak["lost_health"][0]["damage"] < 7, f"too early it does less: {weak['lost_health'][0]['damage']}")
    g.step(ticks=20)
    g.step(jump=True)
    while g.scan()["me"]["speed"][1] > -0.1:
        g.step()
    critical = g.step(look=pig["entity"], attack=True)
    check(critical["lost_health"][0]["damage"] == 10.5, f"a strike while falling is critical: {critical['lost_health'][0]['damage']}")
    away = g.step(yaw=90, pitch=0, attack=True)
    check(away["struck"] == ["nothing"] and "lost_health" not in away, "a click to the other side hits nothing")
    st.tp(st.at(-3, 0, 0))
    far = g.step(look=pig["entity"], attack=True, ticks=2)
    check(far["struck"] == ["nothing"], "nor does one from 5 blocks away")
    st.command("kill @e[type=pig]")


def bow(st: Stage):
    """Drawn over several steps while the player walks sideways, and shot when a step comes without the button."""
    g = st.game
    x, y, z = st.at(9, 0, 0)
    st.command(f"summon minecraft:pig {x} {y} {z} {{NoAI:1,Attributes:[{{Name:generic.maxHealth,Base:100}}],Health:100f}}")
    st.give("minecraft:bow", "8x minecraft:arrow")
    g.hold(item="minecraft:bow")
    g.advance(5)
    pig = only(g.scan(), "pig")
    target = [pig["at"][0], pig["at"][1] + 0.7, pig["at"][2]]
    for i in range(6):
        r = g.step(ticks=4, look=target, use=True, strafe=1 if i % 2 else -1)
    check(r["uses"]["ticks"] >= 23, f"the bow is drawn for {r['uses']['ticks']} ticks")
    blocked = g.step(look=target, use=True, attack=True)
    check("no click" in blocked.get("attack", ""), "no strike while the bow is drawn")
    g.step(look=target)
    g.step()
    arrow = [p for p in g.scan()["projectiles"] if p.get("yours")]
    check(bool(arrow) and arrow[0]["speed"][0] > 1.5, f"an arrow of a full draw: {arrow and arrow[0]['speed']}")
    r = g.step(ticks=15)
    check(any(e["name"] == "Pig" for e in r.get("lost_health", [])), "and it hits")
    st.command("kill @e[type=pig]")


def building(st: Stage):
    """The right button on a block puts one: a pillar under the own feet."""
    g = st.game
    st.give("16x minecraft:cobblestone")
    g.hold(item="minecraft:cobblestone")
    for _ in range(3):
        g.step(pitch=90, yaw=0, jump=True)
        g.step(ticks=5, use=True)
        g.step(ticks=8)
    check(g.scan()["me"]["at"][1] >= st.y + 2, f"stands at {g.scan()['me']['at'][1]} on what was put in the jump")


def shot(g, name, target):
    """An arrow of a full draw while walking sideways, aimed where the target will be, from what scan says."""
    g.hold(item="minecraft:bow")
    for _ in range(6):
        g.step(ticks=4, look=target["entity"], use=True, strafe=1)
    seen = only(g.scan(), name)
    if seen:
        t = seen["distance"] / 2.9
        point = [seen["at"][i] + seen["speed"][i] * t * (i != 1) + (0.6 * seen["size"][1] + 0.025 * t * t if i == 1 else 0) for i in range(3)]
        g.step(look=point, use=True)
        g.step(look=point)


def react(g, name, sword, me, boss, n):
    """What to do about one scan. Returns whether a strike did damage."""
    if boss["distance"] <= 2.9 and me["weapon"] >= 0.95:
        return bool(g.step(look=boss["entity"], attack=True).get("lost_health"))
    if boss["distance"] > 4.5:
        shot(g, name, boss)
        g.hold(item=sword)
    else:
        far = boss["distance"] > 3.5  # then from side to side, as every arrow that hits pushes back
        g.step(ticks=2, look=boss["entity"], forward=1, sprint=True, jump=far, strafe=(1 if n // 5 % 2 else -1) if far else 0)
    return False


def by_hand(st: Stage, name, sword, seconds=240):
    """The plainest way to fight with nothing but scan and step, for the test only: run at it from side to side, strike when the weapon is ready, shoot
    when it keeps away, eat when it gets bad."""
    g = st.game
    met, signs, apples, hits, gone = False, set(), 0, 0, 0
    for n in range(seconds * 5):
        seen = g.scan()
        me, boss = seen["me"], only(seen, name)
        if boss is None:
            gone += 1
            if met and gone > 5:  # not only behind something for a moment
                break
            g.step(ticks=5)
            continue
        met, gone = True, 0
        signs |= set(boss.get("signs", [])) | ({"uses " + boss["uses"]["item"]} if "uses" in boss else set())
        if n % 150 == 0:
            show({"health": me["health"], "boss": boss["health"], "distance": boss["distance"], "bars": seen["boss_bars"], "apples": apples})
        if me["health"] <= 9 and g.count("minecraft:golden_apple"):
            g.hold(item="minecraft:golden_apple")
            for _ in range(9):
                g.step(ticks=4, use=True)
            g.step()
            g.hold(item=sword)
            apples += 1
            continue
        try:
            hits += react(g, name, sword, me, boss, n)
        except Refused as e:
            if "no such entity" not in str(e):
                raise
    show({"health": g.scan()["me"]["health"], "apples": apples, "hits": hits, "signs": sorted(signs)})
    g.advance(60)
    g.pick_up(radius=20)
    st.command(f"kill @e[type=!player,r=60,x={st.x},y={st.y},z={st.z}]")
    return True


def baykok_by_hand(st: Stage):
    """The boss of chapter 2 with plain diamond, in a room in which it cannot keep away."""
    from dj2_bosses import DIAMOND, dressed
    dressed(st, DIAMOND, "minecraft:diamond_sword", apples=12, wide=6)
    st.game.hold(item="minecraft:diamond_sword")
    st.command("kill @e[type=totemic:baykok]")  # one that an earlier try left
    st.command(f"summon totemic:baykok {st.x + 4} {st.y} {st.z}")
    won = by_hand(st, "baykok", "minecraft:diamond_sword")
    check(won and st.game.count("totemic:baykok_bow") == 1, "Baykok falls to a program of scan and step")


def naga_by_hand(st: Stage):
    from dj2_bosses import DIAMOND, dressed, enchanted
    dressed(st, enchanted(DIAMOND, 2), "minecraft:diamond_sword{ench:[{id:16s,lvl:2s}]}")
    st.game.hold(item="minecraft:diamond_sword")
    st.command(f"summon twilightforest:naga {st.x + 8} {st.y} {st.z}")
    won = by_hand(st, "naga", "minecraft:diamond_sword")
    check(won and st.game.count("twilightforest:naga_scale") >= 3, "the Naga falls to a program of scan and step")


ALL = [moving, shooting, creeper, together, striking, bow, building, baykok_by_hand, naga_by_hand]
