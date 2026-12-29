"""The windows behind windows of Mekanism, and the armour upgrades of Ender IO that a key opens, in the real game.

    python3 tests/campaign/test_submenus.py [--lane dj2]
"""
import argparse
import json
import time
import traceback

from dj2 import ROOT, Refused, Stage, check, failures
from dj2_screens import place, spot
from server import Server, copy_world


def show(value, size=1500):
    print("   ", json.dumps(value, ensure_ascii=False)[:size], flush=True)


def names(look):
    return look.get("screen"), [" / ".join([b.get("text", ""), *b.get("hover", [])]).strip(" /") for b in look.get("buttons", []) + look.get("spots", [])]


def words(st, pos, *path):
    """What the screen behind these buttons says when it is opened anew: the server's own state."""
    g = st.game
    g.close()
    st.open(pos)
    look = g.gui()
    for name in path:
        look = g.gui_click(name)
    return json.dumps([names(look), [t["text"] for t in look.get("texts", [])]])


def machine(st):
    g = st.game
    pos = place(st, "mekanism:machineblock")
    st.give("8x mekanism:speedupgrade", "8x mekanism:energyupgrade", "4x mekanism:mufflingupgrade")
    st.open(pos)
    show(names(g.gui()))
    print("  side configuration")
    look = g.gui_click("Side Config")
    show(names(look))
    before = words(st, pos, "Side Config")
    g.gui_click(at=spot(look, "Input (")["at"])
    after = words(st, pos, "Side Config")
    check(before != after, "a side is set, and the machine keeps it")
    for word in ("energy", "eject"):
        try:
            look = g.gui_click(at=spot(g.gui(), word)["at"])
            show(names(look))
            now = words(st, pos, "Side Config")
            check(now != after or word == "energy", f"the part of the side configuration for: {word}")
            after = now
        except (AssertionError, Refused) as e:
            check(False, f"{word}: {str(e)[:300]}")
    g.close()
    print("  transporter configuration")
    st.open(pos)
    look = g.gui_click("Transporter Config")
    show(names(look))
    check(look["screen"] == "GuiTransporterConfig", "opens")
    before = words(st, pos, "Transporter Config")
    g.gui_click(at=spot(look, "strict input")["at"])
    check(words(st, pos, "Transporter Config") != before, "strict input changes")
    g.close()
    print("  upgrades")
    st.open(pos)
    look = g.gui_click("Upgrades")
    show(names(look))
    check(look["screen"] == "GuiUpgradeManagement", "opens")
    window = g.window()
    show(window)
    put = next(s["slot"] for s in window["slots"] if s.get("item") == "mekanism:speedupgrade")
    g.transfer(put)
    g.advance(400)
    look = g.gui()
    show(look, 2500)
    check(g.count("mekanism:speedupgrade") == 0, "the machine takes 8 speed upgrades")
    look = g.gui_click(at=spot(look, "speed")["at"])
    show(look, 2500)
    try:
        look = g.gui_click(at=next(b for b in look["buttons"] if b["button"] == 1)["at"])  # an arrow without a word
    except Refused as e:
        print("    remove:", str(e)[:300])
        look = g.gui()
    g.advance(5)
    check(g.count("mekanism:speedupgrade") >= 1, f"and gives one back: {g.count('mekanism:speedupgrade')}")
    g.close()
    print("  redstone and security")
    st.open(pos)
    look = g.gui()
    before = words(st, pos)
    try:
        look = g.gui_click(at=spot(look, "redstone")["at"])
    except AssertionError:
        look = g.gui_click(at=spot(look, "disabled")["at"])
    check(words(st, pos) != before, "the redstone control changes")
    before = words(st, pos)
    try:
        g.gui_click(at=spot(look, "public")["at"])
        check(words(st, pos) != before, "the security changes")
    except (AssertionError, Refused) as e:
        check(False, f"security: {str(e)[:500]}")
    g.close()


def filters(st):
    g = st.game
    print("  digital miner")
    g.close()
    st.give("mekanism:machineblock:4", "64x minecraft:iron_ore")
    g.hold(item="mekanism:machineblock", meta=4)
    g.right_click(st.at(3, -1, 0), face="up")
    g.advance(5)
    found = [b for b in g.look(radius=8, kind="blocks", block="mekanism")["blocks"]]
    show(found)
    opened = None
    for b in found:
        try:
            st.open(b["pos"] if "pos" in b else b["at"], face="west")
            opened = b
            break
        except Refused as e:
            print("    ", str(e)[:200])
    look = g.gui()
    show(names(look))
    check(look["screen"] == "GuiDigitalMiner", f"opens from the block {opened}")
    look = g.gui_click("Config")
    show(names(look))
    check(look["screen"] == "GuiDigitalMinerConfig", "its configuration opens")
    look = g.gui_click("New Filter")
    show(names(look))
    check(look["screen"] == "GuiMFilterSelect", "a new filter")
    look = g.gui_click("OreDict")
    show(look)
    check(look["screen"] == "GuiMOreDictFilter", "by ore dictionary")
    g.gui_click(at=look["fields"][0]["at"])
    g.gui_type("oreIron", enter=True)
    look = g.gui_click("Save")
    show(look)
    check(look["screen"] == "GuiDigitalMinerConfig" and {"T: 1", "OreDict Filter"} <= {t["text"] for t in look["texts"]}, "the filter is in the list")
    g.close()


