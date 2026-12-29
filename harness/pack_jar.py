"""pack_jar.py BUILD JAR [CLIENT]: put BUILD/classes into JAR.

CLIENT is the folder that mod/build_client.sh makes. With it, the jar also gets the stand-ins for the client, and its manifest tells Forge to
load core/CorePlugin.java, which makes them known, and to open what mod/modbench_at.cfg names.
"""
import pathlib
import sys
import zipfile

MANIFEST = "Manifest-Version: 1.0\n"
CORE = "FMLCorePlugin: modbench.core.CorePlugin\nFMLCorePluginContainsFMLMod: true\nForceLoadAsMod: true\n"
OPEN = pathlib.Path(__file__).resolve().parent.parent / "mod" / "modbench_at.cfg"

build, jar = map(pathlib.Path, sys.argv[1:3])
folders = [(build / "classes", "**/*")]
if client := [pathlib.Path(a) for a in sys.argv[3:]]:
    folders += [(client[0] / "hand", "modbench/**/*"), (client[0] / "made", "fakeclient/**/*")]
made = build / "modbench.jar"
with zipfile.ZipFile(made, "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("META-INF/MANIFEST.MF", MANIFEST + (CORE + f"FMLAT: {OPEN.name}\n" if client else "") + "\n")
    if client:
        z.write(OPEN, f"META-INF/{OPEN.name}")
    for folder, files in folders:
        for file in sorted(folder.glob(files)):
            if file.is_file():
                z.write(file, file.relative_to(folder).as_posix())
jar.write_bytes(made.read_bytes())
print(jar, jar.stat().st_size, "bytes")
