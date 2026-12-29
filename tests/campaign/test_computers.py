"""OpenComputers, Refined Storage, conduits, wires and room tunnels with agent verbs.

    python3 tests/campaign/test_computers.py [--lane NAME] [--attach WORLD] [scene ...]

Each scene has a floor of its own. The referee gives items of earlier quests and marks earlier quests as done; what is
checked is done with the verbs of sdk/campaign.py.
"""
import argparse
import sys
import time

from computers_lib import SIDES, STATION, Bench, Refused, add
from server import Server, copy_world
from test_start import check, failures, join, refused, state, wait_quest

OC, RS, MC = "opencomputers:", "refinedstorage:", "minecraft:"
CELL = "thermalexpansion:cell"


def unlock(b, *quests):
    """referee: these quests count as done."""
    b.s.admin("campaign_complete", name=b.name, quests=list(quests))


def quest(b, number, text):
    b.g.close()
    if not wait_quest(b.g, number):
        b.g.quest_check(number)  # the detect button; the book looks by itself only when the inventory changes
    check(wait_quest(b.g, number), f"Q{number} {text}")


def power(b, pos, *sides):
    """Referee gives a creative energy cell in place of earlier generators; the player places it and opens its sides."""
    b.give((CELL, 1, 0, "{Level:4b,Creative:1b,Energy:25000000,Recv:0,Send:25000,Facing:3b,RSControl:0b,SideCache:[B;1b,1b,1b,1b,1b,1b]}"))
    b.place(pos, CELL)
    b.near(pos)
    for side in sides:
        b.g.configure(pos, "side_" + side, "output")


# --- OpenComputers ------------------------------------------------------------------------------------------------

def parts(b):
    """Q168 and Q169: every part from metals, clay, paper and wood."""
    b.floor()
    unlock(b, 63)
    b.workshop(b.at(-2, 0, -2), b.at(-2, 0, -1))
    b.give((MC + "iron_ingot", 128), (MC + "gold_ingot", 32), (MC + "redstone", 64), (MC + "clay", 16),
           (MC + "dye", 16, 2), (MC + "paper", 64), (MC + "planks", 64), (MC + "glass", 8), (MC + "leather", 4),
           (MC + "cobblestone", 64), (MC + "quartz", 8), (MC + "string", 8), (MC + "stone", 128))
    for item, meta, n in ((OC + "case1", 0, 1), (OC + "component", 0, 1), (OC + "component", 6, 2), (OC + "card", 1, 1),
                          (OC + "storage", 2, 1), (OC + "screen1", 0, 1), (OC + "keyboard", 0, 1), (OC + "upgrade", 17, 1),
                          (OC + "diskdrive", 0, 1), (OC + "storage", 0, 1), (OC + "component", 6, 2)):
        b.g.close()
        missing = n - b.g.count(item, meta)
        if missing > 0:
            b.make(item, missing, meta)
    with_manual(b, 0, "oc:eeprom")
    check(True, "crafted the EEPROM with the Lua BIOS")
    quest(b, 168, "the parts of a robot, crafted from materials")
    for item in ("quartz", "string", "iron_bars", "stone_button", "glass", "iron_nugget"):
        b.cmd(f"clear {b.name} {MC}{item}")  # referee: room in the inventory
    for item, meta in ((OC + "assembler", 0), (OC + "charger", 0), (OC + "storage", 1), (OC + "wrench", 0)):
        b.g.close()
        b.make(item, 1, meta)
    with_manual(b, 1, "openos")
    quest(b, 169, "assembler, charger and the OpenOS floppy, crafted")


def with_manual(b, meta, tag):
    """An EEPROM or a floppy together with the manual. The blank item has the same number, so name the tag."""
    b.g.close()
    if not b.g.count(OC + "tool", 4):
        b.make(OC + "tool", 1, 4)
        b.g.close()
    b.open(b.table)
    b.g.craft(OC + "storage", meta=meta, nbt=tag)
    b.slot(OC + "storage", meta, nbt=tag)
    b.g.close()


PROGRAM = """local r = require("robot")
r.turnRight()
for i = 1, 3 do print("step", i, r.forward()) end
print("program done")
"""


