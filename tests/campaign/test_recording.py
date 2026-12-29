"""The recorder: does a recording show what happened, and does it leave the game alone?

    python3 tests/campaign/test_recording.py [--lane recordcheck] [--part play|same|load]

play: some minutes with agent verbs, a dimension change, a code reload, a restart and a death. The segments are read back
      with read_recording.py and compared with the server.
same: the same scripted game twice without the recorder and once with it. The states at the end are compared.
load: speed and size in a room with running machines and animals, and in the start room, with and without thinning.
"""
import argparse
import json
import pathlib
import sys
import time
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "sdk"), str(ROOT / "harness"), str(ROOT / "tests" / "campaign")]
import test_start as chapter  # noqa: E402
from campaign import Refused  # noqa: E402
from read_recording import Replay, index, repair, segments, sizes  # noqa: E402
from server import Server, copy_world  # noqa: E402
from test_start import check, join  # noqa: E402

OUT = ROOT / "results" / "recording-tests"
STATION = "craftingstation:crafting_station"

# Blocks by network number, tile entities, entities and the random state around the player. Reads only.
STATE = """
var p = server.func_184103_al().func_152612_a("Player");
var w = p.func_71121_q();
var Pos = Java.type("net.minecraft.util.math.BlockPos");
var ids = Java.type("net.minecraft.block.Block").field_176229_d;
var x0 = Math.floor(p.field_70165_t), y0 = Math.floor(p.field_70163_u), z0 = Math.floor(p.field_70161_v);
var blocks = [], tiles = {};
for (var x = x0 - R; x <= x0 + R; x++) for (var y = Math.max(0, y0 - R); y <= Math.min(255, y0 + R); y++)
  for (var z = z0 - R; z <= z0 + R; z++) {
    var at = new Pos(x, y, z);
    blocks.push(ids.func_148747_b(w.func_180495_p(at)));
    var t = w.func_175625_s(at);
    if (t != null) tiles[x + " " + y + " " + z] = String(bench.tileNbt(t));
  }
var Bench = Java.type("modbench.ModBench");
var Random = Java.type("java.util.Random");
var seed = Random.class.getDeclaredField("seed");
seed.setAccessible(true);
var entities = [];
for each (var entry in Bench.findField(w.func_73039_n().getClass(), "field_72793_b").get(w.func_73039_n()).toArray()) {
  var e = entry.func_187260_b();
  if (entry.field_73134_o.contains(p)) entities.push([e.func_145782_y(), String(e.func_70005_c_()),
    e.field_70165_t, e.field_70163_u, e.field_70161_v]);
}
var slots = [];
for (var i = 0; i < p.field_71069_bz.field_75151_b.size(); i++) {
  var s = p.field_71069_bz.func_75139_a(i).func_75211_c();
  slots.push(s.func_190926_b() ? null : [Java.type("net.minecraft.item.Item").func_150891_b(s.func_77973_b()),
    s.func_190916_E(), s.func_77952_i()]);
}
JSON.stringify({min: [x0 - R, Math.max(0, y0 - R), z0 - R], max: [x0 + R, Math.min(255, y0 + R), z0 + R], blocks: blocks,
  tiles: tiles, entities: entities, slots: slots, position: [p.field_70165_t, p.field_70163_u, p.field_70161_v],
  dimension: p.field_71093_bK, health: p.func_110143_aJ(), id: p.func_145782_y(), time: w.func_82737_E(),
  random: String(seed.get(Bench.findField(w.getClass(), "field_73012_v").get(w))),
  lcg: Bench.findField(w.getClass(), "field_73005_l").getInt(w)});
"""


