"""Turn the recording of a run into a page that shows it in 3D, without Minecraft.

    python3 harness/make_viewer.py RUN                    # writes results/runs/RUN/viewer.html
    python3 harness/make_viewer.py FOLDER --out FILE      # any folder with segments and index.jsonl
    python3 harness/make_viewer.py RUN --segments 3-7     # only a part

RUN is a folder in results/runs. A big run becomes a page plus a folder of data files next to it; keep them together. --one-file
prevents that. The page holds textures of the mods and texts of the model: it is for private viewing, never publish it.
How it works: docs/recording.md, "The viewer".
"""
import argparse
import array
import base64
import bisect
import json
import pathlib
import struct
import sys
import time
import zlib

from pack import DEFAULT, ROOT, Pack
from watch import RUNS, rows

sys.path[:0] = [str(ROOT / "tests" / "campaign"), str(ROOT / "harness" / "viewer")]
from assets import Assets  # noqa: E402
from read_recording import Buffer, packets, segments  # noqa: E402

HERE = ROOT / "harness" / "viewer"
FAR = 6  # chunks around the player's way that are kept
ONE_FILE = 40e6  # bytes; more than this goes into files of its own
OBJECTS = {1: "boat", 2: "item", 10: "minecart", 50: "tnt", 51: "ender_crystal", 60: "arrow", 61: "snowball", 62: "egg", 63: "fireball",
           64: "small_fireball", 65: "ender_pearl", 70: "falling_block", 71: "item_frame", 73: "potion", 75: "xp_bottle", 78: "armor_stand"}
TWO_LEGS = ("zombie", "skeleton", "husk", "stray", "pigman", "villager", "witch", "enderman", "vindicator", "evoker", "golem", "armor_stand", "player")
FOUR_LEGS = ("pig", "cow", "sheep", "wolf", "horse", "ocelot", "bear", "llama", "mooshroom", "spider", "donkey", "mule", "creeper")
COLOURS = {"zombie_pigman": "d99a94", "zombie": "4f8a45", "skeleton": "c9c9c9", "creeper": "5cb04c", "spider": "4a3d36", "cave_spider": "1d4a54", "pig": "eda7a5",
           "cow": "5a4334", "sheep": "e6e6e6", "chicken": "f0f0f0", "enderman": "1b1b1f", "blaze": "f0b03a", "slime": "79c266", "bat": "4d4034",
           "villager": "a9765a", "wither": "2b2b2b", "squid": "2d4b63", "witch": "5c4a78", "ghast": "ececec", "xp_orb": "b4f03c", "arrow": "9b7a48",
           "wolf": "cfcaca", "horse": "8d6238", "mooshroom": "a02a26", "rabbit": "a1835f", "tnt": "c23b22"}


def angle(b):
    return round(b * 360 / 256) % 360


def pack(data, level=9):
    return base64.b64encode(zlib.compress(data, level, wbits=-15) if sys.version_info >= (3, 11) else
                            zlib.compress(data, level)[2:-4]).decode("ascii")