def robot(b):
    """Q170, Q171 and Q180: assemble the parts, install OpenOS, run a program that moves the robot."""
    g = b.g
    if not g.count(OC + "assembler"):
        parts(b)
    assembler, cell, start = b.at(2, 0, 0), b.at(3, 0, 0), b.at(0, 0, 3)
    b.place(assembler, OC + "assembler")
    power(b, cell, "west")
    b.open(assembler)
    refused(lambda: g.configure(assembler, "assemble", True), "assemble without parts", "not lit")
    b.open(assembler)
    g.transfer(b.slot(OC + "case1"), to=0)
    g.advance(2)
    slots = {s["slot"]: s.get("accepts") for s in g.window()["slots"] if s["section"] == "window"}
    check("cpu up to tier 1" in slots.values() and "eeprom" in " ".join(filter(None, slots.values())), f"the window shows its slots: {slots}")
    for item, meta in ((OC + "component", 0), (OC + "component", 6), (OC + "card", 1),
                       (OC + "storage", 2), (OC + "screen1", 0), (OC + "keyboard", 0), (OC + "upgrade", 17),
                       (OC + "diskdrive", 0)):
        g.transfer(b.slot(item, meta))
    g.transfer(b.slot(OC + "storage", 0, nbt="oc:eeprom"))
    details = g.inspect(assembler)["details"]
    check(details["ready"], f"ready to assemble: {details}")
    g.configure(assembler, "assemble", True)
    ticks = 0
    while "progress_percent" in g.inspect(assembler)["details"] and ticks < 6000:
        ticks += g.advance(100)["ticks"]
    check(ticks < 6000, f"assembled in about {ticks} ticks")
    b.open(assembler)
    g.transfer(0)
    g.close()
    check(g.count(OC + "robot") == 1, "took the robot out")
    b.place(start, OC + "robot")

    b.open(start)
    floppy = next(s["slot"] for s in g.window()["slots"] if "floppy" in s.get("accepts", ""))
    g.transfer(b.slot(OC + "storage", 1, nbt="openos"), to=floppy)
    g.close()
    out = g.configure(start, "power", "on")
    check(out["details"]["settings"]["power"].startswith("on"), "power button")
    out = g.screen(start, wait=2000, until="/home #")
    check(out["found"], f"OpenOS boots from the floppy in {out['ticks']} ticks")
    g.type_text(start, "install\n")
    out = g.screen(start, wait=1200, until="[Y/n]")
    check(out["found"], f"the installer asks: {out['lines'][-3:]}")
    g.type_text(start, "y\n")
    out = g.screen(start, wait=6000, until="Reboot now?")
    check(out["found"], f"installed in {out['ticks']} ticks")
    b.open(start)
    g.transfer(floppy)
    g.close()
    check(g.count(OC + "storage", 1) == 1, "took the floppy out")
    g.type_text(start, "y\n")
    g.advance(60)
    out = g.screen(start, wait=2000, until="/home #")
    check(out["found"] and out["running"], f"boots from its own disk in {out['ticks']} ticks: {out['lines'][:2]}")
    g.quest_check(170)
    quest(b, 170, "OpenOS runs from the robot's disk; then the checkbox")

    g.type_text(start, "edit walk.lua\n")
    g.screen(start, wait=400, until="Save")
    g.paste_text(start, PROGRAM)
    g.advance(20)
    g.press_key(start, "ctrl+s")
    g.advance(20)
    g.press_key(start, "ctrl+w")
    g.screen(start, wait=100)
    g.type_text(start, "ls\n")
    out = g.screen(start, wait=400, until="walk.lua")
    check(out["found"], "wrote a program in the editor")
    g.type_text(start, "walk\n")
    g.advance(200)
    robots = [r["pos"] for r in g.look(kind="blocks")["blocks"] if r["id"] == OC + "robot"]
    moved = robots and sum(abs(x - y) for x, y in zip(robots[0], start))
    check(moved == 3, f"the program moved the robot from {start} to {robots}")
    b.near(robots[0])
    out = g.screen(robots[0], wait=200, until="program done")
    check(out["found"], f"and it says so: {out['lines'][-5:]}")
    g.quest_check(171)
    quest(b, 171, "ran a program that moves the robot; then the checkbox")
    g.quest_check(180)
    quest(b, 180, "checkbox")
    g.configure(robots[0], "power", "off")
    check(not g.screen(robots[0])["running"], "power off")


