"""Applied Energistics 2: a network with a drive, its terminals, a pattern, and a crafting job in a molecular assembler."""
from dj2 import Stage, check, refused, show

AE = "appliedenergistics2:"


def network(st: Stage):
    g = st.game
    controller = st.put(3, 0, 0, AE + "controller")
    st.put(4, 0, 0, AE + "creative_energy_cell")
    st.put(3, 0, 1, AE + "drive")
    st.put(3, 0, 2, AE + "crafting_storage_4k")
    st.put(3, 0, 3, AE + "interface")
    st.put(3, 0, 4, AE + "molecular_assembler")
    st.give(AE + "part:16", AE + "part:380", AE + "part:360", AE + "part:340", AE + "storage_cell_4k", "64x minecraft:log:0", "10x minecraft:iron_ingot",
            "8x " + AE + "material:52", "5x minecraft:planks:0")
    # Cables and terminals are parts: one block holds several, each on a side.
    g.move(st.at(1, 0, 0))
    g.hold(item=AE + "part", meta=16)
    g.right_click(controller, face="west")
    cable = st.at(2, 0, 0)
    for meta, face in ((380, "west"), (360, "up")):
        g.hold(item=AE + "part", meta=meta)
        g.right_click(cable, face=face)
    show(g.inspect(cable))
    g.advance(40)
    drive = st.at(3, 0, 1)
    g.move(st.at(1, 0, 1))
    w = st.open(drive, "west")
    show(w)
    g.transfer(st.slot(AE + "storage_cell_4k"), 0)
    g.close()
    g.move(st.at(0, 0, 0))
    w = st.open(cable, "west")
    show(w)
    check(w["shows"].get("powered"), "the terminal has power")
    for item in ("minecraft:log", "minecraft:iron_ingot"):
        g.transfer(st.slot(item))
    n = g.network()
    show(n)
    check({i["item"]: i["count"] for i in n["items"]} == {"minecraft:log": 64, "minecraft:iron_ingot": 10}, "the network holds what was put in")
    check(g.network("iron")["found"] == 1, "a search in the network")
    got = g.network_take("minecraft:log", count=5)
    check(got["taken"] == 5 and g.count("minecraft:log") == 5, f"five logs out of the network: {got}")
    refused(lambda: g.network_take("minecraft:diamond"), "what the network does not have", "has no")
    g.close()

    # A pattern for planks, in the interface next to the molecular assembler, and a job that uses it.
    g.move(st.at(1, 0, -2))
    g.hold(item=AE + "part", meta=340)
    g.right_click(cable, face="north")
    w = st.open(cable, "north")
    show(w["buttons"])
    blank = next(s["slot"] for s in w["slots"] if s.get("accepts") == "blank_pattern")
    g.transfer(st.slot(AE + "material", 52), blank)
    g.press("clear")
    g.press("crafting", True)
    grid = [s["slot"] for s in g.window()["slots"] if s.get("accepts") == "ghost: input"]
    show(g.ghost(grid[0], "minecraft:log", 0))
    g.press("encode_and_take")
    made = [s for s in g.inventory()["slots"] if s["item"] == AE + "encoded_pattern"]
    check(bool(made) and "planks" in made[0]["nbt"], f"the pattern terminal writes a pattern: {made}")
    g.close()
    interface = st.at(3, 0, 3)
    g.move(st.at(1, 0, 3))
    w = st.open(interface, "west")
    slot = next(s["slot"] for s in w["slots"] if "pattern" in s.get("accepts", ""))
    g.transfer(st.slot(AE + "encoded_pattern"), slot)
    show(w.get("buttons"))
    g.close()
    g.advance(20)
    g.move(st.at(0, 0, 0))
    st.open(cable, "west")
    check(any(i.get("craftable") for i in g.network("planks")["items"]), "the network can craft planks")
    w = g.network_craft("minecraft:planks", 8)
    for _ in range(10):
        if "can_start" in w["shows"]:
            break
        g.advance(10)
        w = g.window()
    show(w["shows"])
    check(w["shows"].get("can_start"), "the plan can start")
    g.press("start")
    for _ in range(20):
        g.advance(20)
        n = g.network("planks")
        if n["items"] and n["items"][0]["count"] >= 8:
            break
    check(n["items"][0]["count"] >= 8, f"the network has made 8 planks: {n['items'][:1]}")
    w = g.press("crafting_status")
    show(w["shows"])
    g.close()


ALL = [network]
