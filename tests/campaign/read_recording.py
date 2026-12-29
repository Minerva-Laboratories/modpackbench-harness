"""Read a recording of the campaign (docs/recording.md) without any code of the game.

    python3 tests/campaign/read_recording.py FOLDER            # the segments, and what the index holds
    python3 tests/campaign/read_recording.py FOLDER --sizes    # also bytes by packet type
    python3 tests/campaign/read_recording.py FILE.mcpr         # play one segment and show its end
    python3 tests/campaign/read_recording.py FILE.mcpr.part --repair   # finish a segment that a crash cut off

As a module: Replay(path).play(until_ms) gives the world at that moment: blocks, tile entities, entities, inventory.
Written from the public description of protocol 340 (Minecraft 1.12.2) and of the Forge handshake.
"""
import argparse
import collections
import json
import pathlib
import struct
import zipfile
import zlib

NAMES = {
    0x00: "SpawnObject", 0x03: "SpawnMob", 0x05: "SpawnPlayer", 0x06: "Animation", 0x08: "BlockBreakAnimation",
    0x09: "UpdateBlockEntity", 0x0A: "BlockAction", 0x0B: "BlockChange", 0x0F: "Chat", 0x10: "MultiBlockChange",
    0x11: "ConfirmTransaction", 0x12: "CloseWindow", 0x13: "OpenWindow", 0x14: "WindowItems", 0x15: "WindowProperty",
    0x16: "SetSlot", 0x18: "PluginMessage", 0x1B: "EntityStatus", 0x1C: "Explosion", 0x1D: "UnloadChunk",
    0x1E: "ChangeGameState", 0x20: "ChunkData", 0x21: "Effect", 0x22: "Particle", 0x23: "JoinGame", 0x25: "Entity",
    0x26: "EntityMove", 0x27: "EntityLookMove", 0x28: "EntityLook", 0x2D: "Combat", 0x2E: "PlayerList", 0x2F: "PlayerPosLook",
    0x31: "RecipeBook", 0x32: "DestroyEntities", 0x35: "Respawn", 0x36: "HeadLook", 0x3A: "HeldItem", 0x3C: "EntityMetadata",
    0x3E: "Velocity", 0x3F: "Equipment", 0x40: "Experience", 0x41: "Health", 0x43: "Passengers", 0x47: "Time", 0x48: "Title",
    0x49: "Sound", 0x4B: "CollectItem", 0x4C: "EntityTeleport", 0x4D: "Advancements", 0x4E: "EntityProperties",
    0x4F: "EntityEffect",
}


class Buffer:
    def __init__(self, data):
        self.data, self.at = data, 0

    def bytes(self, n):
        if self.at + n > len(self.data):
            raise EOFError
        self.at += n
        return self.data[self.at - n:self.at]

    def unpack(self, form):
        values = struct.unpack_from(">" + form, self.data, self.at)
        self.at += struct.calcsize(">" + form)
        return values if len(values) > 1 else values[0]

    def varint(self):
        value = shift = 0
        while True:
            b = self.data[self.at]
            self.at += 1
            value |= (b & 127) << shift
            shift += 7
            if b < 128:
                return value - (1 << 32) if value >> 31 else value

    def text(self):
        return self.bytes(self.varint()).decode("utf-8")

    def position(self):
        v = self.unpack("Q")
        return tuple(n - (1 << bits) if n >> (bits - 1) else n
                     for n, bits in ((v >> 38, 26), (v >> 26 & 0xFFF, 12), (v & 0x3FFFFFF, 26)))

    def item(self):
        item = self.unpack("h")
        if item < 0:
            return None
        count, meta = self.unpack("bh")
        return {"id": item, "count": count, "meta": meta, "nbt": self.nbt()}

    def nbt(self):
        kind = self.unpack("b")
        if kind == 0:
            return None
        self.bytes(self.unpack("H"))
        return self.tag(kind)

    def tag(self, kind):
        if kind <= 6:
            return self.unpack("bhiqfd"[kind - 1])
        if kind == 7:
            return self.bytes(self.unpack("i"))
        if kind == 8:
            return self.bytes(self.unpack("H")).decode("utf-8", "replace")
        if kind == 9:
            of, n = self.unpack("bi")
            return [self.tag(of) for _ in range(n)]
        if kind == 10:
            out = {}
            while (of := self.unpack("b")) != 0:
                name = self.bytes(self.unpack("H")).decode("utf-8", "replace")
                out[name] = self.tag(of)
            return out
        n = self.unpack("i")
        return [self.unpack("i" if kind == 11 else "q") for _ in range(n)]


