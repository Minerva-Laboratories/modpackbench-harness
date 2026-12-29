"""sources.py [stage1]: write client/build/sources.txt and classpath.txt for build.sh.

Any pack that is here will do, because the helper mod uses the game, Forge and the Replay Mod only.
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
INSTANCES = pathlib.Path.home() / ".var/app/org.prismlauncher.PrismLauncher/data/PrismLauncher/instances"
GAME = INSTANCES / "Compact Claustrophobia Replay/minecraft"
SERVER = next(s for s in (ROOT / "server-cc/Server 1.3.5.2", ROOT / "server-dj2/server") if s.is_dir())

stage1 = sys.argv[1:] == ["stage1"]
build = ROOT / "client/build"
(build / "classes").mkdir(parents=True, exist_ok=True)
sources = [f for f in sorted((ROOT / "client/src").rglob("*.java")) if not (stage1 and f.name != "BenchFilm.java")]
if stage1:
    sources += (ROOT / "client/stage1").rglob("*.java")
jars = [] if stage1 else [GAME / "CLASSLOADER_TEMP"]
jars += [SERVER / "CLASSLOADER_TEMP", *sorted(SERVER.glob("forge-1.12.2-*.jar")), SERVER / "minecraft_server.1.12.2.jar"]
jars += [] if stage1 else sorted((INSTANCES.parent / "libraries/org/lwjgl/lwjgl/lwjgl").rglob("lwjgl-2*.jar"))[-1:]
jars += [] if stage1 else [j for j in sorted((GAME / "mods").rglob("*.jar")) if not j.name.startswith("benchfilm")]
(build / "sources.txt").write_text("".join(f'"{f}"\n' for f in sources))
(build / "classpath.txt").write_text('-cp "' + ":".join(map(str, jars)) + '"\n')
