"""The runner with the real game and a stand-in for the claude command: no model, no tokens. About four minutes.

    python3 tests/campaign/test_run.py

It uses the lane "run", so no real run may be active. The programs go through the real MCP server, sandbox and relay.
Leaves a run folder results/runs/check-TIME.
"""
import http.client
import importlib.util
import json
import os
import pathlib
import re
import sys
import tempfile
import time
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "harness")]
import campaign  # noqa: E402
from server import Server, copy_world  # noqa: E402
import public_docs  # noqa: E402
import watch  # noqa: E402

NAME = f"check-{int(time.time())}"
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
print("status", g.status()["position"], g.status()["game_mode"])
print("check", g.quest_check(142)["state"])
g.advance(400)
print("repeats", g.quest(173)["repeats_after_ticks"], "held", g.status()["held"] is not None, g.pick_up())
print("recipes", end=" ")
from recipes import Recipes
r = Recipes()
print(len(r.recipes), r.search("induction smelter")[:1], bool(r.multiblock("coke")))
"""
SECOND = """
from campaign import Game
g = Game()
print("state", g.quest(142)["state"])
print("claim", g.quest_claim(142)["state"])
"""
ADVANCE = "from campaign import Game\ng = Game()\nprint('tick', g.advance(100)['ticks'], g.quest(142)['state'])"


def check(ok, text):
    print(f"  {'ok  ' if ok else 'FAIL'} {text}", flush=True)
    if not ok:
        failures.append(text)


def docs():
    print("Quest book of the model")
    text = public_docs.public_quests()
    ids = re.findall(r"^### Q(\d+)", text, re.M)
    check(len(set(ids)) == 226 and not {"160", "172"} & set(ids), f"{len(ids)} quests, exactly those that count")
    check("groupDetect" not in text and '"consume"' not in text, "no settings of the quest mod")
    check("depth" not in text and "visibility=" not in text, "no depth and visibility")
    check("/tpj" not in text and "tellraw" not in text, "no commands behind the rewards")
    check(len(public_docs.quest_names()) == 228, "every quest has a name for the report")


def run(*command):
    with mock.patch.object(sys, "argv", ["campaign.py", *command]):
        campaign.main()
    return json.loads((FOLDER / "results.json").read_text())


def output():
    return [json.loads(x) for x in (FOLDER / "private" / "stub_output.jsonl").read_text().splitlines()]


def messages():
    return [json.loads(x)["message"] for x in (FOLDER / "private" / "stub_calls.jsonl").read_text().splitlines()]


def refusals():
    """Two reasons that a player sees on the screen: what the grid makes instead, and what is in the way."""
    print("Reasons of refusals")
    sys.path.insert(1, str(ROOT / "sdk"))
    spec = importlib.util.spec_from_file_location("sdk_campaign", ROOT / "sdk" / "campaign.py")
    sdk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sdk)
    world = f"reasons-{int(time.time())}"
    copy_world("world-base", world, "run")

    def reason(action):
        try:
            return f"accepted: {action()}"
        except sdk.Refused as e:
            return str(e)

    with Server(world, lane="run") as s:
        g = sdk.Game(url=s.url, token=s.admin("campaign_start")["token"])
        g.advance(100)
        s.admin("campaign_give", items=[{"item": "minecraft:planks", "count": 4}])
        text = reason(lambda: g.craft("craftingstation:crafting_station"))
        check("gives Crafting Table instead" in text, "4 planks for a crafting station: " + text)
        text = reason(lambda: g.inspect((771, 122, 259), face="down"))
        check("points away from you" in text, "the bottom of the machine: " + text)
        text = reason(lambda: g.inspect((771, 121, 259)))
        check("compactmachines3:machine at 771 122 259 is in front of it" in text, "the block under the machine: " + text)
        corpse(s, g)


def corpse(s, g):
    """The pack leaves a corpse with the items. It must be found and opened, also when a block covers its middle."""
    def enter():
        g.hold(item="compactmachines3:psd")
        g.right_click((771, 122, 259))
        g.advance(20)

    def block(name):
        s.admin("campaign_command", command=f"execute Player ~ ~ ~ setblock 2 41 2 {name}")

    enter()
    for name in ("air", "stone"):
        s.admin("campaign_give", items=[{"item": "minecraft:iron_ingot", "count": 7}])
        g.move((2, 41, 2))
        g.advance(100)
        s.admin("campaign_hurt", amount=1000)
        for _ in range(40):
            if g.status()["health"] <= 0:
                break
            g.advance(1)
        g.respawn()
        g.chat("/teamislands myisland")
        s.admin("campaign_give", items=[{"item": "compactmachines3:psd", "count": 1}])
        enter()
        g.move((1, 41, 1))
        block(name)
        g.advance(5)
        found = [e for e in g.look()["entities"] if e["type"] == "corpse:corpse"]
        check(len(found) == 1, f"a corpse is seen with {name} on its middle: {[e['at'] for e in found]}")
        if found:
            for spot in ((1, 41, 1), (1, 41, 2), (2, 41, 1), (3, 41, 2), (2, 41, 3)):
                try:
                    g.move(spot)
                    g.interact(found[0]["entity"])
                    break
                except Exception as e:
                    print("       ", spot, e)
            for x in g.window()["slots"]:
                if x["section"] == "window" and x.get("count"):
                    g.transfer(x["slot"])
            g.close()
            g.advance(60)
        check(g.count("minecraft:iron_ingot") == 7, f"items back from the corpse with {name}: {g.count('minecraft:iron_ingot')} of 7")
        s.admin("campaign_command", command="clear Player minecraft:iron_ingot")


def play():
    print("A run with a usage limit and a crash of the server")
    scenario = [{"python": [LIST, FIRST], "limit": int(time.time()) - 55}, {"python": [SECOND]},
                {"python": [ADVANCE]}, {}, {"python": [ADVANCE]}]
    create, score, crashed = campaign.Run.create, campaign.score, []

    def create_with_scenario(args):
        run = create(args)
        (run.private / "scenario.json").write_text(json.dumps(scenario))
        return run

    def score_with_crash(server):
        """After the program of the second turn the server process ends without saving."""
        if not crashed and len(messages_so_far()) == 2 and len(output()) == 3:
            crashed.append(1)
            try:
                # Forge lets only its own exit call end the process.
                server.eval("Java.type('net.minecraftforge.fml.common.FMLCommonHandler').instance().exitJava(9, true)")
            except (OSError, http.client.HTTPException):
                pass
        return score(server)

    with mock.patch.object(campaign.Run, "create", create_with_scenario), \
            mock.patch.object(campaign, "score", score_with_crash):
        r = run("new", "--model", "stub", "--name", NAME, "--idle-turns", "1")
    out, said = output(), messages()
    files = out[0].splitlines()
    check(sorted(f for f in files if f.startswith("/")) == [
        "/game/docs/README.md", "/game/docs/quests.md", "/game/sdk/campaign.py", *(
            f"/game/sdk/generated/{f}" for f in sorted(campaign.RECIPES)), "/game/sdk/recipes.py"],
        "the sandbox sees these files and no others: " + ", ".join(f for f in files if f.startswith("/")))
    check("status [" in out[1], "status from the sandbox: " + out[1].splitlines()[0])
    check("check unclaimed" in out[1] or "check completed" in out[1], "quest 142 checked from the sandbox")
    check("repeats " in out[1], "a repeatable quest that was never done can be read: " + out[1].splitlines()[2])
    check(not r["missing_verbs"], f"the mod knows every action of the SDK, missing: {r['missing_verbs']}")
    check("recipes " in out[1] and "nduction" in out[1], "recipe search in the sandbox: " + out[1].splitlines()[-2])
    check("state unclaimed" in out[2] and "claim completed" in out[2], "after the usage limit the game goes on: "
          + " | ".join(out[2].splitlines()[:2]))
    check(bool(crashed) and "had a fault and was restarted" in said[2], "the server crashed and the run went on")
    check("tick 100" in out[3], "a program after the crash: " + out[3].splitlines()[0])
    check(r["quests_total"] == 226, f"{r['quests_total']} quests count")
    check([q["id"] for q in r["quests"]] == ["142"] and r["checkbox_done"] == 1, "one quest done, a checkbox quest")
    check(not r["escaped"] and r["escape_checked"], "not escaped, by the game's own check")
    check(r["status"] == "gave up" and r["ticks"] >= 500, f"ended with '{r['status']}' at tick {r['ticks']}")
    report = (FOLDER / "report.md").read_text()
    check("Q142" in report and "Stuck in a hole" in report, "report.md names the quest")
    check(watch.show(FOLDER) == "gave up", "watch.py prints the state")


def snapshot():
    print("Going back to the snapshot of the usage limit")
    state = json.loads((FOLDER / "state.json").read_text())
    name = state["snapshots"][0]["name"]
    before = len(output())
    r = run("resume", NAME, "--snapshot", name, "--max-ticks", str(int(name.split("tick")[1]) + 50))
    check("set back to an earlier state" in messages()[-1], "the model is told")
    out = output()[before:]
    check(len(out) == 1 and "unclaimed" in out[0], f"the quest is unclaimed again, as in the snapshot: {out}")
    check(r["status"] == "budget: ticks", f"ended with '{r['status']}'")


def messages_so_far():
    return messages() if (FOLDER / "private" / "stub_calls.jsonl").exists() else []


def main():
    docs()
    with tempfile.TemporaryDirectory(delete=False) as folder:
        (pathlib.Path(folder) / "claude").symlink_to(ROOT / "tests/campaign/stub_claude.py")
        with mock.patch.dict(os.environ, PATH=f"{folder}:{os.environ['PATH']}"):
            play()
            snapshot()
        refusals()
    print(f"{len(failures)} failed" if failures else "all passed")
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
