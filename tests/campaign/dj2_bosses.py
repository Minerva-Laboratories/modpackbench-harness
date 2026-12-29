"""Bosses, with the gear of a much later chapter: called as the quests say, fought with the agent's own verbs until they drop what the quest wants."""
from dj2 import Refused, Stage, check, show

SWORD = "draconicevolution:draconic_sword{Energy:16000000}"
ARMOR = {"head": "helm", "chest": "chest", "legs": "legs", "feet": "boots"}


def dressed(st: Stage, armor, sword, *more, wide=12, apples=8):
    """What a player can have in the chapter of the boss, and golden apples. The same arena."""
    armed(st, wide=wide)
    st.command(f"clear {st.name}")
    for slot, item in zip(("head", "chest", "legs", "feet"), armor):
        name, _, nbt = item.partition("{")
        st.command(f"replaceitem entity {st.name} slot.armor.{slot} {name} 1 0" + (" {" + nbt if nbt else ""))
    st.command(f"replaceitem entity {st.name} slot.weapon.offhand minecraft:shield")
    st.give(sword, f"{apples}x minecraft:golden_apple", "minecraft:bow{ench:[{id:48s,lvl:3s},{id:51s,lvl:1s}]}", "minecraft:arrow", *more)
    st.game.advance(20)


def duel(st: Stage, name, sword, rounds=150, careful=11):
    """Fight with pauses: an apple when half of the health is gone, the bow while the boss is out of reach. True when it fell and the player lives."""
    g = st.game
    near, met, eaten = True, False, 0
    for n in range(rounds):
        me = g.status()
        if me["health"] <= 0:
            show({"round": n, "apples": eaten, "messages": [m["text"] for m in g.messages()[-2:]]})
            return False
        there = [e for e in g.look(radius=48, kind="entities")["entities"] if name in e["name"].lower()]
        if not there:
            if met:
                break
            g.advance(10)
            continue
        met = True
        if n % 10 == 0:
            show({"round": n, "health": me["health"], "boss": there[0].get("health"), "apples": eaten})
        try:
            if me["health"] <= careful and g.count("minecraft:golden_apple"):
                g.hold(item="minecraft:golden_apple")
                g.use(ticks=34)
                eaten += 1
                continue
            g.hold(item=sword if near else "minecraft:bow")
            r = g.fight(there[0]["entity"], ticks=40, stop_health=8) if near else g.shoot(there[0]["entity"])
            near = bool(r.get("hits")) if near else True
        except Refused as e:
            if "dead" not in str(e):
                near = not near
                g.advance(5)
    if g.status()["health"] <= 0:
        return False
    print(f"    after {n} rounds, health {g.status()['health']}, {eaten} apples")
    g.advance(100)
    g.pick_up(radius=20)
    st.command(f"kill @e[type=!player,r=60,x={st.x},y={st.y},z={st.z}]")
    return True


DIAMOND = [f"minecraft:diamond_{part}" for part in ("helmet", "chestplate", "leggings", "boots")]


def enchanted(items, level):
    return [f"{i}{{ench:[{{id:0s,lvl:{level}s}}]}}" for i in items]


def baykok_in_time(st: Stage):
    """Chapter 2: plain diamond, and a small room, so that the archer cannot keep away."""
    dressed(st, DIAMOND, "minecraft:diamond_sword", wide=5)
    st.command(f"summon totemic:baykok {st.x + 3} {st.y} {st.z}")
    won = duel(st, "baykok", "minecraft:diamond_sword")
    check(won and st.game.count("totemic:baykok_bow") == 1, "Baykok falls to a player of chapter 2")


def naga_in_time(st: Stage):
    """Chapter 5: diamond with a little protection."""
    dressed(st, enchanted(DIAMOND, 2), "minecraft:diamond_sword{ench:[{id:16s,lvl:2s}]}")
    st.command(f"summon twilightforest:naga {st.x + 8} {st.y} {st.z}")
    won = duel(st, "naga", "minecraft:diamond_sword")
    check(won and st.game.count("twilightforest:naga_scale") >= 3, "the Naga falls to a player of chapter 5")


def wither_in_time(st: Stage):
    """Chapter 5 as well. The referee calls it; how it is built is in the other test."""
    dressed(st, enchanted(DIAMOND, 4), "minecraft:diamond_sword{ench:[{id:17s,lvl:4s}]}", apples=16)
    st.command(f"summon minecraft:wither {st.x + 8} {st.y} {st.z}")
    won = duel(st, "wither", "minecraft:diamond_sword", 300)
    check(won and st.game.count("minecraft:nether_star") == 1, "the Wither falls to a player of chapter 5")


def sunstorm_in_time(st: Stage):
    """Chapter 14: well enchanted diamond and the fiery sword of the Twilight Forest."""
    g = st.game
    dressed(st, enchanted(DIAMOND, 4), "twilightforest:fiery_sword{ench:[{id:16s,lvl:5s},{id:20s,lvl:2s}]}", "divinerpg:eden_chunk", apples=40)
    altar = st.put(4, 0, 0, "divinerpg:sunstorm_spawner")
    g.move(st.at(2, 0, 0))
    g.hold(item="divinerpg:eden_chunk")
    g.right_click(altar)
    won = duel(st, "sunstorm", "twilightforest:fiery_sword", 400, careful=13)
    check(won and g.count("divinerpg:sunstorm_statue") == 1, "the Sunstorm falls to a player of chapter 14")


