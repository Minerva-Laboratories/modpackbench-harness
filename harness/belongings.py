"""What the player has and has done, at any moment of a run: his statistics, baubles, backpacks and ender chest.

The recording does not have them, but the game saves two files of the player every 45 seconds, stats/UUID.json and playerdata/UUID.dat in the
folder of the world. HISTORY keeps a copy of both for each time that they changed, named by the clock, and thins the old ones out. mirror.py
fills it for a run that plays on another computer, Belongings.work() for one that plays here. BELONGINGS reads them for the page.

The names come from the files of the game and its mods, from packs/PACK/generated/items.jsonl and from the client of the camera. How each mod
saves what is in its bags was read in its classes, see bag().
"""
import decimal
import gzip
import hashlib
import json
import math
import pathlib
import re
import struct
import threading
import time
import zipfile

from lane import LANES
from pack import ROOT
from questbook import readable

EVERY = 10  # seconds between two looks at the world of a run on this computer
ALL = 2 * 3600  # seconds before the newest copy of which every one is kept
STEPS = (2 * 86400, 300), (math.inf, 1200)  # and then one for so many seconds, up to that age: about 1 MB for each day of a run
LINES = 8  # of a tooltip, as in the notes of the camera
ALIKE = 5  # pictures at most of items that differ only in the numbers of their tag, such as the mana in a ring: these change with every save
BROKEN = OSError, EOFError, ValueError, KeyError, IndexError, TypeError, AttributeError, struct.error, gzip.zlib.error  # of a file that is not whole


# ---- NBT ----
class Byte(int):
    end = "b"


class Short(int):
    end = "s"


class Long(int):
    end = "L"


class Float(float):
    end = "f"


class Ints(list):
    end, letter = "", "I"


class Longs(list):
    end, letter = "L", "L"


NUMBERS = {1: ("b", Byte), 2: ("h", Short), 3: ("i", int), 4: ("q", Long), 5: ("f", Float), 6: ("d", float)}


def read_nbt(data):
    """The tag in a file of the game. Numbers keep their type as a class, because the text of a tag has it (mojangson)."""
    data = gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data
    at = 0

    def take(n):
        nonlocal at
        if n < 0 or at + n > len(data):
            raise EOFError("the tag ends too early")
        at += n
        return data[at - n:at]

    def number(form):
        return struct.unpack(">" + form, take(struct.calcsize(form)))[0]

    def text():
        # Java writes the character 0 in two bytes, and one outside the first plane as two halves.
        raw = take(number("H")).replace(b"\xc0\x80", b"\0")
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return raw.decode("utf-8", "surrogatepass").encode("utf-16", "surrogatepass").decode("utf-16", "replace")

    def value(kind):
        if kind in NUMBERS:
            form, make = NUMBERS[kind]
            return make(number(form))
        if kind == 7:
            return take(number("i"))
        if kind == 8:
            return text()
        if kind == 9:
            of, n = number("b"), number("i")
            return [value(of) for _ in range(n)] if of else []
        if kind == 10:
            out = {}
            while of := number("b"):
                name = text()
                out[name] = value(of)
            return out
        if kind in (11, 12):
            n = number("i")
            return (Ints if kind == 11 else Longs)(struct.unpack(f">{n}{'iq'[kind - 11]}", take(n * 4 * (kind - 10))))
        raise ValueError(f"no tag of type {kind}")

    kind = number("b")
    text()
    return value(kind)


def java_float(value):
    """The shortest text of a float with 32 bits, as Java writes it."""
    text = repr(float(value))
    for digits in range(1, 10):
        if struct.pack(">f", float(f"{value:.{digits}g}")) == struct.pack(">f", value):
            text = f"{value:.{digits}g}"
            break
    return java_double(float(text))


def java_double(value):
    if not math.isfinite(value):
        return "NaN" if value != value else "Infinity" if value > 0 else "-Infinity"
    if value == 0 or 1e-3 <= abs(value) < 1e7:
        text = f"{decimal.Decimal(repr(value)):f}"
        return text if "." in text else text + ".0"
    sign, digits, power = decimal.Decimal(repr(value)).as_tuple()
    text = "".join(map(str, digits))
    return f"{'-' * sign}{text[0]}.{text[1:].rstrip('0') or '0'}E{len(text) + power - 1}"


