"""export_game.py PACK: the classes of the game as Forge loads them, into CLASSLOADER_TEMP of the pack's main server folder.

They are the compile-time classpath of mod/build.sh (readable class names, SRG members). Forge loads them without starting a server, so
this needs neither our mod nor the mods of the pack, unlike dump_classes.py. They contain game code: never publish them.
"""
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

from pack import ROOT, Pack

JAVA = "/usr/lib/jvm/java-8-openjdk-amd64/bin/java"
# The compiler module of Java 21 for Java 8, as in mod/build.sh: a computer that only has the runtime of Java 8 has no javac.
JAVAC = ["/usr/lib/jvm/java-21-openjdk-amd64/bin/java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-nowarn", "-proc:none", "-source", "8", "-target", "8",
         "-bootclasspath", "/usr/lib/jvm/java-8-openjdk-amd64/jre/lib/rt.jar"]


def main(name):
    pack = Pack(name)
    target = pack.server / "CLASSLOADER_TEMP"
    if target.exists():
        raise SystemExit(f"{target} is there already")
    jars = [pack.server / pack.forge, pack.server / "minecraft_server.1.12.2.jar", *sorted((pack.server / "libraries").rglob("*.jar"))]
    path = ":".join(str(j.resolve()) for j in jars)
    with tempfile.TemporaryDirectory(prefix="modbench-export-") as work:
        work = pathlib.Path(work)
        (work / "classes").mkdir()
        subprocess.run([*JAVAC, "-cp", path, "-d", work / "classes",
                        *(ROOT / "mod" / "export").rglob("*.java")], check=True, stderr=subprocess.DEVNULL)
        run = subprocess.run([JAVA, "-Xmx2G", "-Dlegacy.debugClassLoading=true", "-Dlegacy.debugClassLoadingSave=true",
                              f"-Dmodbench.jars={jars[1].resolve()}:{jars[0].resolve()}", "-cp", f"{work / 'classes'}:{path}",
                              "net.minecraft.launchwrapper.Launch", "--tweakClass", "modbench.export.ExportTweaker"],
                             cwd=work, capture_output=True, text=True, timeout=600)
        told = re.search(r"\[modbench\] exported (\d+) classes, (\d+) failed (.*)", run.stdout + run.stderr)
        if not told or int(told[2]):
            raise SystemExit(told[0][:3000] if told else (run.stdout + run.stderr)[-3000:])
        shutil.move(work / "CLASSLOADER_TEMP", target)
    print(told[0], target)


if __name__ == "__main__":
    main(sys.argv[1])