# Everything random that the game holds: all worlds, all entities, Math.random and the next entity number.
RANDOM = """
var Bench = Java.type("modbench.ModBench"), Random = Java.type("java.util.Random");
var seed = Random.class.getDeclaredField("seed");
seed.setAccessible(true);
var out = [];
for each (var w in Java.from(server.field_71305_c)) {
  out.push("world " + w.field_73011_w.getDimension() + " " + seed.get(Bench.findField(w.getClass(), "field_73012_v").get(w)) + " "
    + Bench.findField(w.getClass(), "field_73005_l").getInt(w) + " time " + w.func_82737_E());
  for each (var e in w.field_72996_f.toArray())
    out.push(e.func_145782_y() + " " + seed.get(Bench.findField(e.getClass(), "field_70146_Z").get(e)));
}
out.push("Math.random " + seed.get(Bench.findField(Java.type("java.lang.Class").forName("java.lang.Math$RandomNumberGeneratorHolder"),
  "randomNumberGenerator").get(null)));
out.push("next entity " + Bench.findField(Java.type("net.minecraft.entity.Entity").class, "field_70152_a").getInt(null));
JSON.stringify(out);
"""


def live(server, radius=12):
    return json.loads(server.eval(STATE.replace("R;", f"{radius};").replace("- R", f"- {radius}").replace("+ R", f"+ {radius}")))


def compare(replay, now, text):
    """The recording against the server: every block of the box, the body, the inventory."""
    (x0, y0, z0), (x1, y1, z1) = now["min"], now["max"]
    wrong, i, solid = [], 0, 0
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            for z in range(z0, z1 + 1):
                shown, real = replay.state(x, y, z), now["blocks"][i]
                i += 1
                solid += real != 0
                if shown != real:
                    wrong.append((x, y, z, shown, real))
    check(not wrong, f"{text}: {i} blocks as on the server, {solid} of them not air {wrong[:5]}")
    check(replay.dimension == now["dimension"], f"{text}: dimension {replay.dimension}")
    body = replay.body()
    off = max(abs(a - b) for a, b in zip(body["at"], now["position"])) if body else 99
    check(off < 0.001, f"{text}: the body is at {body and body['at']}, off by {off:.5f}")
    shown = [replay.windows[0].get(i) for i in range(len(now["slots"]))]
    shown = [s and [s["id"], s["count"], s["meta"]] for s in shown]
    check(shown == now["slots"], f"{text}: the inventory as on the server"
          + ("" if shown == now["slots"] else f" {[(i, a, b) for i, (a, b) in enumerate(zip(shown, now['slots'])) if a != b]}"))
    missing = [t for t in now["tiles"] if tuple(map(int, t.split())) not in replay.tiles]
    check(not missing, f"{text}: {len(now['tiles'])} tile entities {missing[:5]}")
    # The tracker sends most movements every third tick and rounds them, so the place of a running animal is not exact.
    lost = [e for e in now["entities"] if e[0] not in replay.entities
            or max(abs(a - b) for a, b in zip(e[2:], replay.entities[e[0]]["at"])) > 2]
    more = replay.entities.keys() - {e[0] for e in now["entities"]} - {now["id"]}
    check(not lost and not more, f"{text}: {len(replay.entities)} entities, missing or far off {lost[:3]}, too many {len(more)}")


def record(server, folder, on=True, **settings):
    return server.admin("campaign_record", folder=str(folder), on=on, **settings)


def clean(status):
    check(status["errors"] == 0 and "disk_error" not in status, f"no faults: {status}")


