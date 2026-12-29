"""The screens of the mods (mod/src/modbench/play/Screens.java): buttons, a list that pops up, a screen behind a screen, a text field, a book, and
every block of the pack that has a window.
"""
import json
import time

from dj2 import ROOT, Refused, Stage, check, refused, show

# Windows that fail for a reason that has nothing to do with the screens: alone on the stage, these blocks are not complete.
ALONE = {"thaumcraft:golem_builder:0", "thaumcraft:thaumatorium_top:0", "appliedenergistics2:crank:0",
         "openblocks:auto_anvil:0", "openblocks:auto_enchantment_table:0", "openblocks:vacuum_hopper:0", "openblocks:xp_bottler:0", "rftools:scanner:0",
         "rftools:remote_scanner:0", "bigreactors:reactorrednetport:0", "bigreactors:reactorredstoneport:0"}
# They hurt or move the player, or there are thousands of them without a window.
SKIP = {"chisel", "chiselsandbits", "minecraft", "simplevoidworld"}


def place(st: Stage, item, meta=0):
    g = st.game
    g.close()
    st.put(2, 0, 0, "minecraft:air")
    st.give(f"{item}:{meta}")
    g.hold(item=item, meta=meta)
    g.right_click(st.at(2, -1, 0), face="up")
    g.advance(3)
    return st.at(2, 0, 0)


def spot(look, *words):
    """The first button or spot that says all of this."""
    for thing in look.get("buttons", []) + look.get("spots", []):
        text = " ".join([thing.get("text", ""), *thing.get("hover", [])]).lower()
        if all(w.lower() in text for w in words):
            return thing
    raise AssertionError(f"nothing says {words}: {json.dumps(look)[:1500]}")


def buttons(st: Stage):
    g = st.game
    st.open(place(st, "enderio:block_alloy_smelter"))
    look = g.gui()
    before = spot(look, "Furnace Mode")["hover"]
    after = spot(g.gui_click("Furnace Mode"), "Furnace Mode")["hover"]
    check(before != after, f"a button of Ender IO: {before} and {after}")
    look = g.gui_click("Redstone Mode")
    show(look.get("spots"))
    look = g.gui_click(at=spot(look, "active with signal")["at"])
    check("Active with signal" in spot(look, "Redstone Mode")["hover"], "a choice from a list that pops up")
    g.close()

    st.open(place(st, "mekanism:machineblock"))
    look = g.gui_click("Side Config")
    show(look)
    check(look["screen"] == "GuiSideConfiguration", "a screen behind the screen of Mekanism")
    side = spot(look, "Input (")
    now = next(b for b in g.gui_click(at=side["at"])["buttons"] if b["button"] == side["button"])
    check(now["hover"] != side["hover"], f"a side of the machine changes: {side['hover']} and {now['hover']}")
    refused(lambda: g.gui_click("no such thing"), "a button that is not there", "nothing on the screen says")
    g.close()
    refused(g.gui, "no window", "no screen is open")


def writing(st: Stage):
    g = st.game
    st.open(place(st, "enderio:block_travel_anchor"))
    look = g.gui()
    show(look)
    g.gui_click(at=look["fields"][0]["at"])
    look = g.gui_type("Home base")
    check(look["fields"][0]["text"] == "Home base", "a text in a field")
    g.close()
    look = (st.open(st.at(2, 0, 0)), g.gui())[1]
    check(look["fields"][0]["text"] == "Home base", "the block keeps the text")
    g.close()


def books(st: Stage):
    g = st.game
    st.give("botania:lexicon")
    g.hold(item="botania:lexicon")
    look = g.gui_use()
    show(look)
    check(len(look.get("buttons", [])) > 5, "a book opens")
    g.close()
    g.empty_hand()
    refused(g.gui_use, "an empty hand", "no screen opens")


