"""setup_dj2.py [--accept-eula] [--mods FOLDER]: make server-dj2/, the server of Divine Journey 2, and everything that a run needs.

It downloads, and leaves out what is already there:
    the files of the pack    github.com/Divine-Journey-2/divine-journey-2, tag 2.23.4
    Forge 14.23.5.2860       maven.minecraftforge.net; its installer also fetches Minecraft's server and the libraries
    205 mods of the server   api.curseforge.com, with an API key in CFAPIKEY; or --mods, a folder that has the jars, such as mods/ of the
                             server pack that the browser downloads from CurseForge
    numpy                    PyPI, a pinned wheel with its checksum (sandbox/packages.json), 16 MB, for the programs of the model
Nothing of this may be committed. --accept-eula says that a person has read and accepted https://aka.ms/MinecraftEULA.

Then it builds the mod in the lane, makes the base world and the recipe index. That starts the game twice and takes about 20 minutes.
"""
import argparse
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
HOME = ROOT / "server-dj2"
SERVER = HOME / "server"
VERSION, SEED = "2.23.4", "20261224"
PACK = "divine-journey-2"
MODS = 205
FORGE = "1.12.2-14.23.5.2860"
MAVEN = f"https://maven.minecraftforge.net/net/minecraftforge/forge/{FORGE}/forge-{FORGE}-installer.jar"
JAVA = "/usr/lib/jvm/java-8-openjdk-amd64/bin/java"
CHANGED = {"online-mode": "false", "allow-flight": "true", "level-seed": SEED, "spawn-protection": "0"}


def run(*command: str, **more) -> None:
    print("$", *command, flush=True)
    subprocess.run(command, check=True, cwd=more.pop("cwd", ROOT), **more)


def python(*command: str) -> None:
    run(sys.executable, *command)


def fetch(url: str) -> bytes:
    asked = urllib.request.Request(url, headers={"User-Agent": "modbench-setup"})  # Forge's server refuses the name that Python gives by itself
    with urllib.request.urlopen(asked, timeout=120) as reply:
        return reply.read()


def pack_files() -> None:
    source = HOME / "pack-src"
    if not source.exists():
        run("git", "-c", "advice.detachedHead=false", "clone", "-q", "--depth", "1", "--branch", VERSION, "https://github.com/Divine-Journey-2/divine-journey-2", str(source),
            env={**os.environ, "GIT_LFS_SKIP_SMUDGE": "1"})
    for name in ("config", "scripts", "groovy", "structures"):
        if (SERVER / name).exists():
            continue
        shutil.copytree(source / "overrides" / name, SERVER / name)
        for file in (SERVER / name).rglob("*"):
            if file.is_file() and b"@PACK_VERSION@" in (data := file.read_bytes()):
                file.write_bytes(data.replace(b"@PACK_VERSION@", VERSION.encode()))
    lines = [x for x in (source / "serverfiles/server.properties").read_text().splitlines() if x.split("=")[0] not in CHANGED]
    (SERVER / "server.properties").write_text("\n".join([*lines, *(f"{k}={v}" for k, v in CHANGED.items())]) + "\n")
    for name in ("ops", "whitelist", "banned-players", "banned-ips"):
        if not (SERVER / f"{name}.json").exists():
            (SERVER / f"{name}.json").write_text("[]\n")


def forge() -> None:
    if (SERVER / f"forge-{FORGE}.jar").exists():
        return
    installer = HOME / "dl" / MAVEN.rsplit("/", 1)[1]
    installer.parent.mkdir(exist_ok=True)
    installer.write_bytes(fetch(MAVEN))
    if hashlib.sha1(installer.read_bytes()).hexdigest() != fetch(MAVEN + ".sha1").decode().strip():
        sys.exit("the installer of Forge is damaged; start again")
    run(JAVA, "-jar", str(installer), "--installServer", ".", cwd=SERVER)


def mods(folder: pathlib.Path | None) -> None:
    wanted = SERVER / "mods"
    wanted.mkdir(exist_ok=True)
    if folder:
        for jar in folder.glob("*.jar"):
            if not (wanted / jar.name).exists():
                shutil.copy2(jar, wanted / jar.name)
    have = len(list(wanted.glob("*.jar")))
    if have >= MODS:
        return
    if folder:
        sys.exit(f"{have} mods, but the pack has {MODS} for the server: is {folder} its mods folder?")
    if "CFAPIKEY" not in os.environ:
        sys.exit("the mods are missing: put an API key of CurseForge into the variable CFAPIKEY, or use --mods")
    python("harness/fetch_mods.py", str(HOME / "pack-src/manifest.json"), str(wanted))
    if len(list(wanted.glob("*.jar"))) < MODS:
        sys.exit("some mods are still missing, see above; start again when they are in " + str(wanted))


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--accept-eula", action="store_true")
    a.add_argument("--mods", type=pathlib.Path)
    a.add_argument("--lane", default="dj2")
    a = a.parse_args()
    if not pathlib.Path(JAVA).exists():
        sys.exit(f"Java 8 is missing: {JAVA}")
    SERVER.mkdir(parents=True, exist_ok=True)
    if not (SERVER / "eula.txt").exists() and not a.accept_eula:
        sys.exit("read https://aka.ms/MinecraftEULA and say --accept-eula")
    pack_files()
    forge()
    mods(a.mods)
    (SERVER / "eula.txt").write_text("eula=true\n")
    if not (SERVER / "CLASSLOADER_TEMP").exists():
        python("harness/export_game.py", PACK)
    python("harness/quest_dump.py", PACK)
    if not (ROOT / "lanes" / a.lane).exists():
        python("harness/lane.py", a.lane, PACK)
    run("sh", "mod/build.sh", a.lane)
    if not (SERVER / json.loads((ROOT / "packs" / PACK / "pack.json").read_text())["base_world"]).exists():
        python("harness/make_base_world.py", a.lane)
    python("harness/export_jei.py", a.lane)
    python("harness/fetch_packages.py", *json.loads((ROOT / "packs" / PACK / "pack.json").read_text())["packages"])
    print("ready:", SERVER)


if __name__ == "__main__":
    main()