def mojangson(value):
    """The same text as NBTBase.toString() of 1.12.2, which JsonToNBT reads back. The names stay in the order of the file: the client of the
    camera has them in the same one, so its pictures are found by this text."""
    def quoted(text):
        return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'
    if isinstance(value, dict):
        return "{" + ",".join((k if re.fullmatch(r"[A-Za-z0-9._+-]+", k) else quoted(k)) + ":" + mojangson(v) for k, v in value.items()) + "}"
    if isinstance(value, (Ints, Longs)):
        return f"[{value.letter};" + ",".join(f"{x}{value.end}" for x in value) + "]"
    if isinstance(value, list):
        return "[" + ",".join(map(mojangson, value)) + "]"
    if isinstance(value, bytes):
        return "[B;" + ",".join(f"{x - 256 if x > 127 else x}B" for x in value) + "]"
    if isinstance(value, str):
        return quoted(value)
    if isinstance(value, float):
        return java_float(value) + "f" if isinstance(value, Float) else java_double(value) + "d"
    return f"{int(value)}{getattr(value, 'end', '')}"


def within(tag, *path):
    """What is at this path in a tag, None when it is not there."""
    for name in path:
        tag = tag.get(name) if isinstance(tag, dict) else None
    return tag


# ---- The history on disk ----
def newest(folder, pattern):
    return max(folder.glob(pattern), key=lambda p: p.stat().st_mtime, default=None)


class History:
    """Copies of the two files of the player: results/live-films/RUN/belongings/KIND-CLOCK. The clock is the time at which the game saved it."""
    KINDS = {"stats": "stats/*.json", "player": "playerdata/*.dat"}

    def __init__(self, run, folder=None):
        """RUN is the name of the run."""
        self.folder = pathlib.Path(folder or ROOT / "results" / "live-films" / run / "belongings")
        self.seen, self.added, self.lock = {}, 0, threading.Lock()

    def clocks(self, kind):
        return sorted(int(p.name.split("-")[1]) for p in self.folder.glob(f"{kind}-*") if p.name.split("-")[1].isdecimal())

    def path(self, kind, clock):
        return self.folder / f"{kind}-{clock}"

    def read(self, kind, clock):
        """The content of a copy: the statistics or the tag of the player."""
        data = gzip.decompress(self.path(kind, clock).read_bytes())
        return json.loads(data) if kind == "stats" else read_nbt(data)

    def at(self, kind, clock):
        """The time of the newest copy that is not after CLOCK, or else of the first one. None without any."""
        clocks = self.clocks(kind)
        return max((c for c in clocks if c <= clock), default=clocks[0] if clocks else None)

    def take(self, world):
        """Keep what is new in this folder of a world. A file that is missing or half written is looked at again the next time."""
        world, new = pathlib.Path(world), False
        for kind, pattern in self.KINDS.items():
            try:
                if not (file := newest(world, pattern)):
                    continue
                state = file.stat()
                mark = str(file), state.st_mtime_ns, state.st_size
                if self.seen.get((kind, world)) == mark:
                    continue
                data = file.read_bytes()
                if data[:2] == b"\x1f\x8b":
                    data = gzip.decompress(data)
                whole = json.loads(data) if kind == "stats" else read_nbt(data)
                if not isinstance(whole, dict) or kind == "player" and "Inventory" not in whole:
                    continue
                new = self.put(kind, int(state.st_mtime), data) or new
                self.seen[kind, world] = mark
            except BROKEN:
                pass
        return new

    def take_snapshots(self, folder):
        """The same for the older copies of the world that a run makes (campaign.py). They keep the times of the files."""
        for world in sorted(pathlib.Path(folder).glob("*-tick*")):
            self.take(world)

    def put(self, kind, clock, data):
        with self.lock:
            before = max((c for c in self.clocks(kind) if c <= clock), default=None)
            if before is not None and (before == clock or gzip.decompress(self.path(kind, before).read_bytes()) == data):
                return False
            self.folder.mkdir(parents=True, exist_ok=True)
            half = self.folder / f"half-{kind}"
            half.write_bytes(gzip.compress(data, 9, mtime=0))
            half.replace(self.path(kind, clock))
            self.added += 1
            if self.added % 50 == 1:
                self.thin()
            return True

    def thin(self):
        """Of each stretch of time the last copy stays, and the first one of all."""
        for kind in self.KINDS:
            clocks = self.clocks(kind)
            for clock, after in zip(clocks[1:], clocks[2:]):
                age = clocks[-1] - clock
                step = next(step for until, step in STEPS if age < until) if age > ALL else 1
                if clock // step == after // step:
                    self.path(kind, clock).unlink(missing_ok=True)


