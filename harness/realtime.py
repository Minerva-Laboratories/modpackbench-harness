"""The run by the clock on the wall: when the game went on, how far, and when it stood still because the model was thinking.

The recording has no pauses and no clock, only the ticks of the game. The index says at which time every verb began, and the transcript
when a program was running. From both come PIECES: [from, to, segment, ms, ms, why] with clock times in seconds. WHY is "" while the
game goes on, "thinking", "program" when a program runs without using the game, or "way" when it only looks for a way to walk. A CLIP is the film of one segment and a PLAN for the
page, which stops the film for as long as the game stood still. The last seconds come from the file that the recorder still writes.
"""
import json
import os
import struct
import zipfile
import zlib

from windows import OPENS, number

STILL = 1.2  # seconds without a change that count as a pause
KEY = 80  # ms of film between two marks of its line
FLASH = 250  # ms of film; a window that is open for less would only flicker
LATE = 2.5  # seconds that the files can be behind the clock
SLACK = 1000  # ms of the game: nothing has to change in every tick


def place(path, key, value):
    """A byte in a long file of JSON lines from which on all lines are that have at least this VALUE. The line before them is included."""
    with open(path, "rb") as f:
        low, high = 0, f.seek(0, os.SEEK_END)
        while high - low > 2000:
            middle = (low + high) // 2
            f.seek(middle)
            f.readline()
            found = None
            while found is None and f.tell() < high:
                try:
                    found = json.loads(f.readline()).get(key)
                except ValueError:
                    break
            if found is None or found >= value:
                high = middle
            else:
                low = middle
        return low


def part(path, key, first, last):
    """The lines whose KEY is between the two values, and at least one more on each side."""
    begin = place(path, key, first)
    with open(path, "rb") as f:
        f.seek(begin)
        if begin:
            f.readline()
        for line in f:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            yield row
            if (row.get(key) or 0) > last:
                return


def runs(events):
    """[(from, to)]: when programs ran, by the clock. TO is None for one that still runs."""
    begun, out, newest = {}, [], 0
    for event in events:
        at, message = event.get("received"), event.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not at or not isinstance(content, list):
            continue
        for part in content:
            if part.get("type") == "tool_use":
                begun[part.get("id")] = newest = at
            elif part.get("type") == "tool_result" and part.get("tool_use_id") in begun:
                out.append((begun.pop(part["tool_use_id"]), at))
    # A program without an answer from before the last one was lost in a restart.
    out += [(at, None) for at in begun.values() if at >= newest - 1]
    merged = []
    for a, b in sorted(out, key=lambda r: r[0]):
        if merged and (merged[-1][1] is None or a <= merged[-1][1]):
            if merged[-1][1] is not None and (b is None or b > merged[-1][1]):
                merged[-1] = (merged[-1][0], b)
        else:
            merged.append((a, b))
    return merged


def pauses(running, a, b):
    """The parts of the time from A to B in which no program ran."""
    out, at = [], a
    for start, end in running:
        if end is not None and end <= at:
            continue
        if start >= b:
            break
        if start > at:
            out.append((at, start))
        at = b if end is None else max(at, end)
    if at < b:
        out.append((at, b))
    return out


def pieces(rows, running, now):
    """See above. ROWS are the lines of the index in any order."""
    # The line "recording" of each start of the server has the length of the whole recording as its ms, and the game stood still before it.
    marks = sorted(((r["time"] / 1000, r["segment"], r["ms"], 50 * (r.get("end_tick", r["tick"]) - r["tick"])) for r in rows if r.get("type") != "recording"),
                   key=lambda m: m[0])
    lost = {r["time"] / 1000 for r in rows if (r.get("error") or "").startswith("no way to walk")}
    out = []

    def put(a, b, segment, m0, m1, why):
        if b > a:
            if why and out and out[-1][5] == why and out[-1][2] == segment and out[-1][1] == a:
                out[-1][1] = b
            else:
                out.append([a, b, segment, m0, max(m0, m1), why])

    for (t, segment, ms, _), (t1, after, ms1, _) in zip(marks, marks[1:]):
        if after != segment:
            ms1 = ms
        still = [p for p in pauses(running, t, t1) if p[1] - p[0] >= STILL]
        if still:
            put(t, still[0][0], segment, ms, ms1, "")
            put(still[0][0], still[-1][1], segment, ms1, ms1, "thinking")
            put(still[-1][1], t1, segment, ms1, ms1, "program" if t1 - still[-1][1] >= STILL else "")
        else:
            put(t, t1, segment, ms, ms1, "program" if ms1 == ms and t1 - t >= STILL else "")
    if marks and running and running[-1][1] is not None and running[-1][1] < now - LATE:
        t, segment, ms, took = marks[-1]
        end = max(t, running[-1][1])
        put(t, end, segment, ms, ms + took, "")
        put(end, now - LATE, segment, ms + took, ms + took, "thinking")
    return stops(out, lost)


def stops(found, lost):
    """The same pieces, but many short ones after another in which the game did not go on are one pause. A program that tries to walk where no way
    leads makes hundreds of them: each search takes about a second, in which the game waits. LOST are the times of these searches."""
    out, group = [], []

    def close():
        if group and group[-1][1] - group[0][0] >= STILL:
            search = sum(b - a for a, b, *_ in group if a in lost)
            out.append([group[0][0], group[-1][1], *group[0][2:5], "way" if 2 * search > group[-1][1] - group[0][0] else "program"])
        else:
            out.extend(group)
        group.clear()

    for piece in found:
        a, b, segment, m0, m1, why = piece
        if why not in ("", "program") or m1 != m0 or group and (segment, m0) != (group[0][2], group[0][3]):
            close()
        if why in ("", "program") and m1 == m0:
            group.append(piece)
        else:
            out.append(piece)
    close()
    return out


