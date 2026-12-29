"""Make the camera of a pack: a Prism instance that only watches recordings. Downloads nothing and changes no other instance.

    python3 client/instance.py --pack divine-journey-2 --from "Divine Journey 2"

--from is the player's own instance of the pack in Prism Launcher, of any version near that of the server. The mods come from the
server where it has them and from that instance where it does not, by the pack's own list of files. The settings, the scripts and the
resources are those of the server's version. The Replay Mod and the helper mod come from the camera of the first pack.

It stops if the instance exists already. docs/recording.md, "The game for it", tells what differs from the pack and why.
"""
import argparse
import json
import pathlib
import re
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
from client import CAMERAS, FIRST, INSTANCES  # noqa: E402

# Resource Loader and the Replay Mod do not work together; Custom Main Menu hides the Replay Viewer; Crash Assistant opens a window of its
# own; OptiFine replaces parts of the renderer that the Replay Mod films with.
OUT = re.compile(r"ResourceLoader|CustomMainMenu|CrashAssistant|OptiFine|phosphor", re.I)
OPTIONS = """version:1343
fov:0.0
gamma:1.0
renderDistance:8
guiScale:2
particles:0
bobView:true
maxFps:120
fancyGraphics:true
ao:2
clouds:true
resourcePacks:["pack"]
lang:en_us
fullscreen:false
enableVsync:false
pauseOnLostFocus:false
snooperEnabled:false
mipmapLevels:4
soundCategory_master:0.0
soundCategory_music:0.0
showSubtitles:false
realmsNotifications:false
narrator:0
tutorialStep:none
"""


def files(manifest):
    return {f["projectID"]: f["fileID"] for f in json.loads(manifest.read_text())["files"]}


def names(mods):
    """{project: file name} of the mods that Prism put there."""
    out = {}
    for path in (mods / ".index").glob("*.toml"):
        text = path.read_text()
        name, project = re.search(r"^filename = ['\"](.+)['\"]", text, re.M), re.search(r"project-id = (\d+)", text)
        if name and project:
            out[int(project[1])] = name[1]
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pack", required=True)
    parser.add_argument("--from", dest="source", required=True)
    args = parser.parse_args()
    pack = json.loads((ROOT / "packs" / args.pack / "pack.json").read_text())
    mine = CAMERAS[args.pack]
    server, lists, extra = ROOT / pack["server"], ROOT / mine["files"], ROOT / mine["files"] / "overrides"
    source, first, to = (INSTANCES / name for name in (args.source, CAMERAS[FIRST]["instance"], mine["instance"]))
    if to.exists():
        sys.exit(f"{to} exists")
    game = to / "minecraft"

    wanted, had = files(lists / "manifest.json"), files(source / "flame/manifest.json")
    known = names(source / "minecraft/mods")
    mods = {p.name: p for p in (server / "mods").glob("*.jar")}
    for project, file in wanted.items():
        if had.get(project) == file and project in known:
            mods.setdefault(known[project], source / "minecraft/mods" / known[project])

    (game / "mods").mkdir(parents=True)
    (game / "disabled-mods").mkdir()
    for name, path in sorted(mods.items()):
        shutil.copy2(path, game / ("disabled-mods" if OUT.search(name) else "mods") / name)
    for name in ("replaymod-1.12.2-2.6.28.jar", "benchfilm-0.1.jar"):
        shutil.copy2(first / "minecraft/mods" / name, game / "mods" / name)
    for name in ("config", "scripts", "groovy", "structures"):
        if (extra / name).is_dir():
            shutil.copytree(extra / name, game / name)
    shutil.copy2(first / "minecraft/config/replaymod.cfg", game / "config/replaymod.cfg")
    look = game / "resourcepacks/pack"
    shutil.copytree(extra / "resources", look / "assets")
    shutil.copytree(extra / "resources", game / "resources")
    (look / "pack.mcmeta").write_text(json.dumps({"pack": {"pack_format": 3, "description": pack["title"]}}))
    (game / "options.txt").write_text(OPTIONS)
    for name in ("replay_recordings", "film"):
        (game / name).mkdir()

    shutil.copy2(source / "mmc-pack.json", to / "mmc-pack.json")
    settings = (first / "instance.cfg").read_text()
    change = {"name": to.name, "notes": f"{pack['title']} with Replay Mod, only to watch recordings.", "MaxMemAlloc": mine["heap_mb"],
              "lastLaunchTime": 0, "lastTimePlayed": 0, "totalTimePlayed": 0}
    for key, value in change.items():
        settings = re.sub(rf"^{key}=.*$", f"{key}={value}", settings, flags=re.M)
    settings = re.sub(r"^uuid=.*\n", "", settings, flags=re.M)
    (to / "instance.cfg").write_text(settings)
    print(f"{to}\n{len(list((game / 'mods').glob('*.jar')))} mods, left out: {sorted(p.name for p in (game / 'disabled-mods').iterdir())}")
    print(f"the pack's list has {len(wanted)} files, {len(mods)} are here")


if __name__ == "__main__":
    main()