def world_of(run, lanes=LANES):
    """The folder of the world of a run that plays on this computer, None when it is not known."""
    try:
        state = json.loads((pathlib.Path(run) / "state.json").read_text(encoding="utf-8"))
        lane, world = state["config"]["lane"], state["world"]
    except BROKEN:
        return None
    return lanes / lane / world if plain_name(lane) and plain_name(world) else None


def plain_name(text):
    """Whether this can be the name of a folder. It goes into a command for another computer."""
    return isinstance(text, str) and re.fullmatch(r"\w[\w.-]*", text, re.A) is not None


# ---- Names ----
def key_of(name, damage=0, tag=None, lasting=False):
    """The name of the picture of an item, as client/src/benchfilm/Notes.java makes it. LASTING: the item has a durability."""
    lasting = lasting and not (tag and within(tag, "Unbreakable"))
    text = f"{name}:{0 if lasting else damage}{mojangson(tag) if tag else ''}"
    return hashlib.sha1(text.encode("utf-8", "replace")).hexdigest()[:16]


def still(tag):
    """A tag without what may move in it: all its numbers are 0."""
    if isinstance(tag, dict):
        return {k: still(v) for k, v in tag.items()}
    if isinstance(tag, str):
        return tag
    return [still(v) for v in tag] if type(tag) is list else 0


def bare(text):
    """A text without the colours of the game."""
    return re.sub("\u00a7.", "", text)


class Items:
    """Names, tooltips and durability of items by "id:damage", from the list that export_game.py wrote. Only the places of the lines are kept."""

    def __init__(self, path):
        self.path, self.places, self.any = pathlib.Path(path), {}, {}
        at = 0
        try:
            with open(self.path, "rb") as f:
                for line in f:
                    if found := re.match(rb'\{"id":"([^"{]+)(.)', line):
                        name = found[1].decode()
                        if found[2] == b'"' or name not in self.places:
                            self.places[name] = at
                        self.any.setdefault(name.rpartition(":")[0], name)
                    at += len(line)
        except OSError:
            pass

    def get(self, name, damage=0):
        """{"name", "tip", "durability"} of the item, {} when the list does not have it."""
        at = self.places.get(f"{name}:{damage}")
        if at is None and (at := self.places.get(f"{name}:0")) is None:
            at = self.places.get(self.any.get(name))
        if at is None:
            return {}
        with open(self.path, "rb") as f:
            f.seek(at)
            return json.loads(f.readline())


def texts(game):
    """The English names of creatures and statistics by their key, from the game and the mods in this folder. It takes a second."""
    out, jars = {}, [*pathlib.Path(game).glob("minecraft_server*.jar"), *sorted(pathlib.Path(game).glob("mods/**/*.jar"))]
    try:  # the folder of a client has the game itself elsewhere
        jars.insert(0, next(pathlib.Path(game).parents[2].glob("libraries/com/mojang/minecraft/1.12.2/*client.jar")))
    except (StopIteration, IndexError):
        pass
    for jar in jars:
        try:
            with zipfile.ZipFile(jar) as z:
                for name in z.namelist():
                    if re.fullmatch(r"assets/[^/]+/lang/en_us\.lang", name, re.I):
                        for line in z.read(name).decode("utf-8", "replace").splitlines():
                            key, equals, text = line.partition("=")
                            if equals and key.startswith(("entity.", "stat.")):
                                out[key.strip()] = bare(text.strip())
        except (OSError, zipfile.BadZipFile):
            pass
    return out


