"""What tells a player that something goes wrong: who hits, and why a way is closed."""
from dj2 import Refused, Stage, check, show


def hurt(st: Stage):
    """A zombie comes while the player waits. The waiting ends, and the reply says who it was."""
    g = st.game
    st.command("time set 18000")
    x, y, z = st.at(5, 0, 0)
    st.command(f'summon minecraft:zombie {x} {y} {z} {{HandItems:[{{}},{{}}],ArmorItems:[{{}},{{}},{{}},{{}}]}}')
    r = g.advance(2000)
    show(r)
    check(r["ticks"] < 1999 and "stopped" in r and r["hurt_by"][0]["by"] == "Zombie", "the waiting ends when the zombie hits")
    st.command("kill @e[type=zombie]")
    st.command(f"effect {st.name} minecraft:regeneration 5 5")
    g.advance(60)
    st.tp(st.at(0, 8, 0))
    r = g.advance(60)
    show(r)
    check(r["ticks"] >= 60 and r["hurt_by"][0]["by"] == "fall", "a fall has its name and does not end the waiting")


def danger(st: Stage):
    """Health runs out with nobody around. Waiting, digging and walking end at half of what there was."""
    g = st.game
    st.command(f"effect {st.name} minecraft:instant_health 1 5")
    st.command(f"effect {st.name} minecraft:wither 60 1")
    r = g.advance(2000)
    show(r)
    check(r["ticks"] < 600 and "lose health" in r["stopped"] and 8 <= r["health"] <= 10 and r["hurt_by"][0]["by"] == "wither", "the waiting ends at half of the health")
    rock = st.put(1, 0, 0, "minecraft:obsidian")
    st.give("minecraft:stone_pickaxe")
    g.hold(item="minecraft:stone_pickaxe")
    st.command(f"effect {st.name} minecraft:wither 60 1")
    try:
        show(g.mine(rock))
        check(False, "digging ends too")
    except Refused as e:
        check("half of your health" in str(e), str(e))
    left = g.status()["health"]
    check(2 <= left <= 5, f"{left} health left")
    st.command(f"effect {st.name} clear")
    st.command(f"effect {st.name} minecraft:instant_health 1 5")
    g.advance(5)
    st.command(f"effect {st.name} minecraft:wither 60 3")
    try:
        for _ in range(8):
            g.move(st.at(-6, 0, 0))
            g.move(st.at(6, 0, 0))
        check(False, "walking ends too")
    except Refused as e:
        check("stopped on the way" in str(e) and "wither" in str(e), str(e))
    g.move(st.at(0, 0, 0)) if g.status()["health"] > 6 else None
    st.command(f"effect {st.name} clear")
    st.tp(st.at(0, 0, 0))
    sand = st.put(1, 0, 0, "minecraft:sand")
    check("mined" in g.mine(sand), "a short dig gets done with little health")
    st.command(f"effect {st.name} clear")
    st.command(f"effect {st.name} minecraft:instant_health 1 5")


def ways(st: Stage):
    """The refusals of move name the block or the hole."""
    g = st.game
    for x in range(1, 6):
        for y in range(-1, 4):
            st.put(x, y, 0, "minecraft:stone")
            st.put(x, y, 1, "minecraft:stone")
            st.put(x, y, -1, "minecraft:stone")
    st.put(1, 0, 0, "minecraft:air")
    st.put(1, -1, 0, "minecraft:air")
    st.put(1, -2, 0, "minecraft:stone")
    for goal, word in (((1, -1, 0), "To step down there, minecraft:stone at"), ((3, 0, 0), "minecraft:stone at"), ((-3, 4, 0), "no floor under it")):
        try:
            g.move(st.at(*goal))
            check(False, f"no way to {goal}")
        except Refused as e:
            check(word in str(e), str(e))


def corners(st: Stage):
    """Lava and fire beside the way: no step cuts a corner through them, and there is a detour when one exists."""
    g = st.game
    for block in ("minecraft:lava", "minecraft:fire"):
        st.command(f"effect {st.name} minecraft:instant_health 1 5")
        st.command(f"effect {st.name} clear")
        # A wall from side to side with one gap at the corner of two cells, and that block in the other two.
        wall = "{} {} {} {} {} {}".format(*st.at(2, 0, -12), *st.at(3, 2, 12))
        st.command(f"fill {wall} stone")
        for x, z in ((2, 0), (3, 1), (3, 0), (2, 1)):
            for y in (0, 1):
                st.put(x, y, z, "minecraft:air")
        for x, z in ((3, 0), (2, 1)):
            st.put(x, -1, z, "minecraft:netherrack")
            # The thin end of a stream, which does not run on into the gap.
            st.put(x, 0, z, block, 7 if block == "minecraft:lava" else 0)
        st.tp(st.at(0, 0, 0))
        g.advance(5)
        try:
            g.move(st.at(3, 0, 1))
            check(False, f"no way past the corner with {block}")
        except Refused as e:
            check("At the corner" in str(e) and block in str(e), str(e))
        for y in (0, 1):  # a door at the end of the wall
            st.put(2, y, 6, "minecraft:air")
            st.put(3, y, 6, "minecraft:air")
        g.move(st.at(5, 0, 0))
        s = g.status()
        check(s["health"] == 20 and s["block"][0] == st.at(5, 0, 0)[0], f"around it without a wound: {s['health']} health at {s['block']}")
        st.tp(st.at(0, 0, 0))
        st.command(f"fill {wall} air")


ALL = [hurt, danger, ways, corners]
