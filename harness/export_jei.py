"""export_jei.py LANE [DUMP]: write everything that Just Enough Items shows in the lane's pack to files, and make the recipe index from them.

It also writes the file viewer_blocks of the pack if there is none, as export_blocks.py does.

Starts a server of its own with a new world and stops it afterwards. The pack needs "client" in its pack.json, because the recipe viewer runs on the
stand-ins of mod/fake. DUMP is the folder of the pack's index with "/jei" at the end if none is given; import_jei.py reads it again without a server.
A DUMP of its own keeps the last export; then the index is not made, so that both can be compared first.

The mobs, chests and plants of Just Enough Resources need the jar of that mod. It is for clients only, so it comes from the instance that films the pack
(client/cameras.json). Without it these pages are missing and everything else is there.
"""
import json
import pathlib
import subprocess
import sys
import time

import import_jei
import jei_dump
from lane import pack_of
from pack import ROOT
from server import Server, copy_world

INSTANCES = pathlib.Path.home() / ".var/app/org.prismlauncher.PrismLauncher/data/PrismLauncher/instances"


def resources(pack) -> pathlib.Path | None:
    camera = json.loads((ROOT / "client/cameras.json").read_text(encoding="utf-8")).get(pack.name)
    found = sorted((INSTANCES / camera["instance"] / "minecraft/mods").glob("JustEnoughResources-*.jar")) if camera else []
    return found[0] if found else None


def main() -> None:
    lane = sys.argv[1]
    pack = pack_of(lane)
    dump = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else pack.recipes / "jei").resolve()
    jar = resources(pack)
    print("Just Enough Resources:", jar.name if jar else "not found, so there will be no mobs, chests and plants", flush=True)
    world = f"export-{int(time.time())}"
    copy_world(pack.base_world, world, lane)
    with Server(world, lane=lane, max_seconds=3600) as s:
        print("boot", round(s.boot_seconds), "s", flush=True)
        s.admin("campaign_start", name="Player")
        s.advance(600)  # some mods work out their recipes in the background
        started = time.time()
        result = s.admin("campaign_jei", name="Player", folder=str(dump), timeout=3600, **({"resources": str(jar)} if jar else {}))
        (dump / "multiblocks.json").write_text(json.dumps(s.admin("campaign_multiblocks"), indent=1))
        if not pack.viewer_blocks.exists():
            print("blocks for the viewer", s.admin("campaign_blocks", file=str(pack.viewer_blocks)))
        log = s.log_path
    problems = result.pop("problems")
    print(json.dumps(result), round(time.time() - started), "s;", len(problems), "kinds of problems")
    for what, times in sorted(problems.items(), key=lambda p: -p[1])[:40]:
        print(f"{times:6} {what[:240]}")
    if log.stat().st_size > 50e6:  # the mods complain about every single recipe
        log.unlink()
    print(json.dumps(jei_dump.prepare(dump, frozenset(import_jei.CHANCE_OF) | {import_jei.CRUSHER}), indent=1, ensure_ascii=False))
    if dump == (pack.recipes / "jei").resolve():
        subprocess.run([sys.executable, str(pathlib.Path(__file__).with_name("import_jei.py")), pack.name, str(dump)], check=True)


if __name__ == "__main__":
    main()