# ---- Statistics ----
PLAIN = "leaveGame"
TIMES = "playOneMinute timeSinceDeath sneakTime"
WAYS = "walk crouch sprint swim fall climb fly dive minecart boat pig horse aviate"
COUNTS = ("mobKills animalsBred playerKills fishCaught talkedToVillager tradedWithVillager cakeSlicesEaten cauldronFilled cauldronUsed armorCleaned "
          "bannerCleaned brewingstandInteraction beaconInteraction dropperInspected hopperInspected dispenserInspected noteblockPlayed noteblockTuned "
          "flowerPotted trappedChestTriggered enderchestOpened itemEnchanted recordPlayed furnaceInteraction craftingTableInteraction chestOpened "
          "sleepInBed shulkerBoxOpened")
# In the order of StatList of the game.
GENERAL = [f"stat.{x}" for x in (PLAIN, *TIMES.split(), *(f"{w}OneCm" for w in WAYS.split()), "jump", "drop", "damageDealt", "damageTaken", "deaths",
                                 *COUNTS.split())]
OTHER_KEY = {"stat.craftingTableInteraction": "stat.workbenchInteraction"}
GROUPS = {"mineBlock": "mined", "craftItem": "crafted", "useItem": "used", "breakItem": "broken", "pickup": "picked", "drop": "dropped"}
MOBS = {"killEntity": "killed", "entityKilledBy": "killedBy"}


def shown(key, value):
    """The value as the Statistics screen writes it (StatBase). Damage has no unit there: 2.00 is one heart."""
    if key.removeprefix("stat.") in TIMES.split():
        text, parts = f"{java_double(value / 20)} s", value / 20
        for size, unit in ((60, "m"), (60, "h"), (24, "d"), (365, "y")):
            parts /= size
            if parts > 0.5:
                text = f"{parts:.2f} {unit}"
        return text
    if key.endswith("OneCm"):
        metres = value / 100
        return f"{metres / 1000:.2f} km" if metres / 1000 > 0.5 else f"{metres:.2f} m" if metres > 0.5 else f"{value} cm"
    return f"{value * 0.1:.2f}" if key in ("stat.damageDealt", "stat.damageTaken") else f"{value:,}"


# ---- Bags ----
CAPABILITY = "ForgeCaps", "Parent"  # where Forge saves the inventory that an item brings itself
DYES = "white orange magenta light_blue yellow lime pink gray silver cyan purple blue brown green red black".split()
STORAGE = 1, *range(9, 127, 9)  # CoreProps.STORAGE_SIZE of CoFH
CHESTS = (9, 54), (9, 81), (12, 108), (9, 45), (9, 72), (12, 108), (12, 108)  # of Iron Chests by the damage value: iron, gold, diamond, copper, ...
WORN = {100: 3, 101: 5, 102: 9, 103: 1}  # columns of the inventory upgrade of Ender IO by the slot of the armor


def amount(stack):
    """How many there are: some mods write a number beside "Count", which only goes to 127."""
    return int(next((stack[k] for k in ("ActualCount", "Cnt") if k in stack), stack.get("Count", 1)))


def slotted(rows):
    """{slot: stack} of a list of stacks that name their slot."""
    rows = rows if isinstance(rows, list) else []
    return {int(r["Slot"]) & 255 if isinstance(r["Slot"], Byte) else int(r["Slot"]): r for r in rows if isinstance(r, dict) and "Slot" in r and r.get("id")}


def packed(data):
    """A stack as Extra Utilities packs it into bytes (AltStackStorage)."""
    if not data:
        return None
    flags, at = data[0], 2 + data[1]
    name = data[2:at].decode("utf-8")
    out = {"id": name if ":" in name else "minecraft:" + name, "Count": 1 if flags & 8 else 64 if flags & 16 else None, "Damage": 0}
    if out["Count"] is None:
        out["Count"], at = struct.unpack_from(">b", data, at)[0], at + 1
    if flags & 1:
        out["Damage"], at = struct.unpack_from(">h", data, at)[0], at + 2
    for flag, part in ((2, "tag"), (4, "ForgeCaps")):
        if flags & flag:
            size = struct.unpack_from(">H", data, at)[0]
            out[part], at = read_nbt(data[at + 2:at + 2 + size]), at + 2 + size
    return out


