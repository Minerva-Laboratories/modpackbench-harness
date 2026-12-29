"""Server folders for parallel work ("lanes") and the limit on how many servers run at once.

A lane is a server folder of its own: mods, libraries and jars are links to the main server folder, while config,
scripts, worlds and the ModBench jar are private. `python3 harness/lane.py NAME [PACK]` creates one.
A lane belongs to one modpack, see harness/pack.py.
"""
import fcntl
import shutil
import sys
import time

from pack import DEFAULT, ROOT, Pack, of_lane

LANES = ROOT / "lanes"
SLOTS = 3


def lane_dir(name):
    """The folder of a lane; without a name the main server folder of the default pack."""
    return Pack().server if name is None else LANES / name


def pack_of(name):
    return Pack() if name is None else of_lane(LANES / name)


def ports(name):
    """(harness port, game port) of a lane. The number comes from the pack and the order in which lanes were created."""
    index = 0 if name is None else int((LANES / name / "lane.index").read_text())
    first = pack_of(name).port + 10 * index
    return first, first - 1


def check_lane(name, pack):
    """Refuse a lane of another pack: its mods and the ModBench jar in it do not fit."""
    made = any((LANES / name / file).exists() for file in ("lane.index", "pack"))  # the second also when it is half made
    if made and pack_of(name).name != pack:
        raise SystemExit(f"the lane {name} belongs to the pack {pack_of(name).name}, use another name")


def make_lane(name, pack=DEFAULT):
    """Create the lane if it is missing and return its folder."""
    check_lane(name, pack)
    lane = LANES / name
    if (lane / "lane.index").exists():
        return lane
    pack = Pack(pack)
    main = pack.server
    LANES.mkdir(exist_ok=True)
    with open(LANES / "create.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        used = [int(p.read_text()) for p in LANES.glob("*/lane.index")]
        lane.mkdir(exist_ok=True)
        (lane / "pack").write_text(pack.name + "\n")
        for link in (pack.forge, "minecraft_server.1.12.2.jar", "libraries", "server-icon.png"):
            if not (lane / link).exists():
                (lane / link).symlink_to(main / link)
        for folder in pack.copies:
            if folder == pack.base_world and not (main / folder).exists():
                continue  # a new pack: harness/make_base_world.py makes it in the first lane
            if not (lane / folder).exists():
                shutil.copytree(main / folder, lane / folder)
        for f in [*main.glob("*.json"), main / "eula.txt", main / "server.properties"]:
            shutil.copy(f, lane / f.name)
        (lane / "mods").mkdir(exist_ok=True)
        for mod in (main / "mods").iterdir():
            target = lane / "mods" / mod.name
            if not mod.name.startswith("modbench") and not target.exists():
                target.symlink_to(mod)
        jar = main / "mods" / "modbench-0.1.jar"
        if jar.exists():  # else `mod/build.sh LANE` makes the first one
            shutil.copy(jar, lane / "mods" / jar.name)
        (lane / "lane.index").write_text(str(max(used, default=0) + 1))
    return lane


class Slot:
    """One of the SLOTS places for a running server. The lock ends with this process, whatever happens to it."""

    def __init__(self, wait=3600):
        LANES.mkdir(exist_ok=True)
        deadline = time.time() + wait
        while True:
            for i in range(SLOTS):
                f = open(LANES / f"slot-{i}.lock", "w")
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    self.file = f
                    return
                except BlockingIOError:
                    f.close()
            if time.time() > deadline:
                raise TimeoutError("no free server slot")
            time.sleep(2)

    def release(self):
        self.file.close()


if __name__ == "__main__":
    print(make_lane(*sys.argv[1:3]), *ports(sys.argv[1]))
