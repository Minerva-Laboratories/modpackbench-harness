"""quest_dump.py [PACK]: write the quest book of a pack as a readable file, docs/quests.md for the default pack.

For a pack whose score are chapters it also writes the list of the chapters with their gates: the quests that a later chapter needs
directly. A quest needs all its prerequisites, so a finished gate means that the way to it is finished too.

Also usable as a module (load_quests).
"""
import json
import re
import sys

from pack import DEFAULT, Pack


def _strip(o):
    """BetterQuesting writes NBT types into the keys ("name:8"). Drop them."""
    if isinstance(o, dict):
        return {re.sub(r":\d+$", "", k): _strip(v) for k, v in o.items()}
    return [_strip(x) for x in o] if isinstance(o, list) else o


def values(o):
    return list(o.values()) if isinstance(o, dict) else (o if isinstance(o, list) else [])


def clean(text):
    return re.sub("§.", "", text or "").strip()


def item(it):
    out = f"{it.get('Count', 1)}x {it.get('id', '')}:{it.get('Damage', 0)}"
    if it.get("OreDict"):
        out += f" (or any {it['OreDict']})"
    tag = it.get("tag")
    return out + (f" tag={json.dumps(tag)[:200]}" if tag else "")


def load_quests(pack=DEFAULT):
    """Returns (quests by id, [(line title, line description, [quest ids])])."""
    pack = Pack(pack)
    data, texts = _strip(json.loads(pack.quest_book.read_text(encoding="utf-8"))), pack.texts()
    quests = {}
    for i, q in enumerate(values(data["questDatabase"])):
        quests[q.get("questID", i)] = q
    for entry in [*quests.values(), *values(data["questLines"])] if texts else ():
        p = entry["properties"]["betterquesting"]
        p.update({k: texts.get(p[k], p[k]) for k in ("name", "desc") if k in p})
    lines = []
    # A pack whose score are chapters needs them in the order of the book.
    for line in sorted(values(data["questLines"]), key=lambda x: x.get("order", 0) if pack.chapters else 0):
        p = line["properties"]["betterquesting"]
        lines.append((clean(p.get("name")), clean(p.get("desc")), [q.get("id", 0) for q in values(line["quests"])]))
    return quests, lines


def depth_of(quests):
    memo = {}

    def depth(i):
        if i not in memo:
            memo[i] = 0
            memo[i] = 1 + max((depth(p) for p in values(quests[i].get("preRequisites")) if p in quests), default=0)
        return memo[i]
    return {i: depth(i) for i in quests}


def chapters(quests, lines, pack):
    """[{"title", "quests", "gates"}]. A quest in two chapters belongs to the first."""
    of = {}
    for n, (_, _, ids) in enumerate(lines):
        for i in ids:
            if i in quests and str(i) not in pack.not_counted:
                of.setdefault(i, n)
    gates = {p for i, n in of.items() for p in values(quests[i].get("preRequisites")) if of.get(p, n) < n}
    out = [{"title": title, "quests": [str(i) for i in of if of[i] == n], "gates": [str(i) for i in of if of[i] == n and i in gates]}
           for n, (title, _, _) in enumerate(lines)]
    for chapter in out:
        chapter["gates"] = chapter["gates"] or chapter["quests"]  # nothing comes after it: all of it
    return out


def describe(i, q, depth):
    p = q["properties"]["betterquesting"]
    out = [f"### Q{i} {clean(p.get('name'))}  (depth {depth})"]
    pre = values(q.get("preRequisites"))
    flags = [f"{k}={p[k]}" for k in ("questLogic", "taskLogic", "visibility", "isMain", "autoClaim", "repeatTime",
                                     "globalShare", "lockedProgress") if k in p and p[k] not in (0, -1, "AND", "NORMAL")]
    out.append(f"needs: {', '.join(f'Q{x}' for x in pre) or 'nothing'}" + (f"; {', '.join(flags)}" if flags else ""))
    desc = clean(p.get("desc"))
    if desc:
        out.append("text: " + " ".join(desc.split()))
    for t in values(q.get("tasks")):
        parts = [item(x) for x in values(t.get("requiredItems"))]
        parts += [f"{x.get('Amount')} mB {x.get('FluidName')}" for x in values(t.get("requiredFluids"))]
        rest = {k: v for k, v in t.items() if k not in ("requiredItems", "requiredFluids", "taskID", "index",
                "partialMatch", "ignoreNBT", "autoConsume", "groupDetect") and v not in ("", 0, [], {})}
        out.append(f"- task {t.get('taskID')}: {'; '.join(parts)} {json.dumps(rest) if rest else ''}".rstrip())
        extra = {k: t[k] for k in ("partialMatch", "ignoreNBT", "consume", "autoConsume", "groupDetect") if k in t}
        if extra:
            out[-1] += f" {json.dumps(extra)}"
    for r in values(q.get("rewards")):
        parts = [item(x) for x in values(r.get("rewards")) + values(r.get("choices"))]
        rest = {k: v for k, v in r.items() if k not in ("rewards", "choices", "rewardID", "index")}
        out.append(f"- reward {r.get('rewardID')}: {'; '.join(parts)} {json.dumps(rest) if rest else ''}".rstrip())
    return "\n".join(out)


def main(pack=DEFAULT):
    pack = Pack(pack)
    quests, lines = load_quests(pack.name)
    depth = depth_of(quests)
    out = [f"# Quest book of {pack.title} ({len(quests)} quests)\n"]
    placed = set()
    for title, desc, ids in lines:
        out.append(f"## {title} ({len(ids)} quests)\n\n{' '.join(desc.split())}\n")
        for i in sorted((i for i in ids if i in quests), key=lambda i: (depth[i], i)):
            placed.add(i)
            out.append(describe(i, quests[i], depth[i]) + "\n")
    lost = [i for i in quests if i not in placed]
    if lost:
        out.append("## Not in any chapter\n")
        out += [describe(i, quests[i], depth[i]) + "\n" for i in lost]
    target = pack.quests
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(out), encoding="utf-8")
    print(target, len("\n".join(out)), "characters")
    if pack.chapters:
        found = chapters(quests, lines, pack)
        pack.chapters.write_text(json.dumps(found, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(pack.chapters, len(found), "chapters,", sum(len(c["gates"]) for c in found), "gates")
    for title, _, ids in lines:
        known = [i for i in ids if i in quests]
        print(f"{len(known):4} quests, depth {min(depth[i] for i in known)}-{max(depth[i] for i in known)}: {title}")
    kinds = {}
    for q in quests.values():
        for t in values(q.get("tasks")):
            kinds[t.get("taskID")] = kinds.get(t.get("taskID"), 0) + 1
    print(kinds, "not in a chapter:", len(lost))


if __name__ == "__main__":
    main(*sys.argv[1:2])