def bag(stack, player, slot=None):
    """(columns, number of slots, {slot: stack}) of what is inside of an item, None when it holds nothing or saves it elsewhere (Ender Pouch,
    the pouches of Roots, storage modules of RFTools). SLOT is the one in which the player has it."""
    name, damage, tag = stack["id"], int(stack.get("Damage", 0)), stack.get("tag") or {}
    mod, _, item = name.partition(":")
    own = within(stack, *CAPABILITY)
    if mod == "simplybackpacks" and item.endswith("backpack"):
        inside = slotted(within(own, "Inventory") or within(tag, "inv", "Items"))
        size = {"common": 18, "uncommon": 33, "rare": 66, "epic": 99}.get(item.removesuffix("backpack"), 18)
        return 9 if size == 18 else 11, size, inside
    if found := re.fullmatch(r"danknull:dank_null_(\d)", name):
        return 9, 9 * min(6, int(found[1]) + 1), slotted(within(tag, "DankNullCap", "danknull-inventory"))
    if name in ("botania:baublebox", "botania:flowerbag"):
        return (6, 24, slotted(own)) if item == "baublebox" else (8, 16, slotted(own))
    if name == "thaumcraft:focus_pouch":
        return 6, 18, slotted(tag.get("Items"))
    if name == "actuallyadditions:item_bag":  # every slot has an entry, also an empty one
        return 7, 28, {n: s for n, s in enumerate(tag.get("Items") or []) if s.get("id")}
    if found := re.fullmatch(r"abyssalcraft:crystalbag_(small|medium|large|huge)", name):
        size = {"small": 18, "medium": 36, "large": 54, "huge": 72}[found[1]]
        return 9, int(tag.get("InvSize") or size), slotted(tag.get("ItemInventory"))
    if name == "extrautils2:bagofholding":
        digits, inside = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ", {}
        for key, value in (tag.get("Items") or {}).items():
            value = packed(value) if isinstance(value, bytes) else value
            if value and value.get("id") and key in digits:
                inside[digits.index(key)] = value
        return 9, 54, inside
    if name == "evilcraft:exalted_crafter" and damage & 1:  # the wooden ones; the others open the ender chest
        return 9, 27, slotted(tag.get("NBTSimpleInventory"))
    if name == "immersiveengineering:toolbox":
        return 8, 23, slotted(within(own, "Items") or tag.get("Inv"))
    if name == "thermalexpansion:satchel":  # an enchantment makes it larger, but the number of the enchantment is another one in each world
        rows = tag.get("Inventory") or {}
        inside = {int(k[4:]): v for k, v in rows.items() if re.fullmatch(r"[Ss]lot\d+", k) and v.get("id")}
        level = 0 if damage > 4 else next(n for n in range(damage + 1, len(STORAGE)) if STORAGE[n] > max(inside, default=0))
        return max(9, level) if level else 1, STORAGE[level], inside
    if name == "projecte:item.pe_alchemical_bag" and damage < 16:  # every bag of a colour is the same one
        return 13, 104, slotted(within(player, "ForgeCaps", "projecte:alch_bags", DYES[damage]))
    if name == "roots:wildwood_quiver":
        return 3, 6, slotted(within(tag, "quiver", "Items"))
    if name == "bloodmagic:sigil_holding":
        return 5, 5, slotted(within(tag, "itemInventory", "Items"))
    if name == "openblocks:dev_null":
        return 1, 1, slotted(within(tag, "inventory", "Items"))
    if name == "enderutilities:nullifier":
        return 9, 9, slotted(tag.get("Items"))
    if name in ("enderutilities:handybag", "enderutilities:inventoryswapper"):  # the things are in the memory card that is chosen
        card = slotted(tag.get("Items")).get(int(tag.get("Selected_memorycard_items", 0)), {})
        return 9, 48 if item == "inventoryswapper" else 55 if damage == 1 else 27, slotted(within(card, "tag", "Items"))
    if name == "appliedenergistics2:portable_cell":
        inside = {n: {**tag[f"#{n}"], "Cnt": tag.get(f"@{n}", 1)} for n in range(27) if within(tag, f"#{n}", "id")}
        return 9, 27, inside
    if name == "mekanism:machineblock" and damage == 13:
        return 9, 54, slotted(within(tag, "mekData", "Items"))
    if isinstance(within(tag, "enderio:inv", "Items"), list):
        return WORN.get(slot, 9), int(tag["enderio:inv"].get("Size", 0)), slotted(tag["enderio:inv"]["Items"])
    rows = within(tag, "BlockEntityTag", "Items")
    if name.startswith("ironchest:iron_shulker_box_") and damage < len(CHESTS):
        return *CHESTS[damage], slotted(rows)
    if re.fullmatch(r"minecraft:\w+_shulker_box", name) or isinstance(rows, list) and rows:
        return 9, 27, slotted(rows)
    return None


