"""What the game showed in a filmed clip besides the picture: hearts, armor, food, air, effects, boss bars, chat, the way of the player, the time.

    python3 harness/extras.py results/mirror/RUN results/live-films/RUN/live-7          # prints the facts of one clip
    python3 harness/extras.py results/mirror/RUN --warm results/live-films/RUN/extras   # looks through all segments and keeps what clips need of them

All of it is in the packets of the recording, so it also works for clips that were filmed long ago. known() is for those and keeps its answer
in the folder of the clip. facts() is for a clip that is being made: stream.py has the packets and the film line in its hands then.

Two things are only told when they change, and a segment does not begin with them: the attributes of the body (armor, most health) and the
boss bars. They come from the segments before (start()). What nothing tells is null.
"""
import bisect
import concurrent.futures
import ctypes
import functools
import hashlib
import json
import math
import os
import pathlib
import re
import struct
import subprocess
import sys
import threading
import time
import zipfile

import realtime
from pack import ROOT
from windows import number

sys.path.insert(0, str(ROOT / "client"))
import client as camera  # noqa: E402

FIRST = 50  # ms; the camera never begins before this (START_MS in Director.java)
OFTEN = 0.1  # seconds of film between two places of the player
HOURS = 0.5  # seconds of film between two times of the day
FAR = 100  # segments to look back at most. A boss near his house was on the screen for 41 of them
OPEN = 3  # of these the first ones are opened when it was not done before, see warm(); that takes 0.1 to 0.5 seconds each
FOREVER = 32767  # ticks; the game writes **:** for such an effect
FILE = "extra.json"

JOIN, SPAWN, MESSAGE, CHAT, BAR, UNDO, DATA, HEALTH, TIME, TELEPORT, ATTRIBUTES, EFFECT, CHUNK = (
    0x23, 0x05, 0x18, 0x0F, 0x0C, 0x33, 0x3C, 0x41, 0x47, 0x4C, 0x4E, 0x4F, 0x20)
OF_BODY = {UNDO, DATA, TELEPORT, ATTRIBUTES, EFFECT, SPAWN}
WANTED = OF_BODY | {JOIN, MESSAGE, CHAT, BAR, HEALTH, TIME, CHUNK}
# AppleSkin tells the saturation at once, the game only together with the health or the food. The others are from the start of a segment.
CHANNELS = b"\x09appleskin\x02", b"\x06FML|HS\x03", b"\x05FORGE\x01"
COLORS = "pink", "blue", "red", "green", "yellow", "purple", "white"

# The effects of the game (net.minecraft.potion.Potion): number, name in the registry, key of its text, column and row of its icon, and whether
# the game counts it as a good one. The icons are 18 x 18, below y = 198 of textures/gui/container/inventory.png.
VANILLA = {name: (key, icon, good) for name, key, icon, good in (
    ("speed", "moveSpeed", (0, 0), True), ("slowness", "moveSlowdown", (1, 0), False), ("haste", "digSpeed", (2, 0), True),
    ("mining_fatigue", "digSlowDown", (3, 0), False), ("strength", "damageBoost", (4, 0), True), ("instant_health", "heal", None, True),
    ("instant_damage", "harm", None, True), ("jump_boost", "jump", (2, 1), True), ("nausea", "confusion", (3, 1), False),
    ("regeneration", "regeneration", (7, 0), True), ("resistance", "resistance", (6, 1), True), ("fire_resistance", "fireResistance", (7, 1), True),
    ("water_breathing", "waterBreathing", (0, 2), True), ("invisibility", "invisibility", (0, 1), True), ("blindness", "blindness", (5, 1), False),
    ("night_vision", "nightVision", (4, 1), True), ("hunger", "hunger", (1, 1), False), ("weakness", "weakness", (5, 0), False),
    ("poison", "poison", (6, 0), False), ("wither", "wither", (1, 2), False), ("health_boost", "healthBoost", (7, 2), True),
    ("absorption", "absorption", (2, 2), True), ("saturation", "saturation", None, True), ("glowing", "glowing", (4, 2), False),
    ("levitation", "levitation", (3, 2), False), ("luck", "luck", (5, 2), True), ("unluck", "unluck", (6, 2), False))}
NUMBERS = {i: "minecraft:" + name for i, name in enumerate(VANILLA, 1)}
# Effects of mods whose classes were read: (name when no text has it, icon, good). The game itself shows magnetic nowhere.
MODS = {"totemic:bat": (None, (0, 0), False), "immersiveengineering:flammable": (None, (0, 0), False), "bloodmagic:soul_fray": ("Soul Fray", None, False)}
# The icons of these are in a picture of their mod, which the page asks for by this name (films.py). That the figure in flames is flammable was only seen there.
PICTURES = {"immersiveengineering:flammable": "gui-immersive"}
UNSEEN = {"tconstruct:magnetic"}
# Names of dimensions that their type does not say well enough.
PLACES = {"overworld": "Overworld", "the_nether": "The Nether", "the_end": "The End", "aetheri": "The Aether", "twilight_forest": "The Twilight Forest",
          "deep_dark": "The Deep Dark", "simplevoidworld": "The Void", "underworld": "The Underworld", "emptiness": "The Emptiness",
          "moon.moon": "The Moon", "extrautils2_quarry_dim": "Quantum Quarry", "compactmachines": "Compact Machines"}