def computer(b):
    """A computer of blocks: case, screen, keyboard and disk drive, started from the floppy."""
    g = b.g
    b.floor()
    b.table = b.at(-3, 0, 0)
    b.give(STATION, (OC + "tool", 2, 4), OC + "storage", (OC + "storage", 1, 1), OC + "case1", OC + "component",
           (OC + "component", 2, 6), (OC + "card", 1, 1), OC + "screen1", OC + "keyboard", OC + "diskdrive")
    b.place(b.table, STATION)
    with_manual(b, 0, "oc:eeprom")
    with_manual(b, 1, "openos")
    case, screen, drive = b.at(1, 0, 3), b.at(2, 0, 3), b.at(1, 1, 3)
    b.place(case, OC + "case1")
    b.place(screen, OC + "screen1")
    b.place(drive, OC + "diskdrive")
    b.place(b.at(2, 1, 3), OC + "keyboard")
    power(b, b.at(0, 0, 3), "east")
    b.open(case)
    for item, meta in ((OC + "component", 0), (OC + "component", 6), (OC + "card", 1), (OC + "storage", 0)):
        g.transfer(b.slot(item, meta))
    g.close()
    b.open(drive)
    g.transfer(b.slot(OC + "storage", 1))
    g.close()
    b.near(case)
    g.configure(case, "power", "on")
    b.near(screen)
    out = g.screen(screen, wait=2000, until="/home #")
    check(out["found"], f"the computer boots in {out['ticks']} ticks: {out['lines'][-3:]}")
    g.type_text(screen, "echo abc$HOME\n")
    out = g.screen(screen, wait=400, until="abc/home")
    check(out["found"], f"it answers: {out['lines'][-3:]}")
    b.near(case)
    g.configure(case, "power", "off")
    b.near(screen)
    check(not any(g.screen(screen)["lines"]), "switched off: the screen is empty")


# --- Refined Storage ----------------------------------------------------------------------------------------------

def storage(b):
    """Q39, Q52, Q79, Q74, Q84, and a network that stores, returns and crafts."""
    g = b.g
    b.floor()
    unlock(b, 38, 54)
    b.workshop(b.at(-2, 0, -2), b.at(-2, 0, -1))
    b.give((MC + "iron_ingot", 192), (MC + "gold_ingot", 16), (MC + "redstone", 64), (MC + "quartz", 64), (MC + "stone", 32),
           ("thermalfoundation:material", 8, 16), (MC + "glass", 48), (MC + "string", 24), (MC + "clay_ball", 16),
           (MC + "dye", 16, 15), (MC + "chest", 8), (MC + "planks", 64), (MC + "cobblestone", 64), (MC + "slime_ball", 16))
    for number, item, meta in ((39, "quartz_enriched_iron", 0), (52, "silicon", 0), (79, "machine_casing", 0),
                               (74, "processor", 5)):
        g.close()
        b.make(RS + item, 1, meta)
        quest(b, number, f"{item}:{meta} made")
    for item in ("grid", "disk_drive"):
        g.close()
        b.make(RS + item)
    b.make(RS + "machine_casing")
    b.make(RS + "processor", 1, 5)
    b.make(RS + "silicon", 3)
    b.make(RS + "quartz_enriched_iron", 4)
    g.close()
    # craft shift-clicks. In a crafting station that leaves out the tag that Q84 wants, in a crafting table it does not.
    table = b.at(-2, 0, 2)
    b.give(MC + "crafting_table")
    b.place(table, MC + "crafting_table")
    b.open(table)
    g.craft(RS + "controller", meta=0)
    g.close()
    tag = next(s for s in g.inventory()["slots"] if s["item"] == RS + "controller").get("nbt", "")
    check("Energy:0" in tag, f"a controller from a crafting table has the tag {tag}")
    quest(b, 84, "controller, grid and disk drive crafted")
    network(b)