def where(slot):
    """The words for a slot of the inventory in the file of the player."""
    worn = {100: "Worn on the feet", 101: "Worn on the legs", 102: "Worn on the chest", 103: "Worn on the head", -106: "Off hand"}
    return worn.get(slot) or (f"Hotbar slot {slot + 1}" if 0 <= slot < 9 else f"Inventory slot {slot - 8}")


class Pile:
    """The different items of an answer, and their entries [number, count, rest of the durability]."""

    def __init__(self, look):
        self.look, self.items, self.numbers = look, [], {}

    def entry(self, stack):
        name, damage, tag = stack["id"], int(stack.get("Damage", 0)), stack.get("tag") or None
        key, item, lasts = self.look(name, damage, tag)
        if key not in self.numbers:
            self.numbers[key] = len(self.items)
            self.items.append(item)
        out = [self.numbers[key], amount(stack)]
        return out + [round(max(0, 1 - damage / lasts), 2)] if lasts and damage > 0 and not within(tag, "Unbreakable") else out

    def slots(self, size, inside):
        size = max(size, max(inside, default=-1) + 1)
        return [self.entry(inside[n]) if n in inside else 0 for n in range(size)]


class Belongings:
    """The answers stats-CLOCK and bag-CLOCK of the page."""

    def __init__(self, run, pack, icons=None, names=None, clips=None, items=None, game=None, folder=None):
        """RUN is the folder of the run, PACK a Pack. ICONS is the folder with the pictures of the camera, NAMES the dictionary that Films
        fills with {key: {"name", "tip"}}, CLIPS the one of Stream, whose clips have names of items too. The rest is for tests."""
        self.run, self.pack, self.icons = pathlib.Path(run), pack, icons and pathlib.Path(icons)
        self.names, self.clips = {} if names is None else names, {} if clips is None else clips
        self.history = History(self.run.name, folder)
        self.source, self.game = items or pack.recipes / "items.jsonl", game
        self.items = self.texts = None
        self.learned, self.read = {}, set()
        self.asked, self.kept, self.lock = {}, {}, threading.RLock()
        self.kinds, self.alike = {}, {}  # key -> the one without moving numbers, for what wanted() gave last, and that one -> the keys that were asked for

    def answer(self, name):
        """What the page asks for with this NAME, None if it is not ours."""
        if found := re.fullmatch(r"(stats|bag)-(\d{1,12})", name):
            return (self.stats if found[1] == "stats" else self.bag)(int(found[2]))
        return None

    def work(self):
        """Runs in a thread of its own: keeps the history of a run that plays on this computer. For another run mirror.py does it."""
        if self.run.parent != ROOT / "results" / "runs":
            return
        self.history.take_snapshots(self.run / "snapshots")
        while True:
            try:
                if world := world_of(self.run):
                    self.history.take(world)
            except OSError as e:
                print("no copy of the player:", type(e).__name__, e, flush=True)
            time.sleep(EVERY)

    # ---- Names and pictures ----
    def load(self):
        """The long lists, when the first answer needs them."""
        with self.lock:
            if self.items is None:
                self.items = Items(self.source)
            if self.texts is None:
                game = self.game or self.pack.server
                if not (pathlib.Path(game) / "mods").is_dir():
                    from feed import camera  # only a computer with a camera has this one
                    game = camera.GAME
                self.texts = texts(game)
            for number, clip in list(self.clips.items()):
                if number not in self.read:
                    self.read.add(number)
                    self.learned.update((i["icon"], i) for i in clip.get("items", ()) if i.get("icon"))

    def look(self, name, damage=0, tag=None):
        """(key, {"icon", "name", "tip"}, durability) of an item. The client of the camera knows the names best."""
        told = self.items.get(name, damage)
        lasts = told.get("durability", 0)
        key = key_of(name, damage, tag, lasts > 0)
        known = self.learned.get(key) or self.names.get(key) or {}
        given = within(tag, "display", "Name")
        words = known.get("name") or (bare(given) if isinstance(given, str) else None) or told.get("name") or readable(name)
        icon = key if self.drawn(key) else None
        if tag and not icon and self.alike:  # the picture of one with other numbers
            icon = next((k for k in reversed(self.alike.get(key_of(name, damage, still(tag), lasts > 0), ())) if self.drawn(k)), None)
        return key, {"icon": icon, "name": words, "tip": (known.get("tip") or told.get("tip") or [])[:LINES]}, lasts

    def drawn(self, key):
        return self.icons is not None and (self.icons / f"{key}.png").exists()

    def wanted(self, most=400):
        """The items of the newest answers without a picture, in the form that Client.items() of feed.py takes: [{"key", "id", "damage", "nbt"}].
        What it gives goes into NAMES. tried() counts them: an item is asked for twice at most, because some cannot be drawn."""
        self.load()
        found, self.kinds = {}, {}

        def ask(name, damage=0, tag=None):
            key, _, lasts = self.look(name, damage, tag)
            if tag:
                kind = self.kinds[key] = key_of(name, damage, still(tag), lasts > 0)
                others = {*self.alike.get(kind, ()), *(k for k in found if self.kinds.get(k) == kind)} - {key}
                if len(others) >= ALIKE:
                    return
            if not self.drawn(key) and self.asked.get(key, 0) < 2:
                found[key] = {"key": key, "id": name, "damage": 0 if lasts else damage, "nbt": mojangson(tag) if tag else ""}

        now = time.time()
        try:
            for stack in self.things(self.history.read("player", self.history.at("player", now))):
                ask(stack["id"], int(stack.get("Damage", 0)), stack.get("tag"))
        except BROKEN:
            pass
        try:
            for name in self.counted(self.history.read("stats", self.history.at("stats", now)))[0]:
                ask(name)
        except BROKEN:
            pass
        return list(found.values())[:most]

    def tried(self, items):
        """The client was asked for these ITEMS of wanted(), with or without success. Not when it could not open: that is no fault of theirs."""
        for key in (item["key"] for item in items):
            self.asked[key] = self.asked.get(key, 0) + 1
            if (kind := self.kinds.get(key)) and key not in self.alike.setdefault(kind, []):
                self.alike[kind].append(key)

    # ---- The answers ----
    def answered(self, kind, clock, make, empty):
        """What MAKE gives for the newest copy at this time, kept while nothing about it changes."""
        self.load()
        at = self.history.at(kind, clock)
        if at is None:
            return empty
        now = at, len(self.names), len(self.read), self.icons.stat().st_mtime_ns if self.icons and self.icons.is_dir() else 0
        kept = self.kept.get((kind, at))
        if not kept or kept[0] != now:
            try:
                kept = now, {"at": at, **make(self.history.read(kind, at))}
            except BROKEN as e:
                print(f"cannot read {kind}-{at}:", type(e).__name__, e, flush=True)
                return empty
            for old in list(self.kept)[:-20]:
                self.kept.pop(old, None)
            self.kept[kind, at] = kept
        return kept[1]

    def stats(self, clock):
        return self.answered("stats", clock, self.count, {"at": None, "general": [], "blocks": [], "mobs": []})

    def bag(self, clock):
        return self.answered("player", clock, self.unpack, {"at": None, "items": [], "baubles": [], "backpacks": [], "ender": None})

    @staticmethod
    def counted(told):
        """({item: {"mined": n, ...}}, {creature: {"killed": n, ...}}, {the other statistics: n}). The game writes "a.b.c" for the item "a:b.c"."""
        items, mobs, rest = {}, {}, {}
        for key, value in told.items():
            value = value.get("value") if isinstance(value, dict) else value  # one with a progress has both
            if not isinstance(value, int):
                continue
            _, group, name = (key.split(".", 2) + ["", ""])[:3]
            if group in GROUPS and name:
                items.setdefault(name.replace(".", ":", 1), {})[GROUPS[group]] = value
            elif group in MOBS and name:
                mobs.setdefault(name, {})[MOBS[group]] = value
            else:
                rest[key] = value
        return items, mobs, rest

    def count(self, told):
        items, mobs, rest = self.counted(told)

        def title(key):
            words = OTHER_KEY.get(key, key)
            return self.texts.get(words) or self.texts.get(words + ".name") or readable(key.split(".")[-1])
        general = [{"key": k, "name": title(k), "value": rest.get(k, 0), "text": shown(k, rest.get(k, 0))}
                   for k in [*GENERAL, *sorted(k for k, v in rest.items() if k not in GENERAL and v and k.startswith("stat."))]]
        blocks = []
        for name, counts in items.items():
            _, item, _ = self.look(name)
            blocks.append({"id": name, "name": item["name"], "icon": item["icon"], **{g: counts.get(g, 0) for g in GROUPS.values()}})
        creatures = [{"id": n, "name": self.texts.get(f"entity.{n}.name") or readable(n.replace(":", ".").split(".")[-1]),
                      **{g: counts.get(g, 0) for g in MOBS.values()}} for n, counts in mobs.items()]
        return {"general": general, "blocks": sorted(blocks, key=lambda b: (-b["mined"], -b["used"], b["name"])),
                "mobs": sorted(creatures, key=lambda m: (-m["killed"], -m["killedBy"], m["name"]))}

    @staticmethod
    def baubles(player):
        """[(name of the slot, its number, stack or None)]"""
        out = []
        for kind in within(player, "ForgeCaps", "baubles:container", "Types") or ():
            inside = slotted(kind.get("Items"))
            for n in range(int(kind.get("Count", 0))):
                out.append((readable(kind["Name"]), n, inside.get(n)))
        return out

    def carried(self, player):
        """[(stack, words for its place, slot of the inventory or None)] of all that the player has with him."""
        out = [(s, where(int(s["Slot"])), int(s["Slot"])) for s in player.get("Inventory", ()) if s.get("id")]
        out.sort(key=lambda each: each[2])
        out += [(s, f"Bauble slot {name}", None) for name, _, s in self.baubles(player) if s]
        return out + [(s, f"Ender chest slot {n + 1}", None) for n, s in sorted(slotted(player.get("EnderItems")).items())]

    def things(self, player):
        """Every stack that an answer about this player shows."""
        yield from (s for _, _, s in self.baubles(player) if s)
        yield from slotted(player.get("EnderItems")).values()
        for stack, _, slot in self.carried(player):
            if found := self.opened(stack, player, slot):
                yield from found[2].values()

    @staticmethod
    def opened(stack, player, slot):
        """bag(), but a bag that is saved in another way than expected is only not shown."""
        try:
            return bag(stack, player, slot)
        except BROKEN as e:
            print("cannot open", stack.get("id"), type(e).__name__, e, flush=True)
            return None

    def unpack(self, player):
        pile, packs = Pile(self.look), []
        baubles = [{"slot": name, "item": pile.entry(s) if s else 0} for name, _, s in self.baubles(player)]
        for stack, place, slot in self.carried(player):
            if found := self.opened(stack, player, slot):
                columns, size, inside = found
                name = self.look(stack["id"], int(stack.get("Damage", 0)), stack.get("tag"))[1]["name"]
                packs.append({"name": name, "where": place, "columns": columns, "slots": pile.slots(size, inside)})
        ender = pile.slots(27, slotted(player["EnderItems"])) if isinstance(player.get("EnderItems"), list) else None
        return {"items": pile.items, "baubles": baubles, "backpacks": packs, "ender": ender}
