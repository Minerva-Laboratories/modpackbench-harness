"""The map of the run as JourneyMap would have drawn it, made from the chunks in the recording: day, night, topographic, biomes and cave slices.

    python3 harness/worldmap.py RUN_FOLDER --out FOLDER [--follow]     # draw what is new; --follow goes on while the run is played
    python3 harness/worldmap.py --looks --out FOLDER [--pack NAME]     # only the colours of the blocks, which the first call makes by itself

The JourneyMap of the camera draws nothing in a replay, and it would only know what was filmed. The recording has every chunk that the player
received, with its light and biomes. The newest segments are read first, so that the present place is there at once. A chunk is only drawn when
nothing newer is known of it. OUT keeps what is known (regions/), the pictures (tiles/), the parts of JourneyMap's own interface (skins/) and
the list of all that (map.json), so a new start goes on where the last one ended.

The rules of the picture (which neighbours make a step lighter, how deep water shows the ground, how dark the night is) were measured on
tiles that JourneyMap 5.7.1 drew of the same land; its colours of heights are read from its own settings. Pictures of the game stay in OUT.
"""
import argparse
import collections
import io
import json
import math
import os
import pathlib
import re
import signal
import struct
import subprocess
import sys
import threading
import time
import zipfile
import zlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
for more in (ROOT / "harness", ROOT / "client", ROOT / "harness" / "viewer", ROOT / "sandbox"):
    if str(more) not in sys.path:
        sys.path.append(str(more))

SIDE = 512  # blocks and pixels of a tile
CHUNKS = SIDE // 16
SURFACES = "day", "night", "topo", "biome"
DEATHS = 60  # the newest ones that the map shows
TILE = re.compile(r"tile-(-?\d+)-([a-z]+)-(\d+)-(-?\d+)-(-?\d+)")
SKIN = re.compile(r"skin-([a-z0-9-]+)")
KINDS = {"base": "home", "home": "home", "death": "death"}  # of the player's own waypoints; all others are "waypoint"
CEILED = (-1, 144)  # the Nether and the rooms of Compact Machines: from above there is only the roof, so the small map shows the slice
NAMES = {0: "Overworld", -1: "The Nether", 1: "The End", 7: "Twilight Forest", 20: "Betweenlands", 50: "The Abyssal Wasteland", 51: "The Dreadlands",
         52: "Omothol", 53: "The Dark Realm", 66: "Erebus", 111: "Lost Cities", 144: "Compact Machines", -28: "Moon", -29: "Mars"}
FOREVER = {"Cache-Control": "private, max-age=31536000, immutable"}

# What the map does with a block. NOTHING: air and what JourneyMap leaves out, such as flowers. WATER and CLEAR let the block below show through.
NOTHING, WATER, CLEAR, SOLID, FULL = 1, 2, 4, 8, 16
GRASS, FOLIAGE = 1, 2  # colours that the biome decides
AIR, ROCK = 0, 1  # the first two numbers of the palette


def hexed(n):
    return n >> 16, n >> 8 & 255, n & 255


def numbers():
    """numpy, from where harness/fetch_packages.py unpacks it for the programs of the model."""
    try:
        import numpy
    except ImportError:
        from box import package_folder
        sys.path.append(str(package_folder("numpy")))
        import numpy
    return numpy


# --- The recording ---------------------------------------------------------------------------------------------------

def varint(data, at):
    value = shift = 0
    while True:
        b = data[at]
        at += 1
        value |= (b & 127) << shift
        if b < 128:
            return value, at
        shift += 7


class Reader:
    """What the packets of one segment say about the land. READ can be called again with more bytes while the segment is still written."""

    def __init__(self, registries):
        self.registries = registries  # {checksum: (kind, {number: name})}, shared by all segments, which repeat the same lists
        self.blocks, self.biomes, self.lists, self.parts = None, None, None, None
        self.dimension, self.rest = None, b""
        self.chunks = {}  # (dimension, cx, cz) -> [packet of the whole chunk, then packets of parts of it and (place, state) in their order]
        self.fresh = set()  # the keys that changed since somebody cleared this

    def read(self, data):
        data = self.rest + data if self.rest else data
        at, end, head = 0, len(data), struct.Struct(">ii").unpack_from
        while at + 8 <= end:
            _, size = head(data, at)
            begin, at = at + 8, at + 8 + size
            if at > end:
                at = begin - 8
                break
            kind = data[begin]
            if kind == 0x20:
                cx, cz, full = struct.unpack_from(">ii?", data, begin + 1)
                key = self.dimension, cx, cz
                if full:
                    self.chunks[key] = [data[begin + 1:at]]
                elif key in self.chunks:
                    self.chunks[key].append(data[begin + 1:at])
                self.fresh.add(key)
            elif kind == 0x0B:
                v = int.from_bytes(data[begin + 1:begin + 9], "big")
                x, y, z = v >> 38, v >> 26 & 0xFFF, v & 0x3FFFFFF
                x, z = x - (x >> 25 << 26), z - (z >> 25 << 26)
                self.change(x >> 4, z >> 4, y << 8 | (z & 15) << 4 | x & 15, varint(data, begin + 9)[0])
            elif kind == 0x10:
                cx, cz = struct.unpack_from(">ii", data, begin + 1)
                many, p = varint(data, begin + 9)
                for _ in range(many):
                    xz, y = data[p], data[p + 1]
                    state, p = varint(data, p + 2)
                    self.change(cx, cz, y << 8 | (xz & 15) << 4 | xz >> 4, state)
            elif kind == 0x18 and self.blocks is None or kind == 0x18 and self.biomes is None:
                self.message(data[begin + 1:at])
            elif kind == 0x23:
                self.dimension = struct.unpack_from(">i", data, begin + 6)[0]
            elif kind == 0x35:
                self.dimension = struct.unpack_from(">i", data, begin + 1)[0]
        self.rest = bytes(data[at:])

    def change(self, cx, cz, place, state):
        key = self.dimension, cx, cz
        if key in self.chunks and place < 65536:
            self.chunks[key].append((place, state))
            self.fresh.add(key)

    def message(self, data):
        """Forge's lists of the numbers of blocks and biomes, whole or in parts."""
        size, at = varint(data, 0)
        channel, body = bytes(data[at:at + size]), bytes(data[at + size:])
        if channel == b"FML|MP":
            if self.parts is None:
                size, at = varint(body, 0)
                self.parts = [body[at:at + size], body[at + size], []]
                return
            self.parts[2].append(body[1:])
            if len(self.parts[2]) < self.parts[1]:
                return
            (channel, _, found), self.parts = self.parts, None
            body = b"".join(found)
        if channel != b"FML|HS" or body[:1] != b"\x03":
            return
        size, at = varint(body, 2)
        name = body[at:at + size]
        if name not in (b"minecraft:blocks", b"minecraft:biomes"):
            return
        check = zlib.crc32(body)
        if check not in self.registries:
            many, at = varint(body, at + size)
            names = {}
            for _ in range(many):
                size, at = varint(body, at)
                entry, at = body[at:at + size].decode(), at + size
                n, at = varint(body, at)
                names[n] = entry
            self.registries[check] = names
        if name == b"minecraft:blocks":
            self.blocks, self.lists = self.registries[check], check
        else:
            self.biomes = self.registries[check]