FIXED = {0: "Overworld", -1: "The Nether", 1: "The End"}


# --- Packets -----------------------------------------------------------------------------------------------------------

def recording(path):
    """The packets of a recording. A finished one is not looked through as in realtime.read(), because walk() does that anyway."""
    if path.suffix != ".mcpr":
        return realtime.read(path)[0]
    with zipfile.ZipFile(path) as z:
        return z.read("recording.tmcpr")


def varint(value):
    out, value = bytearray(), value & 0xFFFFFFFF
    while value > 127:
        out.append(value & 127 | 128)
        value >>= 7
    return bytes(out) + bytes([value])


def text(data, at):
    """(a text of the protocol, where it ends)"""
    size, at = number(data, at)
    return data[at:at + size].decode("utf-8", "replace"), at + size


def walk(packets):
    """(ms, kind, place behind the number of the packet and of the body, end) of every packet that matters here."""
    head, at, size, mine = struct.Struct(">ii").unpack_from, 0, len(packets), None
    while at + 8 <= size:
        ms, length = head(packets, at)
        begin, at = at + 8, at + 8 + length
        if at > size:
            break
        kind = packets[begin]  # the numbers of all packets are below 128
        if kind not in WANTED:
            continue
        begin += 1
        if kind in OF_BODY:
            if mine is None or not packets.startswith(mine, begin):
                continue
            begin += len(mine)
        elif kind == MESSAGE and not packets.startswith(CHANNELS, begin):
            continue
        elif kind == JOIN:
            mine = varint(struct.unpack_from(">i", packets, begin)[0])
        yield ms, kind, begin, at


def data(packets, at):
    """{number: value} of the metadata of a player that matter: 1 air, 7 health, 11 absorption. They come in the order of their numbers."""
    out = {}
    while (n := packets[at]) <= 11:
        kind, at = number(packets, at + 1)
        if kind in (0, 6):
            value, at = packets[at], at + 1
        elif kind == 1:
            value, at = number(packets, at)
            value -= (value >> 31) << 32
        elif kind == 2:
            value, at = struct.unpack_from(">f", packets, at)[0], at + 4
        elif kind in (3, 4):
            value, at = text(packets, at)
        else:
            break
        out[n] = value
    return out


def attributes(packets, at):
    """{name: value} as the game works it out from the base and the modifiers."""
    out = {}
    count, at = struct.unpack_from(">i", packets, at)[0], at + 4
    for _ in range(count):
        name, at = text(packets, at)
        base, at = struct.unpack_from(">d", packets, at)[0], at + 8
        many, at = number(packets, at)
        more = [struct.unpack_from(">db", packets, at + 25 * i + 16) for i in range(many)]
        at += 25 * many
        value = base = base + sum(amount for amount, how in more if how == 0)
        value += sum(base * amount for amount, how in more if how == 1)
        for amount, how in more:
            value *= 1 + amount if how == 2 else 1
        out[name] = value
    return out


def ground(packets, at, end):
    """((cx, cz), where the numbers of its 16 x 16 biomes begin) of a whole chunk, None for a part of one."""
    cx, cz, full = struct.unpack_from(">ii?", packets, at)
    _, at = number(packets, at + 9)
    size, at = number(packets, at)
    return ((cx, cz), at + size - 256) if full and size >= 256 and at + size <= end else None


def bar(packets, at):
    """(id of the bar, what happens, its value): 0 appears, with [name, part, color]; 1 goes; 2 part; 3 name; 4 color; 5 not for us."""
    which, at = packets[at:at + 16].hex(), at + 16
    what, at = number(packets, at)
    if what == 0:
        name, at = text(packets, at)
        return which, what, [name, struct.unpack_from(">f", packets, at)[0], number(packets, at + 4)[0]]
    return which, what, (struct.unpack_from(">f", packets, at)[0] if what == 2 else text(packets, at)[0] if what == 3 else
                         number(packets, at)[0] if what == 4 else None)


def told(bars, which, what, value):
    """Change the open BARS {id: [name, part, color]} by one packet."""
    if what == 0:
        bars[which] = value
    elif what == 1:
        bars.pop(which, None)
    elif which in bars and what in (2, 3, 4):
        bars[which] = [value if i == {2: 1, 3: 0, 4: 2}[what] else old for i, old in enumerate(bars[which])]


