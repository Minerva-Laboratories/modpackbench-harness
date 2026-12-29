"""Do the films show the windows of every mod? Opens each kind of window once on a test server, with the recorder on, and takes a picture of
each with the camera of the pack.

    python3 tests/campaign/film_windows.py record [--lane dj2]        # writes results/recording-tests/windows-TIME, about 10 minutes
    python3 tests/campaign/film_windows.py record FOLDER              # only the kinds that did not open in that recording
    python3 tests/campaign/film_windows.py look FOLDER [--only TEXT]  # pictures in the camera's film/windows, and FOLDER/windows.json

A kind is a mod and the class of its screen. The server and the camera do not fit into 16 GB together: one after the other.
"""
import argparse
import collections
import json
import pathlib
import re
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from dj2 import ROOT, Refused, Stage  # noqa: E402
from dj2_screens import SKIP  # noqa: E402
from server import Server, copy_world  # noqa: E402

sys.path.insert(0, str(ROOT / "client"))
import client as camera  # noqa: E402

PACK = "divine-journey-2"


def kinds(st):
    """{(mod, screen): the blocks that show it}, by the server's own test of all blocks."""
    ids = [json.loads(line)["id"] for line in (ROOT / "packs" / PACK / "generated/items.jsonl").open(encoding="utf-8")]
    ids = [i for i in ids if "{" not in i and i.count(":") == 2 and i.split(":")[2].isdigit() and int(i.split(":")[2]) < 16
           and i.split(":")[0] not in SKIP - {"minecraft"}]
    st.command(f"effect {st.name} minecraft:resistance 100000 5 true")
    x, y, z = st.at(2, 0, 0)
    out = collections.defaultdict(list)
    for k in range(0, len(ids), 25):
        for i, o in st.server.admin("campaign_screens", name=st.name, blocks=ids[k:k + 25], x=x, y=y, z=z).items():
            if "screen" in o:
                out[i.split(":")[0], str(o["screen"])].append(i)
        if k % 500 == 0:
            st.game.advance(1)
            st.tp(st.at(0, 0, 0))
    return out


def record(lane, earlier):
    name = f"windows-{int(time.time())}"
    folder = ROOT / "results/recording-tests" / name
    folder.mkdir(parents=True)
    copy_world("world-base", name, lane)
    with Server(name, lane=lane, max_seconds=5400, idle_seconds=600) as s:
        found = kinds(Stage(s, 1))
        print(f"{sum(map(len, found.values()))} blocks with a window, {len(found)} kinds", flush=True)
        if earlier:
            failed = {(r["mod"], r["screen"]) for r in json.loads((earlier / "windows.json").read_text(encoding="utf-8")) if "error" in r or r["window"]["type"] in NONE}
            found = {kind: blocks for kind, blocks in found.items() if kind in failed}
        st = Stage(s, 2)
        st.command(f"effect {st.name} minecraft:resistance 100000 5 true")
        g, rows = st.game, []
        print(s.admin("campaign_record", name=st.name, on=True, folder=str(folder), segment_ticks=400000), flush=True)
        g.advance(20)
        for n, ((mod, screen), blocks) in enumerate(sorted(found.items())):
            row = {"mod": mod, "screen": screen, "blocks": len(blocks)}
            for block in (blocks[:3] * 2)[:3]:  # one of them stands alone, and some open from the side only
                row["block"] = block
                row.setdefault("tried", []).append(block)
                row.pop("error", None)
                try:
                    one(st, row, folder, n % 20 - 8, n // 20 % 23 - 11, len(row["tried"]))
                    if row["window"].get("type") not in NONE:
                        break
                    row["error"] = "no window of a block"
                except Exception as e:  # the next kind can still work
                    row["error"] = f"{type(e).__name__}: {str(e)[:300]}"
            rows.append(row)
            (folder / "windows.json").write_text(json.dumps(rows, indent=1))
            if n % 25 == 0:
                print(n, row, flush=True)
                st.command(f"clear {st.name}")
        print(s.admin("campaign_record", name=st.name, on=False))
    print(folder, len(rows), "kinds,", sum("error" in r for r in rows), "not opened")


NONE = ("inventory", "ContainerPlayer")  # only his own inventory


def sweep(st, x, z):
    """Take away what stands there. Some machines are up to three blocks wide and high."""
    a, b = st.at(x - 1, 0, z - 1), st.at(x + 2, 3, z + 1)
    st.command("fill " + " ".join(map(str, a + b)) + " air")


def one(st, row, folder, x, z, tried):
    """Place the block, open its window for some ticks, close it and take the block away. Each kind has a place of its own: the client keeps
    the tile entity of some blocks (Dream Lamp) when they go, and nothing else has a window in that place then."""
    g = st.game
    g.close()
    sweep(st, x, z)
    st.tp(st.at(x - 2, 0, z))
    item, meta = row["block"].rsplit(":", 1)
    at = st.at(x, 0, z)
    try:
        st.give(row["block"])
        g.hold(item=item, meta=int(meta))
        g.right_click(st.at(x, -1, z), face="up")
        g.advance(3)
        if g.inspect(at).get("block") in (None, "minecraft:air"):
            raise ValueError("not placed")
    except (Refused, ValueError):
        st.put(x, 0, z, item, int(meta))
    g.advance(5)
    window = st.open(at, face="up" if tried == 1 else "west")  # the west side is the one in front of him
    row["window"] = {k: v for k, v in window.items() if k in ("type", "title")}
    g.advance(3)
    row["at"] = len((folder / "index.jsonl").read_text(encoding="utf-8").splitlines())
    g.advance(3)
    g.close()
    sweep(st, x, z)


def look(folder, only):
    from windows import opened
    rows = json.loads((folder / "windows.json").read_text(encoding="utf-8"))
    index = [json.loads(line) for line in (folder / "index.jsonl").open(encoding="utf-8")]
    segment = next(folder.glob("segment-*.mcpr"))
    opens = opened(segment)
    stills, windows, now = [], [], 0
    for n, row in enumerate(rows):
        if "at" not in row or "error" in row or only and only not in f"{row['mod']} {row['screen']} {row['block']}":
            continue
        ms = row["ms"] = index[row["at"] - 1]["ms"]
        row["packet"] = next((o for o in reversed(opens) if ms - 600 <= o <= ms + 50), None)
        name = re.sub(r"[^A-Za-z0-9_.-]", "_", f"{n:03d}-{row['mod']}-{row['screen']}")
        row["picture"] = name + ".png"
        now = max(ms + 100, now + 1)
        stills.append({"ms": now, "camera": "eyes", "name": name})
        windows.append([ms - 200, ms + 160, "block"])
    print(len(stills), "pictures;", sum(r.get("packet") is None for r in rows if "ms" in r), "windows without a message that opens them", flush=True)
    camera.use(PACK)
    _, told = camera.play(segment, "windows", stills, limit=600 + 6 * len(stills), windows=windows)
    (folder / "told.txt").write_text(told, encoding="utf-8")
    (folder / "windows.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print(*[line.partition(" ")[2] for line in told.splitlines() if "window" in line and " job " not in line], sep="\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=("record", "look"))
    p.add_argument("folder", nargs="?", type=pathlib.Path)
    p.add_argument("--lane", default="dj2")
    p.add_argument("--only", default="")
    a = p.parse_args()
    if a.what == "record":
        record(a.lane, a.folder and a.folder.resolve())
    else:
        look(a.folder.resolve(), a.only)
