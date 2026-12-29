"""The settings of a pack (harness/pack.py), with a made-up second pack next to the real one. No Minecraft, no model.

    python3 tests/campaign/test_pack.py
"""
import json
import pathlib
import re
import struct
import subprocess
import sys
import types
import unittest
import zipfile
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path[:0] = [str(ROOT / "harness"), str(ROOT / "tests" / "campaign")]

import campaign
import lane
import make_viewer
import pack
import public_docs
import public_sdk
import quest_dump
import server
import test_runner

QUESTS = """# Quest book

## One

### Q1 Lumber  (depth 1)
needs: nothing

### Q3 Patience  (depth 1)
needs: nothing

## Two

### Q92 Planks  (depth 2)
needs: Q1
"""


def second_pack(base):
    """A small pack in a temporary folder: its settings, its texts and a server folder without a game."""
    folder, home = base / "packs" / "second", base / "server-second"
    for sub in ("mods", "libraries", "config", "scripts", "world-first"):
        (home / sub).mkdir(parents=True)
    for name in ("forge-2.jar", "minecraft_server.1.12.2.jar", "eula.txt", "server.properties", "ops.json"):
        (home / name).write_text(name)
    with zipfile.ZipFile(home / "mods" / "a.jar", "w") as z:  # as if the pack had The One Probe
        z.writestr("mcjty/theoneprobe/network/PacketGetInfo.class", "")
    (base / "blocks.json").write_text('{"blocks": {}, "entities": {}}')
    (base / "recipes").mkdir()
    (base / "recipes" / "items.jsonl").write_text('{"id": "second:thing:0", "name": "Thing"}\n')
    folder.mkdir(parents=True)
    (folder / "pack.json").write_text(json.dumps({
        "title": "Second Pack 7", "server": str(home), "forge": "forge-2.jar", "heap": "5G", "port": 31000, "packages": [],
        "context": 1_000_000, "effort": "high", "sdk": ["open_world"], "client": False,
        "copies": ["config", "scripts", "world-first"], "base_world": "world-first", "files": {}, "config_edits": [],
        "quest_book": "config/quests.json", "quests": str(base / "quests.md"), "quests_note": "",
        "lang": None, "chapters": None,
        "not_counted": ["3"], "checkboxes": ["1"], "milestone": None, "recipes": str(base / "recipes"),
        "viewer_blocks": str(base / "blocks.json")}))
    (folder / "game.json").write_text('{"commands_text": "/far and /back"}')
    (folder / "goal.md").write_text("- Go far.\n")
    (folder / "recipe_kinds.md").write_text("| Kind |\n")
    (base / "quests.md").write_text(QUESTS)
    (folder.parent / pack.DEFAULT).symlink_to(ROOT / "packs" / pack.DEFAULT)
    return home


