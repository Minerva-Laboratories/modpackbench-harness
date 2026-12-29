"""The whole quest book of a pack for the page: chapters, places on the map, tasks, rewards, and which quests are locked.

It reads any DefaultQuests.json of Better Questing for 1.12.2. The mod writes NBT types into the keys ("name:8", "tag:10").
"""
import hashlib
import json
import pathlib
import re

ANY = 32767  # as a damage value: every variant of the item
TAGS = {"tag", "blockNBT", "nbt", "targetNBT"}  # kept as Mojangson text, the way the game writes a tag
SUFFIX = {"1": "b", "2": "s", "3": "", "4": "L", "5": "f", "6": "d"}
ARRAYS = {"7": ("B", "b", 8), "11": ("I", "", 32), "12": ("L", "L", 64)}
BUCKETS = {"water": "minecraft:water_bucket", "lava": "minecraft:lava_bucket"}
HIDDEN = {"HIDDEN": "The game never shows this quest.", "UNLOCKED": "The game hides this quest until it is unlocked.",
          "COMPLETED": "The game hides this quest until it is done.", "CHAIN": "The game shows this quest when the ones before it appear."}
OPERATIONS = {"EQUAL": "exactly", "LESS_THAN": "less than", "MORE_THAN": "more than", "LESS_OR_EQUAL": "at most", "MORE_OR_EQUAL": "at least",
              "NOT": "anything but"}


def split(key):
    """("name", "8") of "name:8"; the type is "" when the key has none. A key may have colons of its own: "oc:data:10"."""
    found = re.fullmatch(r"(.*):(\d+)", key, re.S)
    return found.groups() if found else (key, "")


def ordered(o):
    """The entries of a list. The mod writes most lists as {"0:10": ..., "1:10": ...}."""
    if isinstance(o, dict):
        def place(key):
            name = split(key)[0]
            return (0, int(name)) if name.isdigit() else (1, 0)
        return [o[k] for k in sorted(o, key=place)]
    return o if isinstance(o, list) else []


def whole(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return default


def quoted(text):
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"') + '"'


def signed(value, bits):
    value = whole(value) & (1 << bits) - 1
    return value - (1 << bits) if value >> bits - 1 else value


def mojangson(value, kind=""):
    """The text that JsonToNBT of 1.12.2 reads back as the same tag. KIND is the NBT type from the key, "" when unknown."""
    if kind in ARRAYS:
        letter, end, bits = ARRAYS[kind]
        return f"[{letter};" + ",".join(f"{signed(x, bits)}{end}" for x in ordered(value)) + "]"
    if kind == "9" or isinstance(value, list):
        if isinstance(value, dict):
            typed = {split(k)[1] for k in value}
            return "[" + ",".join(mojangson(x, typed.copy().pop() if len(typed) == 1 else "") for x in ordered(value)) + "]"
        return "[" + ",".join(mojangson(x) for x in ordered(value)) + "]"
    if isinstance(value, dict):
        pairs = ((split(k), v) for k, v in value.items())
        return "{" + ",".join(f"{name if re.fullmatch(r'[\w.+-]+', name, re.A) else quoted(name)}:{mojangson(v, kind)}" for (name, kind), v in pairs) + "}"
    if kind in ("5", "6") or kind == "" and isinstance(value, float):
        try:
            number = float(value)
        except (TypeError, ValueError):
            number = 0.0
        return (repr(number) if abs(number) < float("inf") else "0.0") + SUFFIX.get(kind, "d")
    if kind in SUFFIX:
        return f"{signed(value, {'1': 8, '2': 16, '3': 32, '4': 64}[kind])}{SUFFIX[kind]}"
    if isinstance(value, bool):
        return "1b" if value else "0b"
    return str(value) if isinstance(value, int) and kind == "" else quoted("" if value is None else value)


def plain(o):
    """The same data without the types in the keys, and with every tag as Mojangson."""
    if isinstance(o, dict):
        out = {}
        for key, value in o.items():
            name, kind = split(key)
            out[name] = (mojangson(value, kind) if value else "") if name in TAGS and not isinstance(value, str) else plain(value)
        return out
    return [plain(x) for x in o] if isinstance(o, list) else o


def low(o):
    """The properties of a quest: the versions of the mod write their names in different cases."""
    inner = (o.get("properties") or {}).get("betterquesting") or {}
    return {k.lower(): v for k, v in inner.items()} if isinstance(inner, dict) else {}


def readable(name):
    """"Iron Ingot" of "minecraft:iron_ingot"."""
    words = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(name).split(":")[-1])
    return " ".join(w[:1].upper() + w[1:] for w in re.split(r"[\s_./]+", words) if w) or "Nothing"