# --- What a segment does not say at its beginning -----------------------------------------------------------------------

def summary(packets):
    """What the next segments need to know of this one: {"armor", "most": the last ones or None, "dead": whether he is, "bars": those that appeared here and are
    open at the end, "changed": {id: last part or None} of those that were open before, "gone": those of them that went, "named": all that appeared}."""
    out = {"armor": None, "most": None, "dead": False, "bars": {}, "gone": [], "changed": {}, "named": {}}
    for _, kind, at, _ in walk(packets):
        if kind == ATTRIBUTES:
            now = attributes(packets, at)
            out["armor"], out["most"] = now.get("generic.armor", out["armor"]), now.get("generic.maxHealth", out["most"])
        elif kind == HEALTH:
            out["dead"] = struct.unpack_from(">f", packets, at)[0] <= 0
        elif kind == BAR:
            which, what, value = bar(packets, at)
            if what == 0:
                out["named"][which] = value
            elif what != 1:
                told(out["named"], which, what, value)
            if what and which not in out["bars"]:
                out["changed"][which] = value if what == 2 else out["changed"].get(which)
                if what == 1:
                    out["gone"].append(which)
            told(out["bars"], which, what, value)
    return out


def ended(path, keep, new=True):
    """summary() of a finished segment, from the folder KEEP if it was done before. Without NEW only then, or else None."""
    return kept(path, keep) or (fresh(path, keep) if new else None)


def kept(path, keep):
    try:
        return remembered(keep / f"{path.stem}.json") if keep else None
    except (OSError, ValueError):
        return None


@functools.lru_cache(1000)
def remembered(path):
    return json.loads(path.read_text(encoding="utf-8"))


@functools.lru_cache(50)
def fresh(path, keep):
    out = summary(recording(path))
    if keep:
        write(keep / f"{path.stem}.json", out)
    return out


def write(path, what):
    """Two threads may do the same at the same time, so each has a file of its own until it is complete."""
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_name(f"{path.name}.{threading.get_ident()}.new")
    new.write_text(json.dumps(what, separators=(",", ":")), encoding="utf-8")
    new.replace(path)


@functools.lru_cache(2000)
def reason(index, segment):
    """Why a segment began: "length", "respawn", "dimension" or "start", which is a restart of the game. None when the index does not say it.

    A verb that ends in the new segment has the number of the old one, so its line can be behind the first one of the new."""
    with open(index, "rb") as f:
        f.seek(max(0, realtime.place(index, "segment", segment) - 50_000))
        for line in f:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get("segment", 0) > segment:
                break
            if row["type"] == "segment" and row["segment"] == segment:
                return row["reason"]
    return None


def start(run, segment, keep=None):
    """{"armor", "most", "bars", "find", "whole"} at the beginning of a segment, from those before it. FIND gives [name, part, color] of a bar by its id, or None:
    one that comes back with a new body is not told again, only its end is. WHOLE is false when a segment is missing that was not looked through yet.

    A new body (after a death or a restart) begins without armor and tells what it puts on. Then, and in another dimension, no bar goes on."""
    folder = run / "recording"

    def look(n):
        path = folder / f"segment-{n:06d}.mcpr"
        return ended(path, keep, n >= segment - OPEN) if n > 0 and path.exists() else None

    def find(which, before=segment):
        part = None
        for n in range(before - 1, max(0, before - 1 - FAR), -1):
            if each := look(n):
                part = each["changed"].get(which) if part is None else part
                if which in each["named"]:
                    name, last, color = each["named"][which]
                    return [name, last if part is None else part, color]
        return None

    armor = most = None
    chain, going, whole = [], True, False  # the segments whose bars go on, the newest first, and whether the one before belongs to them
    for n in range(segment - 1, segment - 1 - FAR, -1):
        why = reason(folder / "index.jsonl", n + 1)
        each = look(n) if why in ("length", "dimension") else None
        if why in ("start", "respawn") or each and why == "dimension" and each["dead"]:
            armor, most, whole = 0 if armor is None else armor, 20 if most is None else most, True
            break
        if not each:
            break
        going = going and why == "length"
        if going:
            chain.append((n, each))
        armor, most = each["armor"] if armor is None else armor, each["most"] if most is None else most
        if armor is not None and most is not None and not going:
            whole = True
            break
    bars = {}
    for n, each in reversed(chain):
        for which, part in each["changed"].items():
            if which not in bars and which not in each["gone"] and (named := find(which, n)):
                bars[which] = named
            if part is not None:
                told(bars, which, 2, part)
        for which in each["gone"]:
            bars.pop(which, None)
        bars.update(each["bars"])
    return {"armor": armor, "most": most, "bars": bars, "find": find, "whole": whole}


