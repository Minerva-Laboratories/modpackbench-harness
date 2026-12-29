"""Real time for the live page: clips of the run by the clock (realtime.py), one after another, and older ones to go back to.

The newest moments and those to which a viewer went back, wherever in the run they are, take turns. When the camera is fast enough there is
time left to film the last hour as well. The clips stay on disk, up to a size; then the one that nobody
saw for the longest time gives its place to the newest.
"""
import collections
import json
import shutil
import time

import realtime
from feed import FOV, camera, tail, words
from sound import add
from windows import inputs, spans

FILES = "third.mp4", "first.mp4", "scene.json"
MOST = 60  # seconds of the clock in a clip
SOON = 30  # the same, when somebody waits for it
AHEAD = 150  # seconds that are filmed ahead of a viewer who went back
READY = 4  # seconds of film that are enough while the player is still moving
PATIENCE = 25  # seconds; the recorder holds the last moment before a pause back until the game goes on
LOST = 300  # seconds behind the clock after which the stream leaves something out
ENOUGH = 75  # seconds behind the clock after which the newest moments are filmed before older ones
SPARE = 45  # seconds from a moment to its clip: when it takes longer, the camera has no time for what nobody asked for
SURE = 12  # seconds that a page stays further behind than the slowest of the last clips needed
MEMORY = 600  # seconds for which it remembers how long a clip took
LATE, FEWER = 60, 15  # when a clip begins so many seconds after its first moment, it gets only so many pictures a second. The camera has to catch up
BACK = 3600  # seconds that it films backwards without being asked
SIZE = 50_000_000_000  # bytes of clips on disk: about six days
LEAVE = 30_000_000_000  # bytes of the disk that stay free, also when the clips are not so many yet
START = 20  # seconds before the first question
WAITING = 500  # moments of the past that it keeps in mind at once; each page asks for another one every few seconds
TICKS = 2  # of the game between two pictures at most: all of them made a clip of a fast stretch take four times as long