def every_window(st: Stage):
    g = st.game
    st.command(f"effect {st.name} minecraft:resistance 100000 5 true")
    ids = [json.loads(line)["id"] for line in (ROOT / "packs/divine-journey-2/generated/items.jsonl").open(encoding="utf-8")]
    ids = [i for i in ids if "{" not in i and i.count(":") == 2 and i.split(":")[2].isdigit() and int(i.split(":")[2]) < 16 and i.split(":")[0] not in SKIP]
    x, y, z = st.at(2, 0, 0)
    seen, bad, start = 0, {}, time.time()
    for k in range(0, len(ids), 25):
        found = st.server.admin("campaign_screens", name=st.name, blocks=ids[k:k + 25], x=x, y=y, z=z)
        for i in ids[k:k + 25]:
            o = found.get(i, {})
            seen += "screen" in o
            if "broken" in o or "incomplete" in o or "error" in o and "window" in o:
                bad[i] = o.get("broken") or o.get("incomplete") or o["error"]
        if k % 500 == 0:
            g.advance(1)
            st.command("kill @e[type=item]")
            st.tp(st.at(0, 0, 0))
    for i, why in bad.items():
        print("  ", i, why[:200])
    print(f"   {seen} screens in {time.time() - start:.0f} s")
    check(seen > 750, "the blocks of the pack show their screens")
    check(set(bad) <= ALONE, f"all of them are complete: {len(set(bad) - ALONE)} are not")


def keys(st: Stage):
    """Keys that mods add to the settings of the client."""
    g = st.game
    known = g.mod_keys()
    by_mod = {}
    for k in known:
        by_mod.setdefault(k["mod"], []).append(k["key"])
    print("   ", json.dumps(by_mod))
    check(len(by_mod) >= 17, f"keys of 18 mods, found {len(by_mod)}; one less after a reload of the code")
    look = g.mod_key(next(k["key"] for k in known if k["mod"] == "baubles"), mod="baubles")
    check(g.window()["type"] != "inventory", f"the key of the baubles opens their slots: {look.get('screen')}")
    g.close()
    refused(lambda: g.mod_key("no such key"), "a key that no mod has", "no mod has the key")
    failed = []
    for k in known:
        try:
            g.mod_key(k["key"], mod=k["mod"])
        except Refused as e:
            failed.append(f"{k['mod']} {k['key']}: {str(e)[:200]}")
        g.close()
    print("   ", *failed, sep="\n    ")
    check(not failed, f"{len(known)} keys pressed with nothing in hand, {len(failed)} failed")


def lists(st: Stage):
    """A list that scrolls: the biomes of the compass. Lazarus had given it up, because it was empty here (26 December 2026)."""
    g = st.game
    st.command(f"clear {st.name}")
    st.give("naturescompass:naturescompass")
    g.hold(item="naturescompass:naturescompass")
    names = lambda look: [(t["text"].split("\n")[0], t["at"][1]) for t in look["texts"] if "Top Block" in t["text"]]
    look = g.gui_use()
    before = names(look)
    check(len(before) > 8, f"the compass lists biomes: {before[:4]}")
    after = names(g.gui_scroll([375, 100], -2))
    check(after != before, f"the wheel moves the list: {after[:3]}")
    g.gui_click(at=[180, 14])  # the field for the search
    look = g.gui_type("Desert")
    found = names(look)
    check(found and all("desert" in name.lower() for name, _ in found), f"the search leaves: {found}")
    off = lambda look: {b["text"] for b in look["buttons"] if b.get("off")}
    check("Start Search" in off(look), "nothing is chosen yet")
    look = g.gui_click(at=[375, found[0][1] + 15])
    check("Start Search" not in off(look), "a click chooses a biome")
    g.gui_click("Start Search")
    g.advance(40)
    check("State:" in json.dumps(g.inventory()) and "BiomeID" in json.dumps(g.inventory()), "the compass searches")
    g.close()


ALL = [buttons, writing, books, every_window, keys, lists]
