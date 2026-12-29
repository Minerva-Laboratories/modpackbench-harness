"""Checks of harness/campaign.py with the fake game and a stand-in for the claude command.

    python3 tests/campaign/test_runner.py

Leaves its runs in a new temporary folder.
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
import zipfile
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path[:0] = [str(ROOT / "harness"), str(ROOT / "tests" / "campaign")]

import campaign

LOGS = [{"verb": "mine", "x": x, "y": 1, "z": 3} for x in range(3)] + [
    {"verb": "move", "x": 3, "y": 1, "z": 2}, {"verb": "mine", "x": 3, "y": 1, "z": 3}]
REST = [{"verb": "craft", "item": "minecraft:planks", "count": 8}, {"verb": "advance", "ticks": 500}]


class RunnerTest(unittest.TestCase):
    def setUp(self):
        self.base = pathlib.Path(tempfile.mkdtemp(prefix="modbench-runner-"))
        (self.base / "bin").mkdir()
        (self.base / "bin" / "claude").symlink_to(ROOT / "tests/campaign/stub_claude.py")
        patches = [mock.patch.object(campaign, "RUNS", self.base),
                   mock.patch.object(campaign, "RETRY", 0.01),
                   mock.patch.dict(os.environ, PATH=f"{self.base / 'bin'}:{os.environ['PATH']}")]
        if not campaign.Pack().quests.exists():  # made from the files of the modpack, so it is not in the repository
            patches.append(mock.patch.object(campaign, "public_quests", lambda name: "# Quest book\n"))
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        # Without the executable bit the real command would be found instead.
        self.assertEqual(shutil.which("claude"), str(self.base / "bin" / "claude"))

    def run_campaign(self, *options, scenario=None, name="r"):
        """Run main() with these options. A scenario is a new run, else the run goes on."""
        create = campaign.Run.create

        def create_with_scenario(args):
            run = create(args)
            (run.private / "scenario.json").write_text(json.dumps(scenario))
            return run

        command = ["new", "--fake", "--model", "stub", "--name", name] if scenario else ["resume", name]
        with mock.patch.object(sys, "argv", ["campaign.py", *command, *options]), \
                mock.patch.object(campaign.Run, "create", create_with_scenario):
            campaign.main()
        asked = (self.base / "r" / "private/stub_calls.jsonl").exists()
        return self.read("results.json"), [json.loads(x) for x in self.read("private/stub_calls.jsonl", raw=True).splitlines()] if asked else []

    def read(self, name, raw=False):
        text = (self.base / "r" / name).read_text()
        return text if raw else json.loads(text)

    def test_ends_after_idle_turns(self):
        results, calls = self.run_campaign(scenario=[{"play": LOGS}, {}, {}, {}, {}])
        self.assertEqual((results["status"], results["quests_done"], results["turns"]), ("gave up", 1, 4))
        self.assertNotIn("--resume", calls[0]["args"])
        self.assertEqual(calls[1]["args"][-2:], ["--resume", "stub-session"])
        self.assertIn("Quests complete: 1 of 3", calls[1]["message"])
        self.assertEqual(results["tokens"], {"input": 4, "cache_write": 400, "cache_read": 0, "output": 200})
        self.assertEqual(results["quests"][0]["output_tokens"], 50)

    def test_waits_for_the_usage_limit(self):
        now = int(time.time())
        results, calls = self.run_campaign(scenario=[{"play": LOGS, "limit": now - 55}, {"play": REST}])
        self.assertEqual((results["status"], results["quests_done"]), ("finished", 3))
        self.assertGreaterEqual(time.time(), now + 5)
        self.assertEqual(len(self.read("state.json")["snapshots"]), 1)
        self.assertIn("Quests complete: 1 of 3", calls[1]["message"])

    def test_stops_at_the_limit_and_resumes(self):
        results, _ = self.run_campaign("--stop-on-limit", scenario=[{"play": LOGS, "limit": int(time.time()) + 9999}, {"play": REST}])
        self.assertEqual((results["status"], results["quests_done"]), ("usage limit", 1))
        results, calls = self.run_campaign()
        self.assertEqual((results["status"], results["quests_done"], len(calls)), ("finished", 3, 2))

    def test_budgets(self):
        results, _ = self.run_campaign("--max-ticks", "200", scenario=[{"play": LOGS + REST, "sleep": 60}])
        self.assertEqual((results["status"], results["quests_done"]), ("budget: ticks", 0))
        self.assertLess(results["model_seconds"], 30)

    def test_what_a_score_needs_is_kept(self):
        self.run_campaign("--context", "300000", "--idle-turns", "1", scenario=[{"play": LOGS}, {}, {}])
        (self.base / "r/recording").mkdir(exist_ok=True)
        death = '{"type":"death","tick":5}\n'
        (self.base / "r/recording/index.jsonl").write_text('{"type":"quest","id":1}\n' + death + death + death[:-1])
        results, _ = self.run_campaign("--context", "300000", "--idle-turns", "1")
        self.assertEqual((results["deaths"], results["context"], results["code"]), (2, 300000, [campaign.code_version()]))
        self.assertLess(abs(time.time() - results["started"]), 60)
        for part in ("model", "effort", "pack", "quests_done", "ticks", "model_seconds", "tokens", "game_actions"):
            self.assertIn(part, results)
        report = self.read("report.md", raw=True)
        self.assertIn("deaths      2", report)
        self.assertIn("context 300,000 tokens", report)

    def test_a_new_library(self):
        if not campaign.has_library(campaign.Pack()):
            self.skipTest("the recipe index of the modpack is not here")
        """A run keeps its recipe library until --new-library. The results say when that was, and the model is told once."""
        wait = {"play": [{"verb": "advance", "ticks": 1}]}
        results, _ = self.run_campaign("--idle-turns", "1", scenario=[{"play": LOGS}, {}, {}, wait, {}, {}])
        self.assertEqual(results["library"], [], "a run with the fake game has none")
        sdk = self.base / "r/public/sdk"
        (sdk / "generated").mkdir()
        for name in ("recipes.py", *(f"generated/{f}" for f in campaign.RECIPES)):
            (sdk / name).write_text("old\n")
        (sdk / "campaign.py").write_text("old tools\n")
        results, calls = self.run_campaign("--idle-turns", "1")
        self.assertEqual((sdk / "campaign.py").read_text(), "old tools\n")
        self.assertEqual((results["library"], (sdk / "recipes.py").read_text()), ([], "old\n"))
        self.assertNotIn("library", calls[2]["message"])
        results, calls = self.run_campaign("--idle-turns", "1", "--new-library")
        self.assertIn("The recipe library in /game/sdk changed while the run was stopped", calls[3]["message"])
        self.assertNotIn("library", calls[4]["message"])
        first, second = results["library"]
        self.assertEqual((first["tick"], first["recipes"], second["tick"], second["tokens"]), (0, 1, 260, 453))  # three turns of 151 tokens
        self.assertGreater(second["recipes"], 1000)
        self.assertEqual((sdk / "recipes.py").read_bytes(), (ROOT / "sdk/recipes.py").read_bytes())
        self.assertIn("def quest(", (sdk / "campaign.py").read_text())
        self.assertEqual(len(second["tools"]), 12)
        self.assertIn("ways(item)", self.read("public/docs/README.md", raw=True))
        self.assertIn(f"from tick 260 on `{second['id']}`", self.read("report.md", raw=True))
        results, calls = self.run_campaign("--idle-turns", "1", "--new-library")
        self.assertEqual(results["library"], [first, second])
        self.assertNotIn("library", calls[5]["message"])
        (sdk / "campaign.py").write_text("old tools\n")  # only the tools are other ones
        results, _ = self.run_campaign("--idle-turns", "1", "--new-library")
        self.assertEqual((len(results["library"]), results["library"][2]["id"]), (3, second["id"]))

    def test_new_tools_need_a_mod_that_knows_them(self):
        if not campaign.has_library(campaign.Pack()):
            self.skipTest("the recipe index of the modpack is not here")
        jar = self.base / "mod.jar"
        with zipfile.ZipFile(jar, "w") as z:
            z.writestr("modbench/play/Campaign.class", b"\x01\x00\x04move\x01\x00\x03gui")
            z.writestr("assets/notes.txt", b"read_book")
        sdk = 'self.act("move", x=x)\n        return self.act("read_book")["pages"]\nself.act("gui")'
        self.assertEqual(campaign.lacking(jar, sdk), ["read_book"])
        self.assertEqual(campaign.lacking(jar, sdk.replace("read_book", "gui")), [])
        self.run_campaign("--idle-turns", "1", scenario=[{"play": LOGS}, {}])
        run = campaign.Run(self.base / "r")
        run.config["fake"] = False  # only for the question whether the tools can be handed over
        (run.dir / "public/sdk/campaign.py").write_text("old tools\n")
        with mock.patch.object(campaign, "lacking", return_value=["read_book"]), self.assertRaisesRegex(SystemExit, "does not know read_book"):
            run.look_at_library(True)
        self.assertEqual((run.dir / "public/sdk/campaign.py").read_text(), "old tools\n")
        self.assertNotIn("news", run.state)

    def test_goes_back_to_a_snapshot(self):
        self.run_campaign("--snapshot-quests", "1", "--idle-turns", "1", scenario=[{"play": LOGS + REST[:1]}, {}, {}])
        state = self.read("state.json")
        self.assertEqual(len(state["snapshots"]), 2)
        self.run_campaign("--snapshot", state["snapshots"][0]["name"], "--idle-turns", "1")
        self.assertIn("set back to an earlier state", json.loads(self.read("private/stub_calls.jsonl", raw=True).splitlines()[-1])["message"])
        self.assertEqual(self.read("state.json")["score"]["done"], ["1"])

    def test_unchanged_files_of_a_snapshot_are_links(self):
        real = campaign.save_game

        def save(server):
            real(server)
            (server.world_dir / "region").mkdir(exist_ok=True)
            (server.world_dir / "region/same").write_text("same")

        with mock.patch.object(campaign, "save_game", save):
            self.run_campaign("--snapshot-quests", "1", "--idle-turns", "1", scenario=[{"play": LOGS + REST[:1]}, {}, {}])
        first, second = (self.base / "r/snapshots" / x["name"] for x in self.read("state.json")["snapshots"])
        self.assertTrue((first / "region/same").samefile(second / "region/same"))
        self.assertFalse((first / "state.json").samefile(second / "state.json"))
        self.assertNotEqual((first / "state.json").read_text(), (second / "state.json").read_text())

    def test_game_fault(self):
        real, calls = campaign.score, []

        def faulty(server):
            calls.append(1)
            if len(calls) == 3:
                raise campaign.GameDown("test")
            return real(server)

        with mock.patch.object(campaign, "score", faulty):
            results, calls = self.run_campaign(scenario=[{"play": LOGS}, {"play": LOGS + REST}])
        self.assertIn("had a fault and was restarted", calls[1]["message"])
        self.assertEqual(results["status"], "finished")

    def test_model_errors(self):
        results, _ = self.run_campaign(scenario=[{"error": "authentication_failed"}] * 4)
        self.assertTrue(results["status"].startswith("model error"))
        self.assertEqual(results["turns"], 3)

    def test_waits_for_the_network(self):
        down = {"error": "unknown", "text": "API Error: Connection error."}
        results, _ = self.run_campaign(scenario=[down] * 7 + [{"play": LOGS + REST}])
        self.assertEqual((results["status"], results["turns"]), ("finished", 8))

    def test_other_errors_end_the_run(self):
        results, _ = self.run_campaign(scenario=[{"error": "invalid_request"}] * 6)
        self.assertEqual((results["status"], results["turns"]), ("model error: stub error", 5))

    def test_a_lost_conversation_starts_a_new_one(self):
        lost = {"error": "unknown", "text": "No conversation found with session ID: x"}
        results, calls = self.run_campaign(scenario=[{"play": LOGS}, lost, lost, lost, {"play": REST}])
        self.assertEqual(results["status"], "finished")
        self.assertIn("--resume", calls[3]["args"])
        self.assertNotIn("--resume", calls[4]["args"])
        self.assertIn("still in /work", calls[4]["message"])

    def test_weekly_usage(self):
        scenario = [{"play": [{"usage": {"week": 0.49}}, *LOGS, {"usage": {"week": 0.5}}, *REST], "sleep": 60},
                    {"play": [{"usage": {"week": 0.5}}, *REST], "sleep": 60},
                    {"play": [{"usage": {"week": 0.01, "week_ends": 2_000_604_800}}, *REST]}]
        results, calls = self.run_campaign("--max-weekly", "50", "--context", "150000", scenario=scenario)
        self.assertEqual((results["status"], results["quests_done"]), ("stopped: weekly usage of the plan at 50.0 %", 1))
        self.assertLess(results["model_seconds"], 30)
        self.assertEqual((calls[0]["context"], results["context"]), ("150000", 150_000))
        self.assertEqual([json.loads(x)["week"] for x in self.read("usage.jsonl", raw=True).splitlines()], [49.0, 50.0])
        results, _ = self.run_campaign("--max-weekly", "50")
        self.assertTrue(results["status"].startswith("stopped: weekly usage"))
        self.assertEqual(results["context"], 200_000)
        # A later resume in a new week is a decision of the user, so it goes on.
        results, _ = self.run_campaign("--max-weekly", "50")
        self.assertEqual(results["status"], "finished")

    def test_a_new_week_ends_the_run(self):
        results, _ = self.run_campaign("--max-weekly", "50", scenario=[
            {"play": [{"usage": {"week": 0.4}}, *LOGS, {"usage": {"week": 0.0, "week_ends": 2_000_604_800}}], "sleep": 60}])
        self.assertEqual(results["status"], "stopped: a new week of the plan began")

    def test_weekly_usage_that_is_not_reported(self):
        wait = [{"verb": "advance", "ticks": 1}] * 25
        results, _ = self.run_campaign("--max-weekly", "50", scenario=[{"play": wait, "sleep": 60}])
        self.assertEqual(results["status"], "stopped: the claude command does not report the weekly usage")
        # It is reported at the start of a turn and then only when it changes.
        (self.base / "r").rename(self.base / "r-first")
        results, _ = self.run_campaign("--max-weekly", "50", scenario=[{"play": [{"usage": {"week": 0.1}}, *wait, *LOGS, *REST]}])
        self.assertEqual(results["status"], "finished")

    def test_weekly_limit(self):
        results, _ = self.run_campaign("--max-weekly", "50", scenario=[
            {"play": LOGS, "limit": int(time.time()) + 9999, "limit_type": "seven_day"}])
        self.assertEqual(results["status"], "stopped: the weekly limit of the plan is reached")

    def test_never_pays(self):
        """Extra usage is switched on: the run waits before the included usage is gone, and at once if it has begun."""
        for more in ({"five_hours": 0.98, "overageStatus": "allowed"}, {"isUsingOverage": True}):
            info = {"week": 0.2, "resetsAt": int(time.time()) + 9999, **more}
            results, _ = self.run_campaign("--stop-on-limit", name="r", scenario=[
                {"play": [*LOGS, {"usage": info}], "sleep": 60}])
            self.assertEqual(results["status"], "usage limit")
            (self.base / "r").rename(self.base / f"r{len(list(self.base.iterdir()))}")

    def test_stop_file(self):
        threading.Timer(3, lambda: (self.base / "r" / "stop").touch()).start()
        results, _ = self.run_campaign(scenario=[{"play": LOGS, "sleep": 60}, {"play": REST}])
        self.assertTrue(results["status"].startswith("stopped: the file 'stop'"))
        self.assertLess(results["model_seconds"], 30)
        results, calls = self.run_campaign()
        self.assertEqual((results["turns"], len(calls)), (1, 1))
        (self.base / "r" / "stop").rename(self.base / "r" / "stop.old")
        results, _ = self.run_campaign()
        self.assertEqual(results["status"], "finished")

    def test_stop_file_while_it_waits_for_the_limit(self):
        threading.Timer(5, lambda: (self.base / "r" / "stop").touch()).start()
        began = time.time()
        with mock.patch.object(campaign.time, "sleep", lambda s, real=time.sleep: real(min(s, 1))):
            results, _ = self.run_campaign(scenario=[{"play": LOGS, "limit": int(time.time()) + 9999}])
        self.assertTrue(results["status"].startswith("stopped: the file 'stop'"))
        self.assertLess(time.time() - began, 30)

    def test_full_disk(self):
        results, calls = self.run_campaign("--min-free-gb", "1e6", scenario=[{"play": LOGS}])
        self.assertEqual(calls, [])
        self.assertTrue(results["status"].startswith("stopped: only"), results["status"])

    def test_silence(self):
        with mock.patch.object(campaign, "SILENCE", 6):
            results, calls = self.run_campaign(scenario=[{"play": LOGS, "sleep": 600}, {"play": REST}])
        self.assertEqual(results["status"], "finished")
        self.assertIn("You were interrupted", calls[1]["message"])

    def test_planned_restart(self):
        results, _ = self.run_campaign("--restart-hours", "0", scenario=[{"play": LOGS + REST}])
        self.assertEqual((results["status"], results["turns"]), ("finished", 1))

    def test_a_server_that_does_not_stop_gives_its_place_back(self):
        self.run_campaign("--idle-turns", "1", scenario=[{}])
        for fault in (subprocess.TimeoutExpired("x", 1), AttributeError("token"), RuntimeError("ERROR")):
            run = campaign.Run(self.base / "r")
            run.server = server = mock.Mock()
            server.stop.side_effect = fault
            run.stop_game()
            server.proc.terminate.assert_called_once()
            server.slot.release.assert_called_once()
            self.assertIsNone(run.server)

    def test_settings_of_the_pack_are_changed_before_each_start(self):
        file = self.base / "lane/config/backups.cfg"
        file.parent.mkdir(parents=True)
        file.write_text("general {\n    B:enabled=true\n}\n")
        edits = [{"file": "config/backups.cfg", "old": "B:enabled=true", "new": "B:enabled=false"}]
        run = types.SimpleNamespace(pack=types.SimpleNamespace(config_edits=edits), config={"lane": "lane"})
        with mock.patch.object(campaign, "lane_dir", lambda name: self.base / name):
            for _ in range(2):
                campaign.Run.edit_config(run)
                self.assertEqual(file.read_text(), "general {\n    B:enabled=false\n}\n")

    def test_the_3d_page_only_at_the_end(self):
        run = types.SimpleNamespace(viewer=None, viewer_started=-1e9, config={"fake": False}, private=self.base, dir=self.base)
        args = types.SimpleNamespace(viewer_minutes=0)
        with mock.patch.object(campaign.subprocess, "Popen") as start:
            campaign.Run.make_viewer(run, args)
            start.assert_not_called()
            campaign.Run.make_viewer(run, args, last=True)
            start.assert_called_once()
            run.viewer.poll.return_value = 0
            campaign.Run.make_viewer(run, types.SimpleNamespace(viewer_minutes=60))
            start.assert_called_once()  # not due yet

    def test_foreign_tool(self):
        with self.assertRaises(SystemExit):
            self.run_campaign(scenario=[{"extra_tools": ["Bash"], "play": LOGS}])
        self.assertEqual(self.read("results.json")["game_actions"], 0)

    def test_signal_ends_everything(self):
        code = (f"import sys, pathlib; sys.path.insert(0, {str(ROOT / 'harness')!r}); import campaign\n"
                f"campaign.RUNS = pathlib.Path({str(self.base)!r}); sys.argv = ['campaign.py', 'resume', 'r']; campaign.main()")
        self.run_campaign("--idle-turns", "1", scenario=[{}, {"play": LOGS, "sleep": 600}])
        runner = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.DEVNULL)
        time.sleep(3)
        self.assertEqual(self.models(), 1)
        runner.terminate()
        runner.wait(40)
        time.sleep(1)
        self.assertEqual(self.models(), 0)
        results = self.read("results.json")
        self.assertEqual((results["status"], results["quests_done"]), ("interrupted", 1))
        self.assertEqual((results["ticks"], results["game_actions"]), (260, 5))
        self.assertIn("interrupted", self.read("state.json")["note"])

    def models(self):
        out = subprocess.run(["pgrep", "-fc", f"claude -p .*{self.base}"], capture_output=True, text=True).stdout
        return int(out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
