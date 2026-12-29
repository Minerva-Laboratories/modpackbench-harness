"""The real live page with real data and without a camera, only for this computer:

    python3 tests/live/look.py RUN_FOLDER FILMS_FOLDER [--port 8791] [--minutes 20] [--map 40]

RUN_FOLDER is the recording and the transcript of a run (results/mirror/RUN or results/runs/RUN), FILMS_FOLDER the clips that another page has made of
it (results/live-films/RUN). Both can be in another copy of the project, which also lends the files of the pack that git does not have. They are only
read: all that this page makes goes to results/look/RUN of its own copy. While the other page films, its new clips appear here too, so real time works.
It never starts the camera or the game, so a moment without a clip stays without one. It ends by itself after MINUTES.
"""
import argparse
import json
import os
import pathlib
import signal
import sys
import threading
import time

HERE = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE / "harness"))
import live  # noqa: E402
import pack  # noqa: E402
import realtime  # noqa: E402
from films import Films  # noqa: E402
from gate import clean  # noqa: E402
from stream import AHEAD  # noqa: E402

KEY = "look"  # nobody else can reach the address


def lender(run):
    """The copy of the project that a folder of a run belongs to."""
    return next((folder for folder in run.parents if (folder / "harness").is_dir()), HERE)


class Shelf:
    """Takes the clips of the other page over as they come, and puts the pauses between them that need no film."""

    def __init__(self, films):
        self.films, self.stream, self.known, self.empty = films, films.stream, {}, set()
        for clip in self.stream.clips.values():
            self.known[clip["place"]] = clip["id"]

    def step(self):
        now = time.time()
        for path in self.stream.folder.glob("live-*/scene.json"):
            place = path.parent.name
            if place in self.known and now - path.stat().st_mtime > 60:
                continue
            try:
                clip = json.loads(path.read_text(encoding="utf-8"))
                if self.known.get(place) == clip["id"]:
                    continue
                size = self.stream.size(path.parent)
            except (OSError, ValueError, KeyError):  # it is written at this moment
                continue
            if self.stream.clips.pop(self.known.get(place), None):  # the folder has another clip now
                self.stream.version += 1
                self.stream.gone.append((self.stream.version, self.known[place]))
            self.known[place] = clip["id"]
            self.stream.put({**clip, "size": size})
            self.stream.needs.append((now, clip["made"] - clip["from"]))
        newest = max((c["to"] for c in self.stream.clips.values()), default=now)
        for at in {newest - 3600, *self.stream.viewers}:
            for start, end in self.stream.holes(max(at, self.stream.begin), min(newest, at + (3600 if at == newest - 3600 else AHEAD))):
                if (start, end) not in self.empty and not self.pause(start, end):
                    self.empty.add((start, end))

    def pause(self, start, end):
        """The game stood still from START to END. False when it did not."""
        _, found, _ = self.stream.around(start, end)
        if not found:
            return False
        _, last, segment, _, plan = realtime.clip(found, end - start)
        if segment is not None:
            return False
        self.stream.put({"id": self.films.number(), "from": start, "to": max(last, end), "plan": plan, "film": False, "words": ""})
        return True

    def work(self):
        while not self.films.ended:
            try:
                self.step()
            except Exception as e:
                print("no new clips:", type(e).__name__, str(e)[:300], flush=True)
            time.sleep(2)


def start(run, clips, out=None, port=0, segments=40):
    """(films, server, address). SEGMENTS is the number of the newest ones that the map is made of, 0 for all."""
    run, clips, other = run.resolve(), clips.resolve(), lender(run.resolve())
    out = (out or HERE / "results" / "look" / run.name).resolve()
    if other != HERE and (out == other or other in out.parents) or out in (run, clips):
        raise SystemExit(f"{out} belongs to the other page")
    out.mkdir(parents=True, exist_ok=True)
    pack.ROOT = other  # for the paths of the pack only: all other parts have read it already
    if packages := sorted(HERE.parent.glob("*/sandbox/packages/numpy-*-python3.12")):  # of any copy that fetch_packages.py was used in
        os.environ["PYTHONPATH"] = str(packages[-1])  # for the program that draws the map
    drawing = []
    if segments:
        drawing += ["--only", ",".join(str(int(p.stem.split("-")[1])) for p in sorted((run / "recording").glob("segment-*.mcpr"))[-segments:])]
    films = Films(run, clean, folder=out, clips=clips, drawing=drawing)
    if films.pack.viewer_blocks.exists():
        films.map.options += ("--blocks", str(films.pack.viewer_blocks))
    films.feed.client.opened = True  # the camera of the other page is open
    snapshots = other / "results" / "runs" / run.name / "snapshots"
    if snapshots.is_dir():
        films.belongings.history.take_snapshots(snapshots)
    films.start(film=False)
    threading.Thread(target=Shelf(films).work, daemon=True).start()
    server = live.serve("127.0.0.1", port, live.handler(None, KEY, films=films))
    return films, server, f"http://127.0.0.1:{server.server_address[1]}/{KEY}/"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run", type=pathlib.Path)
    parser.add_argument("films", type=pathlib.Path)
    parser.add_argument("--port", type=int, default=8791)
    parser.add_argument("--minutes", type=float, default=20)
    parser.add_argument("--map", type=int, default=40, metavar="SEGMENTS", help="draw the map from so many of the newest segments; 0 for all of them")
    parser.add_argument("--out", type=pathlib.Path, help="default: results/look/RUN")
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    films, server, address = start(args.run, args.films, args.out, args.port, args.map)
    try:
        print(address, flush=True)
        time.sleep(60 * args.minutes)
    except KeyboardInterrupt:
        pass
    finally:
        films.end()
        server.shutdown()


if __name__ == "__main__":
    main()
