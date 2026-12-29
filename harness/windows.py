"""When the player has which window open in a recording, and time for a viewer to see it.

The model needs a window for a twentieth of a second. A film shows every window for about a second or more: the recording goes slower
in that time, with the world around it. The client draws the windows (client/src/benchfilm/Windows.java).
"""
import struct
import zipfile

USING = {"transfer", "click_slot", "craft"}
INSIDE = {"gui_click", "gui_scroll", "gui_drag", "gui_draw", "gui_type", "gui_key"}  # what he does on the screen of a mod; the camera does it again
ALONE = {"gui_use", "mod_key"}  # can open a screen that only the client knows
CLOSING = {"close", "right_click", "left_click", "mine", "jump_to", "fight", "shoot", "move", "use", "interact", "step"}
# Messages of mods that open a window without Forge. Mekanism: Logistical Sorter, tabs of machines, Digital Miner, Oredictionificator.
OWN = b"\x03MEK\x0e\x00\x00\x00\x01", b"\x03MEK\x12", b"\x03MEK\x13\x00\x00\x00\x01", b"\x03MEK\x08\x00\x00\x00\x01"
OPENS = (b"\x03FML\x01",) + OWN
LOOK = 900  # ms of film for a window
EACH = 300  # ms more for everything he does in it
MOST = 3500


def number(data, i):
    """A number of the protocol, and where it ends."""
    n = shift = 0
    while True:
        n |= (data[i] & 127) << shift
        i, shift = i + 1, shift + 7
        if data[i - 1] < 128:
            return n, i


def opened(path):
    """The milliseconds of a recording at which a window opens: the game's own message, Forge's or a mod's."""
    with zipfile.ZipFile(path) as z:
        data = z.read("recording.tmcpr")
    out, i = [], 0
    while i + 8 <= len(data):
        ms, size = struct.unpack_from(">ii", data, i)
        kind = data[i + 8]
        if kind == 0x13 or kind == 0x18 and data.startswith(OPENS, i + 9):
            out.append(ms)
        i += 8 + size
    return out


def spans(opens, verbs):
    """[[from, to, "block" or "own", things done]]: windows of blocks, and his inventory while he moves things without a window.

    The recording has no packet for a window that he closes himself. It ends with the next thing that needs it closed. The click
    that opens a window has the same millisecond as the window, so that one does not count."""
    out = []
    ends = [(v["ms"], v["ms"] + 50 * (v["end_tick"] - v["tick"])) for v in verbs if v["verb"] in CLOSING]
    using = [(v["ms"], v["ms"] + 50 * (v["end_tick"] - v["tick"])) for v in verbs if v["verb"] in USING]
    inside = [v["ms"] for v in verbs if v["verb"] in INSIDE and "error" not in v]
    took = {v["ms"]: v["ms"] + 50 * (v["end_tick"] - v["tick"]) for v in verbs}
    alone = [v["ms"] for v in verbs if v["verb"] in ALONE and v.get("screen")]
    opens = sorted(set(opens) | {ms for ms in alone if not any(ms <= o <= took[ms] for o in opens)})
    last = max((v["ms"] + 50 * (v["end_tick"] - v["tick"]) for v in verbs), default=0)
    for i, ms in enumerate(opens):
        end = min([start for start, _ in ends if start > ms] + opens[i + 1:i + 2] + [max(last, ms)])
        out.append([ms, max(end, ms + 50), "block", sum(ms <= start < max(end, ms + 50) for start in [s for s, _ in using] + inside)])
    blocks = list(out)
    mine = []
    for start, end in using:
        if any(a <= start < b for a, b, _, _ in blocks):
            continue
        if mine and start - mine[-1][1] <= 500 and not any(mine[-1][1] <= a <= start for a, _, _, _ in blocks):
            mine[-1][1], mine[-1][3] = max(end, start + 50), mine[-1][3] + 1
        else:
            mine.append([start, max(end, start + 50), "own", 1])
    return sorted(out + mine)


def inputs(verbs, shown, start, end):
    """What he did on screens from START to END, for the camera: the verbs with "at", the place of the pointer. A click that the
    recording has only by name (before 26 December 2026) is left out."""
    begin = min([a for a, b, *_ in shown if a <= start < b] + [start])
    out = []
    for v in verbs:
        if v["verb"] not in INSIDE | {"gui_use"} or "error" in v or not begin <= v["ms"] <= end:
            continue
        what = {**v["args"], "ms": v["ms"], "verb": v["verb"]}
        at = v.get("at") or [v["args"].get("x"), v["args"].get("y")]
        if v["verb"] in ("gui_click", "gui_scroll", "gui_drag"):
            if None in at:
                continue
            what["at"] = at
        out.append(what)
    return out


def hold(line, shown):
    """The film line with enough time for every window. A line is [[film ms, recording ms], ...]."""
    marks = {ms for _, ms in line} | {ms for a, b, _, _ in shown for ms in (a, b) if line[0][1] < ms < line[-1][1]}
    marks = sorted(marks)

    def film(ms):
        for (f0, r0), (f1, r1) in zip(line, line[1:]):
            if r0 <= ms <= r1:
                return f0 + (f1 - f0) * (ms - r0) / (r1 - r0)

    out, at = [[line[0][0], line[0][1]]], float(line[0][0])
    for a, b in zip(marks, marks[1:]):
        took = film(b) - film(a)
        for start, end, _, things in shown:
            if start <= a and b <= end:
                took = max(took, min(MOST, LOOK + EACH * things) * (b - a) / (end - start))
        at += took
        out.append([max(out[-1][0] + 1, round(at)), b])
    return out


def cut(line, length):
    """The first part of a film line."""
    out = [line[0]]
    for at, ms in line[1:]:
        before = out[-1]
        if at >= length:
            out.append([length, round(before[1] + (ms - before[1]) * (length - before[0]) / (at - before[0]))])
            break
        out.append([at, ms])
    return out
