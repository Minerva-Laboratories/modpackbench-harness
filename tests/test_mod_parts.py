"""Static checks of the mod's sources: which files may name classes of mods that a pack may lack. Needs no game.

    python3 tests/test_mod_parts.py

A class that is missing ends the code that names it, so the core of the campaign must not name any, nor call a part or an adapter
directly. See play/Parts.java.
"""
import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SOURCES = ROOT / "mod" / "src" / "modbench"
PLAY = SOURCES / "play"
# Packages that are always there: Java, the game, Forge, its libraries and our own code.
ALWAYS = ("java.", "javax.", "com.sun.", "net.minecraft.", "net.minecraftforge.", "com.google.", "com.mojang.", "io.netty.",
          "org.apache.", "org.objectweb.asm.", "sun.misc.", "it.unimi.dsi.fastutil.", "modbench.")
# The stand-in for the client (mod/fake) is only there for a pack with "client" in pack.json. Parts.java loads these files only then; Tips.java asks first.
CLIENT = ("net.minecraft.client.", "org.lwjgl.", "modbench.core.ClientSide")
ON_CLIENT = {"Screens", "ModKeys", "Displays", "ClientStart", "JeiIndex", "Overlay", "Tips", "TipEvents", "Attunement", "Reader", "Drawings", "Research"}
# RecipeIndex is not split yet. The others belong to the old track, which needs Compact Machines.
NOT_SPLIT = {"RecipeIndex", "Room", "Referee", "Recipes"}
# What a part or an adapter needs besides the packages of the class in its table: libraries that come with that mod.
WITH = {"Quests": ("bq_standard.",), "PackTips": ("stanhebben.zenscript.",), "Squeezers": ("org.cyclops.",), "ConduitAdapter": ("com.enderio.",), "BloodAltar": ("bloodmagic.",), "Discoveries": ("micdoodle8.",), "Computers": ("scala.",)}
# Parts that call the adapter of the same mod, and two helpers of Screens.
PAIRS = {("Computers", "ComputerAdapter"), ("Displays", "Screens"), ("Reader", "Screens")}
NAME = re.compile(r"\b((?:[a-z_][a-z0-9_]*\.){2,}[A-Z]\w*)")
IMPORT = re.compile(r"^import (?:static )?([\w.$]+(?:\.\*)?);", re.M)


def code(text):
    """Without comments and texts."""
    return re.sub(r'/\*.*?\*/|//[^\n]*|"(?:\\.|[^"\\])*"', "", text, flags=re.S)


def foreign(text):
    text = code(text)
    return {n for n in [*NAME.findall(text), *IMPORT.findall(text)] if not n.startswith(ALWAYS) or n.startswith(CLIENT)}


def table(file):
    """{class of ours: class of the mod} from the table KNOWN of a file."""
    text = file.read_text(encoding="utf-8")
    return dict(re.findall(r'\{"(\w+)", "([\w.]+)"\}', text[text.index("KNOWN"):]))


PARTS, ADAPTERS = table(PLAY / "Parts.java"), table(PLAY / "adapters" / "Adapters.java")
WINDOWS = table(PLAY / "windows" / "WindowParts.java")
KNOWN = {**PARTS, **ADAPTERS, **WINDOWS}


def packages(name):
    """The packages that a part or an adapter may use."""
    parts = KNOWN[name].split(".")
    root = parts[:2] if parts[0] in ("com", "org", "net", "xyz", "li", "fi") else parts[:1]
    return ".".join(root) + ".", *WITH.get(name, ())


def faults(name, text):
    """What the file NAME.java may not name."""
    if name in NOT_SPLIT:
        return set()
    allowed = (packages(name) if name in KNOWN else ()) + (CLIENT if name in ON_CLIENT else ())
    found = {n for n in foreign(text) if not n.startswith(allowed)}
    words = set(re.findall(r"\w+", code(text)))
    return found | {other for other in KNOWN if other in words and other != name and (name, other) not in PAIRS}


class ModPartsTest(unittest.TestCase):
    def test_every_file_names_only_what_it_may(self):
        found = {f.name: faults(f.stem, f.read_text(encoding="utf-8")) for f in SOURCES.rglob("*.java")}
        self.assertGreater(len(found), 50)
        self.assertEqual({name: sorted(x) for name, x in found.items() if x}, {})

    def test_the_check_finds_each_kind_of_fault(self):
        for name, line, wanted in (
                ("Look", "import nc.radiation.RadiationHelper;", "nc.radiation.RadiationHelper"),
                ("Look", "import nc.radiation.*;", "nc.radiation.*"),
                ("Look", "import nc.Global;", "nc.Global"),
                ("Campaign", "li.cil.oc.Settings.get();", "li.cil.oc.Settings"),
                ("Bot", "modbench.play.adapters.NuclearAdapter.hud(p, o);", "NuclearAdapter"),
                ("Windows", "accepts = Storage.mark(s);", "Storage"),
                ("ModularMachineryAdapter", "NuclearAdapter.text(key);", "NuclearAdapter"),
                ("ThermalAdapter", "import nc.radiation.RadiationHelper;", "nc.radiation.RadiationHelper"),
                ("ModBench", "import org.dave.compactmachines3.tile.TileEntityMachine;", "org.dave.compactmachines3.tile.TileEntityMachine")):
            self.assertIn(wanted, faults(name, line), line)
        self.assertEqual(faults("Look", '// Storage\nString s = "nc.radiation.RadiationHelper"; import java.util.List;'), set())

    def test_every_part_is_listed(self):
        """A part or an adapter that is missing in its table would never be loaded."""
        for folder, base, known in ((PLAY, "Part", PARTS), (PLAY / "adapters", "Adapter", ADAPTERS), (PLAY / "windows", "WindowPart", WINDOWS)):
            made = {f.stem for f in folder.glob("*.java") if re.search(rf"class \w+ implements {base}\b", f.read_text(encoding="utf-8"))}
            self.assertEqual(made, set(known))

    def test_the_looked_for_class_is_used(self):
        """The class that shows that a mod is there must be one that the file itself needs, or it could load without it."""
        for folder, known in ((PLAY, PARTS), (PLAY / "adapters", ADAPTERS), (PLAY / "windows", WINDOWS)):
            for name, wanted in known.items():
                if wanted.startswith("modbench."):
                    self.assertTrue((ROOT / "mod/src" / (wanted.replace(".", "/") + ".java")).exists())
                else:
                    self.assertRegex((folder / f"{name}.java").read_text(encoding="utf-8"), rf"\b{re.escape(wanted)}\b")

    def test_rules_of_the_packs(self):
        """game.json has exactly what Rules.java reads."""
        wanted = set(re.findall(r'(?:get|texts|getAsJsonArray)\((?:o, )?"(\w+)"\)', (PLAY / "Rules.java").read_text(encoding="utf-8")))
        files = list((ROOT / "packs").glob("*/game.json"))
        self.assertTrue(files)
        for file in files:
            rules = json.loads(file.read_text(encoding="utf-8"))
            self.assertEqual(set(rules), wanted)
            re.compile(rules["commands"])


if __name__ == "__main__":
    unittest.main()
