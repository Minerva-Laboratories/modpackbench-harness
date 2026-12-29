"""To other places: the Moon with a rocket, once Planet Progression has found it, and the portals."""
import test_space as space
from dj2 import Stage, check, refused, show

GC = "galacticraftcore:"


def moon(st: Stage):
    g = st.game
    if "destinations" in g.space():  # left by a test that was stopped
        g.travel("overworld")
        st.tp(st.at(0, 0, 0))
    print("   ", st.command(f"removeAllUnlockedCelestialBody {st.name}", as_player=True))
    st.give(f"9x {GC}landing_pad", f"{GC}fuel_loader", f"{GC}battery", f"{GC}fuel_canister_partial:1", f"{GC}oxygen_mask", f"{GC}oxygen_gear", f"{GC}oxygen_tank_heavy_full",
            f"{GC}oxygen_tank_heavy_full", f"{GC}parachute", f"{GC}rocket_t1:3")
    space.wear(g, mask=(GC + "oxygen_mask", 0), gear=(GC + "oxygen_gear", 0), tank1=(GC + "oxygen_tank_heavy_full", 0), tank2=(GC + "oxygen_tank_heavy_full", 0), parachute=(GC + "parachute", 0))
    ready = space.pad_and_fuel(g, st.at(2, 0, 5), GC + "rocket_t1")
    check(ready["fuel"] >= 990, f"in the fuelled rocket: {ready}")
    g.launch()
    if g.space()["vehicle"]["phase"] == "on the ground":
        g.launch()  # the first press may only warn
    space.wait_for(g, lambda: "destinations" in g.space(), 4000)
    before = g.space().get("destinations")
    print("   ", st.command(f"unlockCelestialBody {st.name} moon", as_player=True), [m["text"] for m in g.messages()[-2:]])
    g.advance(20)
    names = g.space().get("destinations")
    print("    the map:", before, "and with the Moon found:", names)
    moon = next((n for n in names or [] if "moon" in n.lower()), None)
    check(moon is not None and moon not in (before or []), "only what the telescope has found is on the map")
    show(g.travel(moon))
    check(g.status()["dimension"] == -28, "on the way down to the Moon")
    down = g.land()
    check(down["vehicle"]["on_ground"] and g.status()["health"] > 0, f"landed: {down['vehicle']}")
    show(g.space())


def fly_to(st: Stage, name, dimension, rocket):
    """With the padding against heat and cold."""
    g = st.game
    st.give(f"9x {GC}landing_pad", f"{GC}fuel_loader", f"{GC}battery", f"{GC}fuel_canister_partial:1", f"{GC}fuel_canister_partial:1", f"{GC}oxygen_mask", f"{GC}oxygen_gear",
            f"{GC}oxygen_tank_heavy_full", f"{GC}oxygen_tank_heavy_full", f"{GC}parachute", f"galacticraftplanets:{rocket}:3", *(f"galacticraftplanets:thermal_padding:{i}" for i in range(4)))
    space.wear(g, mask=(GC + "oxygen_mask", 0), gear=(GC + "oxygen_gear", 0), tank1=(GC + "oxygen_tank_heavy_full", 0), tank2=(GC + "oxygen_tank_heavy_full", 0), parachute=(GC + "parachute", 0),
               **{f"thermal{i}": ("galacticraftplanets:thermal_padding", i) for i in range(4)})
    space.pad_and_fuel(g, st.at(2, 0, 5), "galacticraftplanets:" + rocket)
    g.launch()
    if g.space()["vehicle"]["phase"] == "on the ground":
        g.launch()
    space.wait_for(g, lambda: "destinations" in g.space(), 4000)
    st.command(f"unlockCelestialBody {st.name} {name}", as_player=True)
    g.advance(20)
    names = g.space().get("destinations")
    show(names)
    goal = next((n for n in names or [] if name in n.lower()), None)
    check(goal is not None, f"{name} is on the map")
    show(g.travel(goal))
    down = g.land()
    check(g.status()["dimension"] == dimension and g.status()["health"] > 0, f"landed on {g.status()['dimension_name']}: {down.get('vehicle')}")
    g.sneak()
    g.advance(2)
    g.sneak(False)
    g.advance(40)
    show(g.space())
    check("vehicle" not in g.space(), "out of the lander")


def mars(st: Stage):
    fly_to(st, "mars", -29, "rocket_t2")


def venus(st: Stage):
    fly_to(st, "venus", -31, "rocket_t3")


def asteroids(st: Stage):
    fly_to(st, "asteroids", -30, "rocket_t3")


def nether(st: Stage):
    g = st.game
    for x in range(4):
        for y in range(5):
            if x in (0, 3) or y in (0, 4):
                st.put(4, y, x - 1, "minecraft:obsidian")
    st.give("minecraft:flint_and_steel")
    g.hold(item="minecraft:flint_and_steel")
    g.move(st.at(3, 0, 0))
    g.right_click(st.at(4, 0, 0), face="up")
    g.advance(5)
    g.move(st.at(4, 1, 0))
    g.advance(120)
    where = g.status()
    show({k: where[k] for k in ("dimension", "dimension_name", "position")})
    check(where["dimension"] == -1, "through a portal into the Nether")


def aether(st: Stage):
    """A portal that wants an item first."""
    g = st.game
    for x in range(4):
        for y in range(5):
            if x in (0, 3) or y in (0, 4):
                st.put(4, y, x - 1, "minecraft:glowstone")
    st.give("minecraft:water_bucket", "contenttweaker:crown_of_skies")
    g.hold(item="minecraft:water_bucket")
    g.move(st.at(3, 0, 0))
    show(g.right_click(st.at(4, 0, 0), face="up"))
    g.advance(5)
    print("    in the frame:", g.inspect(st.at(4, 1, 0)).get("id"))
    g.empty_hand()
    g.move(st.at(4, 1, 0))
    g.advance(120)
    if g.status()["dimension"] == 0:  # once in a world
        check("you'll need to use" in str(g.messages()[-6:]), "the portal is closed and says what it wants")
        g.move(st.at(2, 0, 0))
        g.hold(item="contenttweaker:crown_of_skies")
        g.right_click(st.at(4, 1, 0))
        check("you may enter" in str(g.messages()[-6:]), "it takes the crown")
        g.empty_hand()
        g.move(st.at(4, 1, 0))
        g.advance(120)
    check(g.status()["dimension"] == 4, f"into {g.status()['dimension_name']}")


ALL = [moon, mars, venus, asteroids, nether, aether]
