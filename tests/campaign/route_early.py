"""A playthrough of the first chapter with agent verbs only: nothing is given, the referee only starts and saves.

    python3 tests/campaign/route_early.py [--lane early]              # all stages from world-base
    python3 tests/campaign/route_early.py --from iron [--to compactor]  # continue from the world saved before a stage
    python3 tests/campaign/route_early.py --attach WORLD --from iron --to iron   # in a running serve_lane.py server

After each stage the world is saved as `route-STAGE` in the lane (a later copy gets a number), with the notes of the
route in `route.json` inside it. The route itself lives in route_stages.py.
"""
import argparse
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "sdk"), str(ROOT / "harness"), str(ROOT / "tests" / "campaign")]
from campaign import Game, Refused  # noqa: E402
from lane import lane_dir  # noqa: E402
from route_stages import STAGES, Route  # noqa: E402
from server import Server, copy_world  # noqa: E402


def latest(stage, lane):
    """The newest saved world of a stage."""
    found = [p for p in lane_dir(lane).glob(f"route-{stage}*") if (p / "route.json").exists()
             and p.name.split("~")[0] == f"route-{stage}"]
    return max(found, key=lambda p: (p / "route.json").stat().st_mtime).name if found else None


def save(server, route, stage, lane):
    server.admin("campaign_save", timeout=300)
    name = f"route-{stage}"
    if (lane_dir(lane) / name).exists():
        name += f"~{int(time.time())}"
    copy_world(server.world, name, lane)
    (lane_dir(lane) / name / "route.json").write_text(json.dumps(route.notes, indent=1))
    return name


def done_quests(server):
    states = server.admin("campaign_status", name="Player")["quests"]
    return {int(q) for q, v in states.items() if v in ("completed", "unclaimed")}


def play(server, stages, notes, lane, keep):
    token = server.admin("campaign_start", name="Player")["token"]
    route = Route(Game(url=server.url, token=token), notes)
    ok = True
    for stage in stages:
        t0, tick0, before = time.time(), route.g.status()["tick"], done_quests(server)
        print(f"== {stage}", flush=True)
        try:
            STAGES[stage](route)
        except (Refused, AssertionError) as e:
            import traceback
            traceback.print_exc()
            print(f"FAIL {stage}: {e}", flush=True)
            ok = False
            print("      status", route.g.status(), "\n      inventory", route.g.inventory(), "\n      look",
                  route.g.look(radius=4, kind="all"), flush=True)
        s = route.g.status()
        new = sorted(done_quests(server) - before)
        route.notes.setdefault("log", []).append(
            {"stage": stage, "ticks": s["tick"] - tick0, "end_tick": s["tick"], "seconds": round(time.time() - t0),
             "quests": new, "ok": ok})
        total = len(done_quests(server))
        print(f"{'ok  ' if ok else 'FAIL'} {stage}: {s['tick'] - tick0} ticks, {time.time() - t0:.0f} s, new quests {new}, "
              f"{total} in all, health {s['health']}, food {s['food']}", flush=True)
        if not ok:
            break
        if keep:
            print("     saved as", save(server, route, stage, lane), flush=True)
    return ok


def main():
    names = list(STAGES)
    parser = argparse.ArgumentParser()
    parser.add_argument("--lane", default="early")
    parser.add_argument("--from", dest="first", choices=names, default=names[0])
    parser.add_argument("--to", dest="last", choices=names, default=names[-1])
    parser.add_argument("--attach", help="world of a running server")
    parser.add_argument("--no-save", action="store_true")
    args = parser.parse_args()
    first = names.index(args.first)
    stages = names[first:names.index(args.last) + 1]
    if args.attach:
        server = Server.attach(args.attach, lane=args.lane)
        live = lane_dir(args.lane) / f"{args.attach}.route.json"
        base = latest(names[first - 1], args.lane) if first else None
        path = live if live.exists() else lane_dir(args.lane) / base / "route.json" if base else None
        notes = json.loads(path.read_text()) if path else {}
        ok = play(server, stages, notes, args.lane, not args.no_save)
        live.write_text(json.dumps(notes, indent=1))
        sys.exit(not ok)
    base = latest(names[first - 1], args.lane) if first else "world-base"
    if base is None:
        sys.exit(f"no saved world of the stage {names[first - 1]}")
    path = lane_dir(args.lane) / base / "route.json"
    notes = json.loads(path.read_text()) if path.exists() else {}
    world = f"playing-{int(time.time())}"
    copy_world(base, world, args.lane)
    with Server(world, lane=args.lane, max_seconds=5400, idle_seconds=600) as server:
        ok = play(server, stages, notes, args.lane, not args.no_save)
    print("ALL STAGES OK" if ok else "STOPPED")
    sys.exit(not ok)


if __name__ == "__main__":
    main()