def warm(run, keep, stop=lambda: False):
    """Look through all finished segments, so that no clip has to wait for it and each knows everything before it. Three minutes for 600 the first time.
    STOP() is asked before each of them. One that cannot be read is passed over."""
    for path in sorted((run / "recording").glob("segment-*.mcpr")):
        if stop():
            return
        try:
            ended(path, keep)
        except Exception as e:
            print("cannot read", path.name, type(e).__name__, str(e)[:300], flush=True)


# --- Texts -------------------------------------------------------------------------------------------------------------

def game(run):
    """The folder of the installed game with the pack of a run, or None."""
    entry = camera.CAMERAS.get(camera.pack_of(run))
    folder = entry and camera.INSTANCES / entry["instance"] / "minecraft"
    return folder if folder and folder.is_dir() else None


@functools.lru_cache(4)
def english(folder, keep=None):
    """{key: text} of the game, its mods and the pack, as the game FOLDER has them. It takes a second, so KEEP gets a copy: private, like all assets."""
    if not folder:
        return {}
    jars = [camera.INSTANCES.parent / "libraries/com/mojang/minecraft/1.12.2/minecraft-1.12.2-client.jar", *sorted((folder / "mods").rglob("*.jar"))]
    jars = [jar for jar in jars if jar.is_file()]
    mark = hashlib.md5("".join(f"{jar.name} {jar.stat().st_size}\n" for jar in jars).encode()).hexdigest()
    saved = keep and keep / "english.json"
    if saved and saved.exists():
        try:
            old = json.loads(saved.read_text(encoding="utf-8"))
            if old.pop("", None) == mark:
                return old
        except ValueError:
            pass
    out = {}

    def add(data):
        for line in data.decode("utf-8", "replace").splitlines():
            key, equals, value = line.partition("=")
            if equals and not line.startswith("#"):
                out[key.strip()] = value

    for jar in jars:
        try:
            with zipfile.ZipFile(jar) as z:
                for name in z.namelist():
                    if name.startswith("assets/") and name.lower().endswith("/lang/en_us.lang"):
                        add(z.read(name))
        except (OSError, zipfile.BadZipFile):
            pass
    for place in ("resourcepacks/pack/assets", "resources"):
        for path in sorted((folder / place).glob("*/lang/en_us.lang")):
            add(path.read_bytes())
    if saved:
        write(saved, {"": mark, **out})
    return out


def plain(component, texts):
    """The words of a chat component: JSON as text, or what it holds. TEXTS() gives the texts of the game, only asked for when a key needs them."""
    if isinstance(component, str) and component[:1] in ("{", "[", '"'):
        try:
            component = json.loads(component)
        except ValueError:
            pass

    def words(o):
        if isinstance(o, list):
            return "".join(map(words, o))
        if not isinstance(o, dict):
            return str(o)
        own = o.get("text") or ""
        if not own and "translate" in o:
            own = filled(texts().get(o["translate"], o["translate"]), [words(each) for each in o.get("with", [])])
        elif not own:
            own = str(o["score"].get("value", "")) if isinstance(o.get("score"), dict) else o.get("selector") or o.get("keybind") or ""
        return own + "".join(map(words, o.get("extra", [])))
    return re.sub("§.", "", words(component)).strip()


def filled(form, values):
    """A text of the game with its places filled: %s in their order, %1$s by number."""
    order = iter(values)

    def one(found):
        if found[0] == "%%":
            return "%"
        return (values[int(found[1]) - 1] if 0 < int(found[1]) <= len(values) else "") if found[1] else next(order, "")
    return re.sub(r"%(?:(\d+)\$)?[sdf]|%%", one, form)


def title(name):
    """the_dark_realm -> The Dark Realm"""
    return " ".join(w if i and w in ("of", "the", "and") else w[:1].upper() + w[1:] for i, w in enumerate(re.split(r"[_. ]+", name)))


def dimension(which, types=()):
    """The name of a dimension in English. TYPES is {number: name of its type}, which every segment tells: dimensions()."""
    kind = dict(types).get(which, "").rpartition(":")[2]
    return FIXED.get(which) or PLACES.get(kind) or (title(kind.rpartition(".")[2]) if kind else f"Dimension {which}")


def dimensions(packets):
    """{number: name} of all dimensions that a segment knows, for other parts of the page."""
    types = {}
    for ms, kind, at, _ in walk(packets):
        if kind == JOIN:
            break
        if kind == MESSAGE and packets.startswith(CHANNELS[2], at):
            types.update([kind_of(packets, at)])
    return {**FIXED, **{which: dimension(which, types) for which in types}}


def kind_of(packets, at):
    """(number, type) of a dimension from Forge's message."""
    which, size = struct.unpack_from(">ih", packets, at + 7)
    return which, packets[at + 13:at + 13 + size].decode("utf-8", "replace")