class Looks:
    """Numbers for the blocks, items and entities that appear. The page gets one table for the whole run."""

    def __init__(self, assets, entities):
        self.assets, self.entities = assets, entities
        self.blocks, self.block_no = [{"name": "Air"}], {"minecraft:air:0": 0}
        self.items, self.item_no, self.kinds, self.kind_no = [], {}, [], {}
        self.by_spawn = {e["spawn"]: (name, e) for name, e in entities.items() if "spawn" in e}

    def block(self, name, meta):
        key = f"{name}:{meta}"
        if key not in self.block_no:
            look = self.assets.block(name, meta) if name else {"name": "Unknown block", "quads": [], "solid": False, "misty": False}
            if name and not look["quads"]:
                self.block_no[key] = 0
                return 0
            self.block_no[key] = len(self.blocks)
            entry = {"name": look["name"], "id": key, "q": [
                [*(round(v, 3) for p in points for v in p), *(round(v, 2) for w in uv for v in w), tile, cull] for points, uv, tile, cull in look["quads"]]}
            for k in ("solid", "misty"):
                if look[k]:
                    entry[k] = 1
            if "front" in look:
                entry["front"] = look["front"]
            self.blocks.append(entry)
        return self.block_no[key]

    def item(self, name, meta):
        key = f"{name}:{meta}"
        if key not in self.item_no:
            look = self.assets.item(name, meta) if name else {"name": "Unknown item", "tile": 0}
            entry = {"name": look["name"]}
            number = self.block(name, look["block"]) if "block" in look else 0
            if number:
                quads = self.blocks[number]["q"]
                entry.update(block=number, tile=next((q[20] for q in quads if q[21] == 3), quads[0][20]))
            else:
                entry["tile"] = look.get("tile", 0)
            self.item_no[key] = len(self.items)
            self.items.append(entry)
        return self.item_no[key]

    def kind(self, name):
        """name: a registry name, or "mod number" for the entities that Forge announces."""
        if name not in self.kind_no:
            registry, e = self.by_spawn.get(name) or (name, self.entities.get(name, {}))
            short = registry.partition(":")[2] or registry
            if short == "player":  # the game does not list him among the entities
                e = {"width": 0.6, "height": 1.8, **e}
            shape = "item" if short == "item" else "player" if short == "player" else "block" if short == "falling_block" else \
                "two" if any(w in short for w in TWO_LEGS) else "four" if any(w in short for w in FOUR_LEGS) else "box"
            colour = next((c for k, c in COLOURS.items() if k in short), None) or f"{zlib.crc32(short.encode()) & 0x7f7f7f | 0x404040:06x}"
            self.kind_no[name] = len(self.kinds)
            self.kinds.append({"name": short.replace("_", " ").capitalize(), "shape": shape, "w": round(e.get("width", 0.6), 2),
                               "h": round(e.get("height", 0.9), 2), "color": [int(colour[i:i + 2], 16) for i in (0, 2, 4)]})
        return self.kind_no[name]


