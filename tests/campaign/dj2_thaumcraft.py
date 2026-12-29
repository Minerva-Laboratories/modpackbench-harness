"""Thaumcraft: magic dust on blocks, the Thaumonomicon, scanning, and a theory at the research table."""
from dj2 import Stage, check, show
from dj2_screens import spot


def book(st: Stage):
    """The way of the pack to the Thaumonomicon, and the first steps of the research."""
    g = st.game
    st.command(f"thaumcraft research {st.name} reset")
    x, y, z = st.at(1, 0, 0)
    st.command(f'summon item {x} {y} {z} {{Item:{{id:"thaumcraft:crystal_essence",Count:1b,Damage:0s,tag:{{Aspects:[{{key:"aer",amount:1}}]}}}}}}')
    g.advance(60)
    st.put(2, 0, 0, "minecraft:bookshelf")
    st.give("3x thaumcraft:salis_mundus")
    g.hold(item="thaumcraft:salis_mundus")
    show(g.right_click(st.at(2, 0, 0)))
    for _ in range(10):
        g.advance(20)
        if any(s["item"] == "thaumcraft:thaumonomicon" for s in g.inventory()["slots"]):
            break
        st.tp(st.at(1, 0, 0))
    check(any(s["item"] == "thaumcraft:thaumonomicon" for s in g.inventory()["slots"]), "a crystal in hand, dust on a bookshelf: the Thaumonomicon")
    g.hold(item="thaumcraft:thaumonomicon")
    g.use()
    look = g.gui_use()
    check("First Steps" in spot(look, "First Steps")["hover"], "the map of the research")
    look = g.gui_click("First Steps")
    show(look, 3000)
    check(look["screen"] == "GuiResearchPage", "the pages of a research")


def theory(st: Stage):
    """The research table: a table of wood and ink, then cards until the inspiration is used up."""
    g = st.game
    st.command(f"thaumcraft research {st.name} FIRSTSTEPS")
    st.put(2, 0, 0, "thaumcraft:table_wood")
    st.give("thaumcraft:scribing_tools", "32x minecraft:paper")
    g.hold(item="thaumcraft:scribing_tools")
    g.right_click(st.at(2, 0, 0), face="up")
    g.advance(5)
    st.open(st.at(2, 0, 0))
    g.transfer(st.slot("minecraft:paper"))
    look = g.gui_click("Create Theory")
    show(look, 1500)
    check(bool(spot(look, "the pile")), "a theory begins")
    for turn in range(40):
        if any("Complete" in b.get("text", "") for b in look.get("buttons", [])):
            break
        cards = [s["hover"] for s in look.get("spots", []) if s["hover"][0].startswith("card ")]
        free = [c for c in cards if not any(line.startswith("needs") for line in c)]
        if cards and not free:
            g.gui_click("Scrap Theory")
            look = g.gui_click("Create Theory")
            print("    a new one")
            continue
        # The dearest card, so that the inspiration comes to its end.
        dearest = max(free, key=lambda c: max([int(line.split()[1]) for line in c if line.startswith("costs ")], default=-1)) if cards else None
        look = g.gui_click(dearest[0] if cards else "the pile")
        print("   ", [s["hover"] for s in look["spots"]])
    look = g.gui_click("Complete Theory")
    check(bool(spot(look, "inspiration: ")) and spot(look, "Create Theory"), "the theory is complete and the table is free")
    g.close()


def crucible(st: Stage):
    """Water, fire below, things that give the aspect, and dirt."""
    g = st.game
    st.command(f"thaumcraft research {st.name} all")
    st.put(2, 0, 0, "minecraft:netherrack")
    st.put(2, 1, 0, "thaumcraft:crucible")
    for x, z in ((3, 0), (2, 1), (2, -1)):  # so that the lava stays where it is and burns nothing that misses
        st.put(x, 0, z, "minecraft:stone")
    st.put(1, 0, 0, "minecraft:stone")
    st.put(2, 0, 0, "minecraft:lava")
    st.give("minecraft:water_bucket", "thaumcraft:thaumometer", "3x minecraft:reeds", "minecraft:dirt")
    for x in (0, 1):
        st.put(x, 0, 0, "minecraft:stone")
    st.tp(st.at(0, 1, 0))
    g.hold(item="minecraft:water_bucket")
    g.right_click(st.at(2, 1, 0))
    g.advance(400)
    show(g.inspect(st.at(2, 1, 0)))
    st.throw_in("minecraft:reeds", st.at(2, 1, 0), 3)
    g.hold(item="thaumcraft:thaumometer")
    seen = g.inspect(st.at(2, 1, 0))
    show(seen)
    show(g.status().get("aura_of_the_chunk"))
    check("aqua" in str(seen["probe"]), "the thaumometer shows the essentia in the crucible")
    st.throw_in("minecraft:dirt", st.at(2, 1, 0))
    show([s["item"] for s in g.inventory()["slots"]])
    check(g.count("minecraft:clay_ball") >= 1, "the crucible makes clay from dirt")


def infusion(st: Stage):
    """The altar of the index, woken with dust, and a totem that becomes a charm."""
    g = st.game
    st.command(f"thaumcraft research {st.name} all")
    m = st.server.admin("campaign_multiblocks")["thaumcraft:infusionaltar"]
    low = [min(b[i] for b in m["blocks"]) for i in range(3)]
    for x, y, z, what in m["blocks"]:
        name, meta = what.rsplit(":", 1)
        st.put(x - low[0] - 1, y - low[1], z - low[2] - 1, name, 0 if meta == "*" else int(meta))
        if "matrix" in name:
            matrix = (x - low[0] - 1, y - low[1], z - low[2] - 1)
    st.put(3, 0, 0, "thaumcraft:pedestal_arcane")
    st.put(-3, 0, 1, "thaumcraft:jar_normal", 0, '{Aspect:"victus",AspectFilter:"victus",Amount:250}')
    st.tp(st.at(0, 0, 3))
    hold = lambda item: (st.give(item), g.hold(item=item))  # noqa: E731
    hold("thaumcraft:salis_mundus")
    show(g.right_click(st.at(*matrix)))
    g.advance(80)
    hold("thaumcraft:plate")
    st.tp(st.at(3, 0, 2))
    g.right_click(st.at(3, 0, 0))
    st.tp(st.at(0, 0, 2))
    hold("minecraft:totem_of_undying")
    show(g.right_click(st.at(0, 0, 0)))
    hold("thaumcraft:caster_basic")
    st.tp(st.at(0, 0, 3))
    g.right_click(st.at(*matrix))  # wakes the matrix
    g.advance(20)
    g.right_click(st.at(*matrix))  # begins
    for _ in range(12):
        g.advance(60)
        now = g.inspect(st.at(0, 0, 0)).get("contents")
        if now and "charm" in str(now):
            break
    show(now)
    check("thaumcraft:charm_undying" in str(now), "the infusion makes a charm")


ALL = [book, theory, crucible, infusion]
