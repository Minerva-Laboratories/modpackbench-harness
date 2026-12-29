"""Turn the viewer page of a run into a film, with the installed Chrome (no window) and ffmpeg.

    python3 harness/make_timelapse.py RUN                         # RUN/timelapse.mp4, 60 seconds long
    python3 harness/make_timelapse.py PAGE.html --out FILM.mp4 --seconds 90 --from 0:20:00 --to 1:20:00

Needs a page made by make_viewer.py. Every frame is one moment of the recording, so the film does not depend on the speed of this
computer; it draws on the processor and takes a few pictures per second. Private like the page: never publish it.
"""
import argparse
import pathlib
import subprocess
import sys
import time

from lane import ROOT
from watch import RUNS

sys.path.insert(0, str(ROOT / "harness" / "viewer"))
from chrome import Chrome  # noqa: E402

PLAIN = """(() => { const s = document.createElement('style');
s.textContent = '#controls, nav { display: none !important }';
document.head.append(s); dispatchEvent(new Event('resize')); })()"""


def moment(text):
    """Milliseconds of 90, 1:30 or 0:01:30."""
    total = 0
    for part in text.split(":"):
        total = total * 60 + float(part)
    return total * 1000


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run")
    parser.add_argument("--out", type=pathlib.Path)
    parser.add_argument("--seconds", type=float, default=60, help="length of the film")
    parser.add_argument("--fps", type=int, default=24)
    parser.add_argument("--from", dest="first", type=moment, default=0)
    parser.add_argument("--to", dest="last", type=moment)
    parser.add_argument("--size", default="1280x720")
    args = parser.parse_args()
    page = RUNS / args.run / "viewer.html" if (RUNS / args.run).is_dir() else pathlib.Path(args.run)
    if not page.is_file():
        sys.exit(f"{page} is missing, run harness/make_viewer.py first")
    out = args.out or page.with_name("timelapse.mp4")
    width, height = map(int, args.size.split("x"))
    frames, began = max(2, round(args.seconds * args.fps)), time.time()
    with Chrome(page, width, height) as chrome:
        chrome.wait()
        chrome.run(PLAIN)
        last = min(args.last or 1e18, chrome.run("viewer.total") - 1)
        step = (last - args.first) / (frames - 1)
        film = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "image2pipe", "-framerate", str(args.fps), "-c:v", "mjpeg", "-i", "-",
                                 "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "21", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
        try:
            for i in range(frames):
                chrome.run(f"viewer.still({args.first + i * step}, {step})")
                film.stdin.write(chrome.picture("jpeg"))
                if i % 100 == 99:
                    print(f"{i + 1} of {frames} frames, {time.time() - began:.0f} s", flush=True)
        finally:
            film.stdin.close()
            film.wait(120)
    if film.returncode:
        sys.exit("ffmpeg failed")
    print(f"{out}  {out.stat().st_size / 1e6:.1f} MB, {frames} frames, {step * args.fps / 1000:.0f}x speed, {time.time() - began:.0f} s")


if __name__ == "__main__":
    main()