def armour(st):
    g = st.game
    print("  Ender IO")
    keys = [k["key"] for k in g.mod_keys() if k["mod"] == "enderio"]
    show(keys)
    st.give('enderio:item_dark_steel_helmet:0{"enderio.darksteel.upgrade.anvil":{level:2}}', "enderio:item_dark_steel_chestplate", "enderio:item_dark_steel_leggings", "enderio:item_dark_steel_boots")
    st.command(f"xp 100L {st.name}")
    for part in ("helmet", "chestplate", "leggings", "boots"):
        g.hold(item=f"enderio:item_dark_steel_{part}")
        g.use()
        g.advance(2)
    show(g.status().get("armor") or g.inventory().get("armor"))
    look = g.mod_key("Open Dark Steel Upgrade Inventory")
    show(look, 3500)
    show(g.window(), 3500)
    check(look.get("screen") == "DSUGui", f"the key opens the upgrades: {look.get('screen')}")
    return look


def install(st):
    """An upgrade is switched on with experience and put into the helmet through the window of the key; then its own key works."""
    g = st.game
    g.close()
    for level in ("energyupgrade", "nightvision"):
        st.give('enderio:item_dark_steel_upgrade:1{"enderio:dsu":"enderio:%s"}' % level)
    for _ in range(2):
        g.hold(item="enderio:item_dark_steel_upgrade", meta=1)
        print("    used:", json.dumps(g.use())[:300])
        g.advance(5)
        g.empty_hand()
    show([x for x in g.inventory()["slots"] if "upgrade" in x.get("item", "")] if "slots" in g.inventory() else g.inventory(), 2500)
    look = g.mod_key("Open Dark Steel Upgrade Inventory")
    for n in range(2):
        window = g.window()
        mine = [x for x in window["slots"] if x.get("item") == "enderio:item_dark_steel_upgrade" and x["section"] in ("hotbar", "main")]
        show(mine)
        if not mine:
            break
        g.transfer(mine[0]["slot"])
        g.advance(5)
    show(g.window(), 5000)
    show(g.gui(), 3000)
    g.close()
    worn = json.dumps(g.inventory())
    got = [x for x in g.inventory()["slots"] if x["section"] == "armour" and "darksteel.upgrade.energy" in x.get("nbt", "").lower()]
    show(got)
    check(got, "a piece of the armour has the upgrade")


SIDES = ("up", "down", "north", "south", "east", "west")


def sides(st):
    """The faces of Ender IO's machines and capacitor banks, which its own screen shows only as a model."""
    g = st.game
    g.close()
    for block, meta in (("enderio:block_simple_furnace", 0), ("enderio:block_cap_bank", 1)):
        pos = place(st, block, meta)
        settings = lambda: g.inspect(pos)["details"]["settings"]  # noqa: E731
        now = settings()
        show(now)
        check(all(f"side_{s}" in now for s in SIDES), f"{block}: every side is told")
        g.configure(pos, "side_up", "pull")
        g.configure(pos, "side_west", "disabled")
        g.advance(5)
        now = settings()
        check([now[s].split(";")[0] for s in ("side_up", "side_west")] == ["pull", "disabled"], f"{block}: two sides are set: {now}")
        try:
            g.configure(pos, "side_up", "nonsense")
            check(False, "a wrong word is refused")
        except Refused as e:
            print("    ", str(e)[:200])
        window = st.open(pos)
        show(names(g.gui()))
        check(window["type"] not in ("inventory", "ContainerPlayer"), f"{block}: its window opens")
        g.close()


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--lane", default="dj2")
    a = a.parse_args()
    world = f"test-submenus-{int(time.time())}"
    folder = ROOT / "results/recording-tests" / world
    for test in (machine, filters, armour, sides):
        (folder / test.__name__).mkdir(parents=True)
    copy_world("world-base", world, a.lane)
    s = Server(world, lane=a.lane, max_seconds=3600).start()
    try:
        for n, test in enumerate((machine, filters, armour, install, sides)):
            print(test.__name__, flush=True)
            try:
                if test is not install:
                    st = Stage(s, n)
                    print(s.admin("campaign_record", name=st.name, on=True, folder=str(folder / test.__name__), segment_ticks=400000), flush=True)
                    st.game.advance(20)
                test(st)
            except Exception:  # the others are still worth a look
                traceback.print_exc()
                failures.append(test.__name__)
            if test is not armour:
                st.game.close()
                st.game.advance(20)
                print(s.admin("campaign_record", name=st.name, on=False), flush=True)
    finally:
        s.stop()
    print("ALL OK" if not failures else f"{len(failures)} FAILED:\n  " + "\n  ".join(failures))


if __name__ == "__main__":
    main()
