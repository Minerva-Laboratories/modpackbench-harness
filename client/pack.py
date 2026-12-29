"""pack.py: put client/build/classes into the helper mod's jar in every camera that exists (cameras.json)."""
import json
import pathlib
import shutil

here = pathlib.Path(__file__).resolve().parent
build = here / "build"
instances = pathlib.Path.home() / ".var/app/org.prismlauncher.PrismLauncher/data/PrismLauncher/instances"
shutil.make_archive(str(build / "benchfilm"), "zip", build / "classes")
for camera in json.loads((here / "cameras.json").read_text(encoding="utf-8")).values():
    mods = instances / camera["instance"] / "minecraft/mods"
    if mods.is_dir():
        # A client that is open keeps the old file.
        shutil.copy(build / "benchfilm.zip", mods / "benchfilm.new")
        (mods / "benchfilm.new").replace(mods / "benchfilm-0.1.jar")
        print(mods / "benchfilm-0.1.jar")