class SecondPack(test_runner.RunnerTest):
    """The runner with the second pack."""

    def setUp(self):
        super().setUp()
        self.home = second_pack(self.base)
        for patch in (mock.patch.object(pack, "PACKS", self.base / "packs"),
                      mock.patch.object(lane, "LANES", self.base / "lanes")):
            patch.start()
            self.addCleanup(patch.stop)

    def test_a_run(self):
        results, calls = self.run_campaign("--pack", "second", "--idle-turns", "1",
                                           scenario=[{"play": test_runner.LOGS}, {}, {}])
        self.assertEqual((results["pack"], results["quests_done"], results["quests_total"], results["checkbox_done"]),
                         ("second", 1, 2, 1))
        self.assertNotIn("escaped", results)
        self.assertEqual((results["context"], calls[0]["context"]), (1_000_000, "1000000"))
        self.assertEqual((results["effort"], calls[0]["args"][calls[0]["args"].index("--effort") + 1]), ("high", "high"))
        self.assertIn("Quests complete: 1 of 2. Game tick", calls[1]["message"])
        prompt, book = self.read("prompt.md", raw=True), self.read("public/docs/quests.md", raw=True)
        self.assertIn("modpack, Second Pack 7, as", prompt)
        self.assertIn("- Go far.\n", prompt)
        self.assertIn("| Kind |\n", self.read("public/docs/README.md", raw=True))
        self.assertTrue(book.startswith("# Quest book of Second Pack 7\n\nThese 2 quests count"), book)
        self.assertNotIn("Q3", book)
        self.assertIn("\n## Two\n\n### Q92 Planks\n", book)
        sdk = self.read("public/sdk/campaign.py", raw=True)
        self.assertTrue(sdk.startswith('"""Play Second Pack: one method'), sdk[:80])
        self.assertIn("The commands you may use: /far and /back.", sdk)
        for text in (prompt, book, sdk, self.read("report.md", raw=True)):
            self.assertNotRegex(text, r"Claustrophobia|\{\{|[Ee]scape")
        self.assertIn("| Q1 | Lumber |", self.read("report.md", raw=True))

    def test_chapters(self):
        """The score by chapters, from a raw quest book whose texts are only keys."""
        def quest(i, needs, task="retrieval"):
            return {"questID:3": i, "preRequisites:11": needs, "tasks:9": {"0:10": {"taskID:8": f"bq_standard:{task}"}},
                    "properties:10": {"betterquesting:10": {"name:8": f"q.{i}.title", "desc:8": f"q.{i}.desc"}}}

        def line(order, *ids):
            return {"order:3": order, "properties:10": {"betterquesting:10": {"name:8": f"l.{order}"}},
                    "quests:9": {f"{n}:10": {"id:3": i} for n, i in enumerate(ids)}}

        # 1 leads on to 92 in the second chapter; 3 is a side quest of the first; 7 does not count.
        book = {"questDatabase:9": {f"{n}:10": q for n, q in enumerate([quest(1, []), quest(3, [1]), quest(92, [1]), quest(7, [])])},
                "questLines:9": {"0:10": line(1, 92), "1:10": line(0, 1, 3, 7)}}
        (self.home / "config" / "quests.json").write_text(json.dumps(book))
        lang = self.base / "resources" / "second" / "lang"
        lang.mkdir(parents=True)
        (lang / "en_us.lang").write_text("# a comment\nl.0=First\nl.1=Second\nq.1.title=Lumber = wood\nq.1.desc=One%n50%% more\n")
        file = self.base / "packs" / "second" / "pack.json"
        file.write_text(json.dumps(json.loads(file.read_text()) | {
            "lang": str(self.base / "resources"), "chapters": str(self.base / "chapters.json"), "not_counted": ["7"]}))
        quest_dump.main("second")
        self.assertEqual(pack.Pack("second").chapter_list(), [
            {"title": "First", "quests": ["1", "3"], "gates": ["1"]}, {"title": "Second", "quests": ["92"], "gates": ["92"]}])
        self.assertIn("### Q1 Lumber = wood  (depth 1)\nneeds: nothing\ntext: One 50% more\n", (self.base / "quests.md").read_text())

        results, calls = self.run_campaign("--pack", "second", "--snapshot-quests", "1", "--idle-turns", "1", scenario=[
            {"play": test_runner.LOGS}, {"play": test_runner.REST[:1]}, {}, {}])
        self.assertEqual((results["chapters_done"], results["chapters_total"]), (2, 2))
        self.assertEqual([c["title"] for c in results["chapters"]], ["First", "Second"])
        self.assertIn("Quests complete: 1 of 3. Chapters complete: 1 of 2. Game tick", calls[1]["message"])
        self.assertIn("| First | ", self.read("report.md", raw=True))
        # Back to the snapshot after the first chapter.
        first = next(x["name"] for x in self.read("state.json")["snapshots"] if x["quests"] == 1)
        results, _ = self.run_campaign("--snapshot", first, "--idle-turns", "1")
        self.assertEqual((results["chapters_done"], [c["title"] for c in results["chapters"]]), (1, ["First"]))

    def test_finishes_without_the_quests_that_do_not_count(self):
        results, _ = self.run_campaign("--pack", "second", scenario=[{"play": test_runner.LOGS + test_runner.REST}])
        self.assertEqual((results["status"], results["quests_done"]), ("finished", 2))

    def test_a_run_from_before_the_packs(self):
        """Its state does not name a pack. It goes on with the first one."""
        self.run_campaign("--idle-turns", "1", scenario=[{"play": test_runner.LOGS}, {}, {"play": test_runner.REST}])
        state = self.read("state.json")
        del state["config"]["pack"]
        (self.base / "r" / "state.json").write_text(json.dumps(state))
        results, calls = self.run_campaign()
        self.assertEqual((results["status"], results["quests_total"], results["escaped"]), ("finished", 3, True))
        self.assertIn("Escaped: no. Game tick", calls[2]["message"])

    def test_lanes(self):
        folder = lane.make_lane("two", "second")
        self.assertEqual((folder / "forge-2.jar").resolve(), (self.home / "forge-2.jar").resolve())
        self.assertTrue((folder / "mods" / "a.jar").is_symlink())
        self.assertTrue((folder / "world-first").is_dir())
        self.assertFalse((folder / "mods" / "modbench-0.1.jar").exists(), "the first build makes it")
        self.assertEqual(lane.make_lane("two", "second"), folder)
        with self.assertRaisesRegex(SystemExit, "belongs to the pack second"):
            lane.make_lane("two")
        with mock.patch.object(server, "ROOT", self.base):
            command = server.Server("w", lane="two").cmd
        self.assertIn("forge-2.jar", command)
        self.assertIn("-Xmx5G", command)
        self.assertIn(f"-Dmodbench.rules={(self.base / 'packs/second/game.json').resolve()}", command)

    def test_a_half_made_lane_keeps_its_pack(self):
        (self.home / "eula.txt").rename(self.home / "eula")
        with self.assertRaises(FileNotFoundError):
            lane.make_lane("two", "second")
        with self.assertRaisesRegex(SystemExit, "belongs to the pack second"):
            lane.make_lane("two")

    def test_the_jar_of_the_server_folder_is_copied(self):
        (self.home / "mods" / "modbench-0.1.jar").write_text("jar")
        jar = lane.make_lane("two", "second") / "mods" / "modbench-0.1.jar"
        self.assertEqual((jar.is_symlink(), jar.read_text()), (False, "jar"))

    def test_the_viewer_page(self):
        """Of a run with a pack, and of one from before the packs, whose block list and mods come from the first pack."""
        for name, config in (("new", {"pack": "second"}), ("old", {})):
            folder = self.base / name / "recording"
            folder.mkdir(parents=True)
            (folder.parent / "state.json").write_text(json.dumps({"config": config}))
            (folder / "index.jsonl").write_text(json.dumps({"type": "segment", "segment": 1, "ms": 0, "tick": 0, "time": 0}) + "\n")
            # Login success, which every segment begins with, and JoinGame: entity, game mode, dimension.
            stream = b"".join(struct.pack(">ii", 0, len(p)) + p for p in (b"\x02", b"\x23" + struct.pack(">iBi", 7, 0, 0)))
            with zipfile.ZipFile(folder / "segment-000001.mcpr", "w") as z:
                z.writestr("recording.tmcpr", stream)
            wanted = pack.Pack(config.get("pack", pack.DEFAULT))
            blocks = self.base / "blocks.json" if name == "old" else wanted.viewer_blocks
            with mock.patch.object(make_viewer, "RUNS", self.base), mock.patch.object(sys, "argv", ["make_viewer.py", name]), \
                    mock.patch.object(make_viewer, "Assets", wraps=make_viewer.Assets) as assets, \
                    mock.patch.object(make_viewer, "Pack", side_effect=lambda n: self.with_blocks(n, blocks)):
                make_viewer.main()
            self.assertEqual(assets.call_args[0][0], wanted.server)
            self.assertIn("<html", (self.base / name / "viewer.html").read_text())

    @staticmethod
    def with_blocks(name, file):
        """The settings of a pack with another block list: that of the first pack is private and not in the repository."""
        settings = pack.Pack(name)
        settings.viewer_blocks = file
        return settings

    def test_a_lane_from_before_the_packs(self):
        (self.base / "lanes" / "run").mkdir(parents=True)
        (self.base / "lanes" / "run" / "lane.index").write_text("1")
        self.assertEqual(lane.pack_of("run").name, pack.DEFAULT)
        # A new run of another pack must not build its mod into the lane of a paused run.
        with self.assertRaisesRegex(SystemExit, "belongs to the pack " + pack.DEFAULT), \
                mock.patch.object(sys, "argv", ["campaign.py", "new", "--pack", "second", "--model", "m", "--name", "x"]), \
                mock.patch.object(campaign, "LANES", self.base / "lanes"):
            campaign.main()
        self.assertFalse((self.base / "x").exists())

    def test_sources_of_a_build(self):
        out = self.base / "out"
        (self.home / "mods" / "modbench-0.1.jar").write_text("jar")
        subprocess.run([sys.executable, "-I", "harness/merge_sources.py", str(self.home), "forge-2.jar", str(self.home / "hand"), str(out)], cwd=ROOT, check=True)
        jars = (out / "classpath.txt").read_text()
        self.assertIn("server-second/forge-2.jar", jars)
        self.assertIn("mods/a.jar", jars)
        self.assertNotIn("modbench-0.1.jar", jars)
        built = {pathlib.Path(line.strip('"\n')).stem for line in (out / "sources.txt").read_text().splitlines()}
        self.assertTrue({"ModBench", "Bot", "Parts", "Probe", "VanillaAdapter"} <= built)
        self.assertFalse({"Storage", "NuclearAdapter", "Referee", "RecipeIndex"} & built, "files for mods that are not there")

    def test_wrong_settings(self):
        file = self.base / "packs" / "second" / "pack.json"
        file.write_text(json.dumps(json.loads(file.read_text()) | {"tilte": "x"}))
        with self.assertRaisesRegex(SystemExit, "missing or unknown: tilte"):
            pack.Pack("second")
        for name in ("third", "../second", ""):
            with self.assertRaisesRegex(SystemExit, "no pack"):
                pack.Pack(name)