def armed(st: Stage, *more, wide=12):
    """The gear, and an arena that nothing falls out of or flies away from."""
    x, y, z = st.at(0, 0, 0)
    st.command(f"fill {x - wide} {y - 1} {z - wide} {x + wide} {y + 14} {z + wide} bedrock 0 outline")
    st.command("time set 14000")
    for slot, name in ARMOR.items():
        st.command(f"replaceitem entity {st.name} slot.armor.{slot} draconicevolution:draconic_{name} 1 0 {{Energy:16000000}}")
    st.command(f"effect {st.name} minecraft:instant_health 1 5")
    st.command(f"effect {st.name} minecraft:saturation 1 20")
    st.give(SWORD, "minecraft:bow{ench:[{id:48s,lvl:5s},{id:51s,lvl:1s}]}", "minecraft:arrow", *more)
    st.game.advance(40)
    st.game.hold(item="draconicevolution:draconic_sword")


def beat(st: Stage, name, rounds=60):
    """Fight until nobody of this name is left: with the sword, and with the bow while the boss stays out of reach."""
    g = st.game
    sword, met = True, False
    for n in range(rounds):
        there = [e for e in g.look(radius=48, kind="entities")["entities"] if name.lower() in e["name"].lower()]
        if not there:
            if met:
                break
            g.advance(20)
            continue
        met, target = True, there[0]["entity"]
        try:
            g.hold(item="draconicevolution:draconic_sword" if sword else "minecraft:bow")
            r = g.fight(target, ticks=100, stop_health=6) if sword else [g.shoot(target) for _ in range(5)][-1]
            if n % 6 == 0 or r.get("target_dead"):
                show({k: r[k] for k in ("ended", "hits", "target_dead", "target_health", "health", "distance") if k in r})
            if r.get("target_dead"):
                break
            sword = not sword if not r.get("hits") else True
        except Refused as e:
            print("   ", n, there[0]["name"], str(e)[:200])
            sword = not sword
            g.advance(10)
    g.advance(120)
    show(g.look(radius=24, kind="items")["items"][:6])
    g.pick_up(radius=24)
    st.command(f"kill @e[type=!player,r=60,x={st.x},y={st.y},z={st.z}]")


def baykok(st: Stage):
    g = st.game
    armed(st)
    st.command(f"summon totemic:baykok {st.x + 8} {st.y} {st.z}")
    beat(st, "baykok")
    show([s["item"] for s in g.inventory()["slots"]])
    check(g.count("totemic:baykok_bow") == 1, "Baykok falls and leaves the bow of the quest")


def wither(st: Stage):
    """Built by hand from soul sand and skulls."""
    g = st.game
    armed(st, "4x minecraft:soul_sand", "3x minecraft:skull:1")
    for x, y, z in ((5, 0, 0), (5, 1, 0), (5, 1, -1), (5, 1, 1)):
        g.move(st.at(3, 0, 0))
        g.hold(item="minecraft:soul_sand")
        if y == 0:
            g.right_click(st.at(x, -1, z), face="up")
        elif z == 0:
            g.right_click(st.at(x, 0, z), face="up")
        else:
            g.move(st.at(3, 0, z))
            g.right_click(st.at(5, 1, 0), face="north" if z < 0 else "south")
    g.hold(item="minecraft:skull")
    for z in (-1, 0, 1):
        st.put(3, 0, z, "minecraft:stone")
        g.move(st.at(3, 1, z))
        g.hold(item="minecraft:skull")
        g.right_click(st.at(5, 1, z), face="up")
    g.hold(item="draconicevolution:draconic_sword")
    show([e["name"] for e in g.look(radius=16, kind="entities")["entities"]])
    g.move(st.at(-8, 0, 0))
    g.advance(260)
    beat(st, "wither")
    check(g.count("minecraft:nether_star") == 1, "the Wither falls and leaves its star")


def naga(st: Stage):
    g = st.game
    armed(st)
    st.command(f"summon twilightforest:naga {st.x + 8} {st.y} {st.z}")
    beat(st, "naga")
    show([(s["item"], s["count"]) for s in g.inventory()["slots"]])
    check(g.count("twilightforest:naga_scale") >= 3, "the Naga falls and leaves scales")


def sunstorm(st: Stage):
    """1000 health, flies and shoots. Called with a chunk on its altar."""
    g = st.game
    armed(st, "divinerpg:eden_chunk")
    altar = st.put(4, 0, 0, "divinerpg:sunstorm_spawner")
    g.move(st.at(2, 0, 0))
    g.hold(item="divinerpg:eden_chunk")
    show(g.right_click(altar))
    g.hold(item="draconicevolution:draconic_sword")
    beat(st, "sunstorm")
    show([(s["item"], s["count"]) for s in g.inventory()["slots"]])
    check(not [e for e in g.look(radius=48, kind="entities")["entities"] if "sunstorm" in e["name"].lower()], "the Sunstorm falls")


ALL = [baykok, baykok_in_time, naga_in_time, wither_in_time, sunstorm_in_time, wither, naga, sunstorm]