def raw_stream(path):
    """The bytes of recording.tmcpr. A file without its end (a server that died) gives what is there."""
    path = pathlib.Path(path)
    if not path.name.endswith(".part"):
        with zipfile.ZipFile(path) as z, z.open("recording.tmcpr") as f:
            while data := f.read(1 << 20):
                yield data
        return
    with open(path, "rb") as f:
        head = f.read(30)
        if len(head) < 30:
            return
        name, extra = struct.unpack("<HH", head[26:30])
        f.read(name + extra)
        inflate = zlib.decompressobj(-15)
        while (data := f.read(1 << 20)) and not inflate.eof:
            yield inflate.decompress(data)


def packets(path):
    """(milliseconds, packet id, Buffer behind the id) of every complete packet."""
    rest = b""
    for data in raw_stream(path):
        rest += data
        at = 0
        while at + 8 <= len(rest):
            ms, size = struct.unpack_from(">ii", rest, at)
            if at + 8 + size > len(rest):
                break
            b = Buffer(rest[at + 8:at + 8 + size])
            yield ms, b.varint(), b
            at += 8 + size
        rest = rest[at:]
    if rest and not str(path).endswith(".part"):
        raise ValueError(f"{len(rest)} bytes behind the last packet")


class Replay:
    """The state of the client while a segment plays."""

    def __init__(self, path):
        self.path = path
        self.stream = packets(path)
        self.next = None
        self.ms = 0
        self.count = 0
        self.ids = {}  # registry name -> {number: name}
        self.parts = None
        self.dimension = self.player_id = self.camera = self.position = self.health = None
        self.held = 0
        self.windows = collections.defaultdict(dict)  # window -> {slot: item}
        self.swings = 0
        self.forget()

    def forget(self):
        self.sections, self.chunks, self.tiles, self.entities, self.breaking = {}, set(), {}, {}, {}

    def play(self, until=None):
        """Apply everything up to this time (all of it by default) and return self."""
        while True:
            if self.next is None:
                self.next = next(self.stream, None)
            if self.next is None or until is not None and self.next[0] > until:
                return self
            ms, kind, b = self.next
            self.next = None
            if ms < self.ms:
                raise ValueError(f"time runs backwards: {self.ms} -> {ms}")
            self.ms = ms
            if self.count == 0:
                if kind != 2:
                    raise ValueError("the segment does not start with login success")
                self.player = (b.text(), b.text())
            else:
                self.apply(kind, b)
            self.count += 1

    # --- Questions -------------------------------------------------------------------------------------------

    def state(self, x, y, z):
        """The network number of a block: id * 16 + meta. None when its chunk is not loaded."""
        if (x >> 4, z >> 4) not in self.chunks:
            return None
        section = self.sections.get((x >> 4, y >> 4, z >> 4))
        return section[(y & 15) << 8 | (z & 15) << 4 | x & 15] if section else 0

    def block(self, x, y, z):
        s = self.state(x, y, z)
        return None if s is None else (self.ids["minecraft:blocks"].get(s >> 4), s & 15)

    def body(self):
        """The player as others see him."""
        return self.entities.get(self.player_id)

    # --- Packets ---------------------------------------------------------------------------------------------

    def apply(self, kind, b):
        name = "on_" + NAMES.get(kind, "")
        if hasattr(self, name):
            getattr(self, name)(b)

    def on_PluginMessage(self, b):
        channel = b.text()
        if channel == "FML|MP":
            if self.parts is None:
                self.parts = [b.text(), b.unpack("B"), b.unpack("i"), b""]
                return
            b.bytes(1)
            self.parts[1] -= 1
            self.parts[3] += b.bytes(len(b.data) - b.at)
            if self.parts[1]:
                return
            channel, b, self.parts = self.parts[0], Buffer(self.parts[3]), None
        if channel == "FML|HS" and b.unpack("b") == 3:
            b.unpack("?")
            registry = b.text()
            ids = {}
            for _ in range(b.varint()):
                entry = b.text()
                ids[b.varint()] = entry
            self.ids[registry] = ids
        elif channel == "FML" and b.unpack("b") == 2:  # Forge announces the entities of mods by itself
            entity, mod = b.unpack("i"), b.text()
            kind = b.unpack("i")
            b.bytes(16)
            self.entities[entity] = {"kind": f"{mod} {kind}", "at": list(b.unpack("ddd")), "equipment": {}}

    def on_JoinGame(self, b):
        self.player_id, _, self.dimension = b.unpack("iBi")

    def on_Respawn(self, b):
        self.dimension = b.unpack("i")
        self.forget()

    def on_PlayerPosLook(self, b):
        self.camera = b.unpack("ddd")

    def on_Health(self, b):
        self.health = b.unpack("f")

    def on_HeldItem(self, b):
        self.held = b.unpack("b")

    def on_WindowItems(self, b):
        window, n = b.unpack("Bh")
        self.windows[window] = {i: b.item() for i in range(n)}

    def on_SetSlot(self, b):
        window, slot = b.unpack("bh")
        # -2 names a slot of the player's inventory by its number there, which is not a window slot.
        self.windows[window][slot] = b.item()

    def on_ChunkData(self, b):
        cx, cz, full = b.unpack("ii?")
        mask = b.varint()
        size = b.varint()
        end = b.at + size
        start = b.at
        for sky in (True, False):
            b.at = start
            try:
                read = {y: self.section(b, sky) for y in range(16) if mask >> y & 1}
            except (EOFError, IndexError, struct.error):
                continue
            if b.at + (256 if full else 0) == end:
                break
        else:
            raise ValueError(f"chunk {cx} {cz} has an unknown layout")
        b.at = end
        if full:
            self.chunks.add((cx, cz))
            for y in range(16):
                self.sections.pop((cx, y, cz), None)
            for pos in [p for p in self.tiles if p[0] >> 4 == cx and p[2] >> 4 == cz]:
                del self.tiles[pos]
        for y, blocks in read.items():
            self.sections[cx, y, cz] = blocks
        for _ in range(b.varint()):
            tile = b.nbt()
            if "x" in tile:
                self.tiles[tile["x"], tile["y"], tile["z"]] = tile

    @staticmethod
    def section(b, sky):
        bits = b.unpack("B")
        palette = [b.varint() for _ in range(b.varint())]
        n = b.varint()
        value = int.from_bytes(b"".join(reversed([b.bytes(8) for _ in range(n)])), "big")
        b.bytes(4096 if sky else 2048)
        if n * 64 < bits * 4096:
            raise EOFError
        raw = value.to_bytes(n * 8, "little")
        mask = (1 << bits) - 1
        out = []
        for i in range(4096):
            at = i * bits
            v = int.from_bytes(raw[at >> 3:(at >> 3) + 4], "little") >> (at & 7) & mask
            out.append(palette[v] if palette else v)
        return out

    def set_block(self, x, y, z, state):
        if (x >> 4, z >> 4) not in self.chunks:
            return
        section = self.sections.setdefault((x >> 4, y >> 4, z >> 4), [0] * 4096)
        i = (y & 15) << 8 | (z & 15) << 4 | x & 15
        if section[i] >> 4 != state >> 4:
            self.tiles.pop((x, y, z), None)
        section[i] = state

    def on_BlockChange(self, b):
        self.set_block(*b.position(), b.varint())

    def on_MultiBlockChange(self, b):
        cx, cz = b.unpack("ii")
        for _ in range(b.varint()):
            xz, y = b.unpack("BB")
            self.set_block(cx * 16 + (xz >> 4), y, cz * 16 + (xz & 15), b.varint())

    def on_UnloadChunk(self, b):
        cx, cz = b.unpack("ii")
        self.chunks.discard((cx, cz))
        for y in range(16):
            self.sections.pop((cx, y, cz), None)

    def on_UpdateBlockEntity(self, b):
        pos = b.position()
        b.unpack("B")
        self.tiles[pos] = b.nbt()

    def on_BlockBreakAnimation(self, b):
        entity = b.varint()
        self.breaking[entity] = (b.position(), b.unpack("b"))

    # Entities: only where they are.

    def on_SpawnPlayer(self, b):
        entity = b.varint()
        b.bytes(16)
        self.entities[entity] = {"kind": "player", "at": list(b.unpack("ddd")), "equipment": {}}

    def on_SpawnObject(self, b):
        entity = b.varint()
        b.bytes(16)
        kind = b.unpack("b")
        self.entities[entity] = {"kind": f"object {kind}", "at": list(b.unpack("ddd")), "equipment": {}}

    def on_SpawnMob(self, b):
        entity = b.varint()
        b.bytes(16)
        kind = b.varint()
        self.entities[entity] = {"kind": f"mob {kind}", "at": list(b.unpack("ddd")), "equipment": {}}

    def move(self, b):
        entity = self.entities.get(b.varint())
        delta = b.unpack("hhh")
        if entity:
            entity["at"] = [round(a * 4096 + d) / 4096 for a, d in zip(entity["at"], delta)]

    on_EntityMove = on_EntityLookMove = move

    def on_EntityTeleport(self, b):
        entity = self.entities.get(b.varint())
        if entity:
            entity["at"] = list(b.unpack("ddd"))

    def on_Equipment(self, b):
        entity = self.entities.get(b.varint())
        slot = b.varint()
        if entity:
            entity["equipment"][slot] = b.item()

    def on_DestroyEntities(self, b):
        for _ in range(b.varint()):
            self.entities.pop(b.varint(), None)

    def on_Animation(self, b):
        if b.varint() == self.player_id:
            self.swings += 1