# Only the checks above, not once more those of the runner.
for inherited in [name for name in dir(test_runner.RunnerTest) if name.startswith("test_")]:
    setattr(SecondPack, inherited, None)


class PublicSdk(unittest.TestCase):
    def test_every_pack_gets_a_module_without_the_other_mods(self):
        names = {}
        for folder in sorted(p.parent for p in pack.PACKS.glob("*/pack.json")):
            one = pack.Pack(folder.name)
            text = public_sdk.public_sdk(one)
            module = types.ModuleType("sdk")
            exec(compile(text, folder.name, "exec"), module.__dict__)
            self.assertNotRegex(text, r"#\[|#\]|\{\{")
            names[folder.name] = {n for n in vars(module.Game) if not n.startswith("_")}
            for part, word in (("opencomputers", "OpenComputers"), ("refined_storage", "Refined Storage"), ("nuclearcraft", "NuclearCraft"),
                               ("veinminer", "VeinMiner"), ("the_one_probe", "The One Probe"), ("elevator", "elevator"), ("galacticraft", "Galacticraft")):
                self.assertEqual(word in text, part in one.sdk, (folder.name, word))
        first, second = names["compact-claustrophobia"], names["divine-journey-2"]
        self.assertEqual(second - first, {"map", "scan", "step", "excavate", "inspect_entity", "tooltip", "press", "ghost", "network", "network_take", "network_craft",
                                          "chunks", "chunks_set", "waypoint", "waypoints", "waypoint_delete", "performance",
                                          "gui", "gui_click", "gui_type", "gui_key", "gui_scroll", "gui_drag", "gui_draw", "gui_use", "read_book", "mod_keys", "mod_key", "hud"})
        self.assertEqual(first - second, {"screen", "type_text", "press_key", "paste_text", "grid", "grid_take", "grid_craft", "grid_recipe", "set_filter"})

    def test_an_unknown_part(self):
        one = pack.Pack()
        one.sdk = {"opencomputer"}
        with self.assertRaisesRegex(SystemExit, "has no part opencomputer"):
            public_sdk.public_sdk(one)


class FirstPack(unittest.TestCase):
    def test_texts(self):
        first = pack.Pack()
        for name in ("prompt.md", "game_readme.md"):
            self.assertNotIn("{{", first.fill(ROOT / "sandbox" / name))
        book = public_docs.public_quests()
        self.assertIn("These 226 quests count", book)
        self.assertEqual(len(re.findall("^### Q", book, re.M)), 226)
        self.assertTrue(first.checkboxes < set(public_docs.quest_names()))

    def test_packs_can_play_side_by_side(self):
        """Folders count their lanes alone, so the ports of two packs must not meet."""
        first = sorted(pack.Pack(p.parent.name).port for p in pack.PACKS.glob("*/pack.json"))
        self.assertGreaterEqual(min(b - a for a, b in zip(first, first[1:])), 1000)

    def test_the_build_script_gets_both_lines(self):
        out = subprocess.run([sys.executable, "-I", "harness/pack.py"], cwd=ROOT, check=True, capture_output=True, text=True)
        self.assertEqual(out.stdout.splitlines(), [str(pack.Pack().server), pack.Pack().forge, "compact-claustrophobia", ""])


if __name__ == "__main__":
    unittest.main()