class Segment:
    """One segment as a list of events [ms, letter, ...] and a block of bytes for the chunks. The letters are explained in viewer.js."""

    def __init__(self, path, looks, registries):
        self.looks, self.registries = looks, registries
        self.events, self.blob, self.ids = [], bytearray(), {}
        self.at, self.states, self.parts = {}, {}, None
        self.me = self.dimension = None
        self.windows, self.way, self.ms, self.faults = {}, set(), 0, 0
        first = True
        for ms, kind, b in packets(path):
            self.ms = max(self.ms, ms)
            handler = HANDLERS.get(kind)
            if not first and handler:
                try:
                    handler(self, b)
                except (EOFError, IndexError, KeyError, ValueError, struct.error, UnicodeDecodeError):
                    self.faults += 1
            first = False
        near = {(x + dx, z + dz) for x, z in self.way for dx in range(-FAR, FAR + 1) for dz in range(-FAR, FAR + 1)}
        if near:
            self.events = [e for e in self.events if e[1] != "c" or (e[2], e[3]) in near]
        # Only the chunks that stay go into the blob.
        for e in self.events:
            if e[1] == "c":
                for s in e[5]:
                    data, s[3] = s[3], len(self.blob)
                    self.blob += data

    def add(self, letter, *values):
        self.events.append([self.ms, letter, *values])

    def look(self, state):
        if state not in self.states:
            self.states[state] = self.looks.block(self.ids.get("minecraft:blocks", {}).get(state >> 4), state & 15)
        return self.states[state]

    def item(self, i):
        return -1 if i is None else self.looks.item(self.ids.get("minecraft:items", {}).get(i["id"]), i["meta"])

    def message(self, b):
        channel = b.text()
        if channel == "FML|MP":
            if self.parts is None:
                self.parts = [b.text(), b.unpack("B"), b.unpack("i"), []]
                return
            b.bytes(1)
            self.parts[1] -= 1
            self.parts[3].append(b.data[b.at:])
            if self.parts[1]:
                return
            channel, b, self.parts = self.parts[0], Buffer(b"".join(self.parts[3])), None
        if channel == "FML|HS" and b.unpack("b") == 3:
            # Every segment repeats the same long tables: read each only once.
            key = zlib.crc32(b.data), len(b.data)
            if key not in self.registries:
                b.unpack("?")
                registry, ids = b.text(), {}
                for _ in range(b.varint()):
                    entry = b.text()
                    ids[b.varint()] = entry
                self.registries[key] = registry, ids
            registry, ids = self.registries[key]
            self.ids[registry] = ids
        elif channel == "FML" and b.unpack("b") == 2:
            entity, mod, number = b.unpack("i"), b.text(), b.unpack("i")
            b.bytes(16)
            at = b.unpack("ddd")
            self.spawn(entity, self.looks.kind(f"{mod} {number}"), at, angle(b.unpack("b")))

    # --- World ---

    def join(self, b):
        self.me, _, self.dimension = b.unpack("iBi")

    def respawn(self, b):
        self.dimension = b.unpack("i")
        self.at.clear()
        self.add("X")

    def chunk(self, b):
        cx, cz, full = b.unpack("ii?")
        mask = b.varint()
        size = b.varint()
        start, end = b.at, b.at + size
        for light in (4096, 2048):
            b.at, found = start, []
            try:
                for y in range(16):
                    if mask >> y & 1:
                        bits = b.unpack("B")
                        palette = [b.varint() for _ in range(b.varint())]
                        longs = array.array("Q", b.bytes(8 * b.varint()))
                        b.bytes(light)
                        found.append((y, bits, palette, longs))
            except (EOFError, IndexError, struct.error):
                continue
            if b.at + (256 if full else 0) == end:
                break
        else:
            raise ValueError("unknown chunk layout")
        b.at = end
        out = []
        for y, bits, palette, longs in found:
            longs.byteswap()  # now one row of little-endian bits
            if not palette:
                bits, palette, longs = self.shrink(bits, longs)
            looks = [self.look(p) for p in palette]
            if any(looks) or not full:
                out.append([y, bits, looks, longs.tobytes()])
        self.add("c", cx, cz, int(full), out)
        for _ in range(b.varint()):
            self.tile(b.nbt())

    @staticmethod
    def shrink(bits, longs):
        """A section without a palette gets one, with 16 bits per block."""
        raw, mask = longs.tobytes() + bytes(4), (1 << bits) - 1
        values = [int.from_bytes(raw[i * bits >> 3:(i * bits >> 3) + 4], "little") >> (i * bits & 7) & mask for i in range(4096)]
        palette = list(dict.fromkeys(values))
        number = {v: i for i, v in enumerate(palette)}
        return 16, palette, array.array("H", (number[v] for v in values))

    def tile(self, t):
        if t and "x" in t and str(t.get("id", "")).startswith("thermalexpansion") and isinstance(t.get("Facing"), int):
            self.add("f", t["x"], t["y"], t["z"], t["Facing"])

    def tile_update(self, b):
        x, y, z = b.position()
        b.unpack("B")
        self.tile({**(b.nbt() or {}), "x": x, "y": y, "z": z})

    def change(self, b):
        self.add("b", *b.position(), self.look(b.varint()))

    def changes(self, b):
        cx, cz = b.unpack("ii")
        for _ in range(b.varint()):
            xz, y = b.unpack("BB")
            self.add("b", cx * 16 + (xz >> 4), y, cz * 16 + (xz & 15), self.look(b.varint()))

    def unload(self, b):
        self.add("u", *b.unpack("ii"))

    def cracks(self, b):
        b.varint()
        self.add("k", *b.position(), b.unpack("b"))

    # --- Entities ---

    def spawn(self, entity, kind, at, yaw, extra=-1):
        self.at[entity] = [round(v * 4096) for v in at]
        self.add("e", entity, kind, *(round(v, 2) for v in at), yaw, extra)
        self.walked(entity)

    def walked(self, entity):
        if entity == self.me:
            x, _, z = self.at[entity]
            self.way.add((x >> 16, z >> 16))

    def player(self, b):
        entity = b.varint()
        b.bytes(16)
        self.spawn(entity, self.looks.kind("minecraft:player"), b.unpack("ddd"), angle(b.unpack("b")))

    def object(self, b):
        entity = b.varint()
        b.bytes(16)
        kind = OBJECTS.get(b.unpack("b"), "object")
        at = b.unpack("ddd")
        _, yaw = b.unpack("bb")
        data = b.unpack("i")
        self.spawn(entity, self.looks.kind("minecraft:" + kind), at, angle(yaw),
                   self.look((data & 4095) << 4 | data >> 12 & 15) if kind == "falling_block" else -1)

    def orb(self, b):
        self.spawn(b.varint(), self.looks.kind("minecraft:xp_orb"), b.unpack("ddd"), 0)

    def mob(self, b):
        entity = b.varint()
        b.bytes(16)
        name = self.ids.get("minecraft:entities", {}).get(b.varint(), "minecraft:unknown")
        self.spawn(entity, self.looks.kind(name), b.unpack("ddd"), angle(b.unpack("b")))

    def move(self, b, turn=False):
        entity = b.varint()
        delta = b.unpack("hhh")
        if entity in self.at:
            self.at[entity] = [a + d for a, d in zip(self.at[entity], delta)]
            self.add("m", entity, *(round(v / 4096, 2) for v in self.at[entity]), *([angle(b.unpack("b"))] if turn else []))
            self.walked(entity)

    def teleport(self, b):
        entity = b.varint()
        at = b.unpack("ddd")
        if entity in self.at:
            self.at[entity] = [round(v * 4096) for v in at]
            self.add("m", entity, *(round(v, 2) for v in at), angle(b.unpack("b")))
            self.walked(entity)

    def turn(self, b):
        entity = b.varint()
        yaw, pitch = b.unpack("bb")
        self.add("r", entity, angle(yaw), round(pitch * 360 / 256))

    def head(self, b):
        self.add("h", b.varint(), angle(b.unpack("b")))

    def swing(self, b):
        entity = b.varint()
        if b.unpack("B") in (0, 3):
            self.add("s", entity)

    def destroy(self, b):
        gone = [b.varint() for _ in range(b.varint())]
        for entity in gone:
            self.at.pop(entity, None)
        self.add("d", *gone)

    def equipment(self, b):
        entity, slot = b.varint(), b.varint()
        self.add("q", entity, slot, self.item(b.item()))

    def data(self, b):
        """Of the entity data only the stack of a dropped item matters."""
        entity = b.varint()
        while (key := b.unpack("B")) != 255:
            kind = b.varint()
            if kind == 5:
                value = b.item()
                if key == 6:
                    self.add("i", entity, self.item(value), value["count"] if value else 0)
            elif kind in (0, 6):
                b.bytes(1)
            elif kind in (1, 10, 12):
                b.varint()
            elif kind == 2:
                b.bytes(4)
            elif kind in (3, 4):
                b.text()
            elif kind == 7:
                b.bytes(12)
            elif kind == 8:
                b.bytes(8)
            elif kind in (9, 11):
                if b.unpack("?"):
                    b.bytes(8 if kind == 9 else 16)
            elif kind == 13:
                b.nbt()
            else:
                return

    # --- The player's own things ---

    def slot(self, window, slot, item):
        """Tell the page about a slot of the player's inventory, also when it is seen through the window of a block."""
        if window == -2:  # numbered as in the inventory: 0-8 is the bar, then the rest
            slot = slot + 36 if slot < 9 else slot
        elif window != 0:
            if window not in self.windows or slot < self.windows[window] - 36:
                return
            slot += 45 - self.windows[window]
        if 0 <= slot < 46:
            self.add("v", slot, self.item(item), item["count"] if item else 0)

    def slots(self, b):
        window, n = b.unpack("Bh")
        self.windows[window] = n
        for i in range(n):
            self.slot(window, i, b.item())

    def one_slot(self, b):
        window, slot = b.unpack("bh")
        self.slot(window, slot, b.item())

    def open(self, b):
        b.unpack("B")
        b.text()
        self.add("w", plain(b.text()))

    def close(self, b):
        self.add("w", "")

    def held(self, b):
        self.add("x", b.unpack("b"))

    def health(self, b):
        health = b.unpack("f")
        self.add("H", round(health, 1), b.varint())

    def chat(self, b):
        text = plain(b.text())
        if b.unpack("b") != 2 and text.strip():
            self.add("t", text[:500])