def biome(name):
    """minecraft:extreme_hills -> Extreme Hills. The recording has only the names of the registry."""
    return title(name.partition(":")[2] or name)


def effect(name, texts):
    """(name in English, place of the icon or None, good) of an effect with this name in the registry."""
    mod, _, own = name.partition(":")
    if mod == "minecraft" and own in VANILLA:
        key, icon, good = VANILLA[own]
        shown = texts().get("effect." + key) or title(own)
    else:
        spare, icon, good = MODS.get(name, (None, None, True))
        keys = own, f"effect.{mod}.{own}", f"{mod}.potion.{own}", f"potion.{mod}.{own}", f"potions.{mod}.{own}", f"{mod}.effect.{own}", f"effect.{own}", f"potion.{own}"
        shown = spare or next((texts()[key] for key in keys if key in texts()), None) or title(own)
    return shown, icon and [18 * icon[0], 198 + 18 * icon[1]], good


# --- The film ----------------------------------------------------------------------------------------------------------

class Film:
    """Where the milliseconds of a recording are in a film. LINE is [[film ms, recording ms], ...]."""

    def __init__(self, line):
        self.line = [[at, max(FIRST, ms)] for at, ms in line]
        self.stops = [ms for _, ms in self.line]
        self.first, self.last, self.length = self.stops[0], self.stops[-1], self.line[-1][0] / 1000

    def at(self, ms):
        """The second at which a packet of this moment is there: the first one, when the film stands still there."""
        i = bisect.bisect_left(self.stops, ms)
        if i == 0:
            return 0.0
        (f0, r0), (f1, r1) = self.line[i - 1:i + 1] if i < len(self.line) else self.line[-2:]
        return round((f0 + (f1 - f0) * (min(ms, r1) - r0) / max(1, r1 - r0)) / 1000, 3)

    def ms(self, t):
        """And the other way."""
        t *= 1000
        for (f0, r0), (f1, r1) in zip(self.line, self.line[1:]):
            if t <= f1:
                return r0 + (r1 - r0) * max(0, t - f0) / max(1, f1 - f0)
        return self.last


class Rows:
    """The rows of one kind: only where something changed, one for each moment."""

    def __init__(self):
        self.rows = []

    def add(self, t, *values):
        values = list(values)
        if self.rows and self.rows[-1][0] == t:
            self.rows.pop()
        if not self.rows or self.rows[-1][1:] != values:
            self.rows.append([t, *values])


def line(clip, rows, events):
    """The film line of a clip that was made before, from its plan: the plan has the film by the clock, the index and the transcript have the game by the
    clock. ROWS and EVENTS are the lines of both around it."""
    begin, out = clip["from"], []
    found = [p for p in realtime.pieces(rows, realtime.runs(events), max(r["time"] for r in rows) / 1000) if p[2] == clip["segment"]]
    for a, b, f0, f1, why in clip["plan"]:
        if why or b <= a:
            continue
        for x, y, _, m0, m1, _ in realtime.between(found, begin + a, begin + b):
            for at, ms in ((x, m0), (y, m1)):
                film = round(1000 * (f0 + (f1 - f0) * (at - begin - a) / (b - a)))
                if not out or film > out[-1][0] and ms >= out[-1][1]:
                    out.append([film, ms])
    if not out:
        raise ValueError("the index has nothing about this clip")
    out[0][0] = 0
    if len(out) == 1:
        out.append([max(1, round(1000 * clip["seconds"])), out[0][1]])
    thin = out[:1]  # as realtime.clip() does it
    for mark in out[1:]:
        if mark is out[-1] or mark[0] - thin[-1][0] >= realtime.KEY:
            if mark is out[-1] and len(thin) > 1 and mark[0] - thin[-1][0] < realtime.KEY:
                thin.pop()
            thin.append(mark)
    return thin


def around(run, clip):
    """The lines of the index and of the transcript that line() needs, as Stream.around() reads them."""
    rows = list(realtime.part(run / "recording" / "index.jsonl", "time", 1000 * (clip["from"] - 60), 1000 * clip["to"]))
    return rows, list(realtime.part(run / "transcript.jsonl", "received", clip["from"] - 3600, clip["to"]))


# --- The facts ---------------------------------------------------------------------------------------------------------