def index(folder):
    """The lines of index.jsonl; a line that a crash cut off is left out."""
    out = []
    for line in (pathlib.Path(folder) / "index.jsonl").read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def segments(folder):
    """All segment files in order, also one without an end."""
    return sorted(p for p in pathlib.Path(folder).glob("segment-*") if p.suffix in (".mcpr", ".part"))


def sizes(paths):
    """Bytes and number of packets by type. Mod messages are split by channel."""
    out = collections.defaultdict(lambda: [0, 0])
    for path in paths:
        for i, (_, kind, b) in enumerate(packets(path)):
            name = NAMES.get(kind, hex(kind))
            if i == 0:
                name = "LoginSuccess"
            elif kind == 0x18:
                name += " " + b.text()
            out[name][0] += len(b.data) + 8
            out[name][1] += 1
    return out


def repair(path):
    """Write a finished copy of a cut segment next to it."""
    path = pathlib.Path(path)
    target = path.with_name(path.name.removesuffix(".part"))
    last = 0
    with zipfile.ZipFile(target, "x", zipfile.ZIP_DEFLATED) as z:
        with z.open("recording.tmcpr", "w") as f:
            for ms, _, b in packets(path):
                f.write(struct.pack(">ii", ms, len(b.data)) + b.data)
                last = ms
        z.writestr("metaData.json", json.dumps({
            "singleplayer": False, "serverName": "ModBench", "duration": last, "date": int(path.stat().st_mtime * 1000),
            "mcversion": "1.12.2", "fileFormat": "MCPR", "fileFormatVersion": 14, "protocol": 340,
            "generator": "ModBench recorder", "selfId": -1, "players": []}))
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", type=pathlib.Path)
    parser.add_argument("--sizes", action="store_true")
    parser.add_argument("--repair", action="store_true")
    args = parser.parse_args()
    if args.repair:
        print(repair(args.path))
        return
    if args.path.is_dir():
        lines = index(args.path)
        files = segments(args.path)
        for o in lines:
            if o["type"] == "segment":
                print(f"{o['file']}  tick {o['tick']}  dimension {o['dimension']}  ({o['reason']})")
            elif o["type"] in ("quest", "death"):
                print(f"    tick {o['tick']}  {o['type']} {o.get('quest', '')} {o.get('name', o.get('cause', ''))}")
        print(f"{sum(o['type'] == 'verb' for o in lines)} verbs, {len(files)} segments, "
              f"{sum(f.stat().st_size for f in files) / 1e6:.2f} MB")
    else:
        files = [args.path]
        r = Replay(args.path).play()
        print(f"{r.count} packets, {r.ms / 1000:.1f} s, dimension {r.dimension}, {len(r.chunks)} chunks, "
              f"{len(r.tiles)} tile entities, {len(r.entities)} entities, player at {r.body() and r.body()['at']}")
    if args.sizes:
        for name, (size, count) in sorted(sizes(files).items(), key=lambda e: -e[1][0]):
            print(f"{size:12d} bytes {count:8d} x {name}")


if __name__ == "__main__":
    main()