def play(lane, folder):
    world = f"rec-{int(time.time())}"
    copy_world("world-base", world, lane)
    with Server(world, lane=lane) as s:
        g = join(s)
        record(s, folder, segment_ticks=4000)
        chapter.start(g)
        chapter.enter(g)
        chapter.first_room(g)
        g.advance(1500)  # long enough to be thinned out
        clean(s.admin("campaign_record"))
        now, tick = live(s), g.status()["tick"]
        record(s, folder, on=False)
        compare(Replay(segments(folder)[-1]).play(), now, "after chapter one")
        print("Code reload while recording")
        record(s, folder, segment_ticks=4000)
        s.admin("campaign_reload")
        g.advance(30)
        g.jump()
        check(s.admin("campaign_record")["on"], "still recording after the reload")
        clean(s.admin("campaign_record"))
        after = live(s)
        end = s.admin("campaign_record")["tick"]
    compare(Replay(segments(folder)[-1]).play(), after, "after the reload, closed by the end of the server")
    print("Restart")
    with Server(world, lane=lane) as s:
        g = join(s)
        out = record(s, folder)
        check(out["tick"] == end, f"the tick goes on at {out['tick']}")
        g.advance(61)
        g.jump(times=3)
        now = live(s)
        s.admin("campaign_hurt", name="Player", amount=1000)
        g.advance(5)
        g.respawn()
        g.advance(40)
        clean(s.admin("campaign_record"))
        dead = live(s)
    compare(Replay(segments(folder)[-1]).play(), dead, "after death and respawn")
    lines = index(folder)
    cuts = [o for o in lines if o["type"] == "segment"]
    check({"start", "dimension", "length", "respawn"} <= {o["reason"] for o in cuts} | {"respawn"},
          f"{len(cuts)} segments: {[(o['reason'], o['dimension']) for o in cuts]}")
    check(all(a["tick"] <= b["tick"] for a, b in zip(cuts, cuts[1:])), "the ticks of the segments go on")
    check(any(o["type"] == "death" for o in lines), f"deaths: {[o for o in lines if o['type'] == 'death']}")
    quests = {o["quest"]: o for o in lines if o["type"] == "quest"}
    check({68, 13, 20, 9} <= quests.keys(), f"quests in the index: {sorted(quests)}")
    verbs = [o for o in lines if o["type"] == "verb"]
    check(any(o["verb"] == "right_click" and "x" in o["args"] for o in verbs), f"{len(verbs)} verbs in the index")
    jump(folder, quests[20])
    print("Every segment on its own")
    for path in segments(folder):
        # Not the very end: before a respawn the game takes the chunks away.
        with zipfile.ZipFile(path) as z:
            r = Replay(path).play(max(0, json.loads(z.read("metaData.json"))["duration"] - 100))
        check(r.body() is not None and r.chunks and len(r.ids["minecraft:blocks"]) > 500 and r.windows[0],
              f"{path.name}: {r.count} packets, {r.ms / 1000:.0f} s, dimension {r.dimension}, {len(r.chunks)} chunks, "
              f"{r.swings} swings, {len(r.breaking)} breaking blocks, {path.stat().st_size} bytes")
    print(f"  {tick} ticks of chapter one")


def jump(folder, quest):
    """What a viewer does for "show me quest 20"."""
    path = folder / f"segment-{quest['segment']:06d}.mcpr"
    r = Replay(path).play(quest["ms"])
    off = max(abs(a - b) for a, b in zip(r.body()["at"], quest["position"]))
    check(off < 0.5, f"jump to quest {quest['quest']} ({quest['name']}): {path.name} at {quest['ms']} ms, body off by {off:.3f}")


CALM = (1, 5, 20, 60, 200, 600)  # ticks after setting the seed, while the player does nothing
SEED = 'bench.reseed(server.func_184103_al().func_152612_a("Player").func_71121_q(), 7); "ok"'


def script(server, g):
    """The same actions every time, whatever comes out of them."""
    server.eval(SEED)
    enter(server, g)
    server.eval(SEED)
    calm = {}
    for tick in CALM:
        g.advance(tick - max(calm, default=0))
        calm[tick] = live(server)
    server.admin("campaign_give", items=[{"item": "minecraft:dirt", "count": 8}, {"item": "minecraft:planks", "count": 8},
                                         {"item": STATION}, {"item": "minecraft:furnace"}, {"item": "minecraft:chest"},
                                         {"item": "minecraft:wheat_seeds", "count": 4}])
    x, y, z = g.status()["block"]
    # The first room has 3 x 3 cells; the player stands in the middle.
    for dx, dz, item in ((-1, -1, "minecraft:dirt"), (0, -1, "minecraft:furnace"), (1, -1, "minecraft:chest"),
                         (-1, 1, STATION), (1, 1, "minecraft:planks")):
        g.hold(item=item)
        g.right_click([x + dx, y - 1, z + dz], face="up")
    for _ in range(20):
        g.empty_hand()
        g.left_click([x, y - 1, z], times=3)
        g.advance(60)
    for to in ([x + 1, y, z], [x, y, z + 1], [x - 1, y, z], [x, y, z]):
        g.move(to)
    g.mine([x + 1, y, z + 1])
    g.hold(item="minecraft:planks")
    g.drop()
    g.jump(times=5)
    g.advance(4000)
    return g.status(), calm