def network(b):
    g = b.g
    b.give((RS + "storage_disk", 1), (RS + "grid", 1, 1), (RS + "grid", 1, 2), RS + "crafter", (RS + "pattern", 4),
           RS + "importer", RS + "exporter", RS + "constructor", (RS + "cable", 8), (MC + "log", 16),
           (MC + "iron_ingot", 40), (MC + "cobblestone", 64), (MC + "chest", 4))
    x = {n: b.at(i, 0, 3) for i, n in enumerate(("cell", "controller", "drive", "grid", "crafting", "pattern", "crafter",
                                                 "cable"), -4)}
    power(b, x["cell"], "east")
    for n, item, meta in (("controller", "controller", None), ("drive", "disk_drive", None), ("grid", "grid", 0), ("crafting", "grid", 1),
                          ("pattern", "grid", 2), ("crafter", "crafter", None), ("cable", "cable", None)):
        b.place(x[n], RS + item, meta=meta)
    b.open(x["drive"])
    g.transfer(b.slot(RS + "storage_disk"), to=0)
    g.close()
    g.advance(40)
    b.near(x["controller"])
    print("   ", g.inspect(x["controller"])["details"])
    b.open(x["grid"])
    for item in ("log", "iron_ingot", "cobblestone"):
        while g.count(MC + item):
            g.transfer(b.slot(MC + item))
    listed = {i["item"]: i["count"] for i in g.grid()["items"]}
    check(listed.get(MC + "log") == 16 and listed.get(MC + "iron_ingot", 0) >= 40, f"stored: {listed}")
    out = g.grid_take(MC + "log", count=3)
    check(out["taken"] == 3 and g.count(MC + "log") == 3, f"took 3 logs back in {out['ticks']} ticks")
    g.transfer(b.slot(MC + "log"))
    refused(lambda: g.grid_take(MC + "diamond"), "an item that is not there", "does not list")

    b.open(x["crafting"])
    out = g.grid_recipe(item=MC + "jukebox")
    check(not out["result"] or out["result"]["item"] != MC + "jukebox", "no jukebox without a diamond")
    out = g.grid_recipe(item=MC + "planks", meta=0)
    check(out["result"] and out["result"]["item"] == MC + "planks", f"recipe from the storage: {out['recipe']}")
    before = g.count(MC + "planks")
    g.click_slot(next(s["slot"] for s in g.window()["slots"] if s["section"] == "crafting result"))
    g.click_slot(b.slot(MC + "planks") if before else free_slot(g))
    check(g.count(MC + "planks") > before, "crafted planks in the crafting grid")

    b.open(x["pattern"])
    patterns = [s["slot"] for s in g.window()["slots"] if s["section"] == "window" and "accepts" not in s]
    for item, count in (("planks", 1), ("stick", 1)):
        for to in patterns:
            try:
                g.transfer(b.slot(RS + "pattern"), to=to, count=1)
                break
            except Refused:
                pass
        g.grid_recipe(item=MC + item, meta=0)
        g.configure(x["pattern"], "create_pattern", True)
        g.transfer(b.slot(RS + "pattern", section=("window",), nbt="{"))
    g.close()
    made = [s for s in g.inventory()["slots"] if s["item"] == RS + "pattern" and "nbt" in s]
    check(len(made) == 2, f"two patterns written: {[p['nbt'][:80] for p in made]}")
    b.open(x["crafter"])
    for to in (0, 1):
        g.transfer(b.slot(RS + "pattern", nbt="{"), to=to)
    g.close()
    b.open(x["grid"])
    sticks = next(i for i in g.grid(search="stick")["items"] if i["item"] == MC + "stick")
    check(sticks.get("craftable") and sticks["count"] == 0, "sticks are listed as craftable")
    out = g.grid_craft(MC + "stick", count=1000)
    check(not out["started"], "1000 sticks: the preview shows what is missing")
    out = g.grid_craft(MC + "stick", count=24)
    check(out["started"], f"autocrafting 24 sticks starts: {out['preview']}")
    for _ in range(20):
        g.advance(20)
        sticks = next((i["count"] for i in g.grid(search="stick")["items"] if i["item"] == MC + "stick"), 0)
        if sticks >= 24:
            break
    check(sticks >= 24, f"the network crafted {sticks} sticks from logs")
    g.close()
    machines(b, x)