def amount(number, one, many=None):
    return f"{number:,} {one if number == 1 else many or one + 's'}"


def satisfied(logic, done, total):
    """EnumLogic.getResult of the mod: DONE of TOTAL prerequisites."""
    return {"AND": done >= total, "NAND": done < total, "OR": done > 0, "NOR": done == 0, "XOR": done == 1, "XNOR": done == total - 1}.get(logic, done >= total)


class Book:
    def __init__(self, source, texts=None):
        """TEXTS has the texts of the pack by their key (Pack.texts), for a book that names its quests by keys."""
        self.texts = texts or {}
        data = plain(json.loads(pathlib.Path(source).read_text(encoding="utf-8")))
        self.found = {}  # key -> {"key", "id", "damage", "nbt"}
        self.quests, self.chapters = {}, []
        for place, quest in enumerate(ordered(data.get("questDatabase"))):
            if isinstance(quest, dict):
                number = whole(quest.get("questID"), place)
                self.quests[number] = self.quest(number, quest)
        lines = [line for line in ordered(data.get("questLines")) if isinstance(line, dict)]
        for place, line in sorted(enumerate(lines), key=lambda p: (whole(p[1].get("order"), p[0]), p[0])):
            self.chapters.append(self.chapter(place, line))

    # ---- What the page gets ----
    def static(self, names=None):
        """All that never changes in a run. NAMES has the names of the real client: {key: {"name", "tip"}}."""
        names = names or {}
        items = {}
        for key, item in self.found.items():
            told = names.get(key) or {}
            items[key] = {"id": item["id"], "name": told.get("name") or self.guess(item), "tip": told.get("tip") or []}
        return {"chapters": self.chapters, "quests": self.quests, "items": items}

    def state(self, done):
        """{id: "done", "open" or "locked"} when the quests DONE are done."""
        def of(number, quest):
            if number in done:
                return "done"
            needs = quest["needs"]
            # The mod counts a prerequisite that is not in the book as one that is never done.
            return "open" if not needs or satisfied(quest["logic"], sum(n in done and n in self.quests for n in needs), len(needs)) else "locked"
        return {number: of(number, quest) for number, quest in self.quests.items()}

    def items(self):
        """Every item that needs a picture and a name."""
        return list(self.found.values())

    # ---- Items ----
    def ref(self, name, damage=0, nbt="", **more):
        text = f"{name}|{damage}|{nbt}"
        key = hashlib.sha1(text.encode("utf-8", "surrogatepass")).hexdigest()[:16]
        self.found.setdefault(key, {"key": key, "id": name, "damage": damage, "nbt": nbt})
        return {"key": key, **{k: v for k, v in more.items() if v}}

    def item(self, stack):
        """{"key", "count", "ore"} of an item stack, None when there is none."""
        if not isinstance(stack, dict) or not stack.get("id"):
            return None
        count = whole(stack.get("Count"), 1)
        return {**self.ref(str(stack["id"]), whole(stack.get("Damage")), str(stack.get("tag") or "")), "count": count,
                **({"ore": str(stack["OreDict"])} if stack.get("OreDict") else {})}

    def stacks(self, stacks):
        return [x for x in map(self.item, ordered(stacks)) if x]

    def fluid(self, stack):
        name = str(stack.get("FluidName") or "water")
        bucket = self.ref(BUCKETS[name]) if name in BUCKETS else self.ref("forge:bucketfilled", 0, mojangson({"FluidName": name, "Amount": 1000}))
        return {**bucket, "fluid": name, "name": readable(name), "amount": whole(stack.get("Amount"), 1000)}

    def block(self, block):
        """A block of a "break" or "use" task. A negative meta means every variant."""
        if not isinstance(block, dict) or not block.get("blockID"):
            return None
        meta = whole(block.get("blockMeta", block.get("meta")), -1)
        ore = block.get("oreDict") or block.get("OreDict")
        return {**self.ref(str(block["blockID"]), ANY if meta < 0 else meta, str(block.get("blockNBT") or block.get("nbt") or "")),
                "count": whole(block.get("amount"), 1), **({"ore": str(ore)} if ore else {})}

    @staticmethod
    def guess(item):
        """A name for an item that the client has not named."""
        lost = re.search(r'\borig_id:"([^"]+)"', item["nbt"])  # the mod keeps a missing item inside a placeholder
        fluid = re.search(r'\bFluidName:"([^"]+)"', item["nbt"]) if item["id"] == "forge:bucketfilled" else None
        return readable(fluid[1]) + " Bucket" if fluid else readable(lost[1] if lost else item["id"])

    # ---- Quests and chapters ----
    def read(self, o):
        p = low(o)
        return {k: self.texts.get(v, v) if k in ("name", "desc") and isinstance(v, str) else v for k, v in p.items()}

    def quest(self, number, quest):
        p = self.read(quest)
        needs = list(dict.fromkeys(whole(n, -1) for n in ordered(quest.get("preRequisites"))))
        repeat = whole(p.get("repeattime"), -1)
        return {
            "id": number, "name": str(p.get("name") or f"Quest {number}"), "desc": str(p.get("desc") or ""), "icon": self.item(p.get("icon")),
            "main": bool(p.get("ismain")), "needs": needs, "logic": str(p.get("questlogic") or "AND").upper(),
            "task_logic": str(p.get("tasklogic") or "AND").upper(), "visibility": str(p.get("visibility") or "NORMAL").upper(),
            "hidden": HIDDEN.get(str(p.get("visibility")).upper(), ""), "repeat": repeat if repeat >= 0 else None,
            "auto_claim": bool(p.get("autoclaim")), "in_order": not p.get("simultaneous", 1) and len(ordered(quest.get("tasks"))) > 1,
            "tasks": [self.part(t, "taskID", self.task) for t in ordered(quest.get("tasks")) if isinstance(t, dict)],
            "rewards": [self.part(r, "rewardID", self.reward) for r in ordered(quest.get("rewards")) if isinstance(r, dict)]}

    def chapter(self, place, line):
        p = self.read(line)
        quests = []
        for q in ordered(line.get("quests")):
            number = whole(q.get("id"), -1) if isinstance(q, dict) else -1
            if number in self.quests:
                size = whole(q.get("size"), 24)
                quests.append({"id": number, "x": whole(q.get("x")), "y": whole(q.get("y")), "w": max(8, whole(q.get("sizeX"), size)),
                               "h": max(8, whole(q.get("sizeY"), size))})
        return {"id": whole(line.get("lineID"), place), "name": str(p.get("name") or "Chapter"), "desc": str(p.get("desc") or ""),
                "icon": self.item(p.get("icon")), "visibility": str(p.get("visibility") or "NORMAL").upper(), "quests": quests}

    def part(self, data, name, tell):
        """A task or a reward. Without its mod the game keeps the old data inside a placeholder."""
        if isinstance(data.get("orig_data"), dict):
            data = data["orig_data"]
        full = str(data.get(name) or "unknown")
        try:
            out = tell(full.split(":")[-1], data)
        except (TypeError, ValueError, AttributeError, KeyError):  # a known type with data of another shape
            out = None
        return {"type": full, **{k: v for k, v in (out or self.unknown(full, data, name)).items() if v or k == "title"}}

    def unknown(self, full, data, name):
        """Something of another mod: its title, all items in it, and the rest as lines."""
        items, facts = [], []

        def look(o, path):
            if isinstance(o, dict) and isinstance(o.get("id"), str) and ("Count" in o or "Damage" in o):
                items.append(self.item(o))
            elif isinstance(o, (dict, list)):
                for k, v in o.items() if isinstance(o, dict) else enumerate(o):
                    look(v, [*path, *([] if str(k).isdigit() else [readable(k)])])
            elif o not in ("", None) and path:
                facts.append(f"{', '.join(path)}: {o}")
        look({k: v for k, v in data.items() if k not in (name, "index")}, [])
        return {"title": readable(full), "items": [x for x in items if x], "facts": [f[:300] for f in facts[:20]]}

    def task(self, kind, t):
        items, fluids = self.stacks(t.get("requiredItems")), [self.fluid(f) for f in ordered(t.get("requiredFluids"))]
        required, used = whole(t.get("required"), 1), whole(t.get("requiredUses"), 1)
        facts, more = [], {}
        if kind in ("retrieval", "optional_retrieval", "fluid"):
            title = "Hand in" if t.get("consume") else "Have"
            title += " (optional)" if kind.startswith("optional") else ""
            if t.get("groupDetect"):
                facts.append("All of it at the same time")
        elif kind == "crafting":
            ways = [word for key, word in (("allowCraft", "crafting"), ("allowSmelt", "smelting"), ("allowAnvil", "an anvil")) if t.get(key, key != "allowAnvil")]
            title, facts = "Make", [f"Counts with {' or '.join(ways)}"] if ways else []
        elif kind in ("hunt", "tame"):
            title, more["entities"] = "Kill" if kind == "hunt" else "Tame", [self.entity(t.get("target"), required, t.get("targetNBT"))]
            if t.get("damageType"):
                facts.append(f"With damage of the type {t['damageType']}")
        elif kind == "meeting":
            title, more["entities"] = "Meet", [self.entity(t.get("target"), whole(t.get("amount"), 1), t.get("targetNBT"))]
            facts.append(f"Within {amount(whole(t.get('range'), 4), 'block')}")
        elif kind == "location":
            title, facts = self.location(t)
        elif kind == "block_break":
            title, items = "Break", [x for x in map(self.block, ordered(t.get("blocks"))) if x]
        elif kind == "checkbox":
            title = "Tick the box in the book"
        elif kind == "xp":
            title, more["xp"] = "Hand in experience" if t.get("consume") else "Have experience", self.xp(t)
        elif kind == "scoreboard":
            title = "Reach a score"
            number = whole(t.get("target")) / (whole(t.get("unitConversion"), 1) or 1)
            facts.append(f"{t.get('scoreDisp') or t.get('scoreName') or 'Score'}: {OPERATIONS.get(str(t.get('operation')), 'at least')} "
                         f"{number:,.10g}{t.get('unitSuffix') or ''}")
        elif kind == "advancement":
            title, facts = "Get the advancement", [readable(t.get("advancement_id") or "unknown")]
        elif kind == "trigger":
            title, facts = "Do this", [str(t.get("description") or readable(t.get("trigger") or "unknown"))]
        elif kind in ("interact_item", "interact_entity"):
            item, block = self.item(t.get("item")), self.block(t.get("block"))
            title, items = "Use" if item else "Touch", [x for x in (item, block) if x]
            if kind == "interact_entity":
                more["entities"] = [self.entity(t.get("targetID"), 1, t.get("targetNBT"))]
            if used != 1:
                facts.append(amount(used, "time"))
            ways = [word for key, word in (("onInteract", "right click"), ("onHit", "left click")) if t.get(key)]
            facts += [f"With a {' or '.join(ways)}"] if ways else []
        elif kind in ("rf_charge", "energy", "charge"):
            energy = next((whole(t[k]) for k in ("rf", "RF", "energy", "amount", "requiredEnergy") if k in t), None)
            if energy is None:
                return None
            title, more["energy"] = "Hand in energy", energy
        else:
            return None
        if items and "ignoreNBT" in t and any(self.found[x["key"]]["nbt"] for x in items):
            facts += ["The data of the item does not matter"] if t["ignoreNBT"] else []
        return {"title": title, "items": items, "fluids": fluids, "facts": facts, **more}

    @staticmethod
    def entity(name, count, nbt=""):
        return {"id": str(name or ""), "name": readable(name or "creature"), "count": count, **({"nbt": str(nbt)} if nbt else {})}

    @staticmethod
    def xp(t):
        return amount(whole(t.get("amount"), 1), "level") if t.get("isLevels") else amount(whole(t.get("amount"), 1), "point")

    @staticmethod
    def location(t):
        facts, far = [], whole(t.get("range"), -1)
        title = ("Stay away from " if t.get("invert") else "Go to ") + str(t.get("name") or "a place")
        if t.get("hideInfo"):
            return title, ["The book does not tell where it is"]
        facts.append(f"Dimension {whole(t.get('dimension'))}")
        if far >= 0:
            facts.append(f"Within {amount(far, 'block')} of x {whole(t.get('posX'))}, y {whole(t.get('posY'))}, z {whole(t.get('posZ'))}")
        facts += [f"{word}: {readable(t[key])}" for key, word in (("biome", "Biome"), ("structure", "Structure")) if t.get(key) not in ("", None, -1)]
        return title, facts + (["It must be in sight"] if t.get("visible") else [])

    def reward(self, kind, r):
        if kind == "item":
            return {"title": "You get", "items": self.stacks(r.get("rewards"))}
        if kind == "choice":
            return {"title": "Choose one", "items": self.stacks(r.get("choices"))}
        if kind == "xp":
            return {"title": "Experience", "xp": self.xp(r)}
        if kind == "command":
            title = str(r.get("title") or "")
            return {"title": "Command" if not title or title.startswith("bq_standard.") else title, "facts": [str(r["description"])] if r.get("description") else [],
                    "command": str(r.get("command") or "")}
        if kind == "scoreboard":
            return {"title": "Score", "facts": [f"{r.get('score') or 'Score'}: {whole(r.get('value')):{'+' if r.get('relative') else ''},}"]}
        if kind == "recipe":
            return {"title": "Recipes", "facts": [readable(x) for x in str(r.get("recipes") or "").splitlines() if x.strip()]}
        return None