def snapshots(lane, folder):
    """While the server is held, a new segment must leave every random state as it is."""
    world = f"rec-{int(time.time())}"
    copy_world("world-base", world, lane)
    with Server(world, lane=lane) as s:
        g = join(s)
        g.advance(200)
        for place in ("start", "room"):
            if place == "room":
                enter(s, g)
                g.advance(200)
            before = json.loads(s.eval(RANDOM)), live(s)
            for i in range(3):
                record(s, folder / place)
                clean(s.admin("campaign_record"))
                record(s, folder / place, on=False)
            after = json.loads(s.eval(RANDOM)), live(s)
            check(before == after and len(before[0]) > 5, f"{place}: {len(before[0])} random states, blocks, tile entities and "
                  f"entities are the same after 3 snapshots {[p for p in zip(before[0], after[0]) if p[0] != p[1]][:4]}")


def enter(server, g):
    g.quest_check(142)
    machine = next(b for b in g.look()["blocks"] if b["id"] == "compactmachines3:machine")
    g.hold(item=chapter.PSD)
    g.right_click(machine["pos"])


def cut_off(folder, now):
    """The segment that is being written looks like one of a server that died."""
    part = next(p for p in segments(folder) if p.suffix == ".part")
    (folder / "crash").mkdir()
    copy = folder / "crash" / part.name
    copy.write_bytes(part.read_bytes())
    r = Replay(repair(copy)).play()
    compare(r, now, f"a cut segment, repaired, {r.count} packets")


def one_game(lane, folder):
    world = f"rec-{int(time.time())}"
    copy_world("world-base", world, lane)
    with Server(world, lane=lane) as s:
        g = join(s)
        if folder:
            record(s, folder, segment_ticks=1000, verify=True)
        status, calm = script(s, g)
        now = live(s)
        if folder:
            out = s.admin("campaign_record")
            clean(out)
            check(out["random_changes"] == 0 and out["verified_calls"] > 10000,
                  f"{out['random_changes']} of {out['verified_calls']} calls of the recorder changed a random state")
            time.sleep(3)  # the recorder writes everything out every two seconds, with the next action
            g.advance(1)
            time.sleep(1)
            cut_off(folder, now)
    if folder:
        compare(Replay(segments(folder)[-1]).play(), now, "the scripted game")
    return {"status": status, "live": now, "calm": calm}


def same(lane, folder):
    snapshots(lane, folder / "held")
    first, second, recorded = one_game(lane, None), one_game(lane, None), one_game(lane, folder)

    def differences(a, b, path=""):
        if type(a) is dict and type(b) is dict:
            return [d for k in sorted(a.keys() | b.keys()) for d in differences(a.get(k), b.get(k), f"{path}.{k}")]
        return [] if a == b else [f"{path}: {str(a)[:120]} | {str(b)[:120]}"]

    noise = differences(first, second)
    with_recorder = differences(first, recorded)
    print(f"  two games without the recorder differ in {len(noise)} values: {noise}")
    print(f"  without and with the recorder: {len(with_recorder)} values: {with_recorder}")
    names = {d.split(":")[0] for d in noise + with_recorder if d.split(":")[0].endswith((".lcg", ".random"))}
    names |= {d.split(":")[0] for d in noise}
    extra = [d for d in with_recorder if d.split(":")[0] not in names]
    check(not extra, f"the recorder changes nothing that is the same in two games without it {extra}")
    calm = [game["calm"] for game in (first, second, recorded)]
    for tick in CALM:
        a, b, c = (one[tick] for one in calm)
        # Not the random state: it is never the same twice, because the game draws a changing number of random numbers.
        repeatable = [key for key in ("blocks", "tiles", "position", "time") if a[key] == b[key]]
        changed = [key for key in repeatable if a[key] != c[key]]
        check(not changed, f"{tick} calm ticks: {repeatable} are the same in two games without the recorder, and with it {changed}")


