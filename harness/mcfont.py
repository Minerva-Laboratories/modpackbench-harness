"""The letters of the game as a TrueType font for the page, made from the picture textures/font/ascii.png of the installed game.

    python3 harness/mcfont.py OUT.ttf [PICTURE or JAR]

The letters belong to Mojang, so the font is made on the computer that shows the page and stays in results/. One pixel of the game is 1/8 of the
size: at 8, 16 or 24 px every edge falls on a pixel. Letters that the picture does not have come from the next font of the page.
"""
import io
import json
import pathlib
import struct
import sys
import zipfile

from PIL import Image

PICTURE = "assets/minecraft/textures/font/ascii.png"
FAMILY = "Minecraft Game"
PIXEL = 128  # units of the font for one pixel of the game; the letters are 8 high, 7 of them above the line
# The 256 places of the picture, as in FontRenderer of the game. \0 has no letter.
LETTERS = (
    "ÀÁÂÈÊËÍÓÔÕÚßãõğİıŒœŞşŴŵžȇ\0\0\0\0\0\0\0 !\"#$%&'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_`abcdefghijklmnopqrstuvwxyz{|}~\0"
    "ÇüéâäàåçêëèïîìÄÅÉæÆôöòûùÿÖÜø£Ø×ƒáíóúñÑªº¿®¬½¼¡«»░▒▓│┤╡╢╖╕╣║╗╝╜╛┐└┴┬├─┼╞╟╚╔╩╦╠═╬╧╨╤╥╙╘╒╓╫╪┘┌█▄▌▐▀αβΓπΣσμτΦΘΩδ∞∅∈∩≡±≥≤⌠⌡÷≈°∙·√ⁿ²■\0")


def picture(source):
    """The picture in a file, a jar or a resource pack in a folder."""
    source = pathlib.Path(source)
    if source.is_dir():
        source = source / PICTURE
    if zipfile.is_zipfile(source):
        with zipfile.ZipFile(source) as z:
            return Image.open(io.BytesIO(z.read(PICTURE))).convert("RGBA")
    return Image.open(source).convert("RGBA")


def find(game):
    """Where the client in this folder has its letters: in a resource pack that is switched on, or in the jar of the game. None without any."""
    game, packs = pathlib.Path(game), []
    try:
        line = next(x for x in (game / "options.txt").read_text(encoding="utf-8").splitlines() if x.startswith("resourcePacks:"))
        packs = [game / "resourcepacks" / name for name in json.loads(line.partition(":")[2])]
    except (OSError, StopIteration, ValueError):
        pass
    for pack in reversed(packs):  # the last one is on top
        try:
            if pack.is_dir() and (pack / PICTURE).exists() or zipfile.is_zipfile(pack) and PICTURE in zipfile.ZipFile(pack).namelist():
                return pack
        except (OSError, zipfile.BadZipFile):
            pass
    return jar(game)


def jar(game):
    """The jar of the game that the client in this folder runs with, or None."""
    game = pathlib.Path(game)
    return next(iter(game.parents[2].glob("libraries/com/mojang/minecraft/1.12.2/*client.jar")), None) if len(game.parents) > 2 else None


def glyphs(image):
    """{letter: (width in pixels of the game, [(x0, y0, x1, y1)] in units)}. Equal runs of pixels below each other are one rectangle."""
    size, alpha = image.width // 16, image.getchannel("A")
    unit, out = 8 * PIXEL // size, {}
    for place, letter in enumerate(LETTERS):
        if letter == "\0" or letter in out:
            continue
        left, top = place % 16 * size, place // 16 * size
        cell = alpha.crop((left, top, left + size, top + size)).tobytes()
        rows, begun, boxes, last = [cell[y * size:(y + 1) * size] for y in range(size)], {}, [], -1
        for y, row in enumerate([*rows, bytes(size)]):
            runs, x = {}, 0
            while x < size:
                begin = x
                while x < size and row[x]:
                    x += 1
                if x > begin:
                    runs[begin, x] = begun.pop((begin, x), y)
                    last = max(last, x - 1)
                x += 1
            for (x0, x1), y0 in begun.items():
                boxes.append((x0 * unit, 7 * PIXEL - y * unit, x1 * unit, 7 * PIXEL - y0 * unit))
            begun = runs
        out[letter] = 4 if letter == " " else int(0.5 + (last + 1) * 8 / size) + 1, boxes
    out["\u00a0"] = out[" "]
    return out


