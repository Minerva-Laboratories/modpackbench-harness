"""export_blocks.py [LANE]: write the file viewer_blocks of the lane's pack, what make_viewer.py knows about the blocks and entities of the pack.

Starts a server for about a minute. Only needed again when the mods change. Default lane: viewer.
"""
import sys
import time

from lane import pack_of
from server import Server, copy_world

lane = sys.argv[1] if len(sys.argv) > 1 else "viewer"
world = f"export-{int(time.time())}"
target = pack_of(lane).viewer_blocks
target.parent.mkdir(parents=True, exist_ok=True)
copy_world(pack_of(lane).base_world, world, lane)
with Server(world, lane=lane, max_seconds=600) as s:
    print("boot", round(s.boot_seconds), "s")
    print(s.admin("campaign_blocks", file=str(target)))
print(target, target.stat().st_size, "bytes")