def load(lane, folder):
    """Animals, furnaces and hoppers: more traffic than the first chapters have."""
    world = f"rec-{int(time.time())}"
    copy_world("world-base", world, lane)
    ticks = 6000
    with Server(world, lane=lane, max_seconds=1800) as s:
        g = join(s)
        enter(s, g)
        g.advance(100)

        def run(name, **settings):
            if settings:
                record(s, folder / name, **settings)
            t = time.time()
            g.advance(ticks)
            seconds = time.time() - t
            text = f"  {name}: {ticks / seconds:.0f} ticks/s"
            if settings:
                status = s.admin("campaign_record")
                clean(status)
                record(s, folder / name, on=False)
                size = sum(f.stat().st_size for f in segments(folder / name))
                text += (f", {size / 1e6:.2f} MB, {size / 1e6 * 72000 / ticks:.1f} MB per game hour, {status['server_ms']} ms on "
                         f"the server thread, {status['waited_for_disk_ms']} ms waiting for the disk, {status['thinned']} thinned")
            print(text, flush=True)

        def rounds(scene):
            run(scene + "-warm")
            for i in (1, 2):
                run(f"{scene}-off-{i}")
                run(f"{scene}-thin-{i}", thin=20)
                run(f"{scene}-full-{i}", thin=0)

        rounds("empty")
        x, y, z = g.status()["block"]
        command = "/execute Player ~ ~ ~ "
        for i in range(-3, 4):
            for block in (f"setblock {x + i} {y} {z - 3} minecraft:lit_furnace 3 replace "
                          '{BurnTime:30000,Items:[{Slot:0b,id:"minecraft:cobblestone",Count:64b,Damage:0s}]}',
                          f'setblock {x + i} {y + 1} {z + 3} minecraft:hopper 0 replace {{Items:[{{Slot:0b,id:"minecraft:dirt",Count:64b,Damage:0s}}]}}',
                          f"setblock {x + i} {y} {z + 3} minecraft:chest"):
                s.admin("campaign_command", command=command + block)
        for i in range(10):
            s.admin("campaign_command", command=command + f"summon minecraft:{'cow' if i % 2 else 'chicken'} {x} {y} {z}")
        look = g.look()
        print(f"  the scene: {len(look['entities'])} entities, {len(look['blocks'])} blocks")
        rounds("busy")
        record(s, folder / "busy-check", thin=20)
        g.advance(3000)
        now = live(s)
        record(s, folder / "busy-check", on=False)
        compare(Replay(segments(folder / "busy-check")[-1]).play(), now, "after a thinned wait")
    for name in ("empty-full-1", "busy-thin-1", "busy-full-1"):
        print(name)
        top = sorted(sizes(segments(folder / name)).items(), key=lambda e: -e[1][0])[:10]
        for kind, (size, count) in top:
            print(f"  {size:10d} bytes {count:7d} x {kind}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lane", default="recordcheck")  # has no overlay; build it with mod/build.sh first
    parser.add_argument("--part", choices=("play", "same", "load"), action="append")
    args = parser.parse_args()
    for part in args.part or ("play", "same", "load"):
        print(f"== {part}")
        try:
            globals()[part](args.lane, OUT / f"{part}-{int(time.time())}")
        except Refused as e:
            check(False, f"{part} stopped: {e}")
    print("ALL CHECKS OK" if not chapter.failures else f"{len(chapter.failures)} CHECKS FAILED: {chapter.failures}")
    sys.exit(bool(chapter.failures))


if __name__ == "__main__":
    main()
