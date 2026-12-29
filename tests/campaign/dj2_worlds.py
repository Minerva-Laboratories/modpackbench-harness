"""Other worlds: every portal is built from what its quest says, and the player walks or falls through."""
from dj2 import Refused, Stage, check, show


def frame(st: Stage, block, width=4, height=5):
    """The shape of a portal to the Nether, across the way of the player."""
    for x in range(width):
        for y in range(height):
            if x in (0, width - 1) or y in (0, height - 1):
                st.put(4, y, x - 1, block)


def arrived(st: Stage, name, ticks=160):
    """Stand still until the world is another one, and see that the game can be played there."""
    g = st.game
    for _ in range(ticks // 20):
        if g.status()["dimension"] != 0:
            break
        g.advance(20)
    where = g.status()
    show({k: where[k] for k in ("dimension", "dimension_name", "position", "health")})
    g.advance(40)
    seen = g.look()
    show({"blocks": len(seen.get("blocks", [])), "groups": [x["name"] for x in seen.get("groups", [])][:8], "walls": [x["id"] for x in seen.get("walls", [])][:6]})
    check(name in str(where["dimension_name"]).lower(), f"into {where['dimension_name']}")
    return where


def lit(st: Stage, item, name):
    g = st.game
    st.give(item)
    g.hold(item=item)
    g.move(st.at(3, 0, 0))
    g.right_click(st.at(4, 0, 0), face="up")
    g.advance(5)
    show(g.move(st.at(4, 1, 0)))
    return arrived(st, name)


def twilight(st: Stage):
    """A pool of 2x2 in grass with flowers around it, and the rock thrown in."""
    g = st.game
    for x in range(1, 5):
        for z in range(-1, 3):
            pool = x in (2, 3) and z in (0, 1)
            st.put(x, -2, z, "minecraft:grass")
            st.put(x, -1, z, "minecraft:water" if pool else "minecraft:grass")
            if not pool:
                st.put(x, 0, z, "minecraft:red_flower")
    st.give("contenttweaker:twilight_rock")
    g.hold(item="contenttweaker:twilight_rock")
    show(g.drop(count=1, into=st.at(2, -1, 0)))
    g.advance(100)
    show(g.look(radius=5)["blocks"][:4])
    st.tp(st.at(2, -1, 0))
    arrived(st, "twilight")


def atum(st: Stage):
    """A basin of sandstone with a pillar on each corner, and the scarab thrown in."""
    g = st.game
    for x in range(5):
        for z in range(5):
            st.put(x + 2, 0, z - 2, "minecraft:sandstone")
            rim = x in (0, 4) or z in (0, 4)
            st.put(x + 2, 1, z - 2, "minecraft:sandstone" if rim else "minecraft:water")
            if x in (0, 4) and z in (0, 4):
                st.put(x + 2, 2, z - 2, "minecraft:sandstone")
                st.put(x + 2, 3, z - 2, "minecraft:sandstone")
    st.give("atum:scarab")
    st.put(1, 0, 0, "minecraft:stone")
    st.put(1, 1, 0, "minecraft:stone")
    st.tp(st.at(1, 2, 0))
    g.hold(item="atum:scarab")
    show(g.drop(count=1, into=st.at(3, 1, 0)))
    g.advance(60)
    st.tp(st.at(4, 1, 0))
    arrived(st, "atum")


def erebus(st: Stage):
    """Leaves in a frame, the keystone in front of them and the staff in the keystone."""
    g = st.game
    g.advance(300)  # the portal of Atum closes all portals to a traveller for 15 seconds
    frame(st, "minecraft:stonebrick", 5, 5)
    for y in range(1, 4):
        for z in range(0, 3):
            st.put(4, y, z, "minecraft:leaves", 4)
    st.give("erebus:gaean_keystone", "erebus:portal_activator")
    g.move(st.at(2, 0, 1))
    g.hold(item="erebus:gaean_keystone")
    g.right_click(st.at(3, -1, 1), face="up")
    g.hold(item="erebus:portal_activator")
    show(g.right_click(st.at(3, 0, 1)))
    g.advance(10)
    show(g.inspect(st.at(4, 2, 1)))
    show(g.move(st.at(4, 1, 1)))
    arrived(st, "erebus")


def end(st: Stage):
    """The ring of a stronghold with the eyes put in by hand."""
    g = st.game
    ring = [(x, z, facing) for i in (-1, 0, 1) for x, z, facing in ((i, -2, 0), (i, 2, 2), (-2, i, 3), (2, i, 1))]
    for x, z, facing in ring:
        st.put(4 + x, 0, z, "minecraft:end_portal_frame", facing)
    st.give("12x minecraft:ender_eye")
    g.hold(item="minecraft:ender_eye")
    for x, z, _ in sorted(ring):
        g.move(st.at(4 + x, 0, z), near=3)
        g.right_click(st.at(4 + x, 0, z), face="up")
    g.advance(5)
    st.tp(st.at(4, 1, 0))
    arrived(st, "end")


def deep_dark(st: Stage):
    """This portal is a block to stand on."""
    g = st.game
    st.give("extrautils2:teleporter:1")
    g.hold(item="extrautils2:teleporter")
    g.right_click(st.at(2, -1, 0), face="up")
    g.move(st.at(2, 1, 0))
    arrived(st, "deep", 300)


def void(st: Stage):
    g = st.game
    portal = st.put(2, 0, 0, "simplevoidworld:portal")
    g.right_click(portal)
    arrived(st, "void")


def iceika(st: Stage):
    frame(st, "minecraft:snow")
    lit(st, "divinerpg:snow_globe", "iceika")


def eden(st: Stage):
    frame(st, "divinerpg:divine_rock")
    lit(st, "divinerpg:twilight_clock", "eden")


def wildwood(st: Stage):
    frame(st, "divinerpg:eden_block")
    lit(st, "divinerpg:twilight_clock", "wildwood")


def wasteland(st: Stage):
    g = st.game
    st.give("abyssalcraft:gatewaykey")
    g.hold(item="abyssalcraft:gatewaykey")
    show(g.right_click(st.at(3, -1, 0), face="up"))
    g.advance(20)
    print("    where the key was used:", g.inspect(st.at(3, 1, 0)).get("id"))
    g.move(st.at(3, 1, 0))
    arrived(st, "wasteland")


def apalachia(st: Stage):
    frame(st, "divinerpg:wildwood_block")
    lit(st, "divinerpg:twilight_clock", "apalachia")


def skythern(st: Stage):
    frame(st, "divinerpg:apalachia_block")
    lit(st, "divinerpg:twilight_clock", "skythern")


def mortum(st: Stage):
    frame(st, "divinerpg:skythern_block")
    lit(st, "divinerpg:twilight_clock", "mortum")


def arcana(st: Stage):
    """Twelve frames, put from the middle of the ring so that each looks inside. The last one opens the portal under the player."""
    g = st.game
    st.give("12x divinerpg:arcana_portal_frame")
    g.hold(item="divinerpg:arcana_portal_frame")
    for i in (-1, 0, 1):
        for x, z in ((2, i), (-2, i), (i, 2), (i, -2)):
            if g.status()["dimension"] == 0:
                g.right_click(st.at(x, -1, z), face="up")
    arrived(st, "arcana")


def vethea(st: Stage):
    """A nightmare needs darkness: the bed stands in a closed room."""
    g = st.game
    x, y, z = st.at(0, 0, 0)
    st.command(f"fill {x - 9} {y - 1} {z - 9} {x + 9} {y + 6} {z + 9} stone 0 outline")
    g.advance(20)
    st.give("divinerpg:nightmare_bed")
    g.hold(item="divinerpg:nightmare_bed")
    g.turn(yaw=-90, pitch=40)
    g.right_click(st.at(2, -1, 0), face="up")
    g.empty_hand()
    show(g.right_click(st.at(2, 0, 0)))
    arrived(st, "vethea")


def underworld(st: Stage):
    """Two by two inside, of Demonstone."""
    g = st.game
    for y in range(4):
        for z in range(4):
            if y in (0, 3) or z in (0, 3):
                st.put(4, y, z - 1, "lightningcraft:stone_block", 3)
    st.give("lightningcraft:material:6")
    g.hold(item="lightningcraft:material", meta=6)
    g.move(st.at(3, 0, 0))
    show(g.right_click(st.at(4, 0, 0), face="up"))
    g.advance(5)
    show(g.move(st.at(4, 1, 0)))
    arrived(st, "underworld")


def next_key(st: Stage, key, name):
    """Use a gateway key on ground that the referee has cleared, and step into what it opens."""
    g = st.game
    here = g.status()["dimension"]
    x, _, z = (int(v // 1) for v in g.status()["position"])
    x, y = x + 40, 150  # away from the portal of the arrival
    st.server.admin("campaign_tp", name=st.name, pos=[x + .5, y, z + .5], dimension=here)
    for _ in range(10):
        st.command(f"execute {st.name} ~ ~ ~ fill {x - 6} {y - 1} {z - 6} {x + 6} {y - 1} {z + 6} stone")  # in the player's world
        st.server.admin("campaign_tp", name=st.name, pos=[x + .5, y, z + .5], dimension=here)
        g.advance(5)
        if g.status()["position"][1] == y:
            break
    st.give(key)
    g.hold(item=key)
    g.right_click([x + 3, y - 1, z], face="up")
    g.advance(20)
    gate = [b["pos"] for b in g.look(radius=10, block="portal", every=True)["blocks"]]
    show(gate[:4])
    low = min(b[1] for b in gate)
    for cell in (b for b in gate if b[1] == low):
        try:
            g.move(cell)
            break
        except Refused as e:
            print("   ", str(e)[:200])
    for _ in range(15):
        if g.status()["dimension"] != here:
            break
        g.advance(20)
    arrived(st, name)


def dread_and_omothol(st: Stage):
    """From the Abyssal Wasteland on with the better keys."""
    g = st.game
    st.give("abyssalcraft:gatewaykey")
    g.hold(item="abyssalcraft:gatewaykey")
    g.right_click(st.at(3, -1, 0), face="up")
    g.advance(20)
    g.move(st.at(3, 1, 0))
    arrived(st, "wasteland")
    st.command(f"effect {st.name} minecraft:resistance 600 5 true")
    g.advance(200)
    next_key(st, "abyssalcraft:gatewaykeydl", "dreadlands")
    g.advance(200)
    next_key(st, "abyssalcraft:gatewaykeyjzh", "omothol")
    st.command(f"effect {st.name} clear")


def dark_realm(st: Stage):
    """The way there is a fall out of Omothol."""
    g = st.game
    st.server.admin("campaign_tp", name=st.name, pos=[3000.5, 30, 3000.5], dimension=52)
    for _ in range(20):
        g.advance(20)
        if g.status()["dimension"] != 52:
            break
    arrived(st, "dark")


def emptiness(st: Stage):
    """Thaumic Augmentation: the conductor goes onto the gauntlet, a rift charges it, and a click opens the fracture."""
    g = st.game
    st.command(f"thaumcraft research {st.name} all")
    st.give("thaumicaugmentation:gauntlet:0{color:8022208}", "thaumicaugmentation:augment_caster_rift_energy_storage")
    g.close()
    g.transfer(st.slot("thaumicaugmentation:gauntlet"), to=1)
    g.transfer(st.slot("thaumicaugmentation:augment_caster_rift_energy_storage"), to=2)
    g.transfer(0)
    show([(s["item"], s["name"]) for s in g.inventory()["slots"]])
    x, y, z = st.at(6, 1, 6)
    st.command(f"summon thaumcraft:FluxRift {x} {y} {z} {{RiftSize:60,RiftSeed:4711,Stability:50.0f}}")
    g.hold(item="thaumicaugmentation:gauntlet")
    g.move(st.at(5, 0, 5), near=2)
    rift = [e for e in g.look(radius=12, kind="entities")["entities"] if "rift" in e["name"].lower()]
    show(rift)
    if rift:
        show(g.interact(rift[0]["entity"]))
    g.advance(200)
    show(g.tooltip())
    st.command("kill @e[type=thaumcraft:fluxrift]")
    x, y, z = st.at(-4, 0, 0)
    st.server.admin("campaign_tp", name=st.name, pos=[x, 120, z], dimension=14676)  # loads that world
    st.command(f"execute {st.name} ~ ~ ~ fill {x - 4} 79 {z - 4} {x + 4} 79 {z + 4} stone")
    st.tp(st.at(0, 0, 0))
    g.advance(20)
    print("   ", st.command(f"thaumicaugmentation makefracture {x} {y} {z} 0 {x} 80 {z} 14676", as_player=True))
    print("   ", st.command(f"thaumicaugmentation makefracture {x} 80 {z} 14676 {x} {y} {z} 0", as_player=True))
    g.advance(20)
    tear = [e for e in g.look(radius=12, kind="entities")["entities"] if "fracture" in e["name"].lower()]
    show(tear)
    g.move(st.at(-2, 0, 0))
    show(g.interact(tear[0]["entity"]))
    g.advance(200)
    show(g.move(st.at(-4, 0, 0)))
    arrived(st, "empt", 200)


ALL = [dark_realm, emptiness, wasteland, twilight, atum, erebus, end, deep_dark, void, iceika, eden, wildwood, apalachia, skythern, mortum, arcana, vethea, underworld, dread_and_omothol]
