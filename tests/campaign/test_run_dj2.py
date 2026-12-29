"""The runner with Divine Journey 2 and a stand-in for the claude command: no model, no tokens. About 20 minutes, because the server needs minutes
to start and does so four times.

    python3 tests/campaign/test_run_dj2.py [--lane NAME]

The programs go through the real MCP server, sandbox and relay. Leaves a run folder results/runs/check-dj2-TIME.
"""
import argparse
import http.client
import json
import os
import pathlib
import re
import sys
import tempfile
import time
import zipfile
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "harness")]
import campaign  # noqa: E402
import public_docs  # noqa: E402
import watch  # noqa: E402

PACK = "divine-journey-2"
NAME = f"check-dj2-{int(time.time())}"
FOLDER = campaign.RUNS / NAME
failures = []

LIST = """
import os
for top in ("/game", "/work", "/home", "/etc"):
    for folder, dirs, files in os.walk(top):
        for f in files: print(os.path.join(folder, f))
"""
FIRST = """
from campaign import Game
g = Game()
s = g.status()
print("status", s["position"], s["game_mode"], s["dimension_name"])
q = g.quests()
print("quests", len(str(q)) > 1000)
look = g.look()
print("look", len(look["blocks"]) + sum(x["count"] for x in look.get("groups", ())) > 10)
from recipes import Recipes
r = Recipes()
print("recipes", len(r.recipes), r.search("induction smelter")[:1])
print("makes", [x["kind"] for x in r.makes("tconstruct:smeltery_controller:0")][:3])
"""
# The first thing that every player does: wood from a tree, planks, a table, a pickaxe.
PLAY = """
from campaign import Game, Refused
g = Game()
logs = []
for _ in range(12):
    logs = g.find("minecraft:log", radius=24) if hasattr(g, "find") else []
    if logs: break
    g.advance(20)
print("actions", [n for n in dir(g) if not n.startswith("_")][:5])
print("inventory", g.inventory()["slots"][:3])
"""
SECOND = """
from campaign import Game
g = Game()
print("tick", g.status()["tick"], "position", g.status()["position"])
print("advance", g.advance(40)["ticks"])
"""


def check(ok, text):
    print(f"  {'ok  ' if ok else 'FAIL'} {text}", flush=True)
    if not ok:
        failures.append(text)


def docs():
    print("Quest book of the model")
    text = public_docs.public_quests(PACK)
    ids = re.findall(r"^### Q(\d+)", text, re.M)
    check(len(set(ids)) > 1200, f"{len(ids)} quests")
    check("groupDetect" not in text and "tellraw" not in text, "no settings of the quest mod and no commands")
    check(not re.search(r"\u00a7.|&[0-9a-fk-or]\b", text), "no codes for colours")


def run(*command):
    with mock.patch.object(sys, "argv", ["campaign.py", *command]):
        campaign.main()
    return json.loads((FOLDER / "results.json").read_text())


def lines(name):
    file = FOLDER / "private" / name
    return [json.loads(x) for x in file.read_text().splitlines()] if file.exists() else []


