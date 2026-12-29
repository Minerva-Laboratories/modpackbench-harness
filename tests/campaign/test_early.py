"""The first chapter played for real: nothing is given, only agent verbs, NORMAL difficulty.

    python3 tests/campaign/test_early.py [--lane early] [--from STAGE] [--to STAGE] [--attach WORLD]

Without --from it starts in world-base (about 10 minutes of play plus the start of the server). With --from it goes on
from the newest saved world of the stage before, see route_early.py. One line per quest, exit code 1 on a failure.
"""
import argparse
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "sdk"), str(ROOT / "harness"), str(ROOT / "tests" / "campaign")]
from lane import lane_dir  # noqa: E402
from route_early import done_quests, latest, play  # noqa: E402
from route_stages import STAGES  # noqa: E402
from server import Server, copy_world  # noqa: E402

# The quests that have to be complete after each stage.
QUESTS = {
    "hands": [142, 68, 159, 13, 20, 32],
    "wood": [9, 29, 154, 137, 8, 25, 22, 28, 21],
    "workshop": [77, 27, 12],
    "fields": [72, 30, 71, 78, 53],
    "mesh": [70, 69],
    "iron": [17, 33],
    "goods": [205, 26, 16, 207, 141, 158],
    "dirt": [],
    "water": [19, 18, 48, 218, 100],
    "cane": [176, 31, 127, 99],
    "stench": [43, 42, 67, 80, 89],
    "metals": [15, 14],
    "boxes": [49, 151, 152, 88, 136, 86],
    "modularium": [],
    "parts": [24, 23],
    "clear": [],
    "compactor": [11, 75],
    "machine": [10, 184, 149],
    "glitch": [140, 91, 135],
}


def run(server, stages, notes, lane):
    failures = 0
    for stage in stages:
        ok = play(server, [stage], notes, lane, keep=False)
        done = done_quests(server)
        for quest in QUESTS[stage]:
            print(f"{'ok  ' if quest in done else 'FAIL'} Q{quest} is complete after the stage {stage}", flush=True)
            failures += quest not in done
        if not ok:
            return failures + 1
    return failures


def main():
    names = list(STAGES)
    parser = argparse.ArgumentParser()
    parser.add_argument("--lane", default="early")
    parser.add_argument("--from", dest="first", choices=names, default=names[0])
    parser.add_argument("--to", dest="last", choices=names, default=names[-1])
    parser.add_argument("--attach", help="world of a running server, started from the stage before --from")
    args = parser.parse_args()
    first = names.index(args.first)
    stages = names[first:names.index(args.last) + 1]
    base = latest(names[first - 1], args.lane) if first else "world-base"
    if base is None:
        sys.exit(f"no saved world of the stage {names[first - 1]}")
    path = lane_dir(args.lane) / base / "route.json"
    notes = json.loads(path.read_text()) if path.exists() else {}
    if args.attach:
        failures = run(Server.attach(args.attach, lane=args.lane), stages, notes, args.lane)
    else:
        world = f"test-early-{int(time.time())}"
        copy_world(base, world, args.lane)
        with Server(world, lane=args.lane, max_seconds=5400, idle_seconds=600) as server:
            failures = run(server, stages, notes, args.lane)
    print("ALL OK" if not failures else f"{failures} FAILED")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
