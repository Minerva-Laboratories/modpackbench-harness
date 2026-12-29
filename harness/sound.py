"""The sound of a film. The Replay Mod films without sound, so the client notes which sounds it would have played (Notes.java)."""
import collections
import pathlib
import subprocess
import tempfile

RATE = 44100
MOST = 240  # sounds in a film; the loudest ones
TWICE = 0.04  # seconds; the same sound again so soon is one


def chosen(events):
    """[(seconds, file, gain, pitch)] without repetitions, in the order of time."""
    out, last = [], {}
    for at, file, gain, pitch in sorted(events):
        if file in last and at - out[last[file]][0] < TWICE:
            before = out[last[file]]
            out[last[file]] = (before[0], file, max(before[2], gain), before[3])
            continue
        last[file] = len(out)
        out.append((at, file, gain, pitch))
    return sorted(sorted(out, key=lambda e: -e[2])[:MOST])


def graph(events, seconds):
    """The input files and FFmpeg's filter graph that mixes them to [out]."""
    uses = collections.defaultdict(list)
    for i, event in enumerate(events):
        uses[event[1]].append(i)
    parts = []
    for n, which in enumerate(uses.values()):
        split = f",asplit={len(which)}" if len(which) > 1 else ""
        parts.append(f"[{n}:a]aresample={RATE},aformat=sample_fmts=fltp:channel_layouts=stereo{split}" + "".join(f"[s{i}]" for i in which))
    for i, (at, _, gain, pitch) in enumerate(events):
        parts.append(f"[s{i}]asetrate={round(RATE * pitch)},aresample={RATE},volume={gain:.3f},adelay={round(at * 1000)}:all=1[e{i}]")
    # The silence makes it as long as the film.
    parts.append(f"anullsrc=r={RATE}:cl=stereo:d={seconds}[none]")
    parts.append("[none]" + "".join(f"[e{i}]" for i in range(len(events))) + f"amix=inputs={len(events) + 1}:normalize=0:duration=first,"
                 "alimiter=limit=0.9:level=0[out]")
    return list(uses), ";\n".join(parts)


def add(events, folder, seconds, films):
    """Mix the sounds, whose files are in FOLDER, and put them into the FILMS: [(from, to)]."""
    files, text = graph(chosen(e for e in events if (pathlib.Path(folder) / e[1]).is_file()), seconds)
    with tempfile.TemporaryDirectory(prefix="sound-") as name:
        script, mix = pathlib.Path(name) / "graph", pathlib.Path(name) / "mix.m4a"
        script.write_text(text)
        inputs = [x for file in files for x in ("-i", str(pathlib.Path(folder) / file))]
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *inputs, "-filter_complex_script", str(script), "-map", "[out]",
                        "-c:a", "aac", "-b:a", "128k", str(mix)], check=True, capture_output=True, text=True, timeout=60)
        for source, to in films:
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(source), "-i", str(mix), "-map", "0:v", "-map", "1:a", "-c", "copy",
                            "-movflags", "+faststart", "-f", "mp4", str(to)], check=True, capture_output=True, text=True, timeout=60)