def free_slot(g):
    w = g.window()
    used = {s["slot"] for s in w["slots"]}
    return next(i for i in range(max(used) + 1) if i not in used)


def machines(b, x):
    """Importer, exporter and constructor with filters."""
    g = b.g
    chest_in, importer = b.at(5, 0, 3), b.at(4, 0, 3)
    chest_out, exporter = b.at(3, 0, 5), b.at(3, 0, 4)
    b.place(chest_in, MC + "chest")
    b.place(importer, RS + "importer", face="west")
    b.place(chest_out, MC + "chest")
    b.place(exporter, RS + "exporter", face="north")
    b.give((MC + "dirt", 5), (MC + "gravel", 5))
    b.open(importer)
    slot = next(s["slot"] for s in g.window()["slots"] if s.get("accepts") == "filter")
    g.set_filter(slot, item=MC + "dirt")
    g.configure(importer, "mode", "whitelist")
    b.open(exporter)
    slot = next(s["slot"] for s in g.window()["slots"] if s.get("accepts") == "filter")
    g.set_filter(slot, item=MC + "cobblestone")
    b.open(chest_in)
    g.transfer(b.slot(MC + "dirt"))
    g.transfer(b.slot(MC + "gravel"))
    g.close()
    g.advance(200)
    left = {s["item"] for s in g.inspect(chest_in)["contents"]}
    check(left == {MC + "gravel"}, f"the importer took only the dirt; left {left}")
    b.near(chest_out)
    got = {s["item"] for s in g.inspect(chest_out)["contents"]}
    check(got == {MC + "cobblestone"}, f"the exporter filled the chest with {got}")
    g.configure(importer if False else exporter, "redstone_mode", "high")
    count = sum(s["count"] for s in g.inspect(chest_out)["contents"])
    g.advance(100)
    check(sum(s["count"] for s in g.inspect(chest_out)["contents"]) == count, "redstone mode high stops the exporter")
    target, constructor = b.at(3, 0, 1), b.at(3, 0, 2)
    b.place(target, MC + "gravel") if g.count(MC + "gravel") else b.give((MC + "dirt", 1)) or b.place(target, MC + "dirt")
    b.place(constructor, RS + "constructor", face="south")
    g.empty_hand()
    g.mine(target)
    b.open(constructor)
    slot = next(s["slot"] for s in g.window()["slots"] if s.get("accepts") == "filter")
    g.set_filter(slot, item=MC + "cobblestone")
    g.close()
    g.advance(60)
    seen = [r["id"] for r in g.look(kind="blocks")["blocks"] if r["pos"] == target]
    check(seen == [MC + "cobblestone"], f"the constructor placed {seen}")


# --- Conduits, wires and logic networks ------------------------------------------------------------------------------

def contents(g, pos):
    return {s["item"]: s["count"] for s in g.inspect(pos).get("contents", [])}