def facts(packets, film_line, before, texts):
    """The answer of extra-<clip id>. BEFORE is from start(), TEXTS a function that gives the texts of the game, see english()."""
    film = Film(film_line)
    hud, effects, bosses, track, chat, over, chunks, biomes = Rows(), Rows(), Rows(), [], [], [], {}, {}
    now = {"health": None, "most": before["most"], "absorption": None, "food": None, "saturation": None, "armor": before["armor"], "air": None}
    active, bars, names, types, seen, clock, place = {}, dict(before["bars"]), dict(NUMBERS), {}, set(), [], None
    first, last = film.first, film.last
    which_dimension = 0
    packets_of_bars = []
    marks = {"hud": False, "effects": False}

    def row():
        full = lambda v, digits=2: None if v is None else round(v, digits)  # noqa: E731
        return (full(now["health"]), full(now["most"]), full(now["absorption"]), now["food"], full(now["saturation"]),
                None if now["armor"] is None else int(now["armor"]), None if now["air"] is None else max(0, min(300, now["air"])))

    def acting(ms):
        out = []
        for n, (level, until, quiet) in active.items():
            name = names.get(n, f"effect_{n}")
            if name in UNSEEN:
                continue
            shown, icon, good = effect(name, texts)
            out.append({"id": name, "name": shown, "level": level, "left": None if until is None else round(max(0, until - ms) / 1000, 2), "good": good,
                        "icon": icon, **({"picture": PICTURES[name]} if name in PICTURES else {}), **({"hidden": True} if quiet else {})})
        return out

    def settle(ms):
        """Write down what the packets of the last moment changed."""
        t = film.at(ms)
        if marks["hud"]:
            hud.add(t, *row())
        if marks["effects"]:
            effects.add(t, acting(max(ms, first)))
        marks.update(hud=False, effects=False)

    begun, moment = False, 0
    for ms, kind, at, end in walk(packets):
        if kind == BAR:  # also those after the film: the end of a bar tells that it was there
            packets_of_bars.append((ms, *bar(packets, at)))
            continue
        if ms > last:
            continue
        if not begun and ms > first:
            begun = True
            marks.update(hud=True, effects=True)
            settle(first)
        if begun and ms != moment:
            settle(moment)
        moment = ms
        if kind == HEALTH:
            now["health"] = struct.unpack_from(">f", packets, at)[0]
            now["food"], at = number(packets, at + 4)
            now["saturation"] = struct.unpack_from(">f", packets, at)[0]
            marks["hud"] = True
        elif kind == DATA or kind == SPAWN:
            if kind == SPAWN:
                place = *struct.unpack_from(">ddd", packets, at + 16), struct.unpack_from(">b", packets, at + 40)[0]
                at += 42
            values = data(packets, at)
            now["air"], now["absorption"] = values.get(1, now["air"]), values.get(11, now["absorption"])
            marks["hud"] = marks["hud"] or 1 in values or 11 in values
        elif kind == TELEPORT:
            place = *struct.unpack_from(">ddd", packets, at), struct.unpack_from(">b", packets, at + 24)[0]
            if ms > first:
                track.append((film.at(ms), place))
        elif kind == ATTRIBUTES:
            values = attributes(packets, at)
            now["armor"], now["most"] = values.get("generic.armor", now["armor"]), values.get("generic.maxHealth", now["most"])
            marks["hud"] = True
        elif kind == EFFECT:
            n, level = packets[at], packets[at + 1]
            ticks, at = number(packets, at + 2)
            active[n] = level + 1, None if ticks >= FOREVER else ms + 50 * ticks, not packets[at] & 2
            marks["effects"] = True
        elif kind == UNDO:
            if active.pop(packets[at], None):
                marks["effects"] = True
        elif kind == CHAT:
            what, at = text(packets, at)
            if ms > first or first <= FIRST:
                words = plain(what, texts)
                if words:
                    (over if packets[at] == 2 else chat).append([film.at(ms), words])
        elif kind == CHUNK:
            if here := ground(packets, at, end):
                chunks[here[0]] = here[1]
        elif kind == TIME:
            clock.append((ms, struct.unpack_from(">q", packets, at + 8)[0]))
        elif kind == JOIN:
            which_dimension = struct.unpack_from(">i", packets, at + 5)[0]
        elif packets.startswith(CHANNELS[0], at):
            if end - at == 15:
                now["saturation"] = struct.unpack_from(">f", packets, at + 11)[0]
                marks["hud"] = True
        elif packets.startswith(CHANNELS[1], at):
            if packets.startswith(b"\x11minecraft:potions", at + 9):
                count, at = number(packets, at + 27)
                for _ in range(count):
                    name, at = text(packets, at)
                    n, at = number(packets, at)
                    names[n] = name
            elif packets.startswith(b"\x10minecraft:biomes", at + 9):
                count, at = number(packets, at + 26)
                for _ in range(count):
                    name, at = text(packets, at)
                    n, at = number(packets, at)
                    biomes[n] = name
        else:
            types.update([kind_of(packets, at)])
        if place and ms <= first:
            track = [(0.0, place)]
    if not begun:
        marks.update(hud=True, effects=True)
        settle(first)
    settle(moment)

    # A bar of which only the end or a change is told was open from the start.
    for _, which, what, _ in packets_of_bars:
        if what and which not in seen and which not in bars and (named := before["find"](which)):
            bars[which] = named
        seen.add(which)
    look = lambda: [{"name": plain(name, texts), "part": round(max(0, min(1, part)), 3), "color": COLORS[color] if color < 7 else "purple"}  # noqa: E731
                    for name, part, color in bars.values()]
    if not packets_of_bars or packets_of_bars[0][0] > first:
        bosses.add(0.0, look())
    for i, (ms, *change) in enumerate(packets_of_bars):
        if ms > last:
            break
        told(bars, *change)
        after = packets_of_bars[i + 1][0] if i + 1 < len(packets_of_bars) else None
        if ms != after and (ms >= first or after is None or after > first):
            bosses.add(film.at(ms), look())
    places, lands = way(track), Rows()
    for t, x, _, z, _ in places:
        x, z = math.floor(x), math.floor(z)
        if (at := chunks.get((x >> 4, z >> 4))) is not None and (name := biomes.get(packets[at + 16 * (z & 15) + (x & 15)])):
            lands.add(t, biome(name))
    return {"hud": hud.rows, "effects": effects.rows, "bosses": bosses.rows, "chat": chat, "over": over, "track": places, "biome": lands.rows,
            "world": days(clock, film, which_dimension, dimension(which_dimension, types)),
            "whole": before["whole"]}


