"""merge_sources.py SERVER FORGE HAND OUT [OVERLAY]: list the Java files of a build in OUT/sources.txt.

SERVER is the main server folder of the pack and FORGE its Forge jar, both from harness/pack.py. HAND has the compiled classes of mod/fake/src, next to those of the game (mod/build_client.sh).
A file in OVERLAY replaces the one with the same path in mod/src, so a lane can try changes that others do not see.
Files for a mod that the pack does not have are left out: parts, adapters and windows by the tables in Parts.java, Adapters.java and WindowParts.java, others by NEEDS.
It also writes OUT/classpath.txt with the exported game classes and every mod jar: javac does not expand "mods/*" here.
Classes of sources that no longer exist stay in OUT/classes: use a new lane after removing a class.
"""
import pathlib
import re
import sys
import zipfile

# Files outside the tables that name classes of a mod.
MACHINES = "org.dave.compactmachines3.tile.TileEntityMachine"
NEEDS = {"modbench/Referee.java": MACHINES, "modbench/Room.java": MACHINES, "modbench/Recipes.java": MACHINES,
         "modbench/play/RecipeIndex.java": "nc.config.NCConfig"}  # not split yet

main, forge, hand, out = pathlib.Path(sys.argv[1]), sys.argv[2], pathlib.Path(sys.argv[3]), pathlib.Path(sys.argv[4])
files = {}
for root in ["mod/src", *sys.argv[5:]]:
    root = pathlib.Path(root)
    files.update({f.relative_to(root): f for f in root.rglob("*.java")})
jars = [hand, hand.parent / "game", main / "CLASSLOADER_TEMP", main / forge, main / "minecraft_server.1.12.2.jar"]
mods = sorted(j for j in (main / "mods").rglob("*.jar") if not j.name.startswith("modbench"))
jars += mods + sorted((main / "libraries").rglob("*.jar"))

needs = {pathlib.Path(f): mod for f, mod in NEEDS.items()}
for table, folder in (("modbench/play/Parts.java", "modbench/play"), ("modbench/play/adapters/Adapters.java", "modbench/play/adapters"),
                      ("modbench/play/windows/WindowParts.java", "modbench/play/windows")):
    text = files[pathlib.Path(table)].read_text(encoding="utf-8")
    needs |= {pathlib.Path(folder) / f"{name}.java": mod for name, mod in re.findall(r'\{"(\w+)", "([\w.]+)"\}', text)}
there = {f.with_suffix("").as_posix().replace("/", ".") for f in files}
for jar in mods:
    with zipfile.ZipFile(jar) as z:
        there |= {n[:-6].replace("/", ".") for n in z.namelist() if n.endswith(".class")} & set(needs.values())
left_out = sorted(f for f, mod in needs.items() if mod not in there)
for f in left_out:
    files.pop(f, None)

(out / "classes").mkdir(parents=True, exist_ok=True)
(out / "sources.txt").write_text("".join(f'"{f.resolve()}"\n' for f in sorted(files.values())))
# mod/stubs has interfaces of absent mods that classes of the pack name. The compiler reads them and writes nothing for them.
(out / "classpath.txt").write_text('-cp "' + ":".join(str(j.resolve()) for j in jars) + '"\n-sourcepath "' + str(pathlib.Path("mod/stubs").resolve()) + '"\n-implicit:none\n')
if left_out:
    print("left out, the pack does not have the mod:", ", ".join(f.stem for f in left_out))
