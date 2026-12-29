"""stills.py FILE.mcpr NAME MS[:CAMERA] ...: pictures of a recording in the real game.

CAMERA is follow (default), eyes, or x,y,z,yaw,pitch of the lens. The times must rise.
"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from client import pack_of, play, use  # noqa: E402

stills = []
for each in sys.argv[3:]:
    ms, _, camera = each.partition(":")
    camera = camera or "follow"
    stills.append({"ms": int(ms), "camera": json.loads(f"[{camera}]") if "," in camera else camera,
                   "name": f"{int(ms):06d}-{'fixed' if ',' in camera else camera}"})
use(pack_of(pathlib.Path(sys.argv[1]).resolve().parent))
folder, told = play(sys.argv[1], sys.argv[2], stills)
print(told)
print(folder)
