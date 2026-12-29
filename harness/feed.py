"""Short films of the newest scenes of a run, from the real Minecraft client, one after another. The live page films with the Client.

    python3 harness/feed.py RUN --clips 2 --keep FOLDER                      # make some and leave copies in FOLDER
    python3 harness/feed.py RUN --at 1:55-80 1:108-121 --fine --keep FOLDER   # these seconds of segment 1, in 1920x1080 and a better quality

The game that plays the run has no picture and is often faster than normal, so this cannot be the very moment: a second Minecraft opens
the recordings and films, at normal speed, the part of the last finished segments where the player does most. Only one client runs at a
time (client/client.py). It stays open between films and closes itself when no new film is asked for during fifteen minutes, or
when the live page closes it.

Every scene is filmed twice in one go: from behind the player, and from his eyes with a wide view, of which the page shows a part as
wide as the viewer likes. With the sounds, and with notes of his inventory and menus for the page (client/src/benchfilm/Notes.java).
"""
import argparse
import bisect
import fcntl
import json
import math
import os
import pathlib
import re
import resource
import shutil
import subprocess
import sys
import time

from lane import ROOT
from make_video import EDGE, times
from sound import add
from watch import RUNS
from windows import INSIDE, USING, cut, hold, inputs, opened, spans

sys.path.insert(0, str(ROOT / "client"))
import client as camera  # noqa: E402

SECONDS = 45  # length of a film
FPS = 24
SOFT = os.environ.get("CAMERA_SOFT") == "1"  # soft shadows in corners; without them the terrain is built twice as fast
SIZE = 1600, 900  # of each of the two pictures
FOV = 100  # degrees from top to bottom in the picture from his eyes
RECENT = 1800  # seconds of real time; older scenes are not news
START = 900  # seconds that the client has for its start and its first film; a large pack needs five minutes only to open
WORK = 420  # seconds for each film after that
QUIET = 120  # seconds in which an open client that has a job writes nothing at all, neither log nor picture: it is stuck and is started again
SESSION = 86400  # seconds after which the client is started again in any case
FULL = 92  # percent of its memory that are still in use after it was cleaned: then it is started again too, because it gets slow
LEFT = 500  # MB of the computer's memory; with less than this free the client is started again as well, but not in its first half hour
IDLE = 14400  # seconds without a film after which the client closes itself
DOING = INSIDE | {"mine", "right_click", "left_click", "use", "craft", "drop", "transfer", "click_slot", "look", "jump_to", "move", "turn"}
CODE = f"-an -c:v libx264 -preset veryfast -crf 25 -maxrate 4500k -bufsize 9M -g {2 * FPS} -pix_fmt yuv420p"
FINE = "-an -c:v libx264 -preset veryfast -crf 17 -pix_fmt yuv420p"
FINE_SIZE, FINE_FPS = (1920, 1080), 30


def arguments(code):
    return ('-y -f rawvideo -pix_fmt bgra -s %WIDTH%x%HEIGHT% -r %FPS% -i - -filter_complex '
            '"[0:v]split=2[a][b];[a]crop=iw/2:ih:0:0[l];[b]crop=iw/2:ih:iw/2:0[r]" '
            f'-map "[l]" {code} third.mp4 -map "[r]" {code} "%FILENAME%"')


ARGUMENTS = arguments(CODE)


def segments(rows):
    """{number: {"moves": [(ms, place)], "doing": [ms], "waits": [(ms, ms)], "clock": [(ms, real time)], "length", "ended"}}"""
    out = {}
    for row in rows:
        s = out.setdefault(row.get("segment"), {"moves": [], "doing": [], "waits": [], "clock": [], "verbs": [], "length": 0, "ended": False})
        s["ended"] |= row["type"] == "segment_end"
        if row["type"] != "verb":
            continue
        ms = row["ms"]
        s["length"] = max(s["length"], ms)
        s["verbs"].append(row)
        s["clock"].append((ms, row["time"] / 1000))
        if row.get("position"):
            s["moves"].append((ms, row["position"]))
        if row["verb"] in DOING:
            s["doing"].append(ms)
        if row["verb"] == "advance":
            s["waits"].append((ms, ms + 50 * (row["end_tick"] - row["tick"])))
    return out