def play(lane):
    print("A run with a usage limit and a crash of the server")
    scenario = [{"python": [LIST, FIRST, PLAY], "limit": int(time.time()) - 55}, {"python": [SECOND]}, {"python": [SECOND]}, {}, {"python": [SECOND]}]
    create, score, crashed = campaign.Run.create, campaign.score, []

    def create_with_scenario(args):
        r = create(args)
        (r.private / "scenario.json").write_text(json.dumps(scenario))
        return r

    def score_with_crash(server):
        """After the program of the second turn the server process ends without saving."""
        if not crashed and len(lines("stub_calls.jsonl")) == 2 and len(lines("stub_output.jsonl")) == 4:
            crashed.append(1)
            try:
                server.eval("Java.type('net.minecraftforge.fml.common.FMLCommonHandler').instance().exitJava(9, true)")
            except (OSError, http.client.HTTPException):
                pass
        return score(server)

    with mock.patch.object(campaign.Run, "create", create_with_scenario), mock.patch.object(campaign, "score", score_with_crash):
        r = run("new", "--pack", PACK, "--lane", lane, "--model", "stub", "--name", NAME, "--idle-turns", "1", "--viewer-minutes", "1")
    out, said = lines("stub_output.jsonl"), [c["message"] for c in lines("stub_calls.jsonl")]
    files = sorted(f for f in out[0].splitlines() if f.startswith("/"))
    wanted = {"/game/docs/README.md", "/game/docs/quests.md", "/game/sdk/campaign.py", "/game/sdk/recipes.py",
              *(f"/game/sdk/generated/{f}" for f in (*campaign.RECIPES, *campaign.MORE_RECIPES))}
    check(set(files) == wanted, f"the sandbox sees the public files and no others: {set(files) ^ wanted}")
    print("   ", out[1][:900].replace("\n", "\n    "))
    check("status [" in out[1] and "survival" in out[1], "status from the sandbox")
    check("quests True" in out[1] and "look True" in out[1], "the quest book and the land around")
    check(re.search(r"recipes \d{5}", out[1]) and "makes [" in out[1], "recipes in the sandbox")
    print("   ", out[2][:600].replace("\n", "\n    "))
    check(not r["missing_verbs"], f"the mod knows every action of the SDK, missing: {r['missing_verbs']}")
    check("advance 40" in out[3], "after the usage limit the game goes on: " + out[3][:200])
    check(bool(crashed) and "had a fault and was restarted" in said[2], "the server crashed and the run went on")
    check("advance 40" in out[4], "a program after the crash: " + out[4][:200])
    check(r["quests_total"] > 1200 and r["chapters_total"] == 30, f"{r['quests_total']} quests and {r['chapters_total']} chapters count")
    check(json.loads((FOLDER / "private" / "stub_calls.jsonl").read_text().splitlines()[0])["context"] == "1000000", "the conversation holds 1M tokens")
    check("--effort" in lines("stub_calls.jsonl")[0]["args"], "the effort of the pack goes to the model")
    check(r["status"] == "gave up", f"ended with '{r['status']}' at tick {r['ticks']}")
    check((FOLDER / "report.md").exists() and watch.show(FOLDER) == "gave up", "report.md and watch.py")
    films = sorted((FOLDER / "recording").glob("segment-*.mcpr"))
    broken = [f.name for f in films if zipfile.ZipFile(f).testzip()]
    check(films and not broken, f"the game is recorded: {len(films)} segments, broken: {broken}")
    viewer = FOLDER / "viewer.html"
    check(viewer.exists() and viewer.stat().st_size > 100_000, "viewer.html: " + (str(viewer.stat().st_size) if viewer.exists() else (FOLDER / "private/viewer.log").read_text()[-600:]))


def snapshot():
    print("Going back to the snapshot of the usage limit")
    state = json.loads((FOLDER / "state.json").read_text())
    name = state["snapshots"][0]["name"]
    before = len(lines("stub_output.jsonl"))
    r = run("resume", NAME, "--snapshot", name, "--max-ticks", str(int(name.split("tick")[1]) + 30))
    check("set back to an earlier state" in lines("stub_calls.jsonl")[-1]["message"], "the model is told")
    check(len(lines("stub_output.jsonl")) == before + 1, "it plays on")
    check(r["status"] == "budget: ticks", f"ended with '{r['status']}'")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--lane", default="rundj2")
    a = a.parse_args()
    docs()
    with tempfile.TemporaryDirectory(delete=False) as folder:
        (pathlib.Path(folder) / "claude").symlink_to(ROOT / "tests/campaign/stub_claude.py")
        with mock.patch.dict(os.environ, PATH=f"{folder}:{os.environ['PATH']}"):
            play(a.lane)
            snapshot()
    print(f"{len(failures)} failed" if failures else "all passed")
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
