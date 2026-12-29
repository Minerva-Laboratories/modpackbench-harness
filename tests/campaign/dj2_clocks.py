"""Waits that mods measure in real seconds go by the game's time here: the world stands while a model thinks."""
import time

from dj2 import Stage, check


def teleports(st: Stage):
    """/home wants five seconds of standing still, and the next one some time later."""
    g = st.game
    g.chat("/sethome test")
    st.tp(st.at(6, 0, 6))
    g.advance(10)
    here = g.status()["position"]
    g.chat("/home test")
    time.sleep(7)
    g.advance(2)
    check(g.status()["position"] == here, "seven real seconds do not move the player")
    began = time.time()
    g.advance(100)
    check(g.status()["position"] != here, f"five seconds of the game do, here in {time.time() - began:.1f} real seconds: {g.status()['position']}")
    g.chat("/delhome test")


def aura(st: Stage):
    """The aura of a chunk refills with the game's time."""
    g = st.game
    st.give("thaumcraft:thaumometer")
    g.hold(item="thaumcraft:thaumometer")
    g.advance(5)
    x, _, z = st.at(0, 0, 0)
    st.server.eval(f"""
        var A = Java.type('thaumcraft.common.world.aura.AuraHandler'); var c = A.getAuraChunk(0, {x} >> 4, {z} >> 4); c.setVis(20); c.setFlux(0); ''""")
    vis = lambda: g.status()["aura_of_the_chunk"]["vis"]  # noqa: E731
    before = vis()
    time.sleep(5)
    after = vis()
    check(after == before, f"five real seconds change nothing: {before} {after}")
    g.advance(2000)
    check(vis() > before + 5, f"2000 ticks fill it: {vis()}")


ALL = [teleports, aura]
