"""A film of the gameplay from the real Minecraft client, without anybody at the keyboard.

    python3 harness/make_video.py RUN SEGMENT                            # the whole segment, long waits 20 times faster
    python3 harness/make_video.py RUN 12 --from 60 --to 120 --speed 2    # seconds of the segment
    python3 harness/make_video.py FOLDER 2 --camera eyes --size 1920x1080

RUN is a run of results/runs or a folder with segments. Writes RUN/replays/RUN-000012.mp4, without sound. The game opens a
window, shows the segment and closes itself (client/client.py). Every frame is drawn on its own, so the film is smooth on a
slow computer too. Private like the recording: the player's name and texts of the mods can be in the picture.
"""
import argparse
import json
import pathlib
import shutil
import subprocess
import sys

from lane import ROOT
from watch import RUNS

sys.path.insert(0, str(ROOT / "client"))
import client as camera  # noqa: E402

LONG = 5000  # ms of a wait that is played faster
EDGE = 1000  # ms at its start and end that are not


def times(waits, first, last, speed, fast):
    """[[film ms, replay ms], ...]: constant speed, but FAST times more in the middle of long waits."""
    out = [[0, first]]

    def go(to, rate):
        to = min(max(to, first), last)
        if to > out[-1][1]:
            out.append([out[-1][0] + max(1, round((to - out[-1][1]) / rate)), to])

    for start, end in waits:
        if end - start >= LONG:
            go(start + EDGE, speed)
            go(end - EDGE, speed * fast)
    go(last, speed)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("run")
    p.add_argument("segment", type=int)
    p.add_argument("--from", dest="first", type=float, default=0, help="second of the segment")
    p.add_argument("--to", dest="last", type=float)
    p.add_argument("--speed", type=float, default=1)
    p.add_argument("--waits", type=float, default=20, help="how much faster long waits go; 1 shows them as they are")
    p.add_argument("--camera", choices=("follow", "eyes"), default="follow")
    p.add_argument("--size", default="1280x720")
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--stills", default="", help="also pictures at these seconds before the film, like 3,7.5")
    p.add_argument("--back", type=int, help="test: after the pictures jump to this millisecond and play")
    p.add_argument("--out", type=pathlib.Path)
    a = p.parse_args()
    folder = RUNS / a.run / "recording" if (RUNS / a.run).is_dir() else pathlib.Path(a.run)
    camera.use(camera.pack_of(folder))
    name = f"{(RUNS / a.run if (RUNS / a.run).is_dir() else folder).name}-{a.segment:06d}"
    segment = folder / f"segment-{a.segment:06d}.mcpr"
    if not segment.is_file():
        sys.exit(f"{segment} is missing (a file that ends in .part is not finished)")
    waits, length = [], 0
    for line in open(folder / "index.jsonl"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e["segment"] == a.segment:
            length = max(length, e["ms"])
            if e.get("verb") == "advance":
                waits.append((e["ms"], e["ms"] + 50 * (e["end_tick"] - e["tick"])))
    last = min(length, a.last * 1000 if a.last else length)
    line = times(sorted(waits), int(a.first * 1000), int(last), a.speed, a.waits)
    frames = line[-1][0] * a.fps // 1000
    if frames < 2:
        sys.exit("nothing to show")
    width, height = map(int, a.size.split("x"))
    need = frames * width * height * 1.5 + 5e9
    if shutil.disk_usage(camera.GAME).free < need:
        sys.exit(f"{frames} frames may need {need / 1e9:.0f} GB of disk; take a shorter part or a higher speed")
    print(f"{(last / 1000 - a.first):.0f} s of the game in {frames / a.fps:.0f} s of film, {frames} frames", flush=True)
    stills = [{"ms": int(float(s) * 1000), "camera": a.camera, "name": f"still-{int(float(s) * 1000):06d}"} for s in a.stills.split(",") if s]
    film = {"times": line, "width": width, "height": height, "fps": a.fps, "camera": a.camera, "frames": "film/frames"}
    pictures, told = camera.play(segment, name, stills, film, a.back, limit=600 + 2 * frames)
    print("\n".join(line.partition(" ")[2] for line in told.splitlines() if " film " in line or "missing" in line))
    out = a.out or (RUNS / a.run / "replays" if (RUNS / a.run).is_dir() else folder) / f"{name}.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)
    # The folder of the frames is used again by the next film, so only as many as this one has.
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", str(a.fps), "-start_number", "0", "-i", str(camera.GAME / "film/frames/%d.png"),
                    "-frames:v", str(frames), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-movflags", "+faststart", str(out)],
                   check=True)
    print(f"{out}  {out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
