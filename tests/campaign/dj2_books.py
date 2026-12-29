"""The manuals of the mods: opens each book of the pack, reads all of it with read_book(), and compares it with the texts in the mod's own files.

A book that opens can still be empty: the Totempedia was, because Totemic fills it only when a client starts. So what counts here is the text, and for
some books how many structures they draw. The part of the mod's texts that must be there is less than all, because some are for things that this pack
switched off, and because a book of research shows only the last stage of an entry.

Not here: the Information Tablet of Draconic Evolution, which loads its pages from the internet, and the Digital Guide of ValkyrieLib, which is empty.
"""
import json
import pathlib
import re
import time
import zipfile

import campaign
from dj2 import ROOT, Refused, Stage, check

HERE = pathlib.Path(__file__).resolve().parent.parent.parent
MODS = ROOT / "server-dj2/server/mods"


def plain(text):
    """Only letters and digits, so that line breaks, colours and signs make no difference."""
    text = re.sub(r"\$\(br2?\)|\$\(li\)|\$\(p\)|<br>|<NP>|\\n|%n|%l", " ", text)
    text = re.sub(r"\$\([^)]*\)|\u00a7.|&[0-9a-fk-or]|<[^>]*>|\{[^}]*\}|\[[^\]]*\]", " ", text)
    return re.sub(r"[^a-z0-9]", "", text.lower())


def jar(name):
    return zipfile.ZipFile(next(MODS.glob(name)))


def lang(name, mod, keys):
    """The longer texts of a language file whose names look like this."""
    z = jar(name)
    file = next(n for n in z.namelist() if n.lower() == f"assets/{mod}/lang/en_us.lang")
    pairs = (line.partition("=")[::2] for line in z.read(file).decode("utf-8", "replace").splitlines())
    return {k: v for k, v in pairs if re.match(keys, k) and len(v) > 80}


def patchouli(name, mod, book):
    out = {}
    z = jar(name)
    for n in z.namelist():
        if not n.startswith(f"assets/{mod}/patchouli_books/{book}/en_us/entries/") or not n.endswith(".json"):
            continue
        try:
            pages = json.loads(z.read(n).decode("utf-8-sig")).get("pages", [])
        except ValueError:
            continue  # the mod's own mistake; the game cannot read it either
        for i, page in enumerate(pages):
            text = page if isinstance(page, str) else str(page.get("text", ""))
            if len(text) > 80:
                out[f"{n.rsplit('/', 1)[1]} {i}"] = text
    return out


def files(name, folder):
    """Every text of 80 letters and more in the JSON files of a folder."""
    out = {}

    def walk(at, value):
        if isinstance(value, dict):
            for k, v in value.items():
                walk(f"{at}/{k}", v)
        elif isinstance(value, list):
            for i, v in enumerate(value):
                walk(f"{at}/{i}", v)
        elif isinstance(value, str) and len(value) > 80:
            out[at] = value

    z = jar(name)
    for n in z.namelist():
        if n.startswith(folder) and n.endswith(".json"):
            walk(n.rsplit("/", 1)[1], json.loads(z.read(n).decode("utf-8-sig")))
    return out


def lines(name, file):
    return {str(i): t for i, t in enumerate(jar(name).read(file).decode("utf-8", "replace").splitlines()) if len(t) > 40 and not t.startswith("{")}


def book(name):
    return 'patchouli:guide_book:0{"patchouli:book":"%s"}' % name


