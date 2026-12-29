"""start_dj2.py [--model MODEL] [--weekly PERCENT] [--name NAME] [more options of campaign.py]: every check, and only if all pass the long run of Divine Journey 2.

For a person in a terminal of their own, after setup_dj2.py. The checks take about 25 minutes and use no model; keep the terminal open until it says
that the run plays. The run then goes on without the terminal. --checks-only ends before the run, --skip-checks starts it at once.

    python3 harness/start_dj2.py --resume dj2-sonnet-1     # go on with a run that was stopped; only the computer is checked
"""
import argparse
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
PACK, MODEL = "divine-journey-2", "claude-opus-5-6"
CHECKS = ("test_sandbox.py", "test_runner.py", "test_pack.py", "test_run_dj2.py")
MEMORY_GB, DISK_GB = 8, 25
LIMITS = ("--max-tokens", "150000000", "--max-ticks", "100000000", "--max-hours", "150", "--snapshot-quests", "10", "--snapshot-minutes", "60",
          "--min-free-gb", "10", "--restart-hours", "6", "--viewer-minutes", "0", "--keep-awake")


def computer() -> list[str]:
    """What is wrong with the computer before anything starts."""
    wrong = []
    free = int(next(x for x in pathlib.Path("/proc/meminfo").read_text().splitlines() if x.startswith("MemAvailable")).split()[1]) / 1e6
    disk = shutil.disk_usage(ROOT).free / 1e9
    print(f"  {free:.1f} GB of memory and {disk:.0f} GB of disk are free")
    if free < MEMORY_GB:
        wrong.append(f"less than {MEMORY_GB} GB of memory is free: close programs")
    if disk < DISK_GB:
        wrong.append(f"less than {DISK_GB} GB of disk is free")
    mains = [p for p in pathlib.Path("/sys/class/power_supply").glob("*/online") if (p.parent / "type").read_text().strip() == "Mains"]
    if mains and not any(p.read_text().strip() == "1" for p in mains):
        wrong.append("the charger is not plugged in")
    server = ROOT / "server-dj2/server"
    if not (server / "world-base").exists() or not (ROOT / "packs" / PACK / "generated/recipes.jsonl").exists():
        wrong.append("the game is not set up: python3 harness/setup_dj2.py")
    sys.path.insert(0, str(ROOT / "sandbox"))
    from box import package_folder
    for name in json.loads((ROOT / "packs" / PACK / "pack.json").read_text())["packages"]:
        if not package_folder(name).exists():
            wrong.append(f"{name} is missing for the sandbox: python3 harness/fetch_packages.py {name}")
    if not shutil.which("claude"):
        wrong.append("the claude command is missing")
    else:
        login = subprocess.run(["claude", "auth", "status"], capture_output=True, text=True).stdout
        if '"loggedIn": false' in login:
            wrong.append("claude is not logged in: start it once and use /login")
    return wrong


def tests() -> list[str]:
    failed = []
    for name in CHECKS:
        log = RESULTS / f"check-{name.removesuffix('.py')}.log"
        began = time.time()
        with log.open("w") as out:
            code = subprocess.run([sys.executable, "-u", f"tests/campaign/{name}"], cwd=ROOT, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL).returncode
        print(f"  {'ok  ' if code == 0 else 'FAIL'} {name}, {time.time() - began:.0f} s{'' if code == 0 else ', see ' + str(log)}", flush=True)
        if code:
            failed.append(name)
    return failed


def clear_stop(folder: pathlib.Path) -> None:
    """The file "stop" ended the run and would end it again. It is kept under another name."""
    stop = folder / "stop"
    if stop.exists():
        stop.rename(folder / f"stop-{int(stop.stat().st_mtime)}")


def start(name: str, which: list[str], weekly: float, more: list[str]) -> None:
    """which: the words for campaign.py that make the run or go on with it."""
    log = RESULTS / f"{name}.log"
    command = [sys.executable, "-u", "harness/campaign.py", *which, "--max-weekly", str(weekly), *LIMITS, *more]
    actions = RESULTS / "runs" / name / "game.jsonl"
    before = actions.stat().st_size if actions.exists() else 0
    print("$", *command, flush=True)
    with log.open("a") as out:
        runner = subprocess.Popen(command, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
    until = time.time() + 1200
    while time.time() < until:
        if runner.poll() is not None:
            sys.exit("the run ended at once:\n" + log.read_text()[-1500:])
        if actions.exists() and actions.stat().st_size > before:
            print(f"THE RUN PLAYS. This terminal is not needed any more.\n  look at it:  python3 harness/watch.py {name}\n  end it:      touch results/runs/{name}/stop")
            return
        time.sleep(5)
    print(f"no action of the model after 20 minutes, see {log}")


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--weekly", type=float, default=80, help="the run ends when the weekly usage of the whole account reaches this")
    a.add_argument("--model", default=MODEL)
    a.add_argument("--name", help="dj2-FAMILY-1 by default, for example dj2-opus-1")
    a.add_argument("--resume", metavar="RUN", help="go on with this run, with the model and effort that it has")
    a.add_argument("--checks-only", action="store_true")
    a.add_argument("--skip-checks", action="store_true")
    a, more = a.parse_known_args()
    a.name = a.resume or a.name or f"dj2-{a.model.removeprefix('claude-').split('-')[0]}-1"
    RESULTS.mkdir(exist_ok=True)
    folder = RESULTS / "runs" / a.name
    if a.resume and not (folder / "state.json").exists():
        sys.exit(f"there is no run {a.name}")
    if folder.exists() and not a.resume and not a.checks_only:
        sys.exit(f"the run {a.name} exists; go on with --resume {a.name}, or give another --name")
    if "CLAUDECODE" in os.environ and not a.checks_only:
        sys.exit("the long run needs a terminal of its own, not one of a Claude session; here only --checks-only")
    print("The computer", flush=True)
    wrong = computer()
    if not wrong and not a.skip_checks and not a.resume:
        print("The checks, about 25 minutes", flush=True)
        wrong = [f"{name} failed" for name in tests()]
    if wrong:
        sys.exit("NOT STARTED:\n  " + "\n  ".join(wrong))
    if a.checks_only:
        print("ALL CHECKS PASSED")
        return
    if a.resume:
        clear_stop(folder)
        start(a.name, ["resume", a.name], a.weekly, more)
    else:
        start(a.name, ["new", "--pack", PACK, "--lane", "dj2-run", "--model", a.model, "--name", a.name], a.weekly, more)


if __name__ == "__main__":
    main()