def between(found, start, end):
    """The pieces from START to END."""
    out = []
    for a, b, segment, m0, m1, why in found:
        x, y = max(a, start), min(b, end)
        if y > x:
            out.append([x, y, segment, round(m0 + (m1 - m0) * (x - a) / (b - a)), round(m0 + (m1 - m0) * (y - a) / (b - a)), why])
    return out


def known(found, segment, have):
    """The pieces up to the moment for which the file of SEGMENT has nothing yet. HAVE is the last ms in it."""
    out = []
    for piece in found:
        a, b, which, m0, m1, why = piece
        if which == segment and m1 > have + SLACK:
            if m0 < have:
                out.append([a, a + (b - a) * (have - m0) / (m1 - m0), which, m0, have, why])
            break
        out.append(piece)
    return out


def clip(found, most):
    """The first pieces that make one film, of at most MOST seconds: (clock from, clock to, segment, film line, plan). The film line is
    [[film ms, recording ms], ...], empty when there is nothing to film. The plan is [[from, to, film from, film to, why], ...] in seconds,
    the first two after the beginning."""
    begin = found[0][0]
    amount = {}
    for a, b, segment, m0, m1, why in found:
        if not why:
            amount[segment] = amount.get(segment, 0) + b - a
    # The player passes through some rooms in a moment. Opening their recording would take longer than they are worth.
    worth = [segment for segment in dict.fromkeys(p[2] for p in found) if amount.get(segment, 0) >= 1]
    chosen = worth[0] if worth else None
    line, plan, film, end = [], [], 0.0, begin
    for a, b, segment, m0, m1, why in found:
        if a - begin >= most or segment != chosen and segment in worth:
            break
        end = b
        if not why and segment == chosen:
            if not line or m0 >= line[-1][1]:
                if not line:
                    line.append([0, m0])
                line.append([round(1000 * (film + b - a)), m1])
            film, before = film + b - a, film
            piece = [a - begin, b - begin, before, film, ""]
        else:
            piece = [a - begin, b - begin, film, film, why or "room"]
        if plan and plan[-1][4] == piece[4]:
            plan[-1][1], plan[-1][3] = piece[1], piece[3]
        else:
            plan.append(piece)
    thin = line[:1]
    for mark in line[1:]:
        if mark is line[-1] or mark[0] - thin[-1][0] >= KEY:
            if mark is line[-1] and len(thin) > 1 and mark[0] - thin[-1][0] < KEY:
                thin.pop()
            thin.append(mark)
    # A long pause can fill the clip before its film begins. Then there is nothing to film.
    return begin, end, chosen if line else None, thin, [[round(x, 3) for x in p[:4]] + p[4:] for p in plan]


def join(plan, more, after):
    """A plan with the pauses of another one that begins AFTER seconds later. The film stays where it ended."""
    out = [list(p) for p in plan]
    film = out[-1][3]
    for a, b, _, _, why in more:
        if out[-1][4] == why and abs(out[-1][1] - (a + after)) < 0.01:
            out[-1][1] = round(b + after, 3)
        else:
            out.append([round(a + after, 3), round(b + after, 3), film, film, why])
    return out


def visible(shown, line):
    """Of the windows [from ms, to ms, ...] those that are open long enough in this film to be seen."""
    def film(ms):
        for (f0, r0), (f1, r1) in zip(line, line[1:]):
            if ms <= r1:
                return f0 + (f1 - f0) * max(0, ms - r0) / max(1, r1 - r0)
        return line[-1][0]
    return [each for each in shown if film(each[1]) - film(each[0]) >= FLASH]


def whole(data):
    """The complete packets of a recording, and the ms of the last one."""
    at = last = 0
    while at + 8 <= len(data):
        ms, size = struct.unpack_from(">ii", data, at)
        if at + 8 + size > len(data):
            break
        at, last = at + 8 + size, ms
    return data[:at], last


def read(path):
    """(packets, last ms) of a recording, also of one that is still being written."""
    if path.suffix == ".mcpr":
        with zipfile.ZipFile(path) as z:
            return whole(z.read("recording.tmcpr"))
    data = path.read_bytes()
    names = struct.unpack_from("<HH", data, 26)
    return whole(zlib.decompressobj(-15).decompress(data[30 + sum(names):]))


def write(packets, last, like, path):
    """A finished recording with these packets. LIKE is another one of the same run, for the list of mods."""
    with zipfile.ZipFile(like) as z:
        about, mods = json.loads(z.read("metaData.json")), z.read("mods.json")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("recording.tmcpr", packets)
        z.writestr("metaData.json", json.dumps({**about, "duration": last}))
        z.writestr("mods.json", mods)


def openings(packets):
    """The milliseconds at which a window opens, as in windows.opened()."""
    out, at = [], 0
    while at < len(packets):
        ms, size = struct.unpack_from(">ii", packets, at)
        kind, end = number(packets, at + 8)
        if kind == 0x13 or kind == 0x18 and packets.startswith(OPENS, end):
            out.append(ms)
        at += 8 + size
    return out