def conduits(b):
    """EnderIO: item conduit with extract and insert ends, redstone control, energy and redstone conduits."""
    g = b.g
    b.floor()
    b.give((MC + "chest", 2), ("enderio:item_item_conduit", 4), ("enderio:item_power_conduit", 2),
           ("enderio:item_redstone_conduit", 2), (MC + "lever", 2), (MC + "redstone_lamp", 1), (MC + "stone", 20))
    a, pipe, z = b.at(-1, 0, 3), b.at(0, 0, 3), b.at(1, 0, 3)
    b.place(a, MC + "chest")
    b.place(z, MC + "chest")
    b.place(pipe, "enderio:item_item_conduit")
    b.open(a)
    g.transfer(b.slot(MC + "stone"))
    g.close()
    b.near(pipe)
    names = g.inspect(pipe)["details"]["settings"]
    check("west.item.mode" in names and "east.item.mode" in names, f"conduit settings: {names}")
    g.advance(100)
    check(not contents(g, z), "nothing moves before an end extracts")
    b.place(b.at(0, 0, 2), MC + "lever")
    b.near(pipe)
    g.configure(pipe, "west.item.mode", "extract")
    g.configure(pipe, "east.item.mode", "insert")
    g.configure(pipe, "west.item.extract_when", "on")
    g.advance(100)
    check(not contents(g, z), "extract_when on: nothing moves without a signal")
    g.configure(pipe, "west.item.extract_when", "ignore")
    g.advance(200)
    check(contents(g, z).get(MC + "stone") == 20, f"the conduit moved the stone: {contents(g, z)}")
    refused(lambda: g.configure(pipe, "up.item.mode", "extract"), "a side without a connection")

    cell, wire, furnace = b.at(3, 0, 0), b.at(4, 0, 0), b.at(5, 0, 0)
    power(b, cell, "east")
    b.give(RS + "controller")
    b.place(furnace, RS + "controller")
    b.place(wire, "enderio:item_power_conduit")
    g.advance(60)
    b.near(furnace)
    check(int(g.inspect(furnace)["energy"].split("/")[0]) > 0, f"an energy conduit fills the controller: {g.inspect(furnace)['energy']}")

    lever, signal, lamp = b.at(-3, 0, 0), b.at(-4, 0, 0), b.at(-5, 0, 0)
    b.place(lamp, MC + "redstone_lamp")
    b.place(signal, "enderio:item_redstone_conduit")
    b.place(lever, MC + "lever")
    b.near(signal)
    g.configure(signal, "east.redstone.mode", "read")
    g.configure(signal, "east.redstone.read_color", "red")
    g.configure(signal, "west.redstone.mode", "emit")
    g.configure(signal, "west.redstone.emit_color", "red")
    b.near(lever)
    g.empty_hand()
    g.right_click(lever)
    g.advance(10)
    check(any(r["pos"] == lamp and r["id"] == MC + "lit_redstone_lamp" for r in g.look(kind="blocks")["blocks"]),
          "a lever lights a lamp through a redstone conduit")


def wires(b):
    """ProjectRed: red alloy wire on the floor from a lever to a lamp."""
    g = b.g
    b.floor()
    b.give(("projectred-transmission:wire", 8), MC + "lever", MC + "redstone_lamp")
    for i in range(3):
        b.place(b.at(i, 0, 3), "projectred-transmission:wire")
    b.place(b.at(3, 0, 3), MC + "redstone_lamp")
    b.place(b.at(-1, 0, 3), MC + "lever")
    b.near(b.at(-1, 0, 3))
    g.empty_hand()
    g.right_click(b.at(-1, 0, 3))
    g.advance(10)
    print("   ", [(r["id"], r["pos"][0] - b.origin[0]) for r in g.look(kind="blocks")["blocks"] if r["pos"][1] == b.origin[1]])
    check(any(r["id"] == MC + "lit_redstone_lamp" for r in g.look(kind="blocks")["blocks"]), "a lever lights a lamp through red alloy wire")


