"""serve_lane.py LANE [BASE_WORLD] [MINUTES]: keep a lane's server up for interactive work.

Run it in the background. It prints the world name when ready and stops after MINUTES, or 5 idle minutes.
Talk to it from other scripts with `Server.attach(world, lane=LANE)`; end it with stop_lane.py.
"""
import sys
import time

from server import Server, copy_world

lane = sys.argv[1]
base = sys.argv[2] if len(sys.argv) > 2 else "world-base"
minutes = int(sys.argv[3]) if len(sys.argv) > 3 else 60
world = f"dev-{int(time.time())}"
copy_world(base, world, lane)
s = Server(world, lane=lane, max_seconds=minutes * 60, idle_seconds=300).start()
print("ready", world, "log", s.log_path, flush=True)
print("exit code", s.proc.wait())