def way(track):
    """[[t, x, y, z, yaw]], at most ten in a second. The place where he stops is always one of them."""
    out, left = [], None

    def put(t, place):
        x, y, z, turn = place
        row = [round(x, 2), round(y, 2), round(z, 2), round(turn * 360 / 256, 1)]
        if not out or row != out[-1][1:]:
            out.append([round(t, 3), *row])

    for t, place in track:
        if left and t - left[0] >= 2 * OFTEN:
            put(max(left[0], out[-1][0] + OFTEN), left[1])
            left = None
        if not out or t - out[-1][0] >= OFTEN - 1e-6:
            put(t, place)
            left = None
        else:
            left = t, place
    if left:  # there is no room for one more before the end of the film, so it takes the place of the last one
        if len(out) > 1:
            out.pop()
        put(left[0], left[1])
    return out


def days(clock, film, which, name):
    """[[t, dimension, its name, time of the day, day]]. The game tells the time once a second, and it goes on by itself. A negative one stands still."""
    out, t = [], 0.0
    while clock:
        ms = film.ms(t)
        since, time = clock[max(0, bisect.bisect_right(clock, (ms, 1 << 62)) - 1)]
        time = -time if time < 0 else time + max(0, int((ms - since) / 50))
        if not out or out[-1][3:] != [time % 24000, time // 24000]:
            out.append([round(t, 3), which, name, time % 24000, time // 24000])
        if t >= film.length:
            break
        t = min(film.length, t + HOURS)
    return out or [[0.0, which, name, None, None]]


# --- For the page ------------------------------------------------------------------------------------------------------

def make(run, segment, packets, film_line, keep=None):
    """facts() of a clip while it is made. PACKETS and FILM_LINE are those that go to the camera. KEEP is a private folder for what other clips need too."""
    return facts(packets, film_line, start(run, segment, keep), lambda: english(game(run), keep))


def filed(clip, folder):
    """The answer of known() when it is there already, else None."""
    try:
        old = json.loads((folder / FILE).read_text(encoding="utf-8"))
        return old if old.get("id") == clip["id"] and "biome" in old else None  # the first ones had no biome
    except (OSError, ValueError, AttributeError):
        return None


def known(run, clip, folder, keep=None):
    """facts() of a clip that was filmed before; CLIP is its scene.json and FOLDER where that is. The answer stays there as extra.json, see save(). The id tells
    whether it is of this clip, because the folder gets another one some day."""
    if old := filed(clip, folder):
        return old
    path = run / "recording" / f"segment-{clip['segment']:06d}.mcpr"
    path = path if path.exists() else path.with_name(path.name + ".part")
    out = {"id": clip["id"], **make(run, clip["segment"], recording(path), clip.get("line") or line(clip, *around(run, clip)), keep)}
    return save(folder, out)


def save(folder, out):
    """Keep the facts in the folder of their clip, with its id: {"id": ..., **make(...)}. Not while warm() has not come to all segments that they need."""
    if out["whole"]:
        write(folder / FILE, out)
    return out


def gentle():
    """This thread only gets what others leave of the processor."""
    try:
        os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 19)
    except OSError:
        pass


def give_back():
    """Free memory goes back to the computer. By itself the C library keeps some 60 MB more of it."""
    try:
        ctypes.CDLL(None).malloc_trim(0)
    except (OSError, AttributeError):  # another C library
        pass


class Facts:
    """The answers of extra-<clip id> for the page and for stream.py. One thread works them all out, one after the other: a segment takes up to 235 MB for
    a moment, and each thread that ever did it would keep that much for itself. Nobody waits long for it, and what fails is empty and tried again later,
    so neither the camera nor the page depends on it."""
    WAIT, ROOM = 20, 8  # seconds that a question waits for its answer, and how many may wait
    AGAIN = 45  # seconds until an answer is worked out again that is empty or not whole
    EMPTY = {"hud": [], "effects": [], "bosses": [], "chat": [], "over": [], "track": [], "biome": [], "world": [], "whole": False}

    def __init__(self, run, keep, folder):
        """KEEP is a private folder for what many clips need, FOLDER the one with a folder for each clip."""
        self.run, self.keep, self.folder = run, keep, folder
        self.room, self.brief = threading.BoundedSemaphore(self.ROOM), {}
        self.pool, self.process, self.ended = concurrent.futures.ThreadPoolExecutor(1, initializer=gentle), None, False

    def begin(self, segment, packets, film_line):
        """Work the facts of a new clip out while the camera films it. The answer goes to end()."""
        begun = self.pool.submit(lambda: make(self.run, segment, packets, film_line, self.keep))
        begun.add_done_callback(lambda _: give_back())
        return begun

    def end(self, begun, clip):
        """The clip is there. Its facts are kept beside it, at once or when they are ready."""
        def ready(done):
            try:
                save(self.folder / clip["place"], {"id": clip["id"], **done.result()})
            except Exception as e:  # then answer() makes them when somebody looks at the clip
                print("no facts of a clip:", type(e).__name__, str(e)[:300], flush=True)
        begun.add_done_callback(ready)

    def answer(self, clip):
        """The facts of a clip, None when too many wait for others."""
        if old := filed(clip, self.folder / clip["place"]) or self.recent(clip):
            return old
        if not self.room.acquire(blocking=False):
            return None
        try:
            job = self.pool.submit(self.old, clip)
            try:
                return job.result(self.WAIT)
            except (concurrent.futures.TimeoutError, concurrent.futures.CancelledError):
                job.cancel()
                return None
        except RuntimeError:  # the page ends
            return None
        finally:
            self.room.release()

    def old(self, clip):
        """The facts of a clip that was filmed before."""
        if old := filed(clip, self.folder / clip["place"]) or self.recent(clip):  # it was made meanwhile
            return old
        try:
            (self.folder / clip["place"]).mkdir(parents=True, exist_ok=True)
            out = known(self.run, clip, self.folder / clip["place"], self.keep)
        except Exception as e:
            print("no facts of a clip:", type(e).__name__, str(e)[:300], flush=True)
            out = {"id": clip["id"], **self.EMPTY}
        give_back()
        if not out["whole"]:
            self.brief = {n: old for n, old in self.brief.copy().items() if time.time() - old[0] < self.AGAIN}
            self.brief[clip["id"]] = time.time(), out
        return out

    def recent(self, clip):
        at, out = self.brief.get(clip["id"], (0, None))
        return out if time.time() - at < self.AGAIN else None

    def lacks(self):
        """Whether a finished segment was not looked through yet."""
        there = {path.stem for path in self.keep.glob("segment-*.json")}
        return any(path.stem not in there for path in (self.run / "recording").glob("segment-*.mcpr"))

    def warm(self):
        """Run warm() in a process of its own and wait for its end. It stops when this program is gone."""
        if self.ended:
            return
        self.keep.mkdir(parents=True, exist_ok=True)
        with open(self.keep / "warm.log", "wb") as log:
            self.process = subprocess.Popen([sys.executable, str(pathlib.Path(__file__).resolve()), str(self.run), "--warm", str(self.keep)],
                                            stdin=subprocess.DEVNULL, stdout=log, stderr=log)
        self.process.wait()

    def stop(self):
        self.ended = True
        if self.process and self.process.poll() is None:
            self.process.terminate()
        self.pool.shutdown(wait=False, cancel_futures=True)


def main():
    if sys.argv[2] == "--warm":
        parent = os.getppid()
        os.setpriority(os.PRIO_PROCESS, 0, 19)
        return warm(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[3]), lambda: os.getppid() != parent)
    run, folder = map(pathlib.Path, sys.argv[1:3])
    clip = json.loads((folder / "scene.json").read_text(encoding="utf-8"))
    out = make(run, clip["segment"], recording(run / "recording" / f"segment-{clip['segment']:06d}.mcpr"), line(clip, *around(run, clip)))
    for name, rows in out.items():
        print(name, "" if isinstance(rows, bool) else f"{len(rows)} rows", *([json.dumps(each) for each in rows[:12]] if isinstance(rows, list) else [rows]), sep="\n   ")


if __name__ == "__main__":
    main()
