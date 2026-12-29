"""make_base_world.py LANE: the world that runs start from. A server of the lane makes it with the seed in its server.properties, and it is
copied to the main server folder of the pack, where new lanes find it.

It is the state of a dedicated server right after its first start: nobody has joined. Prints the start time and the memory of the server.
"""
import pathlib
import re
import shutil
import sys
import time

from lane import lane_dir, pack_of
from server import Server


def memory(pid: int) -> int:
    """MB that the server uses, from its real process: `timeout` is its parent."""
    child = pathlib.Path(f"/proc/{pid}/task/{pid}/children").read_text().split()[0]
    return int(re.search(r"VmRSS:\s+(\d+)", pathlib.Path(f"/proc/{child}/status").read_text())[1]) // 1024


def main(lane: str) -> None:
    pack = pack_of(lane)
    world = pack.base_world
    for folder in (lane_dir(lane) / world, pack.server / world):
        if folder.exists():
            raise SystemExit(f"{folder} is there already")
    with Server(world, lane=lane, max_seconds=3600) as server:
        print(f"ready after {server.boot_seconds:.0f} s, {memory(server.proc.pid)} MB", flush=True)
        took = time.time()
        server.advance(200)
        print(f"200 ticks in {time.time() - took:.1f} s, {memory(server.proc.pid)} MB")
        print("parts:", server.admin("campaign_parts"))
    shutil.copytree(lane_dir(lane) / world, pack.server / world)
    print(pack.server / world)


if __name__ == "__main__":
    main(sys.argv[1])