# The item, where its texts are, and which part of them it must show. 0: it only has to open, because it has hardly any text or no list of it.
BOOKS = [
    ("totemic:totempedia:0", lambda: lang("Totemic-*", "totemic", r"totemic\.page\."), 0.9),
    ("immersiveengineering:tool:3", lambda: lang("ImmersiveEngineering-*", "immersiveengineering", r"ie\.manual\.entry\."), 0.75),
    ("roots:roots_guide:0", lambda: patchouli("Roots-*", "roots", "roots_guide"), 0.9),
    (book("bewitchment:book_of_shadows"), lambda: patchouli("bewitchment-*", "bewitchment", "book_of_shadows"), 0.85),
    (book("bewitchment:codex_infernalis"), lambda: patchouli("bewitchment-*", "bewitchment", "codex_infernalis"), 0.9),
    (book("mysticalworld:world_guide"), lambda: patchouli("mysticalworld-*", "mysticalworld", "world_guide"), 0.8),
    (book("alchemistry:alchemistry_book"), lambda: patchouli("alchemistry-*", "alchemistry", "alchemistry_book"), 0.9),
    (book("bigreactors:erguide"), lambda: patchouli("ExtremeReactors-*", "bigreactors", "erguide"), 0.9),
    (book("twilightforest:guide"), lambda: patchouli("twilightforest-*", "twilightforest", "guide"), 0.9),  # opens with advancements
    ("extrautils2:book:0", lambda: files("extrautils2-*", "assets/extrautils2/lang/book/en_us"), 0.8),
    ("lightningcraft:guide:0", lambda: lang("lightningcraft-*", "lightningcraft", r"lightningcraft\.\w+_info"), 0),
    ("botania:lexicon:0", lambda: lang("botania-*", "botania", r"botania\.page\."), 0.6),  # the knowledge of Alfheim and of the relics is not in it
    ("botania:lexicon:0{knowledge.minecraft:1b,knowledge.relic:1b,knowledge.alfheim:1b}", lambda: lang("botania-*", "botania", r"botania\.page\."), 0.8),
    ("tconstruct:book:0", lambda: files("TConstruct-*", "assets/tconstruct/book/en_us/"), 0.8),
    ("evilcraft:origins_of_darkness:0", lambda: lang("EvilCraft-*", "evilcraft", r"info_book\.evilcraft"), 0.8),
    ("integrateddynamics:on_the_dynamics_of_integration:0", lambda: lang("IntegratedDynamics-*", "integrateddynamics", r"info_book\."), 0.8),
    ("actuallyadditions:item_booklet:0", lambda: lang("ActuallyAdditions-*", "actuallyadditions", r"booklet\."), 0.8),
    ("industrialforegoing:book_manual:0", lambda: lang("industrialforegoing-*", "industrialforegoing", r"text\."), 0.6),
    ("extendedcrafting:guide:0", lambda: lang("extendedcrafting-*", "extendedcrafting", r"guide\.entry"), 0.8),
    ("projecte:item.pe_manual:0", lambda: lang("ProjectE-*", "projecte", r"pe\.manual"), 0.75),
    ("rftools:rftools_manual:0", lambda: lines("rftools-*", "assets/rftools/text/manual.txt"), 0.8),
    ("rftools:rftools_shape_manual:0", lambda: lines("rftools-*", "assets/rftools/text/manual_shape.txt"), 0.8),
    ("rftoolsdim:rftoolsdim_manual:0", lambda: lines("rftoolsdim-*", "assets/rftoolsdim/text/manual_dimension.txt"), 0.8),
    ("guideapi:bloodmagic-guide:0", lambda: lang("BloodMagic-*", "bloodmagicguide", r"guide\.bloodmagic\.entry"), 0.8),
    ("abyssalcraft:necronomicon:0", lambda: lang("AbyssalCraft-*", "abyssalcraft", r"necronomicon\.text"), 0.4),  # its chapters open with each new version of the book
    ("abyssalcraft:abyssalnomicon:0", lambda: lang("AbyssalCraft-*", "abyssalcraft", r"necronomicon\.text"), 0.75),
    ("thaumcraft:thaumonomicon:0", lambda: lang("Thaumcraft-*", "thaumcraft", r"research\."), 0.5),
    ("astralsorcery:itemjournal:0", lambda: lang("astralsorcery-*", "astralsorcery", r"astralsorcery\.journal"), 0.95),
    ("agricraft:journal:0", lambda: lang("agricraft-*", "agricraft", r"agricraft_journal\.introduction"), 1),
    ("aether_legacy:lore_book:0", lambda: {}, 0),
    ("hammercore:manual:0", lambda: {}, 0),
]
# How many structures these draw at least.
DRAWN = {"immersiveengineering:tool:3": 20, "roots:roots_guide:0": 30, "astralsorcery:itemjournal:0": 10, "botania:lexicon:0": 3}
# What opens the pages of the books that show only what one has learned.
LEARN = ("thaumcraft research {} all", "astralsorcery research {} all", "astralsorcery progress {} all", "acunlockallknowledge {}", "advancement grant {} everything")
STORE = ROOT / "results/books"
campaign.PICTURES = str(HERE / "packs/divine-journey-2/pictures.json")


