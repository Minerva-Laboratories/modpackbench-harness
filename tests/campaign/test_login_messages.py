"""Does every segment of a recording start with what the mods told the player at his login?

    python3 tests/campaign/test_login_messages.py [--lane replay]

Records two segments, the second after a code reload. Reads them with read_recording.py.
"""
import argparse
import collections
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "harness"), str(ROOT / "tests" / "campaign")]
from read_recording import NAMES, packets, segments  # noqa: E402
from server import Server, copy_world  # noqa: E402
from test_start import check, failures, join  # noqa: E402


def head(path):
    """Mod messages at time 0: {channel: [number, bytes]}, and those before the first chunk."""
    all_, early = (collections.defaultdict(lambda: [0, 0]) for _ in range(2))
    chunk = False
    for ms, kind, b in packets(path):
        if ms:
            break
        chunk = chunk or NAMES.get(kind) == "ChunkData"
        if NAMES.get(kind) == "PluginMessage":
            size, channel = len(b.data), b.text()
            for out in (all_,) if chunk else (all_, early):
                out[channel][0] += 1
                out[channel][1] += size
    return all_, early


def names_dimensions_first(path):
    """The pack's own dimensions come from their mod, before the world. Forge's message about them would end a replay."""
    named = False
    for ms, kind, b in packets(path):
        if NAMES.get(kind) == "JoinGame":
            return named
        if NAMES.get(kind) == "PluginMessage":
            channel, data = b.text(), bytes(b.data)
            named = named or channel == "JEDChannel"
            if channel == "FORGE" and b"glitch_dimension" in data:
                return False


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--lane", default="replay")
    lane = p.parse_args().lane
    name = f"login-{int(time.time())}"
    folder = ROOT / "results" / "recording-tests" / name
    copy_world("world-base", name, lane)
    with Server(name, lane=lane) as s:
        g = join(s)
        state = s.admin("campaign_record", name="Player", on=True, folder=str(folder), verify=True)
        print(state)
        g.advance(40)
        g.jump()
        s.admin("campaign_reload")
        g.advance(40)
        state = s.admin("campaign_record")
        print(state)
        check(state["errors"] == 0 and "disk_error" not in state, "no errors")
        check(state["random_changes"] == 0, "no random numbers were drawn")
    for path in segments(folder):
        _, early = head(path)
        mods = {c: v for c, v in early.items() if not c.startswith("FML") and c not in ("REGISTER", "FORGE", "MC|Brand")}
        print(f"{path.name}: {path.stat().st_size / 1e6:.2f} MB")
        for channel, (count, size) in sorted(mods.items(), key=lambda e: -e[1][1]):
            print(f"    {size:9d} bytes {count:4d} x {channel}")
        check(mods, f"{len(mods)} mods speak before the first chunk")
        check(names_dimensions_first(path), "the pack's own dimensions are named before the world")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
