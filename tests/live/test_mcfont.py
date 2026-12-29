"""The font made from the letters of the game: python3 tests/live/test_mcfont.py

Works with a picture of its own. With an installed game it also compares the real letters, and with a Chrome it loads the font there.
"""
import io
import pathlib
import random
import struct
import sys
import tempfile
import unittest

from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "harness"), str(ROOT / "harness" / "viewer")]
import mcfont  # noqa: E402

TEXT = "0123456789 Health: 20 (x, y)"
GAME = pathlib.Path.home() / ".var/app/org.prismlauncher.PrismLauncher/data/PrismLauncher/instances/Divine Journey 2 Replay/minecraft"


def made_up(size=8):
    """A picture with other shapes, in the same places as that of the game."""
    dice, image = random.Random(7), Image.new("RGBA", (16 * size, 16 * size))
    for place, letter in enumerate(mcfont.LETTERS):
        if letter not in "\0 ":
            for _ in range(20):
                x, y = dice.randrange(size - size // 8), dice.randrange(size)
                image.putpixel((place % 16 * size + x, place // 16 * size + y), (255, 255, 255, 255))
    return image


def drawn(image, text, scale):
    """The text as the game draws it from the picture."""
    size, x = image.width // 16, 0
    widths = [mcfont.glyphs(image)[c][0] for c in text]
    out = Image.new("L", (sum(widths) * scale, 8 * scale))
    for letter, width in zip(text, widths):
        place = mcfont.LETTERS.index(letter)
        cell = image.getchannel("A").crop((place % 16 * size, place // 16 * size, place % 16 * size + size, place // 16 * size + size))
        out.paste(255, (x * scale, 0), cell.point(lambda a: 255 if a else 0).resize((8 * scale, 8 * scale), Image.NEAREST))
        x += width
    return out


class Letters(unittest.TestCase):
    def check(self, image, text, scales=(1, 2, 4)):
        data = mcfont.build(image)
        self.assertEqual(mcfont.checksum(data), 0xB1B0AFBA)
        for scale in scales:
            face = ImageFont.truetype(io.BytesIO(data), 8 * scale)
            self.assertEqual(face.getname(), ("Minecraft Game", "Regular"))
            self.assertEqual(face.getmetrics(), (7 * scale, scale))
            wanted = drawn(image, text, scale)
            self.assertEqual(face.getlength(text), wanted.width)
            found = Image.new("L", wanted.size)
            ImageDraw.Draw(found).text((0, 0), text, 255, face, anchor="la")
            self.assertEqual(found.tobytes(), wanted.tobytes(), f"other pixels at {8 * scale} px")

    def test_every_letter(self):
        self.assertEqual(len(mcfont.LETTERS), 256)
        text = "".join(dict.fromkeys(mcfont.LETTERS.replace("\0", "")))
        self.check(made_up(), text)
        self.check(made_up(16), text, (2, 4))  # a resource pack with finer letters: at 8 px they have no pixels of their own

    def test_widths_of_the_game(self):
        found = mcfont.glyphs(made_up())
        self.assertEqual((found[" "][0], found["\u00a0"][0]), (4, 4))

    def test_real_letters(self):
        source = mcfont.find(GAME)
        if not source:
            self.skipTest("the game is not installed here")
        image = mcfont.picture(source)
        self.check(image, TEXT)
        self.check(image, "".join(dict.fromkeys(mcfont.LETTERS.replace("\0", ""))))
        widths = {c: width for c, (width, _) in mcfont.glyphs(image).items()}
        self.assertEqual([widths[c] for c in "il.A0 @"], [2, 3, 2, 6, 6, 4, 7])  # as every player of the game knows them

    def test_not_there(self):
        with tempfile.TemporaryDirectory() as name:
            self.assertIsNone(mcfont.find(name))
            self.assertIsNone(mcfont.ready(name, pathlib.Path(name) / "font.ttf"))

    def test_chrome(self):
        """Chrome refuses a font with a small fault, where other programs take it."""
        import base64
        from chrome import Chrome
        source = mcfont.find(GAME)
        image = mcfont.picture(source) if source else made_up()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
            page = pathlib.Path(name) / "page.html"
            page.write_text("<!DOCTYPE html><meta charset=utf-8><body style='margin:0;background:#000'>", encoding="utf-8")
            try:
                browser = Chrome(page, 600, 200, folder=name)
            except SystemExit as e:
                self.skipTest(str(e))
            with browser as chrome:
                code = base64.b64encode(mcfont.build(image)).decode()
                self.assertEqual(chrome.run(f"""(async () => {{
                  const face = new FontFace("Test", Uint8Array.from(atob("{code}"), c => c.charCodeAt(0)));
                  await face.load(); document.fonts.add(face);
                  document.body.innerHTML = '<div style="font:16px/16px Test;color:#fff;white-space:pre">' + {TEXT!r} + '</div>';
                  await document.fonts.ready; await new Promise(ok => requestAnimationFrame(() => requestAnimationFrame(ok)));
                  const range = document.createRange(); range.selectNodeContents(document.body.firstChild);
                  return [face.status, range.getBoundingClientRect().width];
                }})()"""), ["loaded", drawn(image, TEXT, 2).width])
                shot = Image.open(io.BytesIO(chrome.picture())).convert("L")
        wanted = drawn(image, TEXT, 2)
        found = shot.crop((0, 0, *wanted.size))
        differ = sum(abs(a - b) > 60 for a, b in zip(found.tobytes(), wanted.tobytes()))
        self.assertLess(differ, 0.01 * wanted.width * wanted.height)


if __name__ == "__main__":
    unittest.main()