def every_book(st: Stage):
    """One line for each book. What it says goes to results/books, to look at; the texts belong to the mods and stay on this computer."""
    g = st.game
    STORE.mkdir(parents=True, exist_ok=True)
    bad, shown = [], set()
    for command in LEARN:
        st.command(command.format(st.name))
    for item, source, part in BOOKS:
        name = ":".join(item.partition("{")[0].split(":")[:2])
        g.close()
        st.command(f"clear {st.name}")
        st.give(item)
        begin = time.time()
        try:
            g.hold(item=name)
            pages = g.read_book()
        except (Refused, RuntimeError) as e:
            print(f"  NO   {item[:70]}: {str(e)[:300]}")
            bad.append(item)
            continue
        text = "\n\n".join(" > ".join(p["path"]) + "\n" + p["text"] for p in pages)
        (STORE / (re.sub(r"\W+", "_", item)[:80] + ".txt")).write_text(text, encoding="utf-8")
        whole, wanted = " ".join(plain(p["text"]) for p in pages), {k: plain(v) for k, v in source().items()}
        wanted = {k: v for k, v in wanted.items() if len(v) > 40}
        there = [k for k, v in wanted.items() if v[:30] in whole or v[-30:] in whole]
        share = len(there) / len(wanted) if wanted else 0
        drawn = [s for p in pages for s in p.get("structures", [])]
        shown |= {x for p in pages for x in p.get("pictures", [])}
        good = share >= part and len(pages) > 0 and len(set(drawn)) >= DRAWN.get(item, 0) and not any("could not be put" in s for s in drawn)
        print(f"  {'ok ' if good else 'BAD'}  {item[:70]}: {len(pages)} pages, {len(text)} letters, {len(there)} of {len(wanted)} texts, {len(set(drawn))} structures, {time.time() - begin:.1f} s")
        if wanted and share < 1:
            print("        missing:", ", ".join(k for k in list(wanted) if k not in there)[:400])
        if not good:
            bad.append(item)
    check(not bad, f"{len(BOOKS)} books, {len(bad)} cannot be read: {bad}")
    # The descriptions of the pictures (packs/divine-journey-2/pictures.json) reach the pages.
    known = set(json.loads((HERE / "packs/divine-journey-2/pictures.json").read_text(encoding="utf-8")).values())
    check(len(known & shown) >= 0.95 * len(known), f"{len(known & shown)} of {len(known)} described pictures are on a page; not seen: {[x[:50] for x in known - shown][:6]}")


def shape(layers):
    """A structure without the names of its letters: each letter becomes the number of its first place."""
    seen = {}
    return tuple(tuple(tuple(0 if c == "." else seen.setdefault(c, len(seen) + 1) for c in row) for row in layer) for layer in layers)


def structures(st: Stage):
    """What the Engineer's Manual draws is the same as in the recipe library, which has it from another part of the mod."""
    g = st.game
    st.command(f"clear {st.name}")
    st.give("immersiveengineering:tool:3")
    g.hold(item="immersiveengineering:tool")
    drawn = set()
    for page in g.read_book():
        for s in page.get("structures", []):
            drawn.add(shape([line.split(": ", 1)[1].split(" / ") for line in s.splitlines() if line.startswith("layer ")]))
    library = json.loads((HERE / "packs/divine-journey-2/generated/multiblocks.json").read_text(encoding="utf-8"))
    mine = {k: shape(v["layers"]) for k, v in library.items() if k.startswith("IE:")}
    there = [k for k, v in mine.items() if v in drawn]
    check(len(there) >= 17, f"{len(there)} of {len(mine)} structures of the library are drawn in the manual, not there: {[k for k in mine if k not in there]}")
    press = next(s for p in g.read_book("metal press") for s in p.get("structures", []))
    check("facing down" in press and press.count("facing") == 2, "the manual says in words which way the piston and the conveyors look")


def nothing_changes(st: Stage):
    """To read is no action in the game: no message of the clicks reaches the server, and the book stays as it was."""
    g = st.game
    st.command(f"clear {st.name}")
    st.give("thaumcraft:thaumonomicon:0", "minecraft:stone:0")
    g.hold(item="thaumcraft:thaumonomicon")
    before = g.inventory()
    g.read_book()
    check(g.inventory() == before, "reading a book leaves everything as it was")
    check(g.status()["window"] is None, "no window is left open")
    g.hold(item="minecraft:stone")
    try:
        g.read_book()
        check(False, "a stone is no book")
    except Refused as e:
        check("no book opens" in str(e), f"a stone is no book: {e}")
    found = None
    st.give("totemic:totempedia:0")
    g.hold(item="totemic:totempedia")
    found = g.read_book("flute")
    check(0 < len(found) < len(g.read_book()) and all("flute" in json.dumps(p).lower() for p in found), f"{len(found)} pages of the Totempedia with this word")


ALL = [every_book, structures, nothing_changes]