def outline(boxes):
    """A letter in the glyf table. Every rectangle is a contour with its inside on the right."""
    if not boxes:
        return b""
    points = [p for x0, y0, x1, y1 in boxes for p in ((x0, y0), (x0, y1), (x1, y1), (x1, y0))]
    data = struct.pack(">hhhhh", len(boxes), min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
    data += b"".join(struct.pack(">H", 4 * n + 3) for n in range(len(boxes))) + b"\0\0" + b"\1" * len(points)
    for axis in (0, 1):
        before = 0
        for point in points:
            data += struct.pack(">h", point[axis] - before)
            before = point[axis]
    return data + b"\0" * (-len(data) % 4)


def cmap(codes):
    """The table from letters to glyphs, format 4. CODES are sorted, and the glyphs are in the same order from 1 on."""
    runs = []
    for number, code in enumerate(codes, 1):
        if runs and runs[-1][1] == code - 1:
            runs[-1][1] = code
        else:
            runs.append([code, code, number - code & 0xFFFF])
    runs.append([0xFFFF, 0xFFFF, 1])
    n = len(runs)
    power = n.bit_length() - 1
    body = struct.pack(">HHHH", 2 * n, 2 << power, power, 2 * n - (2 << power))
    body += struct.pack(f">{n}H", *(r[1] for r in runs)) + b"\0\0" + struct.pack(f">{n}H", *(r[0] for r in runs))
    body += struct.pack(f">{n}H", *(r[2] for r in runs)) + bytes(2 * n)
    return struct.pack(">HHHHI", 0, 1, 3, 1, 12) + struct.pack(">HHH", 4, len(body) + 6, 0) + body


def names():
    texts = {1: FAMILY, 2: "Regular", 3: FAMILY + " Regular", 4: FAMILY, 5: "Version 1.0", 6: FAMILY.replace(" ", "")}
    records, data = b"", b""
    for number, text in texts.items():
        raw = text.encode("utf-16-be")
        records += struct.pack(">HHHHHH", 3, 1, 0x409, number, len(raw), len(data))
        data += raw
    return struct.pack(">HHH", 0, len(texts), 6 + len(records)) + records + data


def checksum(data):
    data += b"\0" * (-len(data) % 4)
    return sum(struct.unpack(f">{len(data) // 4}I", data)) & 0xFFFFFFFF


def build(image):
    """The bytes of the font."""
    letters = dict(sorted(glyphs(image).items()))
    missing = 6, [(0, 0, PIXEL, 7 * PIXEL), (4 * PIXEL, 0, 5 * PIXEL, 7 * PIXEL), (PIXEL, 0, 4 * PIXEL, PIXEL), (PIXEL, 6 * PIXEL, 4 * PIXEL, 7 * PIXEL)]
    every = [missing, *letters.values()]
    places, data = [0], b""
    for _, boxes in every:
        data += outline(boxes)
        places.append(len(data))
    widths = [PIXEL * width for width, _ in every]
    lefts = [min((b[0] for b in boxes), default=0) for _, boxes in every]
    full = [b for _, boxes in every for b in boxes]
    x0, y0, x1, y1 = min(b[0] for b in full), min(b[1] for b in full), max(b[2] for b in full), max(b[3] for b in full)
    right = min(w - max(b[2] for b in boxes) for w, (_, boxes) in zip(widths, every) if boxes)
    most, em, up, down = max(len(boxes) for _, boxes in every), 8 * PIXEL, 7 * PIXEL, PIXEL
    codes = [ord(x) for x in letters]
    # "maxp" speaks of one instruction although there is none: FreeType moves the edges of letters in a font that has no instructions at all.
    tables = {
        b"OS/2": struct.pack(">HhHHH10hh10s4I4sHHHhhhHHIIhhHHH", 4, sum(widths) // len(widths), 400, 5, 0, em // 2, em // 2, 0, PIXEL, em // 2, em // 2, 0,
                             em // 2, PIXEL, 3 * PIXEL, 0, bytes(10), 7, 0, 0, 0, b"GAME", 0x40, codes[0], codes[-1], up, -down, 0, up, down, 1, 0,
                             5 * PIXEL, 7 * PIXEL, 0, 32, 1),
        b"cmap": cmap(codes),
        b"glyf": data,
        b"head": struct.pack(">IIIIHHqqhhhhHHhhh", 0x10000, 0x10000, 0, 0x5F0F3CF5, 0b1011, em, 0, 0, x0, y0, x1, y1, 0, 8, 2, 1, 0),
        b"hhea": struct.pack(">IhhhHhhh8hH", 0x10000, up, -down, 0, max(widths), min(lefts), right, x1, 1, 0, 0, 0, 0, 0, 0, 0, len(every)),
        b"hmtx": b"".join(struct.pack(">Hh", *each) for each in zip(widths, lefts)),
        b"loca": struct.pack(f">{len(places)}I", *places),
        b"maxp": struct.pack(">I14H", 0x10000, len(every), 4 * most, most, 0, 0, 2, 0, 0, 0, 0, 0, 1, 0, 0),
        b"name": names(),
        b"post": struct.pack(">IIhhIIIII", 0x30000, 0, -PIXEL, PIXEL, 0, 0, 0, 0, 0),
    }
    count = len(tables)
    power = count.bit_length() - 1
    head, body, spot = struct.pack(">IHHHH", 0x10000, count, 16 << power, power, 16 * count - (16 << power)), b"", 0
    for tag, table in tables.items():
        at = 12 + 16 * count + len(body)
        if tag == b"head":
            spot = at + 8  # the place for the sum of the whole file
        head += tag + struct.pack(">III", checksum(table), at, len(table))
        body += table + b"\0" * (-len(table) % 4)
    out = head + body
    return out[:spot] + struct.pack(">I", 0xB1B0AFBA - checksum(out) & 0xFFFFFFFF) + out[spot + 4:]


def font(source, out):
    """Write the font of this picture, jar or resource pack to OUT and return its path."""
    out = pathlib.Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    half = out.with_name(out.name + ".new")
    half.write_bytes(build(picture(source)))
    half.replace(out)
    return out


def ready(game, out):
    """The font of the client in the folder GAME, made if it is not there yet. None when this computer does not have the letters."""
    out = pathlib.Path(out)
    source = None if out.exists() else find(game)
    return out if out.exists() else source and font(source, out)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    if len(sys.argv) > 2:
        letters = sys.argv[2]
    else:
        from feed import camera
        letters = find(camera.GAME)
    if not letters:
        sys.exit("no picture of the letters on this computer")
    print(font(letters, sys.argv[1]))