class Stream:
    def __init__(self, run, client, folder, number):
        """NUMBER gives a new id each time."""
        self.run, self.client, self.folder, self.number = run, client, folder, number
        self.index, self.transcript = run / "recording" / "index.jsonl", run / "transcript.jsonl"
        self.clips, self.version, self.gone = {}, 0, []
        self.at = self.back = None
        self.needs = collections.deque(maxlen=40)
        self.viewers, self.followed, self.turn = {}, 0, False
        self.began = None
        self.always = False  # the camera films day and night, so nothing of the last hour is missing
        self.facts = None  # Facts of extras.py: what the page shows over a clip
        for path in sorted(folder.glob("live-*/scene.json")):
            try:
                clip = json.loads(path.read_text(encoding="utf-8"))
                self.put({**clip, "size": self.size(path.parent)})
            except (ValueError, KeyError, OSError):
                pass

    @property
    def begin(self):
        """When the run began, by the clock."""
        if not self.began and self.index.exists():
            with open(self.index, encoding="utf-8") as f:
                self.began = json.loads(f.readline())["time"] / 1000
        return self.began or time.time()

    def put(self, clip):
        self.version += 1
        clip["version"] = self.version
        self.clips[clip["id"]] = clip

    def told(self, since, at=None):
        """What a page needs to know that knew everything up to the version SINCE. It shows the moment AT."""
        if at:
            if len(self.viewers) >= WAITING:
                self.viewers.pop(min(viewers := self.viewers.copy(), key=viewers.get), None)
            self.viewers[at] = time.time()
        else:
            self.followed = time.time()
        clips = list(self.clips.values())
        new = [{k: c[k] for k in ("id", "from", "to", "plan", "film")} for c in clips if c["version"] > since]
        return {"version": self.version, "clips": sorted(new, key=lambda c: c["from"]), "gone": [n for v, n in self.gone if v > since],
                "begin": self.begin, "delay": round(min(LOST, max(60, SURE + self.need())))}

    def need(self):
        """Seconds from the first moment of a clip until it was ready, the most of the last ones. A single slow one does not count, such as the first after a
        start of the game: every page would stay minutes behind for as long as it is remembered."""
        needs = sorted(need for made, need in self.needs.copy() if time.time() - made < MEMORY)
        return needs[-2] if len(needs) > 3 else needs[-1] if needs else 0

    def read(self):
        """The newest lines of the index, the pieces of the run in them, and what the model did."""
        rows, events = list(tail(self.index, 4_000_000)), list(tail(self.transcript, 2_000_000))
        return rows, realtime.pieces(rows, realtime.runs(events), time.time()), events

    def around(self, start, end):
        """The same for any time of the run."""
        rows = list(realtime.part(self.index, "time", 1000 * (start - 60), 1000 * end))
        events = list(realtime.part(self.transcript, "received", start - 3600, rows[-1]["time"] / 1000))
        return rows, realtime.between(realtime.pieces(rows, realtime.runs(events), rows[-1]["time"] / 1000), start, end), events

    def file(self, segment):
        path = self.run / "recording" / f"segment-{segment:06d}.mcpr"
        part = path.with_name(path.name + ".part")
        for each in (path, part, path):  # it can be finished at this moment
            if each.exists():
                return each
        raise FileNotFoundError(path)

    def step(self):
        """Make the next clip. False when there is nothing to do now."""
        now = time.time()
        rows, found, events = self.read()
        if self.at is None or now - self.at > LOST:
            self.at = now - START
            self.back = self.at if self.back is None else self.back
            self.needs.clear()
        # Who waits for a moment of the past is next after each clip of the newest ones, if those are not late, and before them when nobody follows those.
        newest = self.always or now - self.followed < 12
        if (self.turn and now - self.at < ENOUGH or not newest) and self.asked(now):
            return True
        new = realtime.between(found, self.at, now)
        if new:
            segment = new[-1][2]
            path = self.file(segment)
            if path.suffix == ".part":
                sure = realtime.known(new, segment, realtime.read(path)[1])
                if not sure and new[-1][5] and now - new[-1][0] > PATIENCE:
                    # The end of the last movement is not in the file yet. It is left out, or the pause would come too late.
                    new = [[a, b, s, m1, m1, why or "room"] for a, b, s, _, m1, why in new]
                else:
                    new = sure
        if new:
            begin, end, segment, line, plan = realtime.clip(new, MOST)
            if segment is None:
                self.wait(begin, end, plan)
                self.at = end
            elif line[-1][0] >= 1000 * READY or plan[-1][4] or end < new[-1][1] or now - begin > MOST / 2:
                self.make(rows, events, begin, end, segment, line, plan)
                self.needs.append((time.time(), time.time() - begin))
                self.at, self.turn = end, True
                return True
        return self.fill(now)

    def wait(self, begin, end, plan):
        """Nothing to film: the pause goes on in the last clip."""
        last = max((c for c in self.clips.values() if abs(c["to"] - begin) < 0.01), key=lambda c: c["from"], default=None)
        if last:
            self.put({**last, "to": end, "plan": realtime.join(last["plan"], plan, begin - last["from"])})
        else:
            self.put({"id": self.number(), "from": begin, "to": end, "plan": plan, "film": False, "words": ""})

    def holes(self, start, end):
        return [h for h in realtime.pauses(sorted((c["from"], c["to"]) for c in self.clips.values()), start, end) if h[1] - h[0] > 0.5]

    def asked(self, now):
        """One clip for a viewer who went back."""
        self.viewers = {at: seen for at, seen in self.viewers.copy().items() if now - seen < 12}
        for at in sorted(self.viewers, key=self.viewers.get, reverse=True):
            for start, end in self.holes(max(at, self.begin), min(at + AHEAD, self.at)):
                return self.old(start, end, SOON if start - at < 5 or self.always or now - self.followed < 12 else MOST)
        return False

    def fill(self, now):
        """One clip of the past, for a viewer or else of the last hour."""
        if self.asked(now):
            return True
        if self.always or self.need() > SPARE:
            return False
        while self.back > max(self.begin, now - BACK):
            for start, end in self.holes(max(self.begin, self.back - MOST), self.back):
                return self.old(start, end, MOST)
            self.back -= MOST
        return False

    def old(self, start, end, most):
        self.turn = False
        rows, found, events = self.around(start, end)
        if not found:
            self.put({"id": self.number(), "from": start, "to": end, "plan": [[0, end - start, 0, 0, "room"]], "film": False, "words": ""})
            return True
        _, end, segment, line, plan = realtime.clip(found, most)
        if segment is None:
            self.put({"id": self.number(), "from": found[0][0], "to": end, "plan": plan, "film": False, "words": ""})
        else:
            self.make(rows, events, found[0][0], end, segment, line, plan)
        return True

    def make(self, rows, events, begin, end, segment, line, plan):
        path = self.file(segment)
        packets, last = realtime.read(path)
        # The packets of the last millisecond may not all be there yet.
        line = [[at, min(ms, last - 1)] for at, ms in line]
        if path.suffix == ".part":
            like = max(path.parent.glob("segment-*.mcpr"))
            path = self.folder / "now.mcpr"
            realtime.write(packets, last, like, path)
        facts = self.facts and self.facts.begin(segment, packets, line)  # beside the camera, so that nobody waits for them
        near = line[0][1] - 60_000, line[-1][1] + 5000
        verbs = [r for r in rows if r["type"] == "verb" and r["segment"] == segment and near[0] <= r["ms"] <= near[1]]
        shown = spans([ms for ms in realtime.openings(packets) if near[0] <= ms <= near[1]], verbs)
        pace = (line[-1][1] - line[0][1]) / max(1, line[-1][0])
        late = {"fps": FEWER} if begin >= self.at and time.time() - begin > LATE else {}
        made = self.client.submit(path, line, realtime.visible(shown, line), inputs(verbs, shown, line[0][1], line[-1][1]), number=segment,
                                  pace=max(1, min(4, pace)), ticks=TICKS, **late)
        notes = json.loads((made / "notes.json").read_text(encoding="utf-8"))
        place = self.place()
        to = self.folder / place
        to.mkdir(parents=True, exist_ok=True)
        add(notes.pop("sounds"), camera.GAME / "film" / "sounds", notes["seconds"], [(made / f"{n}.mp4", to / f"{n}.new") for n in ("third", "first")])
        clip = {**notes, "id": self.number(), "place": place, "from": begin, "to": end, "plan": plan, "film": True, "fov": FOV, "real": begin,
                "segment": segment, "words": words(events, begin + 1), "made": time.time()}
        (to / "scene.new").write_text(json.dumps(clip), encoding="utf-8")
        for name in FILES:
            (to / name).with_suffix(".new").replace(to / name)
        self.put({**clip, "size": self.size(to)})
        if facts:
            self.facts.end(facts, clip)

    @staticmethod
    def size(folder):
        return sum((folder / name).stat().st_size for name in FILES)

    def place(self):
        """A folder for a clip: a new one, or that of the clip that nobody saw for the longest time when there is no more room."""
        films = [c for c in self.clips.values() if c["film"]]
        if not films or sum(c.get("size", 0) for c in films) < SIZE and shutil.disk_usage(self.folder).free > LEAVE:
            used = {c["place"] for c in films}
            return next(name for name in (f"live-{n}" for n in range(len(used) + 1)) if name not in used)
        oldest = min(films, key=lambda c: max(c.get("seen", 0), c.get("made", 0)))
        del self.clips[oldest["id"]]
        self.version += 1
        self.gone = self.gone[-300:] + [(self.version, oldest["id"])]
        return oldest["place"]
