"""Tinkers' Construct: patterns, parts, a tool, a modifier, and a smeltery from its blocks to a cast part."""
from dj2 import Stage, check, refused, show, slot_now


def tables(st: Stage):
    g = st.game
    stencil, builder, station, forge = st.at(2, 0, 0), st.at(2, 0, 1), st.at(2, 0, 2), st.at(2, 0, -1)
    st.give("4x tconstruct:pattern:0", "tconstruct:tooltables:1", "tconstruct:tooltables:2", "tconstruct:tooltables:3", "16x minecraft:cobblestone",
            "8x minecraft:planks", "4x minecraft:redstone", "4x minecraft:flint")
    for pos, meta in ((stencil, 1), (builder, 2), (station, 3)):
        g.hold(item="tconstruct:tooltables", meta=meta)
        g.right_click([pos[0], pos[1] - 1, pos[2]], face="up")
    w = st.open(stencil)
    show(w.get("buttons"))
    made = []
    for part in ("tconstruct:pick_head", "tconstruct:binding", "tconstruct:tool_rod"):
        g.press("pattern", part)
        g.transfer(st.slot("tconstruct:pattern"), 0, 1)  # a shift-click on the result makes as many as there are patterns
        g.transfer(1)
        made.append(any(part in s.get("nbt", "") for s in g.window()["slots"] if s["section"] in ("hotbar", "main")))
    check(all(made), f"the stencil table makes the pattern that is chosen: {made}")
    refused(lambda: g.press("pattern", "tconstruct:none"), "a pattern that does not exist", "must be one of")
    g.close()

    w = st.open(builder)
    parts = {"tconstruct:pick_head": "minecraft:cobblestone", "tconstruct:binding": "minecraft:planks", "tconstruct:tool_rod": "minecraft:planks"}
    for part, material in parts.items():
        pattern = next(s["slot"] for s in g.window()["slots"] if s["section"] in ("hotbar", "main") and part in s.get("nbt", ""))
        g.transfer(pattern, 2)
        g.transfer(st.slot(material), 3, 3 if material.endswith("cobblestone") else 1)
        show(g.window()["shows"])
        g.transfer(0)
        for s in (1, 3, 2):
            if slot_now(g.window(), s).get("item"):
                g.transfer(s)
    check(all(g.count(p) >= 1 for p in parts), "the part builder makes the parts")
    g.close()

    w = st.open(station)
    check("tconstruct:pickaxe" in w["buttons"]["tool"]["allowed"], "the tool station offers its tools")
    w = g.press("tool", "tconstruct:pickaxe")
    show(w["shows"])
    for p in w["shows"]["parts"]:
        g.transfer(next(s["slot"] for s in g.window()["slots"] if s.get("item") in p["takes"] and s["section"] in ("hotbar", "main")), p["slot"], 1)
    w = g.press("name", "Digger")
    show(w["shows"])
    out = next(s["slot"] for s in w["slots"] if s.get("item") == "tconstruct:pickaxe")
    g.transfer(out)
    check(g.count("tconstruct:pickaxe") == 1, "a pickaxe with a name")
    check(any(s["name"] == "Digger" for s in g.inventory()["slots"]), "the tool has its name")
    w = g.press("tool", "repair or modify")
    g.transfer(st.slot("tconstruct:pickaxe"), 0)
    g.transfer(st.slot("minecraft:redstone"), 1)
    w = g.window()
    show(w["shows"])
    g.transfer(out)
    g.close()
    tip = g.tooltip(item=None, slot=next(s["slot"] for s in g.inventory()["slots"] if s["item"] == "tconstruct:pickaxe"))
    show(tip["tooltip"])
    check("Modifiers: 2" in tip["tooltip"], "redstone took one of its three modifiers")


def smeltery(st: Stage):
    g = st.game
    # 3 x 3 inside, two layers high, made by the referee; the controller, tank and drain by hand would be the same clicks.
    for x in range(-1, 4):
        for z in range(3, 8):
            st.put(x, -1, z, "tconstruct:seared")
            if x in (-1, 3) or z in (3, 7):
                if (x, z) not in ((-1, 3), (-1, 7), (3, 3), (3, 7)):
                    st.put(x, 0, z, "tconstruct:seared")
                    st.put(x, 1, z, "tconstruct:seared")
    st.give("tconstruct:smeltery_controller", "2x tconstruct:seared_tank", "tconstruct:smeltery_io", "2x tconstruct:faucet", "tconstruct:casting:0", "tconstruct:casting:1",
            "3x minecraft:lava_bucket", "2x minecraft:water_bucket", "18x minecraft:iron_ingot", "10x thermalfoundation:material:132", "tconstruct:cast{PartType:\"tconstruct:pick_head\"}",
            "tconstruct:cast_custom:0")
    tank, controller, drain = st.at(1, 0, 3), st.at(0, 0, 3), st.at(2, 1, 3)  # the drain is higher, so that a table has room under its faucet
    for pos, item in ((controller, "tconstruct:smeltery_controller"), (tank, "tconstruct:seared_tank"), (drain, "tconstruct:smeltery_io")):
        st.command("setblock %d %d %d air" % tuple(pos))
        g.move([pos[0], st.y, st.z + 1])
        g.hold(item=item)
        g.right_click([pos[0], pos[1] - 1, pos[2]], face="up")
    g.advance(5)
    g.hold(item="minecraft:lava_bucket")
    g.right_click(tank)
    show(g.inspect(tank))
    g.advance(40)
    show(g.inspect(controller))
    w = st.open(controller, "north")
    show(w)
    check(w.get("shows", {}).get("formed"), "the smeltery is formed")
    g.close()

    g.move(st.at(2, 0, 1))
    for item in ("minecraft:iron_ingot", "thermalfoundation:material"):
        w = st.open(controller, "north")
        for k in range(3 if item == "minecraft:iron_ingot" else 5):
            g.transfer(st.slot(item), next(s["slot"] for s in g.window()["slots"] if s["section"] == "window" and "item" not in s), 1)
        show(g.window()["shows"])
        g.close()
        g.advance(800 if item != "minecraft:iron_ingot" else 5)
    w = st.open(controller, "north")
    show(w["shows"])
    show(w.get("buttons"))
    fluids = {f["fluid"]: f["mb"] for f in w["shows"]["fluids_from_the_bottom"]}
    check(fluids.get("iron") == 3 * 144 and fluids.get("aluminum") == 5 * 144, f"3 iron and 5 aluminum are melted: {fluids}")
    w = g.press("bottom_fluid", "aluminum")
    check(w["shows"]["fluids_from_the_bottom"][0]["fluid"] == "aluminum", "a fluid is moved to the bottom")
    g.press("bottom_fluid", "iron")
    g.close()

    faucet, table = st.at(2, 1, 2), st.at(2, 0, 2)
    g.move(st.at(1, 0, 1))
    g.hold(item="tconstruct:casting", meta=0)
    g.right_click(st.at(2, -1, 2), face="up")
    g.hold(item="tconstruct:faucet")
    g.right_click(drain, face="north")
    g.hold(item="tconstruct:cast")
    g.right_click(table, face="up")
    show(g.inspect(table))
    g.empty_hand()
    g.right_click(faucet)
    g.advance(300)
    show(g.inspect(table))
    g.empty_hand()
    g.right_click(table, face="up")
    g.pick_up()
    show(g.inventory())
    check(any(s["item"] == "tconstruct:pick_head" and "iron" in s.get("nbt", "") for s in g.inventory()["slots"]), "a pickaxe head of iron is cast")


ALL = [tables, smeltery]
