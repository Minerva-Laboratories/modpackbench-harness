"""What the chapters 2 and 3 want besides crafting: a ceremony of Totemic, and the pyre, the grove, the Fey Crafter and a spell of Roots."""
from dj2 import Stage, check, show, slot_now
from dj2_mechanics import hold


def ceremony(st: Stage):
    """The Rite of Spring: a flute and a drum choose it, music carries it, and the saplings nearby turn into cedars."""
    g = st.game
    st.tp(st.at(0, 0, 2))
    st.put(0, 0, 0, "minecraft:log")
    hold(st, "totemic:totem_whittling_knife")
    g.right_click(st.at(0, 0, 0))
    check("totem_base" in g.inspect(st.at(0, 0, 0))["id"], "the knife makes a totem base")
    for x in (-2, 2):
        st.put(x, 0, 2, "totemic:drum")
    for x in (-3, 3):
        st.put(x, -1, -2, "minecraft:dirt")
        st.put(x, 0, -2, "minecraft:sapling")
        st.put(x, 1, -2, "minecraft:glass")
    hold(st, "totemic:flute")
    g.sneak(True)
    g.use()
    show(g.status().get("totem"))
    check("first_instrument" in g.status().get("totem", {}), "the first instrument is chosen")
    g.advance(25)
    g.empty_hand()
    g.right_click(st.at(2, 0, 2))
    g.sneak(False)
    g.hold(item="totemic:flute")
    totem = g.status().get("totem", {})
    check("music_percent" in totem, f"the ceremony begins: {totem}")
    for _ in range(30):
        g.use()
        for x in (-2, 2):
            g.right_click(st.at(x, 0, 2))
        g.advance(18)
        now = g.status().get("totem", {})
        if "music_percent" not in now:
            break
        totem = now
    show(totem)
    show(now)
    g.advance(100)
    found = g.look(radius=8, block="sapling", every=True)["blocks"]
    items = g.look(radius=8, kind="items")["items"]
    check(any("cedar" in str(x) for x in found + items), f"cedar saplings: {[x['id'] for x in found]} {[x['item'] for x in items]}")


def pyre(st: Stage):
    """Items by hand on the pyre, what lies there on the screen, fire, and the result."""
    g = st.game
    pos = st.put(2, 0, 0, "roots:pyre")
    for item in ("minecraft:waterlily", "roots:terra_moss", "quark:sugar_block", "minecraft:lapis_block", "roots:petals"):
        hold(st, item)
        g.right_click(pos)
    g.empty_hand()
    g.turn(pos=pos)
    look = g.hud()
    show(look)
    check("ewgonia" in str(look), "the screen shows what the pyre will make")
    hold(st, "minecraft:flint_and_steel")
    g.right_click(pos)
    g.advance(400)
    g.pick_up(radius=5)
    check(g.count("roots:dewgonia") == 3, f"the pyre makes dewgonias: {g.count('roots:dewgonia')}")


def grove(st: Stage):
    """The ritual wakes the grove stone, and then the Fey Crafter works with a knife."""
    g = st.game
    fire = st.put(2, 0, 0, "roots:pyre")
    st.put(4, 0, 0, "roots:grove_stone")
    crafter = st.put(-2, 0, 0, "roots:fey_crafter")
    for item, meta in (("minecraft:mossy_cobblestone", 0), ("totemic:cedar_sapling", 0), ("totemic:eagle_drops", 1), ("contenttweaker:root_of_the_fallen", 0), ("roots:petals", 0)):
        hold(st, item, meta)
        g.right_click(fire)
    g.empty_hand()
    g.turn(pos=fire)
    show(g.hud())
    hold(st, "minecraft:flint_and_steel")
    g.right_click(fire)
    for _ in range(20):
        g.advance(100)
        if "valid=true" in g.inspect(st.at(4, 0, 0)).get("state", ""):
            break
    show(g.inspect(st.at(4, 0, 0)))
    check("valid=true" in g.inspect(st.at(4, 0, 0)).get("state", ""), "the grove stone is awake")
    st.give("extrautils2:compresseddirt", "extrautils2:compressedgravel", "minecraft:bone_block", "roots:petals", "roots:terra_moss")
    g.empty_hand()
    g.right_click(crafter)
    for i, item in enumerate(("extrautils2:compresseddirt", "extrautils2:compressedgravel", "minecraft:bone_block", "roots:petals", "roots:terra_moss")):
        g.transfer(st.slot(item), to=i, count=1)
    show(g.gui().get("pictures"))
    check(all(slot_now(g.window(), i).get("item") for i in range(5)), "five things are in the Fey Crafter")
    g.close()
    hold(st, "roots:wood_knife")
    g.right_click(crafter)
    g.advance(200)
    g.pick_up(radius=6)
    made = sum(x["count"] for x in g.inventory()["slots"] if x["item"].startswith("roots:elemental_soil"))  # high above the land it turns into soil of air
    check(made == 4, f"the Fey Crafter makes soil: {made}")


def spell(st: Stage):
    """A spell dust and the gramary in the imbuer teach a spell, the library puts it on a staff, and the staff casts it."""
    g = st.game
    pos = st.put(2, 0, 0, "roots:imbuer")
    hold(st, "roots:spell_dust", nbt='{spell_storage:{s:"roots:spell_sky_soarer"}}')
    g.right_click(pos)
    hold(st, "roots:gramary")
    g.right_click(pos)
    g.advance(400)
    show([m["text"] for m in g.messages()[-4:]])
    g.pick_up(radius=5)
    hold(st, "roots:staff")
    g.mod_key("Open Spell Library")
    w = g.window()
    known = next(x["slot"] for x in w["slots"] if x.get("name") == "Sky Soarer")
    g.click_slot(known)
    g.click_slot(0)
    g.close()
    tip = g.tooltip()
    show(tip)
    check("Sky Soarer" in str(tip), "the spell is on the staff")
    hold(st, "roots:herb_pouch")
    g.use()
    st.give("16x roots:cloud_berry", "16x roots:pereskia", "16x roots:moonglow_leaf")
    for item in ("roots:cloud_berry", "roots:pereskia", "roots:moonglow_leaf"):
        g.transfer(st.slot(item))
    show([x for x in g.window()["slots"] if x["section"] == "window" and x.get("item")])
    g.close()
    g.hold(item="roots:staff")
    g.turn(yaw=0, pitch=-90)
    show(g.hud())
    before = g.status()["position"][1]
    g.use()
    g.advance(8)
    up = g.status()["position"][1]
    check(up > before + 2, f"the staff casts it: up from {before} to {up}")


ALL = [ceremony, pyre, grove, spell]
