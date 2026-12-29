"""Follow a run that plays on another computer: `live.py RUN --from USER@HOST` shows it here, where the camera is.

What the live page needs is copied to results/mirror/RUN every few seconds with rsync over SSH: the recording, the transcript, the results and
the notes and the waypoints of the model, and the two files in which the game saves the player (belongings.py). Nothing is written on the
other computer. The project must be in the same place below the home folder there, and SSH must work without a password.
"""
import os
import pathlib
import subprocess
import time

from belongings import History, world_of
from pack import ROOT

EVERY = 3  # seconds between two copies
PLAYER = 12  # seconds between two looks at the files of the player, which the game saves every 45
AGAIN = 300  # seconds until the older ones are asked for again after a fault
SMALL = "/results.json", "/state.json", "/workspace/", "/workspace/notes.md", "/workspace/waypoints.json"


class Mirror:
    again = 0  # when the older files of the player may be asked for

    def __init__(self, run, host):
        self.place = ROOT / "results" / "mirror" / run
        (self.place / "recording").mkdir(parents=True, exist_ok=True)
        self.source = f"{host}:{ROOT.relative_to(pathlib.Path.home())}/results/runs/{run}"
        self.lanes = pathlib.PurePosixPath(ROOT.relative_to(pathlib.Path.home())) / "lanes"
        self.host, self.history, self.next, self.older, self.told = host, History(run), 0, False, None
        # One connection for all copies.
        self.ssh = ("ssh -o BatchMode=yes -o ConnectTimeout=10 -o ServerAliveInterval=10 -o ControlMaster=auto -o ControlPersist=60 -o ControlPath="
                    + os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "live-%C"))

    def rsync(self, *arguments):
        done = subprocess.run(["rsync", "-a", "-e", self.ssh, *arguments], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=1800)
        if done.returncode != 24:  # the segment that is being written was finished and got its last name meanwhile; the next copy brings it
            done.check_returncode()

    def copy(self):
        # The pictures before the lines that tell of them. A segment that is still written is replaced as a whole, so a reader never sees half of it.
        self.rsync("--include=segment-*", "--exclude=*", f"{self.source}/recording/", f"{self.place}/recording/")
        for part in self.place.glob("recording/segment-*.part"):
            if part.with_suffix("").exists():  # finished there and copied under its last name
                part.replace(self.place / "old.part")
        self.rsync("--append", f"{self.source}/recording/index.jsonl", f"{self.place}/recording/")
        self.rsync("--append", f"{self.source}/transcript.jsonl", f"{self.place}/")
        self.rsync(*(f"--include={name}" for name in SMALL), "--exclude=*", f"{self.source}/", f"{self.place}/")

    def copy_player(self):
        """His statistics and his bags, for the history. Of the snapshots of the run too, once for each connection. A world without them is no fault."""
        if time.monotonic() < self.next:
            return
        self.next = time.monotonic() + PLAYER
        files = "--include=stats/", "--include=stats/*.json", "--include=playerdata/", "--include=playerdata/*.dat"
        try:
            if not self.older and time.monotonic() >= self.again:
                self.again = time.monotonic() + AGAIN  # this thread also copies the recording, so not at once
                self.rsync("-m", "--include=/*-tick*/", *(f.replace("=", "=/*/") for f in files), "--exclude=*", f"{self.source}/snapshots/",
                           f"{self.place}/snapshots/")
                self.history.take_snapshots(self.place / "snapshots")
                self.older = True
            if world := world_of(self.place, self.lanes):
                self.rsync(*(f.replace("=", "=/") for f in files), "--exclude=*", f"{self.host}:{world}/", f"{self.place}/player/")
                self.history.take(self.place / "player")
        except (subprocess.SubprocessError, OSError) as e:
            told = (getattr(e, "stderr", None) or str(e))[-300:]
            if told != self.told:  # the page only lacks what is new, so once is enough
                print("no copy of the player:", type(e).__name__, told, flush=True)
            self.told = told

    def work(self):
        """Runs in a thread of its own. The page goes on with what it has when the other computer cannot be reached."""
        lost = False
        while True:
            try:
                self.copy()
                if lost:
                    print("the other computer is back", flush=True)
                lost = False
                self.copy_player()
            except (subprocess.SubprocessError, OSError) as e:
                if not lost:
                    print("no copy:", type(e).__name__, (getattr(e, "stderr", None) or str(e))[-300:], flush=True)
                lost, self.older, self.again = True, False, 0
            time.sleep(EVERY)