HANDLERS = {
    0x00: Segment.object, 0x01: Segment.orb, 0x03: Segment.mob, 0x05: Segment.player, 0x06: Segment.swing, 0x08: Segment.cracks, 0x09: Segment.tile_update,
    0x0B: Segment.change, 0x0F: Segment.chat, 0x10: Segment.changes, 0x12: Segment.close, 0x13: Segment.open, 0x14: Segment.slots, 0x16: Segment.one_slot,
    0x18: Segment.message, 0x1D: Segment.unload, 0x20: Segment.chunk, 0x23: Segment.join, 0x26: Segment.move, 0x27: lambda s, b: s.move(b, True),
    0x28: Segment.turn, 0x32: Segment.destroy, 0x35: Segment.respawn, 0x36: Segment.head, 0x3A: Segment.held, 0x3C: Segment.data, 0x3F: Segment.equipment,
    0x41: Segment.health, 0x4C: Segment.teleport,
}


def plain(text):
    """The words of a chat component."""
    def words(o):
        if isinstance(o, list):
            return "".join(map(words, o))
        if not isinstance(o, dict):
            return str(o)
        own = o.get("text") or " ".join([o.get("translate", ""), *map(words, o.get("with", []))]).strip()
        return own + "".join(map(words, o.get("extra", [])))
    try:
        text = words(json.loads(text))
    except ValueError:
        pass
    out, skip = [], False
    for c in text:
        if c == "§":
            skip = True
        elif skip:
            skip = False
        else:
            out.append(c)
    return "".join(out)


