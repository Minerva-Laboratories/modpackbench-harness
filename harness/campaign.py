"""Let an isolated model play the campaign, and record its score.

    campaign.py new --model MODEL [budgets]      start a run
    campaign.py resume RUN [budgets]             go on with a run that was stopped

Everything of a run is in results/runs/RUN, see docs/sandbox.md. Ctrl-C, a normal termination signal or a file with the
name "stop" in that folder saves the game and ends everything; the run can be resumed.
"""
import argparse
import contextlib
import fcntl
import filecmp
import hashlib
import http.client
import json
import os
import pathlib
import queue
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import types
import urllib.request
import zipfile

from lane import LANES, ROOT, check_lane, lane_dir, make_lane
from pack import DEFAULT, Pack
from public_docs import public_quests
from public_sdk import public_sdk
from server import Server, copy_world
from watch import write_report

RUNS = ROOT / "results" / "runs"
SANDBOX = ROOT / "sandbox"
TOOLS = ["python", "read_file", "write_file", "list_files"]
# The model process gets these variables and nothing else. No API key: it must use the subscription login.
PASSED_ENV = ("HOME", "PATH", "LANG", "USER", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS")
MODEL_ENV = {
    "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "ENABLE_TOOL_SEARCH": "false",
    "DISABLE_AUTOUPDATER": "1", "CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT": "0", "MCP_TIMEOUT": "60000",
}
# The model sees the path of its working folder, so it is an empty folder outside the home folder. This also keeps
# instruction files of parent folders away.
CWD = pathlib.Path("/tmp/modbench")
PLAYER = "Player"
DONE = {"completed", "unclaimed"}  # quest states that count
# What a player can look up in JEI. hidden.jsonl in the same folder is not public.
RECIPES = ("recipes.jsonl", "items.jsonl", "fluids.jsonl", "ores.json", "multiblocks.json")
MORE_RECIPES = ("stations.json", "kinds.json", "sources.jsonl")  # not in every index. Not natural.json: that is a list of ours and not from the game
LIMIT_WAIT = 1800  # seconds between tries when the reset time is not known
MAX_ERRORS = 5  # model errors in a row before the run stops
MAX_FATAL = 3  # the same for errors such as a lost login, which can also come from a network that is not back yet
RETRY = 15  # seconds before the first retry; it doubles up to RETRY_MOST
RETRY_MOST = 600
PATIENCE = 12 * 3600  # seconds to go on trying when the network or the service is down
OUTAGE = re.compile(r"connect|network|socket|ENOTFOUND|EAI_AGAIN|ECONN|ETIMEDOUT|timed? ?out|overloaded|internal server error|"
                    r"unavailable|no sign of life|API Error: 5\d\d", re.I)
LOST_SESSION = re.compile(r"no conversation found|session id|prompt is too long|context (window|limit|length)", re.I)
SILENCE = 3000  # seconds without any event; the longest program takes 1800


class GameDown(Exception):
    pass


# --- The game: the only part that knows the admin verbs -----------------------------------------------------------

def make_server(config, world):
    """(server object, world folder) for the configured game."""
    if config["fake"]:
        sys.path.insert(0, str(ROOT / "tests" / "campaign"))
        from fake_game import FakeServer
        folder = RUNS / config["run"]
        server = FakeServer(world, folder)
        server.pack = Pack(config.get("pack", DEFAULT))
        return server, folder / world
    server = Server(world, lane=config["lane"], max_seconds=60 * 24 * 3600, idle_seconds=24 * 3600)
    server.cmd = ["setpriv", "--pdeathsig", "TERM", *server.cmd]  # the game ends with the runner, also after a crash
    return server, lane_dir(config["lane"]) / world


def open_campaign(server):
    """Log the player in and return the agent's token. The world remembers a player that was there before."""
    return admin(server, "campaign_start")["token"]


def score(server):
    """The tick since the server started, the quests that are complete now, the number of quests that count, and the
    game's own check of the escape (None when it does not report one)."""
    try:
        s = admin(server, "campaign_status")
    except RuntimeError as e:  # a fault inside the server; a restart is better than the end of a long run
        raise GameDown(str(e)[:300]) from e
    quests = {q: state for q, state in s["quests"].items() if q not in server.pack.not_counted}
    return {"tick": s["tick"], "done": [q for q, state in quests.items() if state in DONE], "total": len(quests),
            "escape_check": bool(s["escape"]) if "escape" in s else None, "escape": s.get("escape")}


def missing_verbs(server, token, sdk):
    """Verbs that the SDK documents and the game does not have: the SDK and the mod are of different versions."""
    body = json.dumps({"verb": "?"}).encode()
    request = urllib.request.Request(f"http://127.0.0.1:{server.port}/agent", body, {"X-Token": token})
    with urllib.request.urlopen(request, timeout=60) as reply:
        known = re.search(r"\[(.*)\]", json.loads(reply.read())["error"]).group(1).split(", ")
    return sorted(set(re.findall(r'self\.act\("(\w+)"', sdk.read_text(encoding="utf-8"))) - set(known))


def lacking(jar, sdk):
    """The same without a game, for the text of an SDK: verbs that no class of the mod in this file names."""
    with zipfile.ZipFile(jar) as z:
        code = b"\n".join(z.read(name) for name in z.namelist() if name.startswith("modbench/play/") and name.endswith(".class"))
    return sorted(verb for verb in set(re.findall(r'self\.act\("(\w+)"', sdk)) if verb.encode() not in code)


def save_game(server):
    admin(server, "campaign_save")


def admin(server, verb):
    try:
        reply = server.admin(verb, timeout=3600, name=PLAYER)
    except (OSError, http.client.HTTPException) as e:
        raise GameDown(f"{verb}: {type(e).__name__}") from e
    if "error" in reply:
        raise RuntimeError(f"{verb}: {reply['error']}")
    return reply


# --- One run ------------------------------------------------------------------------------------------------------

class Count:
    """How many lines of a growing log have a text. Each call reads only what is new, line by line: the logs of a long run have more than 1 GB."""

    def __init__(self, path, text):
        self.path, self.text, self.read, self.found = path, text, 0, 0

    def __call__(self):
        with contextlib.suppress(FileNotFoundError), open(self.path, "rb") as f:
            f.seek(self.read)
            for line in f:
                if not line.endswith(b"\n"):
                    break  # it is still being written
                self.read += len(line)
                self.found += self.text in line
        return self.found


def code_version():
    """The commit of this harness, so that a score can be explained later, with "+changes" if files differ from it."""
    def git(*words):
        return subprocess.run(["git", "-C", str(ROOT), *words], capture_output=True, text=True).stdout.strip()
    return git("rev-parse", "--short", "HEAD") + ("+changes" if git("status", "--porcelain", "--untracked-files=no") else "")


def has_library(pack):
    return (ROOT / "sdk" / "recipes.py").exists() and all((pack.recipes / f).exists() for f in RECIPES)


def library_files(pack):
    """{path below the public folder of a run: file}: the recipe index and the module that searches in it."""
    files = {"sdk/recipes.py": ROOT / "sdk" / "recipes.py"}
    if (pictures := pack.folder / "pictures.json").exists():  # what the pictures in the books of the mods show, for read_book()
        files["sdk/pictures.json"] = pictures
    return files | {f"sdk/generated/{f}": pack.recipes / f for f in (*RECIPES, *MORE_RECIPES) if (pack.recipes / f).exists()}


def library_id(files):
    """What tells one library from another in the results: a short hash of all its files, and how many recipes it has."""
    digest = hashlib.sha256()
    for name, file in sorted(files.items()):
        digest.update(name.encode() + b"\0" + hashlib.sha256(file.read_bytes()).digest())
    with open(files["sdk/generated/recipes.jsonl"], "rb") as f:
        return {"id": digest.hexdigest()[:12], "recipes": sum(1 for _ in f)}


class Run:
    def __init__(self, folder):
        self.dir = folder
        self.private = folder / "private"
        self.state = json.loads((folder / "state.json").read_text())
        self.config = self.state["config"]
        self.pack = Pack(self.config.get("pack", DEFAULT))  # runs of the first weeks do not name it
        self.chapters = self.pack.chapter_list()
        self.server = None
        self.count_played = Count(self.dir / "game.jsonl", b'"played": true')  # game actions, from the log of the relay
        self.count_deaths = Count(self.dir / "recording" / "index.jsonl", b'{"type":"death"')
        self.played = self.count_played()
        self.turn_tokens = {}
        self.turn_started = None
        self.week_ends = None  # of the week in which this process began
        self.unread = 0  # tool calls of this turn before the first report of the weekly usage; then None
        self.game_started = 0.0
        self.viewer, self.viewer_started = None, time.monotonic()

    @classmethod
    def create(cls, args):
        pack = Pack(args.pack)
        if not args.fake:
            check_lane(args.lane, pack.name)
        name = args.name or f"{args.model.replace('/', '-')}-{int(time.time())}"
        folder = RUNS / name
        folder.mkdir(parents=True)
        for sub in ("workspace", "public/sdk", "public/docs", "sock", "snapshots"):
            (folder / sub).mkdir(parents=True)
        (folder / "private").mkdir(mode=0o700)
        if args.fake:
            shutil.copy(SANDBOX / "gamesock.py", folder / "public/sdk")
        if (ROOT / "sdk" / "campaign.py").exists():
            (folder / "public/sdk/campaign.py").write_text(public_sdk(pack), encoding="utf-8")
        elif not args.fake:
            raise SystemExit("sdk/campaign.py is missing")
        library = None
        if not args.fake and has_library(pack):
            library = cls.hand_over(pack, folder / "public")
        elif not args.fake:
            raise SystemExit(f"the recipe index is missing: sdk/recipes.py and {pack.recipes}")
        (folder / "public/docs/quests.md").write_text(public_quests(pack.name), encoding="utf-8")
        (folder / "public/docs/README.md").write_text(pack.fill(SANDBOX / "game_readme.md"), encoding="utf-8")
        for doc in args.public:
            shutil.copy(doc, folder / "public/docs")
        prompt = pack.fill(SANDBOX / "prompt.md")
        (folder / "prompt.md").write_text(prompt + ("\n" + pathlib.Path(args.extra_prompt).read_text()
                                                    if args.extra_prompt else ""))
        config = {"run": name, "model": args.model, "effort": args.effort or pack.effort, "lane": args.lane, "fake": args.fake,
                  "pack": pack.name, "started": round(time.time())}
        state ={"config": config, "world": f"run-{name}" if not args.fake else "world",
                 "session": None, "status": "new", "turns": 0, "idle_turns": 0, "seconds": 0.0,
                 "tokens": {"input": 0, "cache_write": 0, "cache_read": 0, "output": 0},
                 "quests": [], "score": None, "snapshots": [], "last_snapshot": [0, 0.0],
                 "library": [{"tick": 0, "tokens": 0, "model_seconds": 0, **library}] if library else []}
        write_json(folder / "state.json", state)
        run = cls(folder)
        if not args.fake:
            make_lane(args.lane, pack.name)
            # The current mod/src. A run that goes on later keeps this jar.
            subprocess.run(["sh", str(ROOT / "mod" / "build.sh"), args.lane], check=True, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
            copy_world(args.base_world or pack.base_world, state["world"], args.lane)
        return run

    @staticmethod
    def hand_over(pack, public):
        """Copy the recipe library of the pack, and the text that explains it, to what the model can read."""
        files = library_files(pack)
        for name, file in files.items():
            (public / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(file, public / name)
        (public / "docs/README.md").write_text(pack.fill(SANDBOX / "game_readme.md"), encoding="utf-8")
        return library_id(files)

    def look_at_library(self, renew):
        """A run keeps the library and the tools (sdk/campaign.py) that it began with, or gets those of today with --new-library. The results say from which
        moment it had which ones, and the model reads it in the next message. Call this only while no model runs. New tools can need a newer mod in the
        lane; without it nothing is handed over."""
        if not has_library(self.pack):
            if renew:
                raise SystemExit(f"the recipe index is missing: {self.pack.recipes}")
            return
        public = self.dir / "public"
        have = {name: public / name for name in ("sdk/recipes.py", "sdk/pictures.json", *(f"sdk/generated/{f}" for f in (*RECIPES, *MORE_RECIPES))) if (public / name).exists()}
        old = library_id(have) if "sdk/generated/recipes.jsonl" in have else None
        tools, today = public / "sdk/campaign.py", public_sdk(self.pack)
        other_tools = tools.exists() and tools.read_text(encoding="utf-8") != today
        if old == library_id(library_files(self.pack)) and not (other_tools and old):
            return
        if not renew:
            if old:
                self.say("this run keeps the recipe library and the tools that it began with; --new-library gives it those of today")
            return
        if not self.config["fake"] and (lacks := lacking(lane_dir(self.config["lane"]) / "mods/modbench-0.1.jar", today)):
            # The model would be told of tools that do not work, and only once.
            raise SystemExit(f"the mod in lanes/{self.config['lane']} does not know {', '.join(lacks)}: put the new one there before --new-library (sh mod/build.sh {self.config['lane']})")
        used = self.state.setdefault("library", [])
        if old and not used:  # a run from before this was noted
            used.append({"tick": 0, "tokens": 0, "model_seconds": 0, **old})
        used.append({"tick": (self.state["score"] or {"tick": 0})["tick"], "tokens": self.new_tokens(), "model_seconds": round(self.seconds()),
                     **self.hand_over(self.pack, public), "tools": hashlib.sha256(today.encode()).hexdigest()[:12]})
        tools.write_text(today, encoding="utf-8")
        about = self.pack.folder / "new_library.md"
        self.state["news"] = " ".join(about.read_text(encoding="utf-8").split()) if about.exists() else \
            "The recipe library in /game/sdk changed while the run was stopped; /game/docs/README.md explains it."
        self.say(f"the run has the recipe library {used[-1]['id']} from tick {used[-1]['tick']} on")
        self.save()

    def say(self, text):
        print(time.strftime("%H:%M:%S"), text, flush=True)

    # --- Numbers -----------------------------------------------------------------------------------------------

    def tokens(self):
        """Totals of all finished turns plus what the current turn has shown so far."""
        total = dict(self.state["tokens"])
        for message in self.turn_tokens.values():
            for key in total:
                total[key] += message[key]
        return total

    def new_tokens(self):
        """Tokens that count for the budget: everything but cache reads."""
        t = self.tokens()
        return t["input"] + t["cache_write"] + t["output"]

    def seconds(self):
        """Model time. The monotonic clock stands still while the computer is suspended."""
        return self.state["seconds"] + (time.monotonic() - self.turn_started if self.turn_started else 0)

    def save(self):
        s = self.state
        write_json(self.dir / "state.json", s)
        now = s["score"] or {"done": [], "total": None, "tick": 0, "escaped": False, "finished": False,
                             "escape_check": None}
        write_json(self.dir / "results.json", {
            **self.config, "context": s.get("context"), "status": s["status"], "quests_done": len(now["done"]), "quests_total": now["total"],
            "checkbox_done": len(self.pack.checkboxes.intersection(now["done"])),
            **({"escaped": now["escaped"], "escape_checked": now["escape_check"] is not None, "escape": now.get("escape")}
               if self.pack.milestone else {}),
            **({"chapters_done": len(self.chapters_done()), "chapters_total": len(self.chapters), "chapters": s.get("chapters", [])}
               if self.chapters else {}),
            "finished": now["finished"], "ticks": now["tick"], "tokens": self.tokens(),
            "model_seconds": round(self.seconds()), "turns": s["turns"], "game_actions": self.count_played(),
            "deaths": self.count_deaths(), "code": s.get("code", []), "library": s.get("library", []), "plan_usage": s.get("plan_usage"),
            "quests": s["quests"]})

    def chapters_done(self):
        """The titles of the chapters whose gates are all complete, see quest_dump.py."""
        done = set((self.state["score"] or {"done": []})["done"])
        return [c["title"] for c in self.chapters if done.issuperset(c["gates"])]

    def poll(self, starting=False):
        """Read the score and note new quests with the tick and the tokens spent so far."""
        s = self.state
        now = score(self.server)
        if starting:
            # The server counts from its start: the total goes on from the last value, or from the restored snapshot.
            s["tick_base"] = (s["score"]["tick"] if s["score"] else now["tick"]) - now["tick"]
        now["tick"] += s["tick_base"]
        # A repeatable quest opens again later, so a quest counts from the first time it was seen complete.
        known = [q["id"] for q in s["quests"]]
        new = [q for q in now["done"] if q not in known]
        now["done"] = known + new
        escaped = self.pack.milestone in now["done"] if now["escape_check"] is None else now["escape_check"]
        now.update(escaped=escaped or bool(s["score"] and s["score"]["escaped"]), finished=len(now["done"]) >= now["total"])
        s["score"] = now
        for quest in new:
            s["quests"].append({"id": quest, "tick": now["tick"],
                                "tokens": self.new_tokens(), "output_tokens": self.tokens()["output"],
                                "model_seconds": round(self.seconds())})
            self.say(f"quest {quest} complete ({len(now['done'])} of {now['total']}), tick {now['tick']}")
        seen = s.setdefault("chapters", [])
        for title in self.chapters_done():
            if title not in [c["title"] for c in seen]:
                seen.append({"title": title, "tick": now["tick"], "tokens": self.new_tokens(), "model_seconds": round(self.seconds())})
                self.say(f"chapter complete: {title}")
        self.save()

    def over(self, args):
        """Why the run has to end now, or None."""
        if self.state["score"]["tick"] >= args.max_ticks:
            return "budget: ticks"
        if self.new_tokens() >= args.max_tokens:
            return "budget: tokens"
        if self.seconds() >= args.max_hours * 3600:
            return "budget: hours"
        if (self.dir / "stop").exists():
            return "stopped: the file 'stop' is in the folder of the run"
        free = shutil.disk_usage(self.dir).free / 1e9
        if free < args.min_free_gb:
            return f"stopped: only {free:.1f} GB of disk space left"
        return self.over_week(args) if args.max_weekly is not None else None

    def over_week(self, args):
        used = self.state.get("plan_usage")
        if self.unread is not None and self.unread > 20:
            return "stopped: the claude command does not report the weekly usage"
        if not used or self.week_ends is None:
            return None  # the first answer of the model brings the numbers
        if used["week_ends"] > self.week_ends + 3600:
            return "stopped: a new week of the plan began"
        if used["week"] >= args.max_weekly:
            return f"stopped: weekly usage of the plan at {used['week']} %"
        return None

    def note_usage(self, info):
        """The share of the plan that is used, by everything that uses the account. It comes with the first answer of a
        turn and then whenever a number changes."""
        windows = info.get("unifiedWindows") or {}
        week, hours = windows.get("seven_day") or {}, windows.get("five_hour") or {}
        if week.get("utilization") is None:
            return
        self.unread = None
        self.week_ends = self.week_ends or week.get("resetsAt") or 0
        now = {"week": round(100 * week["utilization"], 1), "week_ends": week.get("resetsAt") or 0,
               "five_hours": round(100 * (hours.get("utilization") or 0), 1), "extra_usage": info.get("overageStatus")}
        if now != self.state.get("plan_usage"):
            self.state["plan_usage"] = now
            with open(self.dir / "usage.jsonl", "a") as f:
                f.write(json.dumps({"time": time.time(), **now, "tokens": self.tokens(),
                                    "model_seconds": round(self.seconds())}) + "\n")

    # --- The game ----------------------------------------------------------------------------------------------

    def start_game(self, slot=None):
        self.server, self.world = make_server(self.config, self.state["world"])
        self.server.slot = slot
        if not self.config["fake"]:
            self.edit_config()
        self.say("starting the game (it waits while three other servers run)")
        try:
            self.server.start()
        except (RuntimeError, OSError) as e:
            raise GameDown(f"start: {e}") from e
        self.game_started = time.monotonic()
        token = open_campaign(self.server)
        file = self.private / "game.json"
        with open(os.open(file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            json.dump({"port": self.server.port, "token": token}, f)
        if not self.config["fake"]:
            missing = missing_verbs(self.server, token, self.dir / "public" / "sdk" / "campaign.py")
            self.config["missing_verbs"] = missing
            if missing:
                self.say(f"WARNING: sdk/campaign.py has actions that this mod does not know: {', '.join(missing)}")
            for part, reason in admin(self.server, "campaign_parts")["failed"].items():
                self.say(f"WARNING: the part {part} of our mod does not fit the pack: {reason}"[:500])
        self.poll(starting=True)
        if not self.config["fake"]:
            # For the user, see docs/recording.md. A run goes on without it, for example with the older mod of an old run.
            try:
                self.server.admin("campaign_record", name=PLAYER, on=True, folder=str((self.dir / "recording").resolve()),
                                  tick_base=self.state["tick_base"])
            except (RuntimeError, OSError) as e:
                self.say(f"WARNING: this run is not recorded: {e}"[:300])
        self.say(f"game ready, tick {self.state['score']['tick']}")

    def edit_config(self):
        """Settings of the pack that only cost time, space or safety here. Before each start, so a run that goes on gets later ones too.
        Compact Claustrophobia logs every command that WorldPrimer runs, six lines twice a second: 50 to 120 MB an hour. Divine Journey 2 makes a
        copy of the world of its own every half hour and stops saving meanwhile, which could spoil one of our snapshots."""
        for change in self.pack.config_edits:
            file = lane_dir(self.config["lane"]) / change["file"]
            text = file.read_text(encoding="utf-8")
            if change["old"] in text:
                file.write_text(text.replace(change["old"], change["new"]), encoding="utf-8")

    def stop_game(self):
        """A normal stop saves the world."""
        server, self.server = self.server, None
        if server and (self.config["fake"] or hasattr(server, "proc")):
            try:
                server.stop()
            except (subprocess.TimeoutExpired, OSError, RuntimeError, AttributeError, ValueError, http.client.HTTPException) as e:
                # It hangs, or it never got ready and has no token yet. A termination signal also saves the world.
                self.say(f"the game does not stop when asked ({type(e).__name__}), ending it")
                server.proc.terminate()
                with contextlib.suppress(subprocess.TimeoutExpired):
                    server.proc.wait(120)
                server.slot.release()  # or the next start waits for a place that this process holds itself

    def renew_game(self, args):
        """Start the server again now and then: a Java process that runs for days is a risk. The relay waits meanwhile."""
        if time.monotonic() - self.game_started < args.restart_hours * 3600:
            return
        self.say("planned restart of the game")
        with open(self.private / "game.lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            # Keep the place among the running servers, or another lane takes it.
            slot, self.server.slot = self.server.slot, types.SimpleNamespace(release=lambda: None)
            self.stop_game()
            self.start_game(slot)

    def make_viewer(self, args, last=False):
        """The page for the user (docs/recording.md), by a slow process of its own with at most 4 GB of memory."""
        running = self.viewer and self.viewer.poll() is None
        due = args.viewer_minutes and time.monotonic() - self.viewer_started >= args.viewer_minutes * 60
        if self.config["fake"] or not last and (running or not due):
            return
        with contextlib.suppress(OSError, subprocess.TimeoutExpired):
            if running:
                self.viewer.wait(900)
            self.viewer_started = time.monotonic()
            with open(self.private / "viewer.log", "a") as log:
                self.viewer = subprocess.Popen(
                    ["nice", "-n", "19", "ionice", "-c", "3", "prlimit", "--as=4000000000", sys.executable,
                     str(ROOT / "harness" / "make_viewer.py"), self.dir.name], stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                    start_new_session=True)
            if last:
                self.viewer.wait(900)

    def snapshot(self, args, force=False):
        """Copy the saved world while the relay is held, so that no action falls into the copy."""
        s = self.state
        quests, seconds = s["last_snapshot"]
        done = len(s["score"]["done"])
        if not force and done - quests < args.snapshot_quests and self.seconds() - seconds < args.snapshot_minutes * 60:
            return
        name = f"{len(s['snapshots']):03d}-tick{s['score']['tick']}"
        target = self.dir / "snapshots" / name
        before = target.with_name(s["snapshots"][-1]["name"]) if s["snapshots"] else None
        with open(self.private / "game.lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                if self.server:
                    save_game(self.server)
                shutil.copytree(self.world, target, copy_function=lambda a, b: self.copy_or_link(a, b, before))
                s["snapshots"].append({"name": name, "quests": done})
                self.say(f"snapshot {name}")
            except (RuntimeError, OSError) as e:
                self.say(f"no snapshot: {type(e).__name__} {e}"[:300])
                shutil.rmtree(target, ignore_errors=True)
        s["last_snapshot"] = [done, self.seconds()]
        self.save()

    def copy_or_link(self, source, target, before):
        """A file that did not change since the snapshot before takes no place again. Nothing writes to a snapshot."""
        old = before and before / pathlib.Path(source).relative_to(self.world)
        if old and old.is_file() and filecmp.cmp(source, old, shallow=False):
            os.link(old, target)
        else:
            shutil.copy2(source, target)

    def restore(self, name):
        """Go on from a snapshot, in a new world folder."""
        source = self.dir / "snapshots" / name
        del self.state["quests"][next(x["quests"] for x in self.state["snapshots"] if x["name"] == name):]
        tick = int(name.split("tick")[1])
        self.state["score"].update(escaped=False, tick=tick, done=[q["id"] for q in self.state["quests"]])
        self.state["chapters"] = [c for c in self.state.get("chapters", []) if c["title"] in self.chapters_done()]
        for x in self.state.get("library", []):  # the files of the player do not go back
            x["tick"] = min(x["tick"], tick)
        world = f"{self.state['world'].split('.r')[0]}.r{int(time.time())}"
        shutil.copytree(source, make_server(self.config, world)[1])
        self.state.update(world=world, note=f"The game was set back to an earlier state, tick {name.split('tick')[1]}.")

    # --- The model ---------------------------------------------------------------------------------------------

    def command(self):
        c = self.config
        cmd = ["setpriv", "--pdeathsig", "TERM", "claude", "-p", "--model", c["model"], "--restricted", "--tools", "",
               "--strict-mcp-config", "--mcp-config", str(self.private / "mcp.json"),
               "--allowedTools", ",".join(f"mcp__game__{t}" for t in TOOLS), "--setting-sources", "",
               "--disable-slash-commands", "--output-format", "stream-json", "--verbose",
               "--include-partial-messages",
               "--settings", '{"showThinkingSummaries": true}',  # or the transcript has empty thoughts
               "--system-prompt-file", str(self.dir / "prompt.md")]
        if c["effort"]:
            cmd += ["--effort", c["effort"]]
        return cmd + (["--resume", self.state["session"]] if self.state["session"] else [])

    def message(self, args):
        s, now = self.state, self.state["score"]
        budget = (f"Budget left: {max(0, args.max_ticks - now['tick'])} game ticks and "
                  f"{max(0, args.max_tokens - self.new_tokens())} tokens.")
        note = f"{s.pop('note', '')} {s.get('news', '')}".strip()  # the news stay until the model has answered, see turn()
        if not s["session"] and not s["turns"]:
            return f"The game is ready. {budget} Begin."
        escaped = f"Escaped: {'yes' if now['escaped'] else 'no'}. " if self.pack.milestone else ""
        if self.chapters:
            escaped = f"Chapters complete: {len(self.chapters_done())} of {len(self.chapters)}. "
        return (f"{note} The run is not over. Quests complete: {len(now['done'])} of {now['total']}. "
                f"{escaped}Game tick: {now['tick']}. {budget} Go on.").strip()

    def turn(self, args):
        """One turn of the model. Returns (how it ended, detail)."""
        write_json(self.private / "mcp.json", {"mcpServers": {"game": {
            "command": "setpriv", "args": ["--pdeathsig", "KILL", sys.executable, str(SANDBOX / "mcp_server.py"),
                                           str(self.dir), *self.pack.packages]}}})
        env = {k: os.environ[k] for k in PASSED_ENV if k in os.environ} | MODEL_ENV
        env["CLAUDE_CODE_AUTO_COMPACT_WINDOW"] = str(max(100_000, args.context))  # less is not accepted
        if args.context < 100_000:
            env["CLAUDE_AUTOCOMPACT_PCT_OVERRIDE"] = str(max(1, args.context // 1000))
        if args.context > 200_000:  # else a long conversation is summarized earlier after a wait, such as one for the usage limit
            env["CLAUDE_CODE_IDLE_COMPACT_MIN_TOKENS"] = str(args.context)
        message = self.message(args)
        cwd = CWD / self.config["run"]
        cwd.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.turn_tokens, self.turn_started, self.unread = {}, time.monotonic(), 0
        limit, result, error, outcome, heard = None, None, None, None, time.monotonic()
        with open(self.private / "claude.log", "ab") as errors, \
                open(self.dir / "transcript.jsonl", "a", encoding="utf-8") as transcript:
            proc = subprocess.Popen(self.command(), cwd=cwd, env=env, stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, stderr=errors, text=True, encoding="utf-8",
                                    start_new_session=True)
            try:
                transcript.write(json.dumps({"type": "runner", "time": time.time(), "message": message}) + "\n")
                with proc.stdin as pipe:
                    pipe.write(message)
                for event in events(proc):
                    if event is not None:
                        heard = time.monotonic()
                    if event and event.get("type") == "stream_event":
                        self.count_partial(event["event"])  # too many to keep; the whole messages follow
                    elif event is None:  # nothing new for some seconds
                        outcome = ("over", None) if self.over(args) else None
                        if time.monotonic() - heard > SILENCE:
                            outcome = ("error", "no sign of life from the claude command")
                    else:
                        transcript.write(json.dumps({"received": time.time(), **event}) + "\n")
                        transcript.flush()
                        kind = event.get("type")
                        if kind in ("assistant", "user") and not event.get("error"):
                            self.state.pop("news", None)  # the model has read the message
                        if kind == "system" and event.get("subtype") == "init":
                            self.check_init(event)
                        elif kind == "assistant":
                            error = event.get("error") or error
                        elif kind == "user":  # a tool result: the game may have changed
                            self.poll()
                            if self.unread is not None:
                                self.unread += 1
                            if self.state["score"]["finished"]:
                                outcome = ("finished", None)
                            elif self.over(args):
                                outcome = ("over", None)
                            else:
                                self.snapshot(args)
                                self.renew_game(args)
                                self.make_viewer(args)
                        elif kind == "rate_limit_event":
                            info = event.get("rate_limit_info", {})
                            self.note_usage(info)
                            if info.get("status") == "rejected":
                                limit = info
                            if not args.allow_overage and self.paid_next(info):
                                limit, outcome = info, ("limit", info.get("resetsAt"))
                            elif self.over(args):
                                outcome = ("over", None)
                        elif kind == "result":
                            result = event
                    if outcome:
                        break
            finally:
                end_process(proc, finished=result is not None)
                self.close_turn(result)
                if result is None:
                    self.state["note"] = ("You were interrupted. If a program of yours was running, it was stopped, and "
                                          "part of its actions may have happened.")
        if outcome:
            return outcome
        if result and not result.get("is_error"):
            return "ended", None
        text = str((result or {}).get("result") or (result or {}).get("errors") or f"exit code {proc.returncode}")
        if ((result or {}).get("api_error_status") or 0) >= 500:
            text = f"API Error: {result['api_error_status']} {text}"
        if limit or error == "rate_limit" or (result or {}).get("api_error_status") == 429:
            if args.max_weekly is not None and str((limit or {}).get("rateLimitType")).startswith("seven_day"):
                return "weekly limit", None
            return "limit", (limit or {}).get("resetsAt")
        return ("fatal" if error in ("authentication_failed", "billing_error", "account_on_hold", "model_not_found",
                                     "oauth_org_not_allowed") else "error"), text[:500]

    @staticmethod
    def paid_next(info):
        """Paid extra usage has begun, or it is switched on and the included usage is almost gone."""
        hours = (info.get("unifiedWindows") or {}).get("five_hour") or {}
        return info.get("isUsingOverage") or (
            str(info.get("overageStatus")).startswith("allowed") and (hours.get("utilization") or 0) >= 0.97)

    def check_init(self, event):
        """Refuse to go on if the model has any tool that is not ours."""
        self.state["session"] = event["session_id"]
        tools = sorted(event.get("tools", []))
        if tools != sorted(f"mcp__game__{t}" for t in TOOLS):
            raise SystemExit(f"unexpected tools, the run is stopped: {tools}")
        self.save()

    def count_partial(self, event):
        """Only the raw stream has the real output count of a message, in its last delta."""
        if event["type"] == "message_start":
            self.message_id = event["message"]["id"]
            self.turn_tokens[self.message_id] = usage(event["message"]["usage"])
        elif event["type"] == "message_delta" and event.get("usage"):
            self.turn_tokens[self.message_id]["output"] = event["usage"]["output_tokens"]

    def close_turn(self, result):
        """The totals of the result event, when there is one, replace the sum over messages."""
        total = usage((result or {}).get("usage") or {})
        if total["output"]:
            self.turn_tokens = {"all": total}
        self.state["tokens"], self.turn_tokens = self.tokens(), {}
        self.state["seconds"], self.turn_started = self.seconds(), None
        self.state["turns"] += 1

    # --- The whole run -----------------------------------------------------------------------------------------

    def play(self, args):
        s, errors, crashes, crashed_at = self.state, 0, 0, 0
        first_error = 0.0
        while True:
            try:
                if self.server is None:
                    self.start_game()
                if s["score"]["finished"]:
                    return "finished"
                if self.over(args):
                    return self.over(args)
                s["status"] = "running"
                outcome, detail = self.turn(args)
                self.poll()
            except GameDown as e:
                # Only faults without real progress between them count together.
                actions = self.count_played()
                crashes = crashes + 1 if actions < crashed_at + 100 else 1
                crashed_at = actions
                self.say(f"the game server is gone ({e})")
                with contextlib.suppress(OSError):
                    self.stop_game()
                if crashes > 3:
                    return "game server failed"
                s["note"] = "The game server had a fault and was restarted. Its state can be older than you remember."
                continue
            self.say(f"turn {s['turns']} ended: {outcome} {detail or ''}")
            played, self.played = self.played, self.count_played()
            errors = errors + 1 if outcome in ("error", "fatal") else 0
            if errors == 1:
                first_error = time.monotonic()
            if outcome == "ended":
                s["idle_turns"] = 0 if self.played > played else s["idle_turns"] + 1
                if s["idle_turns"] >= args.idle_turns:
                    return "gave up"
            elif outcome == "weekly limit":
                return "stopped: the weekly limit of the plan is reached"
            elif errors:
                # The network can be away for hours, for example after the laptop was suspended. Other errors do not heal.
                patient = OUTAGE.search(detail or "") and time.monotonic() - first_error < PATIENCE
                if errors >= (MAX_FATAL if outcome == "fatal" else MAX_ERRORS) and not patient:
                    return f"model error: {detail}"
                if errors >= 3 and LOST_SESSION.search(detail or ""):
                    s["session"], errors = None, 0
                    s["note"] = "Your earlier conversation is lost. Your notes and programs are still in /work."
                    self.say("the conversation cannot go on, a new one starts")
                if not self.pause(args, time.time() + min(RETRY_MOST, RETRY * 2 ** errors)):
                    continue
            elif outcome == "limit":
                self.stop_game()  # saves
                self.snapshot(args, force=True)
                until = (detail or time.time() + LIMIT_WAIT) + 60
                s["status"], s["resets_at"] = "waiting for the usage limit", until
                self.save()
                if args.stop_on_limit:
                    return "usage limit"
                self.make_viewer(args)
                self.say("usage limit, waiting until " + time.strftime("%d %b %H:%M", time.localtime(until)))
                self.pause(args, until)
            self.save()

    def pause(self, args, until):
        """Wait for a clock time. False when the run has to end before."""
        while time.time() < until:
            if self.over(args):
                return False
            time.sleep(min(30, max(0.1, until - time.time())))
        return True

    def execute(self, args):
        with open(self.private / "runner.lock", "a") as lock, \
                open(LANES / f"{self.config['lane']}.runner.lock", "a") as lane_lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                if not self.config["fake"]:
                    fcntl.flock(lane_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise SystemExit("another runner uses this run or its lane") from None
            if getattr(args, "snapshot", None):
                self.restore(args.snapshot)
            if args.command == "resume":
                self.look_at_library(args.new_library)
            status = "interrupted"
            awake = args.keep_awake and subprocess.Popen(
                ["setpriv", "--pdeathsig", "TERM", "systemd-inhibit", "--what=idle:sleep", "--who=modpack-bench",
                 f"--why=run {self.dir.name}", "sleep", "infinity"], stdin=subprocess.DEVNULL)
            try:
                status = self.play(args)
            except KeyboardInterrupt:
                pass
            finally:
                self.state["status"] = status
                self.played = self.count_played()
                if self.server and self.state["score"]:
                    with contextlib.suppress(GameDown, RuntimeError):
                        self.poll()  # what was played since the last look
                self.save()
                self.stop_game()
                if not (self.dir / "stop").exists():  # who pauses a run waits for its end, and the 3D page takes a quarter of an hour; the last hourly one stays
                    self.make_viewer(args, last=True)
                if awake:
                    awake.terminate()
                self.say(f"{status}. Results: {self.dir / 'results.json'} and {write_report(self.dir)}")
                if status != "finished":
                    self.say(f"go on with: python3 harness/campaign.py resume {self.dir.name}")


# --- Helpers ------------------------------------------------------------------------------------------------------

def usage(u):
    return {"input": u.get("input_tokens") or 0, "cache_write": u.get("cache_creation_input_tokens") or 0,
            "cache_read": u.get("cache_read_input_tokens") or 0, "output": u.get("output_tokens") or 0}


def write_json(path, value):
    new = path.with_suffix(".new")
    new.write_text(json.dumps(value, indent=1) + "\n")
    os.replace(new, path)


def events(proc):
    """The JSON events of the model process, and None whenever five seconds pass without one."""
    lines = queue.Queue()

    def read():
        with proc.stdout as pipe:
            for line in pipe:
                lines.put(line)
        lines.put(None)

    threading.Thread(target=read, daemon=True).start()
    while True:
        try:
            line = lines.get(timeout=5)
        except queue.Empty:
            yield None
            continue
        if line is None:
            return
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            yield event


def end_process(proc, finished):
    """Wait for the model process if its turn is finished, else ask it to stop, and then insist. Its MCP server and
    sandbox end with it."""
    for sig in (None, signal.SIGINT, signal.SIGTERM, signal.SIGKILL):
        if proc.poll() is None and (sig or finished):
            if sig:
                proc.send_signal(sig)
            with contextlib.suppress(subprocess.TimeoutExpired):
                proc.wait(20)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    new, resume = commands.add_parser("new"), commands.add_parser("resume")
    new.add_argument("--model", required=True)
    new.add_argument("--effort", help="as in pack.json by default")
    new.add_argument("--name")
    new.add_argument("--pack", default=DEFAULT, help="a folder of packs/")
    new.add_argument("--lane", default="run")
    new.add_argument("--base-world", help="a world of the server folder; the one of the pack by default")
    new.add_argument("--public", action="append", default=[], help="another file for /game/docs")
    new.add_argument("--extra-prompt", help="a file added to the prompt, for tests")
    new.add_argument("--fake", action="store_true", help="use tests/campaign/fake_game.py instead of Minecraft")
    resume.add_argument("run")
    resume.add_argument("--snapshot", help="set the game back to this snapshot first")
    resume.add_argument("--new-library", action="store_true", help="give the run the recipe library of today; else it keeps the one it began with")
    for p in (new, resume):
        p.add_argument("--max-ticks", type=int, default=20_000_000)
        p.add_argument("--max-tokens", type=int, default=20_000_000, help="all tokens except cache reads")
        p.add_argument("--max-hours", type=float, default=100, help="hours of model time, without waiting for limits")
        p.add_argument("--idle-turns", type=int, default=3, help="turns without a game action before the run ends")
        p.add_argument("--snapshot-quests", type=int, default=10)
        p.add_argument("--snapshot-minutes", type=float, default=60)
        p.add_argument("--max-weekly", type=float, metavar="PERCENT",
                       help="end when the plan's weekly usage, by everything on the account, reaches this")
        p.add_argument("--context", type=int,
                       help="tokens of conversation before it is summarized, else as in pack.json; more costs more in every call")
        p.add_argument("--min-free-gb", type=float, default=10, help="end when the disk has less free space")
        p.add_argument("--restart-hours", type=float, default=6, help="start the game server again after so many hours")
        p.add_argument("--keep-awake", action="store_true", help="the computer does not go to sleep by itself meanwhile")
        p.add_argument("--viewer-minutes", type=float, default=60, help="how often viewer.html is made; 0: only at the end. It takes longer with every hour of play")
        p.add_argument("--stop-on-limit", action="store_true", help="end at the usage limit instead of waiting")
        p.add_argument("--allow-overage", action="store_true", help="go on with paid extra usage after the limit")
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    LANES.mkdir(exist_ok=True)
    run = Run.create(args) if args.command == "new" else Run(RUNS / args.run)
    args.context = run.state["context"] = args.context or run.pack.context
    if (version := code_version()) not in run.state.setdefault("code", []):
        run.state["code"].append(version)  # a run can go on with a newer harness
    run.execute(args)


if __name__ == "__main__":
    main()
