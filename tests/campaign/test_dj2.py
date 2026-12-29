"""The mods of Divine Journey 2, one mechanic after the other.

    python3 tests/campaign/test_dj2.py --attach WORLD [--only NAME ...] [--lane dj2]

Every dj2_NAME.py has a list ALL of functions, and each gets its own Stage (dj2.py). Without --attach the test starts a server with a new world.
"""
import argparse
import importlib
import pathlib
import sys
import time
import traceback

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from dj2 import Stage, failures  # noqa: E402
from server import Server, copy_world  # noqa: E402

FILES = sorted(p.stem[4:] for p in pathlib.Path(__file__).parent.glob("dj2_*.py"))


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--lane", default="dj2")
    a.add_argument("--attach", metavar="WORLD")
    a.add_argument("--only", nargs="*", default=[], help="files or functions")
    a = a.parse_args()
    if a.attach:
        s = Server.attach(a.attach, lane=a.lane)
    else:
        world = f"test-dj2-{int(time.time())}"
        copy_world("world-base", world, a.lane)
        s = Server(world, lane=a.lane, max_seconds=7200).start()
    try:
        number = 0
        for name in FILES:
            for test in importlib.import_module("dj2_" + name).ALL:
                number += 1
                if a.only and not {name, test.__name__} & set(a.only):
                    continue
                print(f"{name}: {test.__name__}", flush=True)
                try:
                    test(Stage(s, number))
                except Exception as e:
                    traceback.print_exc()
                    failures.append(f"{name}.{test.__name__}: {type(e).__name__}: {e}")
    finally:
        if not a.attach:
            s.stop()
    print("ALL OK" if not failures else f"{len(failures)} FAILED:\n  " + "\n  ".join(failures))
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
