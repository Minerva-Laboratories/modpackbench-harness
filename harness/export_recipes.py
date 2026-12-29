"""export_recipes.py [LANE]: start a server, write the recipe index of its pack (docs/generated/ for the default pack), stop the server.

Needs a ModBench jar whose Referee has the verb `export_recipes` (lane "recipes" by default).
"""
import json
import sys
import time

from lane import pack_of
from server import Server, copy_world

lane = sys.argv[1] if len(sys.argv) > 1 else "recipes"
world = f"export-{int(time.time())}"
copy_world(pack_of(lane).base_world, world, lane)
with Server(world, lane=lane, max_seconds=600) as s:
    print("boot", round(s.boot_seconds), "s")
    s.advance(600)  # Immersive Engineering works out its recycling recipes in the background
    result = s.admin("export_recipes", folder=str(pack_of(lane).recipes), timeout=300)
for kind, n in result["kinds"].items():
    print(f"{n:6} {kind}")
print("errors", json.dumps(result["errors"], indent=1))
