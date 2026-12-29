"""The settings of one modpack: packs/NAME/pack.json and the texts next to it. They are ours; files of a pack never go there.
game.json in the same folder is for the mod, which reads it when the server starts (mod/src/modbench/play/Rules.java).

    pack.py [LANE]      print four lines for mod/build.sh: the main server folder, the Forge jar and the name of the lane's pack, and "client" if it is on

A lane keeps the name of its pack in its file `pack`. A lane or a run without a name belongs to the first pack.
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
PACKS = ROOT / "packs"
DEFAULT = "compact-claustrophobia"
PLACE = re.compile(r"\{\{(\w+)\}\}")


class Pack:
    title: str  # name and version, as the model reads them
    server: pathlib.Path  # the main server folder; the lanes link to it
    forge: str  # file name of the Forge jar in it
    heap: str  # memory of the server, for -Xmx
    port: int  # of the first lane, the next one has 10 more. Every pack has its own, so that folders with different packs can play side by side
    context: int  # tokens of conversation before it is summarized, unless campaign.py gets --context
    effort: str | None  # of the model, unless campaign.py gets --effort; null for the default of the claude command
    sdk: set[str]  # the parts of sdk/campaign.py that the pack has mods for, see public_sdk.py
    packages: list[str]  # of sandbox/packages.json: Python packages for the programs of the model, fetched by fetch_packages.py
    client: bool  # whether the server loads the client code of the mods too, for tooltips, screens and the recipe viewer (mod/fake)
    copies: list[str]  # folders of the server that every lane has for itself
    base_world: str  # the world that a run starts from, a folder of the server
    files: dict[str, str]  # {file of a lane: file in the folder of the pack}: written at every start of the server, for what differs from the pack
    config_edits: list[dict[str, str]]  # {"file", "old", "new"}: changes of the config of a lane before a run
    quest_book: pathlib.Path  # the book of Better Questing, inside the server folder
    quests: pathlib.Path  # the readable book, written by quest_dump.py
    lang: pathlib.Path | None  # the resource folder of the pack (MOD/lang/en_us.lang), when names and quest texts are only keys
    chapters: pathlib.Path | None  # written by quest_dump.py: the chapters in their order, when they are the score
    quests_note: str  # a sentence at the top of the book of the model
    not_counted: set[str]  # quests that are not part of the score
    checkboxes: set[str]  # quests that the player only ticks. They count, and are reported apart
    milestone: str | None  # the quest that stands for the escape when the mod reports no check of its own; null without an escape
    recipes: pathlib.Path  # the folder of the recipe index
    viewer_blocks: pathlib.Path  # written by export_blocks.py

    PATHS = ("server", "quests", "lang", "chapters", "recipes", "viewer_blocks")
    SETS = ("not_counted", "checkboxes", "sdk")

    def __init__(self, name: str = DEFAULT):
        self.name, self.folder = name, PACKS / name
        if not re.fullmatch(r"[a-z0-9-]+", name) or not (self.folder / "pack.json").exists():
            raise SystemExit(f"no pack {name!r} in {PACKS}")
        values = json.loads((self.folder / "pack.json").read_text(encoding="utf-8"))
        if wrong := set(values) ^ set(Pack.__annotations__):
            raise SystemExit(f"{self.folder / 'pack.json'}: missing or unknown: {', '.join(sorted(wrong))}")
        for key, value in values.items():
            setattr(self, key, ROOT / value if key in self.PATHS and value else set(value) if key in self.SETS else value)
        self.quest_book = self.server / self.quest_book
        self.game = self.folder / "game.json"

    def texts(self) -> dict[str, str]:
        """The English texts of the pack by their key, as a client shows them."""
        out = {}
        for file in sorted(self.lang.glob("*/lang/en_us.lang")) if self.lang else ():
            for line in file.read_text(encoding="utf-8").splitlines():
                key, equals, text = line.partition("=")
                if equals and not key.startswith("#"):
                    out[key] = text.replace("%n", "\n").replace("%%", "%")
        return out

    def chapter_list(self) -> list[dict]:
        """[{"title", "quests", "gates"}]. A chapter is complete when its gates are."""
        return json.loads(self.chapters.read_text(encoding="utf-8")) if self.chapters else []

    def fill(self, template: pathlib.Path) -> str:
        """A text for the model. {{title}} stands for the setting, {{packages}} for a sentence about them, any other {{name}} for the file NAME.md of the pack."""
        def value(place: re.Match) -> str:
            if place[1] == "packages":
                pinned = json.loads((ROOT / "sandbox" / "packages.json").read_text(encoding="utf-8"))
                names = " and ".join(f"{p} {pinned[p]['version']}" for p in self.packages)
                return f" Besides the standard library of Python they can import {names}." if names else ""
            return self.title if place[1] == "title" else (self.folder / f"{place[1]}.md").read_text(encoding="utf-8").strip("\n")
        return PLACE.sub(value, template.read_text(encoding="utf-8"))


def of_lane(folder: pathlib.Path) -> Pack:
    file = folder / "pack"
    return Pack(file.read_text(encoding="utf-8").strip() if file.exists() else DEFAULT)


if __name__ == "__main__":
    pack = of_lane(ROOT / "lanes" / sys.argv[1]) if sys.argv[1:] else Pack()
    print(pack.server, pack.forge, pack.name, "client" if pack.client else "", sep="\n")