# --- What the model did ----------------------------------------------------------------------------------------------

def short(text, n):
    text = text.strip()
    return text if len(text) <= n else text[:n * 2 // 3] + f"\n[{len(text) - n} characters left out]\n" + text[-n // 3:]


def said(run):
    """(clock ms, kind, text) from the model's transcript."""
    for e in rows(run / "transcript.jsonl"):
        clock = 1000 * (e.get("received") or e.get("time") or 0)
        if e.get("type") == "runner":
            yield clock, "runner", short(str(e.get("message", "")), 800)
        elif e.get("type") in ("assistant", "user") and isinstance(e.get("message", {}).get("content"), list):
            for p in e["message"]["content"]:
                if p.get("type") == "text":
                    yield clock, "say", short(p["text"], 4000)
                elif p.get("type") == "tool_use":
                    given = p.get("input", {})
                    yield clock, "code", short(given.get("code") or " ".join(map(str, (p["name"].split("__")[-1], given.get("path", ""), given.get("content", "")))), 4000)
                elif p.get("type") == "tool_result":
                    c = p.get("content")
                    text = c if isinstance(c, str) else "\n".join(q.get("text", "") for q in c or [])
                    if text.strip():
                        yield clock, "fault" if p.get("is_error") else "reply", short(text, 1500)


def told(args):
    """The arguments of a verb in a few words."""
    args, out = dict(args), []
    if all(k in args for k in "xyz"):
        out.append(f"{args.pop('x')} {args.pop('y')} {args.pop('z')}")
    out += [str(v) if k in ("item", "slot", "command", "id") else f"{k} {json.dumps(v) if isinstance(v, (dict, list)) else v}" for k, v in args.items()]
    return " ".join(out)[:200]


class Log:
    """What happened by segment: [ms, kind, text, more...] in the order of the clock. A long run has millions of actions, so
    they stay compressed until their segment is written."""

    def __init__(self, run, folder, numbers):
        self.heads, self.ends = {}, {}
        self.packed = {n: [] for n in numbers}
        self.fresh = {}
        self.told = {n: [] for n in numbers}
        places, clocks, starts, ends = (array.array("q") for _ in range(4))
        for o in rows(folder / "index.jsonl"):
            n = o.get("segment")
            if o["type"] == "segment":
                self.heads[n] = o
            elif o["type"] == "segment_end":
                self.ends[n] = max(o["ms"], self.ends.get(n, 0))
            if n not in self.packed:
                continue
            if o["type"] == "verb":
                args = o.get("args") or {}
                spot = [args[k] for k in "xyz"] if o["verb"] != "move" and all(isinstance(args.get(k), int) for k in "xyz") else None
                took = (o.get("end_tick", o["tick"]) - o["tick"]) * 50
                self.add(n, o["time"], o["ms"], "verb", f"{o['verb']} {told(args)}".strip(), took, spot, o.get("error"))
                for column, value in zip((places, clocks, starts, ends), (n, o["time"], o["ms"], o["ms"] + took)):
                    column.append(value)
            elif o["type"] == "quest":
                self.add(n, o["time"], o["ms"], "quest", f"Quest {o['quest']}: {o.get('name', '')}")
            elif o["type"] == "death":
                self.add(n, o["time"], o["ms"], "death", o.get("cause", "The player died"))
        self.press(0)
        for clock, kind, text in said(run):
            # A program stands where its first action starts, a reply where the last action before it ended.
            i = bisect.bisect_left(clocks, clock)
            if kind in ("reply", "fault") and i:
                n, ms = places[i - 1], ends[i - 1]
            elif clocks:
                i = min(i, len(clocks) - 1)
                n, ms = places[i], starts[i]
            else:
                n, ms = min(self.packed), 0
            self.told[n].append((clock, ms, kind, text))

    def add(self, n, *entry):
        self.fresh.setdefault(n, []).append(entry)
        self.press(3)

    def press(self, keep):
        """Compress all but the newest segments."""
        while len(self.fresh) > keep:
            n = next(iter(self.fresh))
            self.packed[n].append(zlib.compress(json.dumps(self.fresh.pop(n)).encode(), 1))

    def of(self, n, length):
        entries = [e for part in self.packed.pop(n) for e in json.loads(zlib.decompress(part))]
        entries += [(clock, min(ms, length), kind, text) for clock, ms, kind, text in self.told.pop(n)]
        order = {"runner": 0, "say": 1, "code": 2}
        entries.sort(key=lambda e: (e[1], e[0], order.get(e[2], 3)))
        return [list(e[1:]) for e in entries]


# --- Output ----------------------------------------------------------------------------------------------------------

def tiles(images):
    """All pictures as bytes. Invisible pixels get the mean colour, or edges would turn dark in the distance."""
    out = bytearray()
    for image in images:
        pixels = list(image.getdata())
        seen = [p for p in pixels if p[3] > 20]
        mean = tuple(sum(p[i] for p in seen) // len(seen) for i in range(3)) if seen else (0, 0, 0)
        for p in pixels:
            out += bytes(p if p[3] > 20 else (*mean, 0))
    return bytes(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run")
    parser.add_argument("--out", type=pathlib.Path)
    parser.add_argument("--segments", help="for example 3-7")
    parser.add_argument("--one-file", action="store_true")
    args = parser.parse_args()
    began = time.time()
    run = RUNS / args.run if (RUNS / args.run).is_dir() else pathlib.Path(args.run)
    folder = run / "recording" if (run / "recording").is_dir() else run
    out = args.out or run / "viewer.html"
    files = {int(p.name.split("-")[1].split(".")[0]): p for p in segments(folder)}
    if args.segments:
        a, _, b = args.segments.partition("-")
        files = {n: p for n, p in files.items() if int(a) <= n <= int(b or a)}
    if not files:
        sys.exit(f"no segments in {folder}")

    state = run / "state.json"
    settings = Pack(json.loads(state.read_text())["config"].get("pack", DEFAULT) if state.exists() else DEFAULT)
    known = json.loads(settings.viewer_blocks.read_text())
    names = {}
    for item in rows(settings.recipes / "items.jsonl"):
        names.setdefault(item["id"].partition("{")[0], item["name"])
    assets = Assets(settings.server, known, names)
    looks, registries = Looks(assets, known["entities"]), {}
    log = Log(run, folder, files)
    side = out.with_name(out.stem + "-data")
    data, table, marks, size, split = {}, [], [], 0, False
    for n, path in files.items():
        try:
            s = Segment(path, looks, registries)
        except FileNotFoundError:
            # The run goes on: the segment that was being written when the folder was listed has its final name by now.
            s = Segment(path.with_name(path.name.removesuffix(".part")), looks, registries)
        if s.faults:
            print(f"segment {n}: {s.faults} packets could not be read")
        ms = max(s.ms, log.ends.get(n, 0))
        happened = log.of(n, ms)
        head = json.dumps({"events": s.events, "log": happened, "me": s.me}, separators=(",", ":"), ensure_ascii=False).encode()
        head += b" " * (-len(head) % 8)
        data[n] = pack(struct.pack("<II", len(head), 0) + head + bytes(s.blob))
        begin = log.heads.get(n, {})
        table.append({"n": n, "ms": ms, "dimension": s.dimension, "tick": begin.get("tick"), "reason": begin.get("reason")})
        marks += [[n, e[0], e[1], e[2]] for e in happened if e[1] in ("quest", "death")]
        size += len(data[n])
        if size > ONE_FILE and not args.one_file:
            # Too much for one page: every segment goes into a file of its own and does not stay in memory.
            split = True
            side.mkdir(exist_ok=True)
            for k, text in data.items():
                (side / f"{k}.js").write_text(f'segmentData[{k}]="{text}"')
            data.clear()
    common = {"title": run.name if run.name != "recording" else run.parent.name, "segments": table, "marks": marks, "blocks": looks.blocks, "items": looks.items,
              "kinds": looks.kinds, "tiles": len(assets.tiles), "made": time.strftime("%Y-%m-%d %H:%M")}
    common = pack(json.dumps(common, separators=(",", ":"), ensure_ascii=False).encode())
    pictures = pack(tiles(assets.tiles))

    scripts = [f'<script type="text/plain" id="common">{common}</script>', f'<script type="text/plain" id="tiles">{pictures}</script>']
    if split:
        scripts.append(f'<script>window.segmentData={{}};window.segmentFolder={json.dumps(side.name)}</script>')
    else:
        scripts += [f'<script type="text/plain" id="segment{n}">{text}</script>' for n, text in data.items()]
    page = (HERE / "page.html").read_text(encoding="utf-8")
    page = page.replace("/*STYLE*/", (HERE / "viewer.css").read_text(encoding="utf-8")).replace("<!--DATA-->", "\n".join(scripts))
    page = page.replace("/*SCRIPT*/", (HERE / "viewer.js").read_text(encoding="utf-8"))
    out.write_text(page, encoding="utf-8")
    size = out.stat().st_size + (size if split else 0)
    hours = sum(row["ms"] for row in table) / 3.6e6
    print(f"{out}  {size / 1e6:.2f} MB{' with its data folder' if split else ''}, {len(table)} segments, {hours:.2f} h of game time, "
          f"{len(looks.blocks)} kinds of block, {len(assets.tiles)} pictures, {time.time() - began:.0f} s")
    if assets.shapeless:
        print("drawn as a box, no readable model:", ", ".join(assets.shapeless))
    if assets.missing:
        print("missing textures:", ", ".join(assets.missing))


if __name__ == "__main__":
    main()
