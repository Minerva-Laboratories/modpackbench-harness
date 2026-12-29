"""public_sdk.py PACK: sdk/campaign.py as the model of this pack gets it, without the mods that the pack lacks.

Lines between `#[NAME` and `#]` in sdk/campaign.py are only for packs with NAME in the setting "sdk" of pack.json, and lines after `#[!NAME`
only for the others. The markers may stand in the text of a method too. {{commands}} is the text of game.json. The file with all its markers is
valid Python as well: our tests use it.
"""
from __future__ import annotations

import json
import re
import sys

from pack import ROOT, Pack

SOURCE = ROOT / "sdk" / "campaign.py"
OPEN = re.compile(r"\s*#\[(!?)(\w+)$")
FIRST = "Compact Claustrophobia"  # the name in the first line of the file


def parts(text: str) -> set[str]:
    return {m[2] for line in text.splitlines() if (m := OPEN.match(line))}


def public_sdk(pack: Pack) -> str:
    text = SOURCE.read_text(encoding="utf-8")
    if unknown := pack.sdk - parts(text):
        raise SystemExit(f"{pack.folder / 'pack.json'}: sdk/campaign.py has no part {', '.join(sorted(unknown))}")
    out, keep = [], None
    for number, line in enumerate(text.split("\n"), 1):
        if m := OPEN.match(line):
            if keep is not None:
                raise SystemExit(f"{SOURCE}:{number}: a part inside a part")
            keep = (m[2] in pack.sdk) != bool(m[1])
        elif line.strip() == "#]":
            if keep is None:
                raise SystemExit(f"{SOURCE}:{number}: no part to close")
            keep = None
        elif keep is not False:
            out.append(line)
    if keep is not None:
        raise SystemExit(f"{SOURCE}: a part is not closed")
    commands = json.loads(pack.game.read_text(encoding="utf-8"))["commands_text"]
    name = re.split(r"," if "," in pack.title else r" \d", pack.title)[0]
    return "\n".join(out).replace("{{commands}}", commands).replace(FIRST, name, 1)


if __name__ == "__main__":
    print(public_sdk(Pack(sys.argv[1])), end="")