def scene(s, first):
    """(score, film line) of the film that begins at this millisecond: how many of its seconds show the player at something."""
    line = cut(times(sorted(s["waits"]), first, s["length"], 1, 20), SECONDS * 1000)
    last = line[-1][1]
    busy = {ms // 1000 for ms in s["doing"] if first <= ms < last}
    places = [p for ms, p in s["moves"] if first <= ms < last]
    walked = sum(min(8, math.dist(a, b)) for a, b in zip(places, places[1:]))
    inside = {v["ms"] // 1000 for v in s["verbs"] if v["verb"] in USING | INSIDE and first <= v["ms"] < last}
    return (len(busy) + min(40, walked) + min(30, 3 * len(inside))) * min(1, line[-1][0] / 1000 / 20), line


def choose(found, done, now):
    """The best scene that was not filmed yet: segment, film line, real time. None if nothing new is worth it."""
    best = None
    for number, s in found.items():
        if not s["ended"] or not s["clock"] or s["length"] < 5000 or now - s["clock"][-1][1] > RECENT:
            continue
        stamps = [ms for ms, _ in s["clock"]]
        for first in range(0, max(1, s["length"] - 5 * EDGE), 5000):
            score, line = scene(s, first)
            if any(n == number and a < line[-1][1] and first < b for n, a, b in done):
                continue
            real = s["clock"][min(len(stamps) - 1, bisect.bisect_left(stamps, first))][1]
            score *= 0.5 ** ((now - real) / 600)
            if line[-1][0] >= 8000 and score > 2 and (best is None or score > best[0]):
                best = score, number, line, real
    return best and best[1:]


def follow(shown, number, line):
    """(film line, whether it can go on in the recording that is open). SHOWN is (segment, ms) of that one. The times of two clips are worked out
    from the index at two moments, so the second can begin a little before the end of the first. Then it waits for a moment."""
    if not shown or shown[0] != number or line[0][1] < shown[1] - 3000 or line[-1][1] <= shown[1]:
        return line, False
    return [[at, max(ms, shown[1])] for at, ms in line], True


def quiet(folder, since, now):
    """Seconds since the client last wrote something into its FOLDER, but not more than since it got its job."""
    return now - max([since, *(p.stat().st_mtime for p in folder.iterdir())])


def free():
    """MB of memory that programs can still get."""
    lines = pathlib.Path("/proc/meminfo").read_text().splitlines()
    return next(int(line.split()[1]) // 1024 for line in lines if line.startswith("MemAvailable"))


class Client:
    """The replay client, kept open. submit() makes one film."""

    def __init__(self):
        self.process = self.lock = None
        self.started, self.opened, self.full = 0, False, 0
        self.shown = None  # (segment, ms) at which the recording that is still open there stands
        self.files = {"feed": 0, "more": 0}

    def running(self):
        return self.process is not None and self.process.poll() is None

    @staticmethod
    def write(name, job):
        (camera.GAME / "film.tmp").write_text(json.dumps(job))
        (camera.GAME / "film.tmp").rename(camera.GAME / name)

    def close(self, stuck=False):
        if self.running():
            if not stuck:
                self.write("film-next.json", {"stop": True})
            try:
                self.process.wait(0.1 if stuck else 60)
            except subprocess.TimeoutExpired:
                (camera.GAME / "film.stop").touch()  # it does not take jobs any more, but its own clock still looks for this
                try:
                    self.process.wait(30)
                except subprocess.TimeoutExpired:
                    raise RuntimeError("the client does not close; its own clock ends it") from None
        for name in ("film-next.json", "film.json"):  # a job that nobody took must not wait for the next start
            if self.lock and (camera.GAME / name).exists():
                (camera.GAME / name).rename(camera.GAME / "film-unused.json")
        if self.lock:
            self.lock.close()
        self.process = self.lock = None
        self.opened, self.full, self.shown = False, 0, None

    def send(self, job, segment=None):
        """Start the client if necessary, give it the job and wait. Returns what the client wrote in its log."""
        age = time.time() - self.started
        if self.running() and (age > SESSION or self.full >= 3 or age > 1800 and free() < LEFT):
            print(f"the client is started again after {age / 3600:.1f} hours,", "its memory is full" if self.full >= 3 else f"{free()} MB are free", flush=True)
            self.close()
        folder = camera.GAME / "film" / "feed"
        folder.mkdir(parents=True, exist_ok=True)
        log = folder / "log.txt"
        job = {"limit_seconds": SESSION + 1800, "out": "film/feed", "next": "film-next.json", "idle": IDLE, "stills": [], **job}
        again = self.running()
        if not again:
            self.close()
            if not (env := camera.screen()):
                raise RuntimeError("no screen: sign in on the desktop first")
            lock = open(ROOT / "client/client.lock", "w")
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                lock.close()
                raise RuntimeError("another film is being made") from None
            self.lock = lock
            if why := camera.ready():
                lock.close()  # and nothing else: the job in the folder can be that of the client which is open
                self.lock = None
                raise RuntimeError(why)
            if (camera.GAME / "film-next.json").exists():  # an order to a client that did not take it is not for this one
                (camera.GAME / "film-next.json").rename(camera.GAME / "film-unused.json")
        before = log.stat().st_size if log.exists() else 0
        if segment:
            # Under a new name first: the client can still have the old file open.
            shutil.copy(segment, camera.GAME / "film" / "feed.new")
            (camera.GAME / "film" / "feed.new").replace(camera.GAME / job["replay"])
        self.write("film-next.json" if again else "film.json", job)
        if not again:
            # A client that crashes would be written to the disk with all its memory. That takes minutes, in which no new one can start. With 1 the
            # kernel leaves it out; with 0 it does not when a program such as systemd-coredump takes it.
            most = resource.getrlimit(resource.RLIMIT_CORE)[1]
            if most:
                resource.setrlimit(resource.RLIMIT_CORE, (1, most))
            self.process = subprocess.Popen(camera.command(), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.started = time.time()
        given, told = time.time(), ""
        until = given + (WORK if again else START)
        while time.time() < until and "job done" not in told:
            if not self.running():
                raise RuntimeError("the client closed: " + told[-300:])
            time.sleep(0.2)
            if log.exists():
                with open(log, encoding="utf-8") as f:
                    f.seek(before)
                    told = f.read()
            if again and quiet(folder, given, time.time()) > QUIET:
                break
        if "job done" not in told:
            self.close(stuck=True)
            raise RuntimeError("the client is stuck and is started again: " + told[-300:])
        self.opened = True
        if left := re.findall(r"memory (\d+) of 100", told):
            self.full = self.full + 1 if int(left[-1]) >= FULL else 0
        return told

    def submit(self, segment, line, shown, done, number=None, **more):
        """DONE is from windows.inputs(). The folder with third.mp4, first.mp4 and notes.json. The next film is written over them. MORE is for the film (Director.java).

        With the NUMBER of the segment the recording stays open, and a film of a later part of it begins ten seconds sooner."""
        line, on = follow(self.shown if self.running() else None, number, line)
        self.shown = None
        # The client has the first file of a recording and the newest one open, so neither may be written over.
        kind = "more" if on else "feed"
        self.files[kind] = 1 - self.files[kind]
        name = f"replay_recordings/{kind}-{self.files[kind]}.mcpr"
        job = {"replay": name, "soft": SOFT, **({"stay": True} if number is not None else {}), **({"goes_on": True} if on else {})}
        told = self.send({**job, "windows": [each[:3] for each in shown], "inputs": done, "film": {
            "times": line, "width": SIZE[0], "height": SIZE[1], "fps": FPS, "camera": "both", "fov": FOV, "notes": "feed/notes.json",
            "frames": "film/feed/first.mp4", "arguments": ARGUMENTS, **more}}, segment)
        if "film done" not in told or "notes:" not in told:
            raise RuntimeError("no film: " + told[-300:])
        if "state staying" in told:
            self.shown = number, line[-1][1]
        return camera.GAME / "film" / "feed"

    def items(self, wanted):
        """Pictures and names of items for the page: {key: {"name", "tip"}} of [{"key", "id", "damage", "nbt"}]. An empty list is a way
        to only open the client."""
        (camera.GAME / "film").mkdir(parents=True, exist_ok=True)
        ask, names = camera.GAME / "film" / "items.json", camera.GAME / "film" / "names.json"
        ask.write_text(json.dumps(wanted), encoding="utf-8")
        self.shown = None  # the client closes the recording first
        told = self.send({"items": ask.name, "names": names.name})
        if "items: " not in told:
            raise RuntimeError("no pictures of items: " + told[-300:])
        return json.loads(names.read_text(encoding="utf-8"))


def clock(line, stamps):
    """[[second of the film, time by the clock], ...] of a film LINE. STAMPS are [(ms of the recording, time), ...] of its segment."""
    out = []
    for (f0, r0), (f1, r1) in zip(line, line[1:]):
        for ms, real in stamps:
            if r0 <= ms <= r1 and r1 > r0:
                at = (f0 + (f1 - f0) * (ms - r0) / (r1 - r0)) / 1000
                if not out or at - out[-1][0] >= 0.5:
                    out.append([round(at, 2), round(real, 2)])
    return out


def words(events, real):
    """What the model wrote last before this time."""
    text = ""
    for event in events:
        if event.get("type") == "assistant" and event.get("received", 0) <= real:
            for part in event["message"].get("content") or []:
                said = part.get("text") or part.get("thinking") or ""
                if part.get("type") in ("text", "thinking") and said.strip():
                    text = " ".join(said.split())
    return text


def tail(path, size):
    """The complete JSON lines in the last part of a long file."""
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        start = max(0, f.tell() - size)
        f.seek(start)
        lines = f.read().split(b"\n")
    for line in lines[1 if start else 0:-1]:
        try:
            yield json.loads(line)
        except ValueError:
            pass


FILES = "third.mp4", "first.mp4", "poster.jpg", "scene.json"


class Feed:
    def __init__(self, run, needed=True):
        """NEEDED: without a camera for this pack the program ends. Else MISSING says that there is none."""
        self.run, self.client, self.done, self.missing = run, Client(), [], False
        try:
            camera.use(camera.pack_of(run))
        except SystemExit:
            if needed:
                raise
            self.missing = True

    def film(self, to, at=None, **more):
        """Make the next film in the folder TO: third.mp4, first.mp4, poster.jpg, and scene.json with {"segment", "from", "to", "real",
        "seconds", "words"} and the notes. Returns the content of scene.json, or None when there is nothing new.

        AT is (segment, from ms, to ms) for a film of this part at normal speed, waits too. MORE is for the film (Director.java)."""
        found = segments(tail(self.run / "recording" / "index.jsonl", 24_000_000))
        chosen = choose(found, self.done, time.time()) if at is None else (
            at[0], [[0, at[1]], [at[2] - at[1], at[2]]], next(t for ms, t in reversed(found[at[0]]["clock"]) if ms <= at[1] or ms == found[at[0]]["clock"][0][0]))
        if not chosen:
            return None
        number, line, real = chosen
        segment = self.run / "recording" / f"segment-{number:06d}.mcpr"
        shown = spans(opened(segment), found[number]["verbs"])
        if at is None:
            line = cut(hold(line, shown), SECONDS * 1000)
        self.done = self.done[-200:] + [(number, line[0][1], line[-1][1])]
        done = inputs(found[number]["verbs"], shown, line[0][1], line[-1][1])
        made = self.client.submit(segment, line, shown, done, **more)
        notes = json.loads((made / "notes.json").read_text(encoding="utf-8"))
        to.mkdir(parents=True, exist_ok=True)
        add(notes.pop("sounds"), camera.GAME / "film" / "sounds", notes["seconds"], [(made / f"{n}.mp4", to / f"{n}.new") for n in ("third", "first")])
        # The middle of the longest time without a menu makes the best small picture.
        edges = [0, *(x for menu in notes["menus"] for x in menu[1:]), notes["seconds"]]
        at = max(zip(edges[::2], edges[1::2]), key=lambda gap: gap[1] - gap[0])
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(sum(at) / 2), "-i", str(to / "third.new"), "-frames:v", "1", "-vf",
                        "scale=480:-1", "-f", "mjpeg", str(to / "poster.new")], check=True, capture_output=True, text=True, timeout=60)
        scene = {**notes, "segment": number, "from": line[0][1], "to": line[-1][1], "real": real, "fov": FOV, "clock": clock(line, found[number]["clock"]),
                 "words": words(tail(self.run / "transcript.jsonl", 6_000_000), real)}
        (to / "scene.new").write_text(json.dumps(scene), encoding="utf-8")
        for name in FILES:
            (to / name).with_suffix(".new").replace(to / name)
        return scene


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run")
    parser.add_argument("--clips", type=int, default=2)
    parser.add_argument("--at", nargs="+", metavar="SEGMENT:FROM-TO", help="films of these seconds, not of the newest scenes")
    parser.add_argument("--fine", action="store_true", help="1920x1080 and a better quality, for a film to keep")
    parser.add_argument("--keep", type=pathlib.Path, required=True)
    args = parser.parse_args()
    parts = [None] * args.clips
    if args.at:
        parts = [(int(n), round(1000 * float(a)), round(1000 * float(b))) for n, a, b in (re.fullmatch(r"(\d+):([\d.]+)-([\d.]+)", x).groups() for x in args.at)]
    more = {"width": FINE_SIZE[0], "height": FINE_SIZE[1], "fps": FINE_FPS, "arguments": arguments(FINE)} if args.fine else {}
    args.keep.mkdir(parents=True, exist_ok=True)
    feed = Feed(RUNS / args.run)
    try:
        for i, at in enumerate(parts):
            began = time.time()
            clip = feed.film(args.keep / f"scene-{i + 1}", at, **more)
            if not clip:
                print("nothing new")
                break
            print(f"{time.time() - began:.0f} s of work,", {k: v if isinstance(v, (int, float, str)) else len(v) for k, v in clip.items()}, flush=True)
    finally:
        feed.client.close()


if __name__ == "__main__":
    main()
