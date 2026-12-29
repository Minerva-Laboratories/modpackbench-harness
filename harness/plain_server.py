"""plain_server.py PACK: the main server folder of the pack plain-forge, only Forge and our mod, from the files of PACK.

It starts in seconds and needs no modpack, so the core of the mod can be tested anywhere (tests/campaign/test_plain.py). The Forge build has to
be the same. eula.txt is copied: a person accepts the EULA of Minecraft in the folder of PACK first.
"""
import json
import shutil
import sys

from pack import Pack

PROPERTIES = """level-seed={seed}
online-mode=false
allow-flight=true
max-tick-time=-1
spawn-protection=0
view-distance=10
"""
SEED = 20261224


def main(source: Pack, target: Pack) -> None:
    if source.forge != target.forge:
        raise SystemExit(f"{source.name} uses {source.forge}, not {target.forge}")
    folder = target.server
    if folder.exists():
        raise SystemExit(f"{folder} is there already")
    for name in ("config", "scripts", "mods"):
        (folder / name).mkdir(parents=True)
    for name in (source.forge, "minecraft_server.1.12.2.jar", "libraries", "CLASSLOADER_TEMP"):
        (folder / name).symlink_to((source.server / name).resolve())
    shutil.copy(source.server / "eula.txt", folder)
    (folder / "server.properties").write_text(PROPERTIES.format(seed=SEED))
    for name in ("ops", "whitelist", "banned-players", "banned-ips"):
        (folder / f"{name}.json").write_text(json.dumps([]))
    print(folder)


if __name__ == "__main__":
    main(Pack(sys.argv[1]), Pack("plain-forge"))