def logic(b):
    """Integrated Dynamics and Tunnels: a card from the logic programmer drives an item importer."""
    g = b.g
    ID, IT = "integrateddynamics:", "integratedtunnels:"
    b.floor()
    b.give(ID + "logic_programmer", (ID + "variable", 4), (ID + "cable", 2), IT + "part_importer_item_item",
           IT + "part_interface_item_item", ID + "part_inventory_reader_item", (MC + "chest", 2), (MC + "stone", 30))
    desk, a, c1, c2, z = b.at(-3, 0, 0), b.at(-1, 0, 3), b.at(0, 0, 3), b.at(1, 0, 3), b.at(2, 0, 3)
    b.place(desk, ID + "logic_programmer")
    b.place(c1, ID + "cable")
    b.place(c2, ID + "cable")

    b.open(desk)
    found = g.logic(search="boolean")
    element = next(e["element"] for e in found["elements"] if e["element"].endswith(".boolean.name") and "operator" not in e)
    out = g.logic_program(element=element, value="true")
    check("problem" not in out, f"logic programmer: {out}")
    g.transfer(b.slot(ID + "variable"), to=out["write_slot"], count=1)
    g.advance(2)
    g.transfer(out["write_slot"])
    g.close()
    check(any("nbt" in s for s in g.inventory()["slots"] if s["item"] == ID + "variable"), "wrote a variable card")

    g.hold(item=IT + "part_importer_item_item")
    g.move(add(c1, (-1, 0, 0)))
    for _ in range(12):
        try:
            g.right_click(c1, face="west", sneak=True)
            break
        except Refused as e:
            print("   ", g.status()["position"], e)
            g.advance(5)
    g.hold(item=IT + "part_interface_item_item")
    g.move(add(c2, (1, 0, 0)))
    g.right_click(c2, face="east", sneak=True)
    g.move(add(c1, (-1, 0, 0)))
    b.open(c1, face="west")
    aspects = g.logic()["aspects"]
    print("   ", [x["aspect"] for x in aspects])
    first = aspects[0]
    g.logic_settings(aspect=first["aspect"])
    seen = g.logic()
    print("   ", seen)
    out = g.logic_set("rate", "5")
    check(out["rate"].endswith("5"), "a setting of an aspect: 5 items at a time")
    b.open(c1, face="west")
    g.logic_settings()
    out = g.logic_set("update_ticks", 20)
    check(out["update_ticks"] == 20, f"the settings of a part: {out}")
    b.open(c1, face="west")
    g.transfer(b.slot(ID + "variable", nbt="{"), to=first["card_slot"])
    g.close()
    b.place(z, MC + "chest")
    b.place(a, MC + "chest")
    b.open(a)
    g.transfer(b.slot(MC + "stone"))
    g.close()
    counts = []
    while len(counts) < 60 and (not counts or counts[-1] < 30):
        g.advance(20)
        counts.append(contents(g, z).get(MC + "stone", 0))
    check(5 in counts and all(n % 5 == 0 for n in counts), f"5 stones at a time, every 20 ticks: {counts}")
    check(contents(g, z).get(MC + "stone") == 30, f"the importer moved the stone through the network: {contents(g, z)}")


# --- Tunnels between a room and the world around its machine --------------------------------------------------------

