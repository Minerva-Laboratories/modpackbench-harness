"""Every recipe of the crafting table, with its own ingredients in the grid. A stand-in of ours once took the place of a class that the game needs for this."""
import collections

from dj2 import Stage, check


def grid(st: Stage):
    r = st.server.admin("campaign_recipes", name=st.name, timeout=600)
    kinds = collections.Counter(r["failed"].values())
    print("    tried", r["tried"], "failed", len(r["failed"]), dict(kinds.most_common(12)))
    print("    ", list(r["failed"].items())[:40])
    check(len(r["failed"]) < r["tried"] / 50, f"the game knows its recipes: {r['tried'] - len(r['failed'])} of {r['tried']}")


def shapeless(st: Stage):
    st.give("4x bewitchment:juniper_wood")
    st.game.craft("bewitchment:juniper_planks", count=8)
    check(st.game.count("bewitchment:juniper_planks") == 8, "planks from a log without a shape")


ALL = [grid, shapeless]
