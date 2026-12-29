"""Start the replay client for one job and wait until it has closed itself.

The client is an instance of Prism Launcher with the helper mod of client/src, one for each pack (cameras.json, instance.py). It opens
with the account that is signed in there, only to watch recordings: it never joins a server. A job is described in
client/src/benchfilm/Director.java. Needs a screen (that of the signed-in desktop is found over SSH too) and free memory, "need_mb" of cameras.json.
"""
import fcntl
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
INSTANCES = pathlib.Path.home() / ".var/app/org.prismlauncher.PrismLauncher/data/PrismLauncher/instances"
APP = "org.prismlauncher.PrismLauncher"
CAMERAS = json.loads(pathlib.Path(__file__).with_name("cameras.json").read_text(encoding="utf-8"))
FIRST = "compact-claustrophobia"


def use(pack):
    """Choose the camera: that of this pack. NAME, GAME and NEED_MB are read from this module each time, so do not import them by name."""
    global NAME, GAME, NEED_MB
    if pack not in CAMERAS or not (INSTANCES / CAMERAS[pack]["instance"]).is_dir():
        sys.exit(f"no camera for {pack}: see client/instance.py")
    NAME, NEED_MB = CAMERAS[pack]["instance"], CAMERAS[pack]["need_mb"]
    GAME = INSTANCES / NAME / "minecraft"


def pack_of(run):
    """The pack of a run's folder, also of its recording folder. The first pack when nothing tells."""
    for folder in (pathlib.Path(run), pathlib.Path(run).parent):
        try:
            return json.loads((folder / "results.json").read_text(encoding="utf-8")).get("pack", FIRST)
        except (OSError, ValueError):
            pass
    return FIRST


NAME, NEED_MB = CAMERAS[FIRST]["instance"], CAMERAS[FIRST]["need_mb"]
GAME = INSTANCES / NAME / "minecraft"


def free_mb():
    for line in open("/proc/meminfo"):
        if line.startswith("MemAvailable"):
            return int(line.split()[1]) // 1024


def screen():
    """The environment with the screen of the desktop. A shell over SSH does not have it, but the user's systemd does. None without one."""
    env = dict(os.environ)
    if not env.get("DISPLAY"):
        told = subprocess.run(["systemctl", "--user", "show-environment"], capture_output=True, text=True).stdout
        for line in told.splitlines():
            name, _, value = line.partition("=")
            if name in ("DISPLAY", "XAUTHORITY", "WAYLAND_DISPLAY", "XDG_SESSION_TYPE", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS"):
                env[name] = value
    return env if env.get("DISPLAY") else None


def command():
    """How the client is started. On the NVIDIA chip if there is one that Flatpak can use: a laptop takes its slower chip else, and films slower
    than the run plays. CAMERA_GPU=default leaves the choice to the desktop."""
    more, driver = [], pathlib.Path("/sys/module/nvidia/version")
    if driver.exists() and os.environ.get("CAMERA_GPU") != "default":
        library = "org.freedesktop.Platform.GL.nvidia-" + driver.read_text().strip().replace(".", "-")
        if library in subprocess.run(["flatpak", "list", "--columns=application"], capture_output=True, text=True).stdout.split():
            more = ["--env=__NV_PRIME_RENDER_OFFLOAD=1", "--env=__GLX_VENDOR_LIBRARY_NAME=nvidia"]
    return ["flatpak", "run", *more, APP, "--launch", NAME]


def ready():
    """Why the client cannot start now, or None."""
    if APP in subprocess.run(["flatpak", "ps", "--columns=application"], capture_output=True, text=True).stdout:
        return "Prism Launcher is open"
    if free_mb() < NEED_MB:
        return f"only {free_mb()} MB of memory are free"


def play(segment, out, stills=(), film=None, back=None, limit=900, patience=3600, windows=None, inputs=()):
    """Show SEGMENT (a .mcpr file); the pictures go to GAME/film/OUT, which is returned. LIMIT is in seconds."""
    if not (env := screen()):
        sys.exit("no screen: sign in on the desktop first, or set DISPLAY")
    folder = GAME / "film" / out
    folder.mkdir(parents=True, exist_ok=True)
    with open(ROOT / "client/client.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        until = time.time() + patience
        while (why := ready()) and time.time() < until:
            print(f"waiting: {why}", flush=True)
            time.sleep(30)
        if why:
            sys.exit(f"gave up: {why}")
        copy = GAME / "replay_recordings" / f"{out}.mcpr"
        shutil.copy(segment, copy)
        job = {"limit_seconds": limit, "replay": f"replay_recordings/{copy.name}", "out": f"film/{out}", "stills": list(stills)}
        if film:
            job["film"] = film
        if back is not None:
            job["back"] = back
        if windows is not None:  # [[from ms, to ms, "own" or "block"]]
            job["windows"], job["inputs"] = windows, list(inputs)  # inputs: harness/windows.py
        (GAME / "film.json").write_text(json.dumps(job))
        log = folder / "log.txt"
        before = log.stat().st_size if log.exists() else 0
        subprocess.run(command(), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if (GAME / "film.json").exists():
            (GAME / "film.json").rename(GAME / "film-unused.json")
            sys.exit("the game did not read its job; start the instance by hand once to see why")
    told = log.read_text()[before:] if log.exists() else ""
    if "the game closes" not in told or "failed" in told.lower():
        print(told)
        sys.exit("the client did not finish its job, see client/log.py")
    return folder, told