class Chunk:
    """The blocks of a chunk as arrays [y][z][x]: STATES as the network numbers them, SKY and LAMP light 0 to 15, and BIOMES [z][x]."""
    places = {}  # bits of a block -> where its bits are

    def __init__(self, np, parts):
        self.np = np
        self.states = np.zeros((256, 16, 16), np.uint32)
        self.sky, self.lamp = np.zeros((256, 16, 16), np.uint8), np.zeros((256, 16, 16), np.uint8)
        self.biomes, self.bright, self.changed = np.zeros((16, 16), np.uint8), None, False
        for part in parts:
            if isinstance(part, tuple):
                self.states.reshape(-1)[part[0]] = part[1]
                self.changed = True
            else:
                self.packet(part)

    def packet(self, data):
        full = data[8]
        mask, at = varint(data, 9)
        size, at = varint(data, at)
        end = at + size
        for sky in (True, False) if self.bright is None else (self.bright,):
            found = self.sections(data, at, end, mask, sky)
            if found is not None and found[1] + 256 * full == end:
                break
        else:
            raise ValueError("a chunk with an unknown layout")
        self.bright = sky if mask or self.bright is None else self.bright
        np = self.np
        if full and self.bright:
            self.sky[:] = 15  # what has no section is empty and open to the sky
        for y, blocks, lights in found[0]:
            self.states[16 * y:16 * y + 16] = blocks.reshape(16, 16, 16)
            nibbles = np.frombuffer(data, np.uint8, 4096 if sky else 2048, lights)
            light = np.stack((nibbles & 15, nibbles >> 4), 1)
            self.lamp[16 * y:16 * y + 16] = light[:2048].reshape(16, 16, 16)
            if sky:
                self.sky[16 * y:16 * y + 16] = light[2048:].reshape(16, 16, 16)
        if full:
            self.biomes = np.frombuffer(data, np.uint8, 256, end - 256).reshape(16, 16)

    def sections(self, data, at, end, mask, sky):
        """[(height, states, where its light begins)] and where it ends, None when it does not fit into the packet."""
        np, out = self.np, []
        for y in range(16):
            if not mask >> y & 1:
                continue
            if at >= end or not 0 < data[at] <= 32:
                return None
            bits, at = data[at], at + 1
            many, at = varint(data, at)
            palette = []
            for _ in range(many):
                if at >= end:
                    return None
                entry, at = varint(data, at)
                palette.append(entry)
            longs, at = varint(data, at)
            if longs != 64 * bits or at + 8 * longs + (4096 if sky else 2048) > end:
                return None
            if bits not in self.places:
                first = np.arange(4096) * bits
                word, shift = first >> 6, (first & 63).astype(np.uint64)
                over = np.nonzero((first & 63) + bits > 64)[0]
                self.places[bits] = word, shift, over, word[over] + 1, (64 - shift[over]).astype(np.uint64), np.uint64((1 << bits) - 1)
            word, shift, over, behind, left, keep = self.places[bits]
            packed = np.frombuffer(data, ">u8", longs, at).astype(np.uint64)
            values = packed[word] >> shift
            values[over] |= packed[behind] << left
            values &= keep
            if palette:
                values = np.asarray(palette, np.uint32)[np.minimum(values, len(palette) - 1)]
            at += 8 * longs
            out.append((y, values.astype(np.uint32), at))
            at += 4096 if sky else 2048
        return out, at

    def relight(self, full, glow):
        """The recording has no light for blocks that changed after the chunk was sent: let it flow into what was opened, and from new torches."""
        np = self.np
        for light, source in ((self.lamp, glow), (self.sky, None)):
            if source is None and not self.bright:
                continue
            light[full] = 0
            if source is not None:
                np.maximum(light, source, out=light)
            for _ in range(14):
                before = light.copy()
                most = np.zeros_like(light)
                for axis in range(3):
                    low, high = [slice(None)] * 3, [slice(None)] * 3
                    low[axis], high[axis] = slice(0, -1), slice(1, None)
                    np.maximum(most[tuple(low)], light[tuple(high)], out=most[tuple(low)])
                    np.maximum(most[tuple(high)], light[tuple(low)], out=most[tuple(high)])
                most[most > 0] -= 1
                most[full] = 0
                np.maximum(light, most, out=light)
                if np.array_equal(before, light):
                    break


def inflated(path):
    """All packets of a finished segment, up to 60 MB. They are unpacked into one piece of memory, and the chunks in Reader are only views of it."""
    with zipfile.ZipFile(path) as z, z.open("recording.tmcpr") as f:
        out = memoryview(bytearray(z.getinfo("recording.tmcpr").file_size))
        at = 0
        while part := f.read(1 << 20):
            out[at:at + len(part)] = part
            at += len(part)
        return out


class Growing:
    """The segment that is still being written. Its file is replaced as a whole, but what was in it stays the same: only the new end is read."""

    def __init__(self, path):
        self.path, self.at, self.inflate = path, None, zlib.decompressobj(-15)

    def more(self):
        with open(self.path, "rb") as f:
            if self.at is None:
                head = f.read(30)
                if len(head) < 30:
                    return b""
                self.at = 30 + sum(struct.unpack_from("<HH", head, 26))
            f.seek(self.at)
            data = f.read()
        self.at += len(data)
        return self.inflate.decompress(data)


# --- How a block looks from above ------------------------------------------------------------------------------------

LAMPS = ((r"(^|_)(lava|fire|glowstone|sea_lantern|lantern|lit_pumpkin|lamp_arcane|nitor.*|portal|beacon|magnum_torch|mega_torch)$", 15),
         (r"^(end_rod|.*(?<!redstone_)torch|fire_bowl|.*brazier)$", 14), (r"lit_.*furnace|.*furnace_lit", 13), (r"^(lit_)?redstone_torch$", 7), (r"^magma$", 3))


# Air, and small things that JourneyMap does not draw.
HIDDEN = re.compile("^air$|^barrier$|^structure_void$|torch|_rail$|^rail$|tripwire|redstone_wire|lever|button|^deadbush$|sapling|_flower$")


SLIME = {"blue": 0x2AED88, "purple": 0xA92DFF, "orange": 0xD09800}  # Tinkers' Construct colours the plants of its islands by itself


def lamp(path):
    return next((n for words, n in LAMPS if re.search(words, path)), 0)


def faces_of(path, state):
    """The files in which Minecraft keeps the look of one of its own blocks: many have one for each kind of the block."""
    kind = state.get("variant") or state.get("type") or ""
    plain = path.rstrip("2").removeprefix("double_") if path != "double_plant" else path
    slab = kind + ("_double_slab" if path.startswith("double_") or "_double_" in path else "_slab")
    names = [f"{state['color']}_{path}"] if "color" in state else []
    names += [slab] if "slab" in path else []
    if kind and "slab" not in path:
        names += [f"{kind}_{plain}", {"syringa": "syringa", "sunflower": "sunflower", "paeonia": "paeonia"}.get(kind, kind)]
    return [*names, path] if path != "double_plant" else [*names, f"double_{kind.removeprefix('double_')}", "double_grass"]


class Folder:
    """A folder with assets that looks like a jar to Assets."""

    def __init__(self, place):
        self.place = place

    def read(self, name):
        return (self.place / name).read_bytes()


