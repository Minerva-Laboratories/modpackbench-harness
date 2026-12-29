"""The quest book as the model gets it: what the book shows a player, without the raw data of docs/quests.md."""
import json
import re

from pack import DEFAULT, Pack

# Objects at the end of a task or reward line of docs/quests.md.
DATA = re.compile(r"\{.*\}")


def quest_names(pack=DEFAULT):
    """{"92": "Punch a tree under an open sky", ...}. Empty without the quest book, which is not in the repository (harness/quest_dump.py makes it)."""
    if not Pack(pack).quests.exists():
        return {}
    return dict(re.findall(r"^### Q(\d+) (.*?)  \(depth", Pack(pack).quests.read_text(encoding="utf-8"), re.M))


def objects(text):
    """The JSON objects in a line, merged."""
    out, decoder = {}, json.JSONDecoder()
    while (start := text.find("{")) >= 0:
        value, end = decoder.raw_decode(text[start:])
        out.update(value)
        text = text[start + end:]
    return out


def line(text):
    """One line of the book for the player."""
    kind = re.match(r"- (task|reward) bq_standard:(\w+):\s*(.*)", text)
    if not kind:
        return re.sub(r"  \(depth \d+\)$", "", re.sub(r"; visibility=\w+", "", text))
    part, name, rest = kind.groups()
    what = rest
    if name in ("location", "command", "block_break"):
        x = objects(rest)
        if name == "command":
            what = f"runs a command when you claim it: {x.get('description', '')}"
        elif name == "block_break":
            what = "; ".join(f"{b['amount']}x {b['blockID']}" for b in x["blocks"].values())
        else:
            what = f"go to \"{x.get('name', '')}\""
            if not x.get("hideInfo"):
                what += f", dimension {x.get('dimension', 0)}"
                if x.get("range", -1) >= 0:
                    what += f", within {x['range']} blocks of {x.get('posX', 0)} {x.get('posY', 0)} {x.get('posZ', 0)}"
    elif name in ("retrieval", "fluid"):
        # Item NBT stays in the text; the settings of the task are the last object.
        settings = re.search(r"(?: \{\"consume\": 1\})? (\{[^{}]*\"groupDetect\"[^{}]*\})$", rest)
        if settings:
            taken = json.loads(settings.group(1)).get("consume")
            what = rest[:settings.start()] + (" (handed in, they are gone)" if taken else "")
    return f"- {part} {name.replace('_', ' ')}: {what}".rstrip(": ")


def public_quests(pack=DEFAULT):
    pack = Pack(pack)
    text = pack.quests.read_text(encoding="utf-8")
    parts = re.split(r"^(?=###? )", text, flags=re.M)  # quests and chapters
    text = "".join(p for p in parts if not p.startswith(tuple(f"### Q{q} " for q in pack.not_counted)))
    count = len(set(re.findall(r"^### Q(\d+)", text, re.M)))
    head, _, body = text.partition("\n")
    return (f"# Quest book of {pack.title}\n\n"
            f"These {count} quests count for the score. \"needs\" lists the quests that unlock a quest. {pack.quests_note}".rstrip() + "\n"
            + "\n".join(line(x) for x in body.splitlines()) + "\n")


if __name__ == "__main__":
    print(public_quests())