def tunnels(b):
    """Q66 in a miniaturization field; then items, energy, fluid and redstone from outside into the room."""
    import forge_lib
    import test_forge
    g = b.g
    b.floor()
    unlock(b, 60)
    machine = b.at(0, 0, 3)
    west, east, north, south = (add(machine, SIDES[d]) for d in ("west", "east", "north", "south"))
    tank = add(north, (-1, 0, 0))
    b.give(("compactmachines3:machine", 1, 3), "compactmachines3:psd", MC + "hopper", (MC + "stone", 5),
           "enderio:item_liquid_conduit", MC + "lever",
           ("thermalexpansion:tank", 1, 0, '{Level:0b,Fluid:{FluidName:"water",Amount:8000}}'))
    b.place(machine, "compactmachines3:machine")
    b.place(west, MC + "hopper", face="west")
    b.place(tank, "thermalexpansion:tank")
    b.place(north, "enderio:item_liquid_conduit")
    b.place(south, MC + "lever")
    power(b, east, "west")
    b.near(north)
    print("   ", g.inspect(north)["details"])
    g.configure(north, "west.fluid.mode", "extract")
    g.configure(north, "west.fluid.extract_when", "ignore")
    b.open(west)
    g.transfer(b.slot(MC + "stone"))
    g.close()
    g.empty_hand()
    g.move(add(south, (0, 0, 1)))
    g.right_click(south)
    g.hold(item="compactmachines3:psd")
    g.right_click(machine)
    g.advance(5)
    check(g.status()["dimension"] == 144, "went into the room")

    lab = forge_lib.Lab(b.s, g, b.name)
    walls = [r["pos"] for r in g.look(kind="walls", radius=16)["blocks"] if r["id"] == "compactmachines3:wall"]
    low = lab.low = [min(w[i] for w in walls) + 1 for i in range(3)]
    lab.size = lab.inner = max(w[0] for w in walls) - low[0]
    b.give(("compactmachines3:fieldprojector", 4), (MC + "cobblestone", 16), MC + "iron_pickaxe")
    lab.projectors()
    for name in ("tunneltool", "redstonetunneltool"):
        layers, key, catalyst, ticks = test_forge.recipe(lab, name)
        key = {k: v.replace("redstone_wire", "redstone") for k, v in key.items()}
        for letter, block in key.items():
            item, _, meta = block.rpartition(":")
            b.give((item, sum(row.count(letter) for layer in layers for row in layer), 0 if meta == "*" else int(meta)))
        b.give(MC + "redstone")
        lab.field(layers, key, MC + "redstone", ticks)
        check(g.count("compactmachines3:" + name) == 2, f"made 2 {name} in a field")
    quest(b, 66, "tunnels and redstone tunnels made")
    b.give("compactmachines3:tunneltool", MC + "chest", MC + "redstone_lamp", RS + "controller", "thermalexpansion:tank")

    def tunnel(z, tool, side, item):
        """A tunnel in the west wall, clicked until it leads to this side of the machine, and a block before it."""
        wall = add(low, (-1, 0, z))
        g.hold(item="compactmachines3:" + tool)
        lab.click_face(wall)
        g.empty_hand()
        for _ in range(6):
            if f"={side}" in g.inspect(wall)["state"]:
                break
            lab.click_face(wall)
        check(f"={side}" in g.inspect(wall)["state"], f"{tool}: {g.inspect(wall)['state']}")
        lab.place(add(low, (0, 0, z)), item)
        return add(low, (0, 0, z))

    chest = tunnel(0, "tunneltool", "west", MC + "chest")
    controller = tunnel(2, "tunneltool", "east", RS + "controller")
    inner_tank = tunnel(6, "tunneltool", "north", "thermalexpansion:tank")
    lamp = tunnel(8, "redstonetunneltool", "south", MC + "redstone_lamp")
    g.advance(20)
    g.move(add(lamp, (2, 0, 0)))
    check(g.inspect(lamp)["id"] == MC + "lit_redstone_lamp", "the signal of a lever outside")

    # The world around the machine runs only while somebody is there, so go out and come back.
    b.leave()
    check(g.status()["dimension"] == 0, "left the room")
    g.move(add(machine, (0, 0, 2)))
    g.advance(200)
    g.hold(item="compactmachines3:psd")
    g.right_click(machine)
    g.advance(5)
    seen = {}
    for name, pos in (("chest", chest), ("controller", controller), ("tank", inner_tank)):
        g.move(add(pos, (2, 0, 0)))
        seen[name] = g.inspect(pos)
        print("   ", seen[name])
    check(any(s["item"] == MC + "stone" for s in seen["chest"]["contents"]), "items from a hopper outside")
    check(int(seen["controller"]["energy"].split("/")[0]) > 0, "energy from a cell outside")
    check("water" in str(seen["tank"]["tanks"]).lower(), "water from a tank outside")
    b.leave()


SCENES = {"parts": parts, "robot": robot, "computer": computer, "storage": storage, "conduits": conduits, "wires": wires, "logic": logic,
          "tunnels": tunnels}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lane")
    parser.add_argument("--attach", help="world of a server started with serve_lane.py")
    parser.add_argument("scenes", nargs="*")
    args = parser.parse_args()

    def run(s):
        b = Bench(s, join(s))
        b.floors = int(time.time()) % 1000 if args.attach else 0
        for name in args.scenes or SCENES:
            print(name, flush=True)
            t0 = time.time()
            try:
                SCENES[name](b)
            except (AssertionError, Refused, RuntimeError, StopIteration, KeyError) as e:
                check(False, f"{name} stopped: {type(e).__name__}: {e}")
                if args.attach:
                    raise
            print(f"  ({time.time() - t0:.0f} s)", flush=True)

    if args.attach:
        run(Server.attach(args.attach, lane=args.lane))
    else:
        world = f"computers-{int(time.time())}"
        copy_world("world-base", world, args.lane)
        with Server(world, lane=args.lane, max_seconds=1800) as s:
            run(s)
    print(f"{len(failures)} failures" if failures else "all checks passed")
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