def looks(game, blocks, client=None):
    """{"blocks": {block: {meta: [red, green, blue, how much it covers of 255, GRASS or FOLIAGE, what the map does with it, its light]}}, "maps": the
    game's two pictures with the greens of all climates}. This opens every mod and takes a minute, so it is done once and in a process of its own."""
    import assets
    from PIL import Image

    class Above(assets.Assets):
        """The mean colour of what one sees from above, with the textures of the game itself."""

        def __init__(self):
            super().__init__(game, {"blocks": blocks}, {})
            if client and client.exists():
                z = zipfile.ZipFile(client)
                for n in z.namelist():
                    if n.startswith("assets/") and n.endswith((".png", ".json")):
                        self.files[n.lower()] = z, n
            for place in (game / "resources", game / "resourcepacks" / "pack" / "assets"):
                for file in place.rglob("*") if place.exists() else ():
                    if file.suffix in (".png", ".json"):
                        self.files.setdefault(f"assets/{file.relative_to(place)}".lower(), (Folder(place), str(file.relative_to(place))))
            self.means = {}

        def average(self, tile):
            """(red, green, blue, share of the picture that is covered) of a tile, without its holes."""
            if tile not in self.means:
                pixels = [p for p in self.tiles[tile].getdata() if p[3] > 0]
                weight = sum(p[3] for p in pixels) or 1
                self.means[tile] = tuple(sum(p[i] * p[3] for p in pixels) / weight for i in range(3)) + (weight / 255 / assets.T ** 2, len(pixels) / assets.T ** 2)
            return self.means[tile]

        def seen(self, name, state):
            """[(tile, area, whether the biome colours it)] of the faces that look up, or of all faces when none does."""
            top, other = [], []
            for model, textures, rx, ry in self.variants(name, state):
                own, elements = self.model(model) if model and not model.endswith((".obj", ".b3d")) else ({}, None)
                textures = {**own, **{k: v for k, v in textures.items() if isinstance(v, str)}}
                for e in elements or []:
                    for side, face in e.get("faces", {}).items():
                        one = assets.Quads()
                        self.element(one, {**e, "faces": {side: face}}, textures, rx, ry)
                        for points, _, tile, _ in one:
                            heights = {round(p[1], 1) for p in points}
                            a, b, c = points[0], points[1], points[2]
                            up = len(heights) == 1 and (b[2] - a[2]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[2] - a[2]) > 0
                            (top if up else other).append((max(heights), tile, self.area(points), "tintindex" in face))
            highest = max((t[0] for t in top), default=0)
            top = [t for t in top if t[0] >= highest - 2] or other
            return [t[1:] for t in top]

        def colour(self, name, meta, info):
            mod, _, path = name.partition(":")
            state, found = state_of(info), []
            for other in [f"minecraft:{n}" for n in faces_of(path, state)] if mod == "minecraft" else [name]:
                try:
                    found = self.seen(other, state)
                except (AttributeError, KeyError, TypeError, ValueError, IndexError):
                    found = []
                if found:
                    break
            if info.get("liquid") and not found:
                fluid = self.picture(f"blocks/{path.removeprefix('flowing_')}_still") if mod == "minecraft" else None
                found = [(fluid, 256, False)] if fluid is not None else []
            if not found:
                quads = self.block(name, meta)["quads"]
                found = [(q[2], self.area(q[0]), False) for q in quads if q[3] == 1] or [(q[2], self.area(q[0]), False) for q in quads]
            total = sum(max(area, 1) * self.average(tile)[4] for tile, area, _ in found) or 1
            mean = [sum(self.average(tile)[i] * max(area, 1) * self.average(tile)[4] for tile, area, _ in found) / total for i in range(3)]
            covered = max((self.average(tile)[3] for tile, _, _ in found), default=1)
            return mean, covered, any(t for _, _, t in found)

    seen, out, faults = Above(), {}, 0
    for name, metas in blocks.items():
        mod, _, path = name.partition(":")
        out[name] = {}
        for meta, info in metas.items():
            leaves = "leaves" in path or path in ("hedge",)
            green = info.get("color") == 31744
            if info.get("render") == "INVISIBLE" or HIDDEN.search(path):
                out[name][meta] = [0, 0, 0, 0, 0, NOTHING, lamp(path)]
                continue
            crop = "crop" in path or path in ("wheat", "carrots", "potatoes", "beetroots", "nether_wart")
            if green and not info.get("opaque") and not leaves and not crop and not info.get("liquid") and not re.search("cactus|log|wood|waterlily|lily", path):
                out[name][meta] = [0, 0, 0, 0, 0, NOTHING, lamp(path)]
                continue
            try:
                mean, covered, tint = seen.colour(name, meta, info)
            except Exception:  # some mod has a file that nobody can read; its block gets the colour of the game's own paper map
                faults += 1
                mean, covered, tint = assets.Assets.map_colour(path, info), 1, False
            kind = SOLID | (FULL if info.get("opaque") else 0)
            if info.get("liquid") and "water" in path and "lava" not in path:
                kind = WATER
            elif not info.get("opaque") and not leaves and not info.get("liquid") and covered < 0.7 and "box" not in info or path in ("ice", "frosted_ice"):
                kind = CLEAR
            grey = max(mean) - min(mean) < 40
            if leaves and covered < 0.95:
                mean = [0.82 * v for v in mean]  # the dark behind their holes
            biome = 0
            if mod == "minecraft" and leaves and state_of(info).get("variant") in ("spruce", "birch"):
                green = (0x61, 0x99, 0x61) if "spruce" in info["state"] else (0x80, 0xA7, 0x55)
                mean = [a * b / 255 for a, b in zip(mean, green)]
            elif mod == "tconstruct" and tint and state_of(info).get("foliage") in SLIME:
                mean = [a * b / 255 for a, b in zip(mean, hexed(SLIME[state_of(info)["foliage"]]))]
            elif tint and grey:
                biome = FOLIAGE if leaves or "vine" in path else GRASS if re.search("grass|fern|plant|reed|moss|turf|clover|lily", path) else 0
            out[name][meta] = [*(min(255, round(v)) for v in mean), round(255 * min(1, covered)), biome, kind, lamp(path)]
    maps = {}
    for name in ("grass", "foliage"):
        found = seen.files.get(f"assets/minecraft/textures/colormap/{name}.png")
        if found:
            maps[name] = zlib.compress(Image.open(io.BytesIO(found[0].read(found[1]))).convert("RGB").tobytes()).hex()
    return {"blocks": out, "maps": maps, "faults": faults}


def state_of(info):
    return dict(p.split("=", 1) for p in info.get("state", "").split(",") if "=" in p)


# --- What is known of the land ---------------------------------------------------------------------------------------

class Palette:
    """A short number for every block that was seen, and tables with its look by that number."""

    def __init__(self, np, table, names=()):
        self.np, self.table = np, table
        self.names, self.number, self.maps = [], {}, {}
        self.rows = np.zeros((0, 7), np.uint8)
        for name in names or ("minecraft:air:0", "solid rock"):
            self.add(name)

    def add(self, name):
        if name not in self.number:
            self.number[name] = len(self.names)
            self.names.append(name)
            block, _, meta = name.rpartition(":")
            metas = self.table.get(block) or {}
            row = metas.get(meta) or next(iter(metas.values()), None)
            if row is None:
                c = zlib.crc32(block.encode())
                row = [90 + (c & 63), 90 + (c >> 8 & 63), 90 + (c >> 16 & 63), 255, 0, SOLID | FULL, 0]
            if len(self.names) == 2:
                row = [0, 0, 0, 255, 0, SOLID | FULL, 0]
            if len(self.names) == 1:
                row = [0, 0, 0, 0, 0, NOTHING, 0]
            if len(self.names) > len(self.rows):
                self.rows = self.np.concatenate((self.rows, self.np.zeros((1024, 7), self.np.uint8)))
            self.rows[len(self.names) - 1] = row
        return self.number[name]

    def translate(self, states, blocks, check):
        """The short numbers for the numbers of the network, of which BLOCKS is the list and CHECK its checksum."""
        np = self.np
        known = self.maps.setdefault(check, np.full(1 << 21, -1, np.int32))
        out = known[states]
        if out.min() < 0:
            for state in np.unique(states[out < 0]).tolist():
                known[state] = self.add(f"{blocks.get(state >> 4, 'minecraft:air')}:{state & 15}")
            out = known[states]
        return out


SURFACE = {"ground": "u2", "cover": "u2", "water": "u2", "high": "u1", "low": "u1", "lamp": "u1", "sky": "u1", "biome": "u1"}
CAVE = {"floor": "u2", "y": "u1", "light": "u1"}


