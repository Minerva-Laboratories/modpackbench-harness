"""How a game server behaves over many hours of play: memory, speed, size of the world, the recording and the logs.

    python3 tests/campaign/soak.py --world WORLD [--lane NAME] [--ticks 600000] [--quiet]

WORLD is a world folder of the lane; a copy is played. --quiet switches off the debug log of WorldPrimer, as the runner does.
Prints one line per 50,000 ticks. Leaves the recording in results/recording-tests.
"""
import argparse
import contextlib
import importlib.util
import pathlib
import re
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "harness")]
from lane import lane_dir  # noqa: E402
from server import Server, copy_world  # noqa: E402

spec = importlib.util.spec_from_file_location("sdk_campaign", ROOT / "sdk" / "campaign.py")
sdk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sdk)


def memory(pid):
    """Resident MB of the Java process below `timeout`."""
    children = pathlib.Path(f"/proc/{pid}/task/{pid}/children").read_text().split()
    text = pathlib.Path(f"/proc/{children[0]}/status").read_text()
    return int(re.search(r"VmRSS:\s+(\d+)", text).group(1)) // 1024


def size(path):
    return int(subprocess.run(["du", "-sk", str(path)], capture_output=True, text=True).stdout.split()[0]) / 1024


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--world", required=True)
    parser.add_argument("--lane", default="prelaunch")
    parser.add_argument("--ticks", type=int, default=600_000)
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--walk", type=int, default=0, help="go to another place this many blocks away after every line, so that new land is made")
    args = parser.parse_args()
    config = lane_dir(args.lane) / "config" / "worldprimer.cfg"
    if config.exists():  # only some packs have this mod
        config.write_text(re.sub("B:enableDebugLogging=(true|false)", f"B:enableDebugLogging={str(not args.quiet).lower()}", config.read_text()))
    world = f"soak-{int(time.time())}"
    copy_world(args.world, world, args.lane)
    recording = ROOT / "results" / "recording-tests" / world
    with Server(world, lane=args.lane, max_seconds=7200) as s:
        g = sdk.Game(url=s.url, token=s.admin("campaign_start")["token"])
        s.admin("campaign_record", on=True, folder=str(recording))
        done, began = 0, time.time()
        print("ticks    ticks/s  server MB  world MB  recording MB  log MB", flush=True)
        while done < args.ticks:
            t0 = time.time()
            start = g.status()["tick"]
            while (now := g.status()["tick"]) < start + 50_000:  # a creature that hits ends a wait early
                g.advance(1990)
                if g.status()["health"] <= 0:
                    g.respawn()
                with contextlib.suppress(sdk.Refused):  # the player can die in the jump
                    g.jump()  # an action, so that the recorder leaves its economy mode now and then
                    g.look()
            done += now - start
            s.admin("campaign_save")
            print(f"{done:8} {(now - start) / (time.time() - t0):7.0f} {memory(s.proc.pid):9} {size(lane_dir(args.lane) / world):9.1f} "
                  f"{size(recording):9.1f} {size(s.log_path):9.1f}", flush=True)
            if args.walk:
                x, _, z = g.status()["block"]
                s.admin("campaign_tp", pos=[x + args.walk + 0.5, 120, z + 0.5], dimension=0)
                s.admin("campaign_command", command="effect Player minecraft:resistance 60 5 true")
        print(f"{time.time() - began:.0f} s")


if __name__ == "__main__":
    main()
