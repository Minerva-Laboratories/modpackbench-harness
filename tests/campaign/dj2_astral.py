"""Astral Sorcery: a constellation on paper, the same one in the sky, the lines between its stars, and the attunement of the player."""
from dj2 import Stage, check, refused, show

NAMES = ("discidia", "armara", "vicio", "aevitas", "evorsio")


PAPER = "astralsorcery:itemconstellationpaper"


def fit(known, seen):
    """The number of the star in seen for each star in known: the same picture at another place and in another size. None if it is another picture."""
    if len(known) != len(seen):
        return None

    def norm(points):
        low = [min(p[i] for p in points) for i in (0, 1)]
        size = max(max(p[i] for p in points) - low[i] for i in (0, 1)) or 1
        return [[(p[i] - low[i]) / size for i in (0, 1)] for p in points]
    known, seen = norm(known), norm(seen)
    out = []
    for p in known:
        near = [(abs(p[0] - q[0]) + abs(p[1] - q[1]), i) for i, q in enumerate(seen)]
        if min(near)[0] > 0.08:
            return None
        out.append(min(near)[1])
    return out if len(set(out)) == len(out) else None


def night(st, day):
    st.command(f"time set {24000 * day + 18000}")
    st.game.advance(40)


def hold(g, name):
    """The paper of this constellation."""
    g.hold(slot=next(s["slot"] for s in g.inventory()["slots"] if s["item"] == PAPER and name in s.get("nbt", "")))


def read(st):
    """{name: the drawing on its paper}"""
    g, out = st.game, {}
    for i, name in enumerate(NAMES):
        st.give(f'{PAPER}{{astralsorcery:{{constellationName:"astralsorcery.constellation.{name}"}}}}')
        g.advance(5)
        hold(g, name)
        look = g.gui_use()
        if not i:
            show(look)
        out[name] = look["stars"][0]
        g.gui_key("escape")
    return out


def sky(st, papers):
    """Look around with the looking glass until there is a constellation that stands on a paper: (name, where the stars are, which is which)."""
    g = st.game
    g.hold(item="astralsorcery:itemhandtelescope")
    for day in range(8):
        night(st, day)
        seen = False
        for yaw, pitch in [(y, p) for y in range(-180, 180, 30) for p in (-90, -75, -60)]:
            g.turn(yaw=yaw, pitch=pitch)
            for group in g.gui_use().get("stars", []):
                seen = True
                if group.get("cut"):
                    continue
                for name, drawn in papers.items():
                    order = fit(drawn["points"], group["points"])
                    if order:
                        return name, group, order
                print("    another picture:", group)
        print("    day", day, "stars" if seen else "nothing")
    raise AssertionError("no constellation in eight nights")


def attunement(st: Stage):
    g = st.game
    st.command("gamerule doDaylightCycle true")
    st.command(f"astralsorcery reset {st.name}")
    papers = read(st)
    check(all(len(p["points"]) > 3 and p["lines"] for p in papers.values()), "the stars and lines on five papers")
    st.give("astralsorcery:itemhandtelescope")
    name, group, order = sky(st, papers)
    print("    in the sky:", name, group)
    check("lines" not in group, "the sky shows the stars without lines")
    lines = [[*group["points"][order[a]], *group["points"][order[b]]] for a, b in papers[name]["lines"]]
    look = g.gui_draw(lines[:-1])
    check("lines" not in look["stars"][0], "a line is missing")
    look = g.gui_draw(lines)
    check(look["stars"] and "lines" in look["stars"][0], "drawn and discovered")
    show(g.status().get("chat"))
    g.gui_key("escape")

    st.tp(st.at(-6, 2, 0))
    layout = st.server.admin("campaign_multiblocks")["astralsorcery:AttunementFrame"]["blocks"]
    print("    the frame:", len(layout), "blocks,", layout[:3])
    for x, y, z, what in layout:
        block, meta = what.rsplit(":", 1)
        st.put(x, y, z, block, int(meta))
    st.put(0, 0, 0, "astralsorcery:blockattunementaltar")
    st.command(f"astralsorcery research {st.name} ATTUNEMENT")
    g.advance(20)
    st.tp(st.at(-6, 1, 0))
    hold(g, name)
    sparks = g.status().get("blue_sparks")
    print("    sparks:", sparks)
    check(bool(sparks), "the paper shows where the relays belong")
    for pos in sparks:
        if pos != st.at(0, 0, 0):
            st.command("setblock {} {} {} astralsorcery:blockattunementrelay".format(*pos))
    g.advance(60)
    check("blue_sparks" not in g.status(), "the altar knows its constellation")
    st.tp(st.at(0, 1, 0))
    g.advance(60)
    print("   ", g.status().get("attuning"))
    check("attuning" in g.status(), "the altar lifts the player")
    g.advance(820)
    check("attuning" not in g.status(), "the flight ends")
    print("   ", st.command(f"astralsorcery progress {st.name}"))
    g.hold(item="astralsorcery:itemhandtelescope")


ALL = [attunement]