class Region:
    """512 x 512 columns. GROUND is the first block from above that hides what is below it, at the height LOW. COVER is glass or the like over it, WATER
    the water over it, and HIGH the height of the first of the three. LAMP and SKY are the light on the ground, and above the water. CAVES has for each slice
    of 16 blocks the floor under open space, 0 where the slice lies above the land, ROCK where nothing is open."""

    def __init__(self, np):
        self.np = np
        for name, kind in SURFACE.items():
            setattr(self, name, np.zeros((SIDE, SIDE), kind))
        self.caves = {}
        self.when, self.sums = np.zeros((CHUNKS, CHUNKS), np.int32), np.zeros((CHUNKS, CHUNKS), np.uint32)
        self.saved = True

    def layer(self, n):
        if n not in self.caves:
            self.caves[n] = {name: self.np.zeros((SIDE, SIDE), kind) for name, kind in CAVE.items()}
        return self.caves[n]

    def save(self, path):
        arrays = {name: getattr(self, name) for name in (*SURFACE, "when", "sums")}
        arrays.update({f"{name} {n}": layer[name] for n, layer in self.caves.items() for name in CAVE})
        new = path.with_suffix(".new")
        with zipfile.ZipFile(new, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
            for name, array in arrays.items():
                z.writestr(name, array.tobytes())
        new.replace(path)
        self.saved = True

    @classmethod
    def load(cls, np, path):
        out = cls(np)
        with zipfile.ZipFile(path) as z:
            for name in z.namelist():
                data = bytearray(z.read(name))
                kind, _, n = name.partition(" ")
                if n:
                    out.layer(int(n))[kind] = np.frombuffer(data, CAVE[kind]).reshape(SIDE, SIDE)
                else:
                    shape = (CHUNKS, CHUNKS) if kind in ("when", "sums") else (SIDE, SIDE)
                    setattr(out, kind, np.frombuffer(data, SURFACE.get(kind) or getattr(out, kind).dtype).reshape(shape))
        return out


def study(np, chunk, blocks, rows):
    """({name: 16 x 16 values} of the surface, {slice: the same for its caves}) of a chunk. BLOCKS are its short numbers and ROWS their looks."""
    kinds = rows[:, 5][blocks]
    if chunk.changed:
        chunk.relight((kinds & FULL) > 0, rows[:, 6][blocks])
    top = 256
    used = np.nonzero((kinds & NOTHING == 0).any((1, 2)))[0]
    top = int(used[-1]) + 1 if len(used) else 1
    z, x = np.ogrid[:16, :16]

    def first(what, below=None):
        """The height of the first such block from above, -1 for none."""
        flipped = what[top - 1::-1] if top < 256 else what[::-1]
        at = flipped.argmax(0)
        return np.where(flipped[at, z, x], top - 1 - at, -1)

    low = first((kinds & SOLID) > 0)
    water, cover = first((kinds & WATER) > 0), first((kinds & CLEAR) > 0)
    high = np.maximum(np.maximum(low, water), cover)
    above = np.minimum(np.maximum(low, 0) + 1, 255)
    ground = np.where(low >= 0, blocks[np.maximum(low, 0), z, x], 0)
    surface = {"ground": ground, "low": np.maximum(low, 0), "high": np.maximum(high, 0), "biome": chunk.biomes,
               "water": np.where(water > low, blocks[np.maximum(water, 0), z, x], 0), "cover": np.where(cover > low, blocks[np.maximum(cover, 0), z, x], 0),
               "lamp": chunk.lamp[np.minimum(np.maximum(high, 0) + 1, 255), z, x], "sky": chunk.sky[above, z, x]}
    caves = {}
    empty = (kinds & NOTHING) > 0
    slices = (top + 15) // 16
    floor = np.zeros((16 * slices, 16, 16), bool)
    floor[:-1] = ~empty[:16 * slices - 1] & empty[1:16 * slices]
    floor = floor.reshape(slices, 16, 16, 16)
    floor[:, 15] = False  # its open space is in the slice above
    flipped = floor[:, ::-1]
    at = flipped.argmax(1)
    for n in range(slices):
        y = 15 - at[n]
        here = flipped[n][at[n], z, x]
        y = np.where(here, 16 * n + y, 0)
        under = high >= 16 * n
        value = np.where(here, blocks[y, z, x], np.where(under, ROCK, 0))
        if not value.any():
            continue
        lit = np.where(here, chunk.lamp[y + 1, z, x] | chunk.sky[y + 1, z, x] << 4, 0)
        caves[n] = {"floor": value, "y": y, "light": lit}
    return surface, caves


# --- The colours of a biome ------------------------------------------------------------------------------------------

# Words in the name of a biome -> (temperature, rain), which choose its green in the colour maps of the game. The first word that fits counts.
CLIMATE = (("void|sky|space|hell|dead|waste|dread|dark_realm|omothol", (0.5, 0.5)), ("cold_beach", (0.05, 0.3)), ("taiga_cold|cold_taiga|snowy_conif", (0, 0.4)),
           ("ice|iceika|frozen|snow|glacier", (0, 0.5)), ("redwood", (0.3, 0.8)), ("taiga|conifer", (0.25, 0.8)), ("stone_beach|extreme_hills|cliffs|crag", (0.2, 0.3)),
           ("desert|dune|sand|mesa|canyon|badlands|atum|volcanic", (2, 0)), ("savanna|outback|arid", (1.2, 0)), ("jungle|rainforest", (0.95, 0.9)),
           ("swamp|mushroom|fung", (0.8, 0.9)), ("birch", (0.6, 0.6)), ("forest|wood|thicket|grove", (0.7, 0.8)), ("beach|plain|meadow|field|shrub|clearing", (0.8, 0.4)))
# (grass, leaves) where the game or the mod names a colour of its own. Those of Traverse are read off JourneyMap's tiles.
OWN = {"minecraft:swampland": (0x6A7039, 0x6A7039), "minecraft:mutated_swampland": (0x6A7039, 0x6A7039), "minecraft:mesa": (0x90814D, 0x9E814D),
       "minecraft:mesa_rock": (0x90814D, 0x9E814D), "minecraft:mesa_clear_rock": (0x90814D, 0x9E814D), "traverse:desert_shrubland": (0xE0CF5C, 0xAAA428)}
VIVID = (-29, 29, -30), (-31, 23, -30)  # JourneyMap's grass and leaves are greener than the game's
# The colours of the biome map: words in the name -> colour.
AREAS = (("deep_ocean", 0x1F3F85), ("ocean", 0x2F5BB0), ("frozen_river|ice_river", 0x9FB9E6), ("river|lake|stream", 0x4A7FD6), ("beach|shore", 0xEFDFA0),
         ("red_desert", 0xC96F35), ("canyon", 0xA5552E), ("mesa|badlands", 0xC4622D), ("desert_shrub", 0xD3BF62), ("desert|dune|sand|atum", 0xE8CF7E), ("jungle", 0x4C8A12),
         ("swamp", 0x4E7A5A), ("mushroom|fung", 0x9A6FA8), ("roofed|dark_forest|spooky|eerie", 0x3A5226), ("birch", 0x5E9A60), ("autumn", 0xC98A3A),
         ("redwood|taiga|conifer", 0x2F7566), ("ice|frozen|snow|glacier|cold", 0xE4EDF6), ("extreme|mountain|highland|cliff|crag|rocky|stone", 0x8A8A86),
         ("savanna|outback|arid", 0xBDB25F), ("forest|wood|thicket|grove", 0x2C7A32), ("plain|meadow|field|clearing|lush", 0x8DB360), ("hell|nether|volcanic|fire", 0x8E2F27),
         ("void|space|sky|empt", 0x5A5A78))


class Biomes:
    """Tables by the number of a biome: GRASS and LEAVES as the map tints with them, WATER, and AREA for the map of biomes."""

    def __init__(self, np, names, maps):
        self.names = names
        green = {}
        for kind in ("grass", "foliage"):
            data = zlib.decompress(bytes.fromhex(maps[kind])) if kind in maps else bytes((110, 170, 70)) * 65536
            green[kind] = np.frombuffer(data, np.uint8).reshape(256, 256, 3)
        tables = {name: np.zeros((256, 3), np.float32) for name in ("grass", "leaves", "water", "area")}
        for n in range(256):
            name = names.get(n, "")
            path = name.partition(":")[2]
            heat, rain = next((c for words, c in CLIMATE if re.search(words, path)), (0.5, 0.5))
            heat = min(1, heat)
            spot = int((1 - rain * heat) * 255), int((1 - heat) * 255)
            grass, leaves = (hexed(c) for c in OWN[name]) if name in OWN else (green["grass"][spot], green["foliage"][spot])
            if "roofed_forest" in path:
                grass = [(c & 0xFE) + d >> 1 for c, d in zip(grass, (0x28, 0x34, 0x0A))]
            tables["grass"][n] = np.clip(np.array(grass, np.int32) + VIVID[0], 0, 255)
            tables["leaves"][n] = np.clip(np.array(leaves, np.int32) + VIVID[1], 0, 255)
            tables["water"][n] = (0xE0, 0xFF, 0xAE) if "swamp" in path else (255, 255, 255)
            c = zlib.crc32(name.encode())
            tables["area"][n] = hexed(next((c for words, c in AREAS if re.search(words, path)), 0x606060 + (c & 0x3F3F3F)))
        self.grass, self.leaves, self.water, self.area = tables.values()


# --- The pictures ----------------------------------------------------------------------------------------------------

RULES = 1  # count up when a rule below changes: then all pictures are drawn again
SUN = 1.06  # daylight on a block
MOON, BLUE = 3.5 / 15, 0.1  # light of the night, and what it has more in blue
SHADE = 0.85  # of red and green on a side that looks away from the light, and of all colours below a line of the topographic map
# By the depth of the water: how much of its own colour and of the ground's one sees.
DEPTHS = ((0, 1), (0.638, 0.32), (0.717, 0.187), (0.757, 0.102), (0.785, 0.045), (0.8, 0.025), (0.807, 0.018), (0.816, 0.012), (0.8275, 0))
NIGHT_WATER = 0.03  # more blue
DIM, OUTDOORS = 0.26, 0.04  # caves without a lamp. JourneyMap leaves them black, and one would see no caves; and what the sky adds
GLOW = 0.4  # caves without a lamp in a world that never gets dark, such as the Nether
LAND = "010c02 041105 071609 0a1b0c 0d200f 102513 132a16 162f19 19341c 1b3a20 1e3f23 214426 24492a 274e2d 2a5330 2d5834 375f41 41674d 4b6e5a 557567 5f7c73 698480 738b8d " \
       "7c929a 8699a6 90a1b3 9aa8c0 a4afcc aeb6d9 b8bee6 c2c5f2 ccccff cccfff ccd2ff ccd6ff ccd9ff ccdcff ccdfff cce2ff cce5ff cce9ff ccecff ccefff ccf2ff ccf5ff ccf9ff " \
       "ccfcff ccffff cfffff d2ffff d6ffff d9ffff dcffff dfffff e2ffff e5ffff e9ffff ecffff efffff f2ffff f5ffff f9ffff fcffff ffffff"
SEA = "000040 02024e 03035d 05056b 070779 080887 0a0a96 0b0ba4 1a1aaa 2a2aaf 3939b5 4848bb 5757c0 6767c6 7676cc 8585d2 9494d7 a4a4dd b3b3e3 c2c2e8 d1d1ee d7d7f0 ddddf2 " \
      "e2e2f4 e8e8f6 eeeef9 f4f4fb f9f9ff f9f9ff f9f9ff f9f9ff f9f9ff"
LINE, SEA_LINE = 0x3F250B, 0x0000DD  # contours
NEAR = (-1, 0), (-1, -1), (0, -1)  # the neighbours to which a step counts
WIDE = (-1, -2), (-2, -1), (-2, -2), (-2, 0), (0, -2)  # and these when the first are level
EDGE = 2  # how far they are away


class Painter:
    def __init__(self, np, palette, biomes):
        self.np, self.palette, self.biomes = np, palette, biomes
        self.land, self.sea = (np.array([hexed(int(c, 16)) for c in text.split()], np.float32) for text in (LAND, SEA))
        self.depths = np.array(DEPTHS, np.float32)

    def shifted(self, a, dz, dx):
        """The neighbours at this distance, for the inner part of an array that has EDGE more on each side."""
        h, w = a.shape
        return a[EDGE + dz:h - EDGE + dz, EDGE + dx:w - EDGE + dx]

    def slopes(self, high):
        """What the steps do to the light: (factor of red and green, factor of blue). HIGH has EDGE more on each side, and 0 where nothing is known."""
        np = self.np
        high = high.astype(np.float32)
        own = self.shifted(high, 0, 0)

        def slope(offsets):
            total = np.zeros_like(own)
            for dz, dx in offsets:
                other = self.shifted(high, dz, dx)
                total += np.where((other > 0) & (own > 0), own / np.maximum(other, 1), 1)
            return total / len(offsets)
        near, far = slope(NEAR), slope(WIDE)
        level = abs(near - 1) < 1e-5
        out = np.where(level, np.where(far > 1 + 1e-5, 1.05, np.where(far < 1 - 1e-5, 0.95, 1)), np.where(near > 1, near * 1.2, near * 0.65))
        out = np.clip(out, 0.2, 1.7)[..., None].astype(np.float32)
        return out * np.where(out < 1, np.array((SHADE, SHADE, 1), np.float32), np.float32(1))

    def tinted(self, blocks, biome):
        """The colours of blocks in their biomes."""
        np, rows = self.np, self.palette.rows
        colour, tint = rows[:, :3][blocks].astype(np.float32), rows[:, 4][blocks]
        for number, table in ((GRASS, self.biomes.grass), (FOLIAGE, self.biomes.leaves)):
            here = tint == number
            if here.any():
                colour[here] *= table[biome[here]] / 255
        return colour

    def surface(self, r, z, x, high, known, bright=True):
        """{type: picture} of a part of a region (two slices). HIGH and KNOWN have EDGE more on each side."""
        np, rows = self.np, self.palette.rows
        ground, water, cover, biome = r.ground[z, x], r.water[z, x], r.cover[z, x], r.biome[z, x]
        own, here = r.high[z, x], self.shifted(known, 0, 0) & (r.ground[z, x] | r.water[z, x] | r.cover[z, x] > 0)
        slope, wet = self.slopes(high), water > 0
        colour = self.tinted(ground, biome) * SUN
        if wet.any():
            deep = np.minimum(own[wet].astype(np.int32) - r.low[z, x][wet], len(DEPTHS) - 1)
            much = self.depths[np.maximum(deep, 1)]
            own_water = rows[:, :3][water[wet]].astype(np.float32) * self.biomes.water[biome[wet]] / 255
            colour[wet] = own_water * much[:, :1] + colour[wet] / SUN * much[:, 1:]
        glass = cover > 0
        if glass.any():
            much = rows[:, 3][cover[glass]][:, None].astype(np.float32) / 255
            colour[glass] = colour[glass] * (1 - much) + rows[:, :3][cover[glass]] * SUN * much
        out = {"day": colour * slope}
        if bright:
            lamp = np.maximum(r.lamp[z, x].astype(np.float32) / 15, MOON)[..., None]
            dark = np.where(wet[..., None], lamp * SUN + np.array((0, 0, NIGHT_WATER), np.float32), (lamp + np.array((0, 0, BLUE), np.float32)) / SUN)
            out["night"] = colour * np.minimum(dark, 1.1) * slope
        out["topo"] = self.heights(high.astype(np.int32), known, own, wet, ground)
        area = self.biomes.area[biome]
        area = np.where(wet[..., None], area * 0.8 + np.array((28, 50, 130), np.float32) * 0.2, area)
        out["biome"] = area * (1 + (slope - 1) * 0.35)
        full = here[..., None] * np.uint8(255)
        return {name: np.concatenate((np.clip(np.rint(c), 0, 255).astype(np.uint8), full), 2) * here[..., None] for name, c in out.items()}

    def heights(self, high, known, own, wet, ground):
        """The topographic map: a colour for every four blocks of height, a line where the next step down begins, and a shadow below it."""
        np = self.np
        band = np.where(known, high // 4, -1)
        mine = self.shifted(band, 0, 0)
        lower, higher = np.zeros(own.shape, bool), np.zeros(own.shape, bool)
        for dz, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            other = self.shifted(band, dz, dx)
            lower |= (other < mine) & (other >= 0)
            higher |= other > mine
        colour = np.where(wet[..., None], self.sea[own // 8], self.land[own // 4])
        hot = (self.palette.rows[:, 6][ground] == 15) & (self.palette.rows[:, 5][ground] == SOLID) & ~wet
        colour = np.where(hot[..., None], self.palette.rows[:, :3][ground], colour)
        colour = np.where((higher & ~wet)[..., None], colour * SHADE, colour)
        return np.where(lower[..., None], np.where(wet[..., None], np.array(hexed(SEA_LINE)), np.array(hexed(LINE))), colour)

    def cave(self, layer, r, z, x, floors, glow=False):
        """The picture of one slice. FLOORS are the heights with EDGE more on each side."""
        np = self.np
        floor, light = layer["floor"][z, x], layer["light"][z, x]
        slope = self.slopes(floors)
        lamp, sky = (light & 15).astype(np.float32), (light >> 4).astype(np.float32)
        plain = GLOW if glow else DIM + OUTDOORS * sky / 15
        power = np.where(lamp > 0, np.maximum(lamp, 3.5) / 15, 0)
        blue = np.where(power > plain, BLUE, BLUE / 3 if not glow else 0)
        power = np.maximum(power, plain)[..., None] + blue[..., None] * np.array((0, 0, 1), np.float32)
        colour = self.tinted(floor, r.biome[z, x]) * np.minimum(power, 1.1) * slope
        colour[floor == ROCK] = 0
        here = (floor > 0)[..., None]
        return np.concatenate((np.clip(np.rint(colour), 0, 255).astype(np.uint8), here * np.uint8(255)), 2) * here


# --- The parts of JourneyMap's own interface -------------------------------------------------------------------------

MARKERS = {"player": "marker-player-32", "player-back": "marker-player-bg-32", "arrow": "marker-dot-arrow", "dot": "marker-dot", "chevron": "marker-chevron",
           "waypoint": "waypoint", "waypoint-death": "waypoint-death", "waypoint-offscreen": "waypoint-offscreen"}
ICONS = ("day", "night", "topo", "biome", "caves", "layers", "follow", "grid", "waypoints", "zoomin", "zoomout", "close", "search", "options", "players", "keys")
BUTTONS = {"button-on": ("flat_button_on", "buttonOn"), "button-off": ("flat_button_off", "buttonOff"), "button-hover": ("flat_button_hover", "buttonHoverOff"),
           "button-disabled": ("flat_button_disabled", "buttonDisabled")}


def skins(game, out):
    """Copy the frame of the small map, the marks and the buttons out of the mod into the folder, in the colours of the theme that the pack uses. Gives
    these colours. frame-square is made for CSS: its corners are 8 pixels, and what is between them can be stretched."""
    from PIL import Image, ImageChops
    jar = next(iter(sorted((game / "mods").glob("journeymap-*.jar"))), None)
    if jar is None:
        return {}
    out.mkdir(parents=True, exist_ok=True)
    settings = sorted((game / "journeymap" / "config").glob("*/journeymap.core.config"))
    name = re.search(r'"themeName": *"(\w+)"', settings[-1].read_text(encoding="utf-8")) if settings else None
    themes = game / "journeymap" / "icon" / "theme" / "flat"
    try:
        theme = json.loads((themes / f"{name[1]}.theme2.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        theme = {}
    square, control = theme.get("minimap", {}).get("square", {}), theme.get("control", {}).get("button", {})
    frame = square.get("frame", {}).get("color", "#ffffff")
    with zipfile.ZipFile(jar) as z:
        def read(path, colour=None):
            image = Image.open(io.BytesIO(z.read(f"assets/journeymap/{path}.png"))).convert("RGBA")
            return ImageChops.multiply(image, Image.new("RGBA", image.size, colour)) if colour else image

        def keep(name, image):
            image.save(out / f"{name}.new", "PNG")
            (out / f"{name}.new").replace(out / f"{name}.png")
        at = "theme/flat/minimap/square/flat_"
        whole = Image.new("RGBA", (24, 24))
        for part, x, y, size in (("topleft", 0, 0, (8, 8)), ("top", 8, 0, (8, 8)), ("topright", 16, 0, (8, 8)), ("left", 0, 8, (8, 8)), ("right", 16, 8, (8, 8)),
                                 ("bottomleft", 0, 16, (8, 8)), ("bottom", 8, 16, (8, 8)), ("bottomright", 16, 16, (8, 8))):
            whole.paste(read(at + part, frame).resize(size, Image.NEAREST), (x, y))
        keep("frame-square", whole)
        keep("frame-circle", read("theme/flat/minimap/circle/flat_rim_512", frame))
        keep("mask-circle", read("theme/flat/minimap/circle/flat_mask_512"))
        keep("compass-point", read("theme/flat/minimap/circle/flat_compass_point", square.get("compassPoint", {}).get("color")))
        for name, path in MARKERS.items():
            keep(name, read(f"ui/img/{path}"))
        for name in ICONS:
            keep(f"icon-{name}", read(f"theme/flat/icon/{name}"))
        for name, (path, key) in BUTTONS.items():
            keep(name, read(f"theme/flat/control/{path}", control.get(key, {}).get("color")))
    label = square.get("labelTop", {})
    return {"frame": frame, "label": label.get("foreground", {}).get("color", "#ffffff"), "labelBack": label.get("background", {}).get("color", "#000000"),
            "labelBackAlpha": label.get("background", {}).get("alpha", 0.7), "iconOn": control.get("iconOn", {}).get("color", "#ffffff"),
            "iconOff": control.get("iconOff", {}).get("color", "#ffffff")}


# --- What the player marked, and where he died -----------------------------------------------------------------------

class Marks:
    """Deaths and claimed chunks from index.jsonl, of which only the new lines are read."""

    def __init__(self, run, kept=None):
        self.path = run / "recording" / "index.jsonl"
        kept = kept or {}
        self.at, self.count, self.deaths = kept.get("at", 0), kept.get("count", 0), kept.get("deaths", [])
        self.claims = {tuple(c[:3]): c[3] for c in kept.get("claims", [])}

    def keep(self):
        return {"at": self.at, "count": self.count, "deaths": self.deaths, "claims": [[*c, loaded] for c, loaded in sorted(self.claims.items())]}

    def read(self):
        """Whether there is something new."""
        news = False
        try:
            with open(self.path, "rb") as f:
                f.seek(self.at)
                for line in f:
                    if not line.endswith(b"\n"):
                        break
                    self.at += len(line)
                    if b'"death"' in line or b'"chunks_set"' in line:
                        try:
                            news = self.row(json.loads(line)) or news
                        except (ValueError, KeyError, TypeError):
                            pass
        except FileNotFoundError:
            pass
        return news

    def row(self, o):
        if o["type"] == "death":
            self.count += 1
            x, y, z = o["position"]
            self.deaths = [*self.deaths, {"name": f"Death {self.count}", "x": x, "y": y, "z": z, "dimension": o["dimension"], "kind": "death", "at": o["time"] / 1000,
                                          "cause": o.get("cause", "")}][-DEATHS:]
            return True
        if o["type"] != "verb" or o.get("verb") != "chunks_set" or o.get("error"):
            return False
        # The index does not say which chunks the mod refused, for example above the limit.
        for cx, cz in o["args"]["chunks"]:
            key, action = (o["dimension"], cx, cz), o["args"]["action"]
            if action == "unclaim":
                self.claims.pop(key, None)
            elif action in ("claim", "load"):
                self.claims[key] = action == "load" or self.claims.get(key, False)
            elif key in self.claims:
                self.claims[key] = False
        return True


# --- The worker ------------------------------------------------------------------------------------------------------

REST = 0.35  # seconds of sleep for each second of work
SAVE = 25  # seconds between two times that everything known goes to the disk
OFTEN = 3  # seconds between two looks at the segment that is being written
MOST = 5  # regions in memory


def write(path, text):
    new = path.with_suffix(".new")
    new.write_text(text, encoding="utf-8")
    new.replace(path)


class Worker:
    def __init__(self, run, out, table, np=None):
        """TABLE is what looks() gave."""
        self.np = np = np or numbers()
        self.run, self.out, self.table = run, out, table
        for name in ("regions", "tiles", "skins"):
            (out / name).mkdir(parents=True, exist_ok=True)
        try:
            self.state = json.loads((out / "map.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.state = {"version": 0, "done": [], "dimensions": {}, "biomes": {}, "blocks": [], "marks": {}, "theme": {}}
        self.done = set(self.state["done"])
        self.palette = Palette(np, table["blocks"], self.state["blocks"])
        self.marks = Marks(run, self.state["marks"])
        self.biomes = {int(n): name for n, name in self.state["biomes"].items()}
        self.painter = None
        self.registries = {}
        self.regions = collections.OrderedDict()  # (dimension, rx, rz) -> Region
        self.dirty = {}  # the same -> chunks (cx, cz) in it that must be painted again
        self.live = self.reader = None
        self.total, self.news = 0, False
        self.saved, self.drawn, self.skipped, self.ended = time.time(), 0, 0, False
        self.found()
        for name, chunks in self.state.get("dirty", {}).items():
            self.dirty[tuple(int(n) for n in name.split("."))] = {tuple(c) for c in chunks}
        check = zlib.crc32(json.dumps([RULES, table["blocks"], table["maps"]]).encode())
        if self.state.get("looks") != check:  # other colours or rules than those of the pictures on the disk
            self.state["looks"] = check
            for path in (out / "regions").glob("*.zip"):
                key = tuple(int(n) for n in path.stem.split("."))
                region = self.region(key)
                self.dirty[key] = {(32 * key[1] + int(x), 32 * key[2] + int(z)) for z, x in zip(*np.nonzero(region.when))}

    def found(self):
        """The last program may have ended between a picture and the list of them. Such a picture is not in the list or is newer than that, and gets a new
        version: the page keeps a picture for ever by its version."""
        try:
            listed = (self.out / "map.json").stat().st_mtime_ns
        except OSError:
            listed = 0
        self.state["version"] = max([self.state["version"], *(v for d in self.state["dimensions"].values() for t in (*d["tiles"].values(), *d["caves"].values())
                                                              for v in t.values())])
        for path in (self.out / "tiles").glob("*.png"):
            if not (name := re.fullmatch(r"(-?\d+)-([a-z]+)-(\d+)-(-?\d+)-(-?\d+)", path.stem)):
                continue
            d = self.state["dimensions"].get(name[1])
            if d is None:  # nothing of this dimension was kept, so its chunks come again
                continue
            tiles, place = self.tiles(d, name[2], name[3]), f"{name[4]},{name[5]}"
            if place not in tiles or path.stat().st_mtime_ns >= listed:
                tiles[place] = self.state["version"] + 1
                self.news = True
        self.state["version"] += self.news

    @staticmethod
    def tiles(d, kind, n):
        """{place: version} of the pictures of one kind."""
        return d["caves"].setdefault(str(n), {}) if kind == "cave" else d["tiles"].setdefault(kind, {})

    # --- Regions ---

    def file(self, key):
        return self.out / "regions" / "{}.{}.{}.zip".format(*key)

    def region(self, key, new=True):
        """The region, from the disk when it is not in memory. None when there is none and it shall not be a new one."""
        if key in self.regions:
            self.regions.move_to_end(key)
            return self.regions[key]
        if self.file(key).exists():
            try:
                found = Region.load(self.np, self.file(key))
            except (zipfile.BadZipFile, ValueError, KeyError):
                found = Region(self.np)
        elif new:
            found = Region(self.np)
        else:
            return None
        self.regions[key] = found
        while len(self.regions) > MOST:
            old = next(k for k in self.regions if k != key)
            gone = self.regions.pop(old)
            if not gone.saved:
                self.write()  # what must still be painted of it, and the numbers of its blocks
                gone.save(self.file(old))
        return found

    # --- Segments ---

    def take(self, reader, segment, keys):
        """Learn these chunks of a segment."""
        np = self.np
        if reader.biomes and any(self.biomes.get(n) != name for n, name in reader.biomes.items()):
            self.biomes.update(reader.biomes)
            self.painter = None
        for key in sorted((k for k in keys if k in reader.chunks and k[0] is not None), key=lambda k: (k[0], k[1] >> 5, k[2] >> 5, k[2], k[1])):
            dimension, cx, cz = key
            place = dimension, cx >> 5, cz >> 5
            region = self.region(place)
            z, x = cz & 31, cx & 31
            if region.when[z, x] > segment:
                continue
            parts = reader.chunks[key]
            check = 0
            for part in parts:
                check = zlib.crc32(b"%d %d" % part if isinstance(part, tuple) else part, check)
            check = check or 1
            region.when[z, x], region.saved = segment, False
            if region.sums[z, x] == check:
                self.skipped += 1
                continue
            try:
                chunk = Chunk(np, parts)
            except (ValueError, IndexError, struct.error) as e:
                print("no chunk", key, "in", segment, type(e).__name__, e, flush=True)
                continue
            surface, caves = study(np, chunk, self.palette.translate(chunk.states, reader.blocks, reader.lists), self.palette.rows)
            a, b = slice(16 * z, 16 * z + 16), slice(16 * x, 16 * x + 16)
            for name, values in surface.items():
                getattr(region, name)[a, b] = values
            for n in set(region.caves) - set(caves):
                for array in region.caves[n].values():
                    array[a, b] = 0
            for n, values in caves.items():
                layer = region.layer(n)
                for name, array in values.items():
                    layer[name][a, b] = array
            region.sums[z, x] = check
            self.drawn += 1
            self.about(dimension, chunk, surface, cx, cz)
            for dz in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    self.dirty.setdefault((dimension, cx + dx >> 5, cz + dz >> 5), set()).add((cx + dx, cz + dz))

    def about(self, dimension, chunk, surface, cx, cz):
        """What the map must know of a dimension: whether it has a sky, and whether a roof covers it, so that only its caves can be drawn."""
        d = self.state["dimensions"].setdefault(str(dimension), {"bright": False, "chunks": 0, "roofs": 0, "tiles": {}, "caves": {}})
        d["bright"] = d["bright"] or bool(chunk.bright)
        d["chunks"] += 1
        bedrock = self.palette.number.get("minecraft:bedrock:0", -1)
        d["roofs"] += int(((surface["ground"] == bedrock) & (surface["high"] > 60)).mean() > 0.9)
        low_x, low_z, high_x, high_z = d.get("bounds", (cx * 16, cz * 16, cx * 16 + 15, cz * 16 + 15))
        d["bounds"] = [min(low_x, cx * 16), min(low_z, cz * 16), max(high_x, cx * 16 + 15), max(high_z, cz * 16 + 15)]

    @staticmethod
    def roofed(d):
        return not d["bright"] and d["roofs"] > d["chunks"] / 2

    # --- Pictures ---

    def around(self, key, name, z, x):
        """An array of the region (of a slice of its caves when NAME is a number) with EDGE more on each side, also from the regions beside it."""
        np, (dimension, rx, rz) = self.np, key
        z0, z1, x0, x1 = z.start - EDGE, z.stop + EDGE, x.start - EDGE, x.stop + EDGE
        out = np.zeros((z1 - z0, x1 - x0), np.uint8)
        for dz in range(z0 // SIDE, (z1 - 1) // SIDE + 1):
            for dx in range(x0 // SIDE, (x1 - 1) // SIDE + 1):
                other = self.region((dimension, rx + dx, rz + dz), new=False)
                if other is None:
                    continue
                a0, a1, b0, b1 = max(z0, dz * SIDE), min(z1, dz * SIDE + SIDE), max(x0, dx * SIDE), min(x1, dx * SIDE + SIDE)
                here = slice(a0 - dz * SIDE, a1 - dz * SIDE), slice(b0 - dx * SIDE, b1 - dx * SIDE)
                if name == "known":
                    rows, columns = np.arange(here[0].start, here[0].stop) // 16, np.arange(here[1].start, here[1].stop) // 16
                    part = other.when[rows][:, columns] > 0
                elif isinstance(name, int):
                    part = other.caves[name]["y"][here] if name in other.caves else 0
                else:
                    part = getattr(other, name)[here]
                out[a0 - z0:a1 - z0, b0 - x0:b1 - x0] = part
        return out

    def paint(self, key):
        """Draw what changed in a region into its pictures. Whether one of them is different now."""
        from PIL import Image
        np, chunks = self.np, self.dirty.pop(key, ())
        region, d = self.region(key, new=False), self.state["dimensions"].get(str(key[0]))
        if region is None or not chunks or d is None:
            return False
        self.painter = self.painter or Painter(np, self.palette, Biomes(np, self.biomes, self.table["maps"]))
        zs, xs = [cz & 31 for _, cz in chunks], [cx & 31 for cx, _ in chunks]
        z, x = slice(16 * min(zs), 16 * max(zs) + 16), slice(16 * min(xs), 16 * max(xs) + 16)
        made = {}
        if not self.roofed(d):
            high, known = self.around(key, "high", z, x), self.around(key, "known", z, x) > 0
            made = {(name, 0): p for name, p in self.painter.surface(region, z, x, high, known, d["bright"]).items()}
        for n, layer in region.caves.items():
            if layer["floor"][z, x].any():
                made["cave", n] = self.painter.cave(layer, region, z, x, self.around(key, n, z, x), glow=self.roofed(d))
        new, name, changed = self.state["version"] + 1, f"{key[1]},{key[2]}", False
        for (kind, n), part in made.items():
            path = self.out / "tiles" / f"{key[0]}-{kind}-{n}-{key[1]}-{key[2]}.png"
            try:
                whole = np.array(Image.open(path))
            except (OSError, ValueError):
                whole = np.zeros((SIDE, SIDE, 4), np.uint8)
            if whole.shape != (SIDE, SIDE, 4):
                whole = np.zeros((SIDE, SIDE, 4), np.uint8)
            tiles = self.tiles(d, kind, n)
            if np.array_equal(whole[z, x], part) and (name in tiles or not path.exists()):
                continue
            whole[z, x] = part
            fresh = path.with_suffix(".new")
            Image.fromarray(whole).save(fresh, "PNG", compress_level=4)
            fresh.replace(path)
            tiles[name] = new
            changed = True
        return changed

    def show(self):
        """Paint everything that changed and tell the page."""
        changed = []
        for key in list(self.dirty):
            if self.ended:  # the next program paints the rest
                break
            changed.append(self.paint(key))
        news = self.marks.read()
        if any(changed) or news or self.news:
            self.state["version"] += 1
            self.news = False
            self.write()
            return True
        return False

    def save(self):
        self.show()
        self.write()
        for key, region in self.regions.items():
            if not region.saved:
                region.save(self.file(key))
        self.state["done"] = sorted(self.done)
        self.write()
        self.saved = time.time()

    def write(self):
        """The list of all. It has to be on the disk before a region: that one uses the numbers of the blocks, and does not know what is not painted yet."""
        self.state.update(biomes=self.biomes, marks=self.marks.keep(), blocks=list(self.palette.names),
                          dirty={"{}.{}.{}".format(*key): sorted(chunks) for key, chunks in self.dirty.items() if chunks})
        write(self.out / "map.json", json.dumps(self.state))

    # --- Work ---

    def segments(self):
        """({number: file} of the finished ones that are not done, newest first, the one that is still written or None)."""
        found, part = {}, None
        for path in (self.run / "recording").glob("segment-*"):
            n = re.fullmatch(r"segment-(\d+)\.mcpr(\.part)?", path.name)
            if n and not n[2]:
                found[int(n[1])] = path
            elif n and (part is None or int(n[1]) > part[0]):
                part = int(n[1]), path
        if part and (part[0] in found or found and part[0] < max(found)):
            part = None
        self.total = len(found)
        return dict(sorted(((n, p) for n, p in found.items() if n not in self.done), reverse=True)), part

    def finished(self, n, path):
        """One segment from its beginning to its end."""
        reader = Reader(self.registries)
        try:
            reader.read(inflated(path))
            if reader.blocks:
                self.take(reader, n, reader.chunks)
        except (zipfile.BadZipFile, KeyError, IndexError, struct.error) as e:  # it would fail the next time as well
            print("no segment", n, type(e).__name__, e, flush=True)
        self.done.add(n)

    def newest(self, part):
        """The new end of the segment that is still written. Whether there was one."""
        n, path = part
        if self.live is None or self.live[0] != n:
            self.live, self.reader = (n, Growing(path)), Reader(self.registries)
        try:
            data = self.live[1].more()
        except (OSError, zlib.error) as e:
            print("reads the newest segment again:", type(e).__name__, e, flush=True)
            self.live = None
            return False
        if data:
            self.reader.read(data)
            if self.reader.blocks and self.reader.fresh:
                fresh, self.reader.fresh = self.reader.fresh, set()
                self.take(self.reader, n, fresh)
                return True
        return False

    def work(self, follow=False, rest=REST, only=None, parent=None):
        """Until everything is done, or with FOLLOW until the PARENT of this process has ended. ONLY names segments, for tests."""
        parent, looked, shown = parent or os.getppid(), 0, 0
        self.show()
        while os.getppid() == parent and not self.ended:
            began = time.time()
            todo, part = self.segments()
            if only is not None:
                todo = {n: p for n, p in todo.items() if n in only}
            if follow and part and began - looked >= OFTEN:
                looked = began
                if self.newest(part):
                    self.show()
            elif follow and not part:
                self.live = self.reader = None
            first = next(iter(todo.items()), None)
            if first:
                self.finished(*first)
                if time.time() - shown > 5:
                    self.show()
                    shown = time.time()
            elif not follow:
                break
            else:
                self.show()
            if began - self.saved > SAVE:
                self.save()
            self.state["progress"] = [len(self.done), self.total]
            time.sleep((time.time() - began) * rest if first else 1)
        self.save()


def table_of(out, pack=None, game=None, blocks=None):
    """The colours of the blocks, made by another process when there are none yet, so that its memory is free again."""
    path = out / "looks.json"
    if not path.exists():
        more = [a for name, value in (("--pack", pack), ("--game", game), ("--blocks", blocks)) if value for a in (name, str(value))]
        subprocess.run([sys.executable, str(pathlib.Path(__file__).resolve()), "--looks", "--out", str(out), *more], check=True)
    return json.loads(path.read_text(encoding="utf-8"))


def make_looks(out, pack, game=None, blocks=None):
    """looks.json and the skins."""
    if not game or not blocks:
        import client
        from pack import Pack
        blocks = blocks or Pack(pack).viewer_blocks
        if not game:
            try:
                client.use(pack)
                game = client.GAME
            except SystemExit:  # no camera here: the mods of the server, and drawn pictures for the blocks of the game itself
                game = Pack(pack).server
    game = pathlib.Path(game).absolute()
    vanilla = game.parents[min(2, len(game.parents) - 1)] / "libraries" / "com" / "mojang" / "minecraft" / "1.12.2" / "minecraft-1.12.2-client.jar"
    found = looks(game, json.loads(pathlib.Path(blocks).read_text(encoding="utf-8"))["blocks"], vanilla)
    found["theme"] = skins(game, out / "skins")
    write(out / "looks.json", json.dumps(found))


# --- The server ------------------------------------------------------------------------------------------------------

class WorldMap:
    """What the page asks for: `map`, `tile-...` and `skin-...`. The worker is a process of its own that ends with this one."""

    def __init__(self, run, folder, pack=None, options=()):
        """OPTIONS are more words for the worker's command."""
        self.run, self.folder, self.pack, self.options = pathlib.Path(run), pathlib.Path(folder), pack, tuple(options)
        self.process, self.began, self.lock = None, 0, threading.Lock()
        self.known, self.stamp, self.first = None, None, {}

    def start(self):
        """Start the worker, or start it again when it has ended, but not more often than once a minute."""
        with self.lock:
            if self.process and self.process.poll() is None or time.time() - self.began < 60:
                return
            self.began = time.time()
            self.folder.mkdir(parents=True, exist_ok=True)
            command = [sys.executable, str(pathlib.Path(__file__).resolve()), str(self.run), "--out", str(self.folder), "--follow", *self.options]
            with open(self.folder / "worker.log", "ab") as log:
                self.process = subprocess.Popen(command + (["--pack", self.pack] if self.pack else []), stdin=subprocess.DEVNULL, stdout=log, stderr=log)

    def stop(self):
        self.began = float("inf")  # no question starts it again
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(20)
            except subprocess.TimeoutExpired:  # it ends by itself when this program does
                pass

    def answer(self, name):
        """(status, body, kind, other headers) as Films.answer gives it, None when the name is not of the map or there is no such picture."""
        if name == "map":
            if self.process:
                self.start()
            return 200, json.dumps(self.map()).encode(), "application/json", {}
        if found := TILE.fullmatch(name):
            path = self.folder / "tiles" / "{}-{}-{}-{}-{}.png".format(*found.groups())
        elif found := SKIN.fullmatch(name):
            path = self.folder / "skins" / f"{found[1]}.png"
        else:
            return None
        try:
            return 200, path.read_bytes(), "image/png", FOREVER
        except OSError:
            return None

    def map(self):
        path = self.folder / "map.json"
        try:
            stamp = path.stat().st_mtime_ns
            if stamp != self.stamp:
                self.known, self.stamp = json.loads(path.read_text(encoding="utf-8")), stamp
        except (OSError, ValueError):
            pass
        known = self.known or {"version": 0, "dimensions": {}, "marks": {}}
        dimensions = []
        for n, d in sorted(known["dimensions"].items(), key=lambda e: (e[0] != "0", int(e[0]))):
            tiles = {kind: self.listed(d["tiles"][kind]) for kind in SURFACES if d["tiles"].get(kind)}
            layers = sorted(int(layer) for layer, t in d["caves"].items() if t)
            if layers:
                tiles["cave"] = {str(layer): self.listed(d["caves"][str(layer)]) for layer in layers}
            if tiles:
                dimensions.append({"id": int(n), "name": NAMES.get(int(n), f"Dimension {n}"), "types": list(tiles), "layers": layers, "bounds": d["bounds"],
                                   "tiles": tiles, "ceiling": int(n) in CEILED})
        marks = known["marks"]
        places = self.waypoints() + marks.get("deaths", [])
        out = {"version": known["version"], "dimensions": dimensions, "waypoints": places,
               "names": {n: NAMES[n] for n in {w["dimension"] for w in places} if n in NAMES},  # also of those without a picture
               "claims": [{"dimension": d, "cx": cx, "cz": cz, "loaded": loaded} for d, cx, cz, loaded in marks.get("claims", [])],
               "skins": sorted(p.stem for p in (self.folder / "skins").glob("*.png")), "theme": known.get("theme", {})}
        if known.get("progress"):
            out["progress"] = known["progress"]
        return out

    @staticmethod
    def listed(tiles):
        return [[*(int(n) for n in place.split(",")), version] for place, version in sorted(tiles.items())]

    def waypoints(self):
        """What the player keeps in waypoints.json, without the notes to himself. His own marks of deaths are left out: the recording knows them all.
        The file has no times. A mark that was there before this page has 0, a later one the time at which it was first seen."""
        path = self.run / "workspace" / "waypoints.json"
        try:
            places, changed = json.loads(path.read_text(encoding="utf-8")), path.stat().st_mtime
        except (OSError, ValueError):
            return []
        out, new = [], bool(self.first)
        for name, w in places.items() if isinstance(places, dict) else ():
            try:
                kind = KINDS.get(str(w.get("kind")), "waypoint")
                x, y, z = (float(v) for v in w["pos"])
                if not all(map(math.isfinite, (x, y, z))):  # JSON for a browser has no such numbers
                    continue
                at = self.first.setdefault(name, changed if new else 0)
                if kind != "death":
                    out.append({"name": str(name)[:80], "x": x, "y": y, "z": z, "dimension": int(w["dimension"]), "kind": kind, "at": at})
            except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
                continue
        return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run", type=pathlib.Path, nargs="?", help="the folder of a run")
    parser.add_argument("--out", type=pathlib.Path, required=True)
    parser.add_argument("--follow", action="store_true", help="go on while the run is played, until the program that started this one ends")
    parser.add_argument("--looks", action="store_true", help="only make the colours of the blocks")
    parser.add_argument("--pack", help="by default that of the run")
    parser.add_argument("--game", type=pathlib.Path, help="the folder of the camera's game, by default that of the pack")
    parser.add_argument("--blocks", type=pathlib.Path, help="blocks.json of harness/export_blocks.py, by default that of the pack")
    parser.add_argument("--only", help="numbers of segments with commas, for tests")
    parser.add_argument("--rest", type=float, default=REST, help="seconds of sleep for each second of work")
    args = parser.parse_args()
    parent = os.getppid()  # it can end while the colours are made
    os.setpriority(os.PRIO_PROCESS, 0, 19)
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # numpy would keep memory for a thread on each core
    args.out.mkdir(parents=True, exist_ok=True)
    pack = args.pack
    if not pack:
        import client
        pack = client.pack_of(args.run) if args.run else client.FIRST
    if args.looks:
        make_looks(args.out, pack, args.game, args.blocks)
        return
    if not args.run:
        parser.error("which run?")
    import fcntl
    lock = open(args.out / "lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit(f"another program already draws the map in {args.out}")
    table = table_of(args.out, pack, args.game, args.blocks)
    began, worker = time.time(), Worker(args.run, args.out, table)
    worker.state["theme"] = table.get("theme", {})
    signal.signal(signal.SIGTERM, lambda *_: setattr(worker, "ended", True))  # not in the middle of a picture
    worker.work(args.follow, args.rest, {int(n) for n in args.only.split(",")} if args.only else None, parent)
    print(f"{worker.drawn} chunks drawn and {worker.skipped} were the same, {round(time.time() - began, 1)} s", flush=True)


if __name__ == "__main__":
    main()
