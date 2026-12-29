"""A small server for the map of the live page (harness/site/map.js) without a run: python3 tests/live/fake_map.py [--port 8790] [--seconds 600]

It makes a world of its own: "map", "tile-..." in all types and "claims". Nothing of it comes from a game. With --world FOLDER --run RUN it
shows what harness/worldmap.py has drawn there of a run, and with --skins FOLDER the own world has the pictures of JourneyMap's interface.
Open http://127.0.0.1:8790/?scene=walk (also stand, cave, night, nether). The server ends by itself after SECONDS. With --check it tries the
map in a Chrome without a window and ends.
"""
import argparse
import functools
import http.server
import io
import json
import pathlib
import re
import sys
import threading
import time
import urllib.parse

from PIL import Image, ImageChops, ImageDraw, ImageEnhance

HERE = pathlib.Path(__file__).resolve().parent
SITE = HERE.parent.parent / "harness" / "site"
FONTS = {"font": "Ubuntu[wdth,wght].ttf", "code-font": "UbuntuSansMono[wght].ttf"}
SIDE = 512
BIOMES = [("#8db360", 96), ("#056621", 118), ("#fa9418", 128), ("#0b6659", 146), ("#606060", 170), ("#ffffff", 256)]


def chance(seed, i, j):
    n = (i * 73856093 ^ j * 19349663 ^ seed * 83492791) & 0xFFFFFFFF
    n = (n ^ n >> 13) * 1274126177 & 0xFFFFFFFF
    return (n ^ n >> 16) & 255


@functools.lru_cache(16)
def noise(seed, cell, rx, rz):
    """Soft hills that go on from one tile to the next: random points far apart, and a curve between them."""
    n = SIDE // cell
    small = Image.new("L", (n + 5, n + 5))
    small.putdata([chance(seed, rx * n + i - 2, rz * n + j - 2) for j in range(n + 5) for i in range(n + 5)])
    big = small.resize(((n + 5) * cell, (n + 5) * cell), Image.BICUBIC)
    return big.crop((2 * cell, 2 * cell, 2 * cell + SIDE, 2 * cell + SIDE))


def height(rx, rz, seed=1):
    out = noise(seed, 256, rx, rz)
    for i, cell in enumerate((128, 64, 32, 16)):
        out = Image.blend(out, noise(seed + i + 1, cell, rx, rz), 0.34 - 0.06 * i)
    return out.point([max(0, min(255, round((v - 128) * 2 + 128))) for v in range(256)])


def ramp(image, stops):
    """Colours by height: [(colour, up to which height)]."""
    tables = [[], [], []]
    for v in range(256):
        colour = next(c for c, top in stops if v < top)
        for k in range(3):
            tables[k].append(int(colour[1 + 2 * k:3 + 2 * k], 16))
    return Image.merge("RGB", [image.point(t) for t in tables])


def shade(colour, h, strength):
    slope = ImageChops.subtract(h, ImageChops.offset(h, 1, 1), 1 / strength, 128)
    return ImageChops.overlay(colour, Image.merge("RGB", [slope] * 3))


def seen(rx, rz):
    """Only the chunks near the way of the player are known."""
    small = Image.new("L", (32, 32))
    small.putdata([255 if ((rx * 32 + i) ** 2 + (rz * 32 + j) ** 2) ** 0.5 < 38 + chance(77, (rx * 32 + i) // 5, (rz * 32 + j) // 5) / 7 else 0 for j in range(32) for i in range(32)])
    return small.resize((SIDE, SIDE), Image.NEAREST)


@functools.lru_cache(64)
def tile(dimension, kind, layer, rx, rz):
    h = height(rx, rz, 1 if dimension == 0 else 60)
    grain = Image.merge("RGB", [noise(9, 2, rx, rz).point([116 + v // 11 for v in range(256)])] * 3)
    known = seen(rx, rz)
    if kind == "cave":
        a, b = noise(200 + layer, 64, rx, rz), noise(300 + layer, 32, rx, rz)
        way = Image.blend(a, b, 0.35).point([255 if abs(v - 128) < (30 if dimension else 13) else 0 for v in range(256)])
        floor = ramp(noise(30 + layer, 16, rx, rz), [("#4a4a4c", 90), ("#6b6b6d", 170), ("#7d7468", 215), ("#c8b04a", 220), ("#646468", 256)] if not dimension else [("#5e1f1c", 120), ("#7a2b26", 180), ("#e06a10", 256)])
        out = shade(floor, b, 3)
        roof = h.point([255 if 40 + v // 3 >= 16 * layer else 0 for v in range(256)])  # a slice is empty only above the land
        out.paste("#17171a", mask=ImageChops.invert(way))
        known = ImageChops.darker(seen(rx, rz), Image.new("L", out.size, 255) if dimension else roof)
    elif kind == "topo":
        step = h.point([v // 10 * 10 for v in range(256)])
        out = ramp(step, [("#1a4a80", 60), ("#2f6fae", 100), ("#5a9a4a", 120), ("#8db35a", 140), ("#d8c46a", 160), ("#c98b45", 185), ("#a05a38", 210), ("#f0f0f0", 256)])
        line = ImageChops.difference(step, ImageChops.offset(step, 1, 0)).point([0 if v == 0 else 255 for v in range(256)])
        out.paste("#00000090", mask=line.point([v // 2 for v in range(256)]))
    elif kind == "biome":
        out = ramp(noise(5, 128, rx, rz), BIOMES)
    else:
        out = ramp(h, [("#2b46a8", 84), ("#3654c0", 100), ("#d9cf98", 107), ("#6aa03c", 165), ("#7f7f7f", 200), ("#8c8c8c", 215), ("#f4f7f7", 256)])
        trees = ImageChops.darker(noise(12, 8, rx, rz).point([255 if v > 128 else 0 for v in range(256)]), noise(11, 64, rx, rz).point([255 if v > 126 else 0 for v in range(256)]))
        out.paste("#2f5a1e", mask=ImageChops.darker(trees, h.point([255 if 107 <= v < 185 else 0 for v in range(256)])))
        out = shade(ImageChops.overlay(out, grain), h, 6)
        if (rx, rz) == (0, 0):
            pen = ImageDraw.Draw(out)
            for x, z, w, d, c in ((20, 16, 26, 18, "#9b7a4a"), (52, 20, 10, 10, "#b8b8b8"), (24, 40, 14, 9, "#8a4a3a"), (48, 38, 18, 3, "#707070")):
                pen.rectangle((x, z, x + w, z + d), fill=c, outline="#4a3a26")
        if kind == "night":
            out = ImageEnhance.Brightness(ImageChops.multiply(out, Image.new("RGB", out.size, "#5a68b0"))).enhance(0.55)
            if (rx, rz) == (0, 0):
                light = Image.new("L", out.size)
                for r in range(26, 0, -1):
                    ImageDraw.Draw(light).ellipse((44 - r, 30 - r, 44 + r, 30 + r), fill=round(180 * (1 - r / 26)))
                out = ImageChops.add(out, Image.merge("RGB", [light, light.point([v * 3 // 4 for v in range(256)]), light.point([v // 3 for v in range(256)])]))
    out.putalpha(known)
    return out


def png(image):
    out = io.BytesIO()
    image.save(out, "PNG", compress_level=1)
    return out.getvalue()


def own_map():
    near = [[x, z, 1] for x in range(-3, 3) for z in range(-3, 3)]
    layers = list(range(5))
    places = [("Home", 40, 66, 30, 0, "home"), ("Iron mine", -210, 34, 96, 0, "waypoint"), ("Thaumcraft tower with a very long name", 320, 71, -140, 0, "waypoint"), ("Village", 88, 65, -310, 0, "waypoint"),
              ("Farm", 95, 64, 72, 0, "waypoint"), ("Nether portal", 12, 64, -44, 0, "waypoint"), ("Lake", -120, 62, -60, 0, "waypoint"), ("Fortress", -40, 60, 88, -1, "waypoint")]
    deaths = [(-180, 30, 80), (60, 70, -20), (61, 70, -24), (240, 68, 200), (-300, 63, -220)]
    return {"version": 1, "waypoints": [{"name": n, "x": x, "y": y, "z": z, "dimension": d, "kind": k, "at": time.time() - 9000} for n, x, y, z, d, k in places]
            + [{"name": "Death", "x": x, "y": y, "z": z, "dimension": 0, "kind": "death", "at": time.time() - 3600 * (i + 1)} for i, (x, y, z) in enumerate(deaths)],
            "dimensions": [{"id": 0, "name": "Overworld", "types": ["day", "night", "topo", "biome", "cave"], "layers": layers, "bounds": [-800, -800, 800, 800],
                            "tiles": {**{k: near for k in ("day", "night", "topo", "biome")}, "cave": {str(n): near for n in layers}}},
                           {"id": -1, "name": "Nether", "types": ["cave", "biome"], "layers": [2, 3, 4], "bounds": [-512, -512, 512, 512],
                            "tiles": {"biome": near, "cave": {str(n): near for n in (2, 3, 4)}}}],
            "claims": [{"dimension": 0, "cx": x, "cz": z, "loaded": 1 <= x <= 3 and 1 <= z <= 2} for x in range(0, 6) for z in range(0, 5) if (x, z) not in ((5, 4), (0, 0))]}


def drawn(run, folder):
    """The answers of the real server part, without its worker."""
    sys.path.insert(0, str(SITE.parent))
    from worldmap import WorldMap
    return WorldMap(run or folder, folder)


class Handler(http.server.BaseHTTPRequestHandler):
    world = skins = font = None
    slow = 0.0
    asked = []

    def do_GET(self):
        path = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path).lstrip("/")
        self.asked.append(path)
        if path == "":
            return self.give((HERE / "fake_map.html").read_bytes(), "text/html; charset=utf-8")
        if self.world and (found := self.world.answer(path)):
            return self.give(found[1], found[2], path != "map")
        if path == "map":
            world = own_map()
            if self.skins:
                world["skins"] = sorted(p.stem for p in self.skins.glob("*.png"))
            return self.give(json.dumps(world).encode(), "application/json")
        found = re.fullmatch(r"tile-(-?\d+)-([a-z]+)-(\d+)-(-?\d+)-(-?\d+)", path)
        if found:
            time.sleep(self.slow)
            dimension, kind, layer, rx, rz = int(found[1]), found[2], int(found[3]), int(found[4]), int(found[5])
            return self.give(png(tile(dimension, kind, layer, rx, rz)), "image/png", True)
        if self.skins and re.fullmatch(r"skin-[\w-]+", path):
            return self.file(self.skins / (path[5:] + ".png"), "image/png")
        if path == "mc-font" and self.font:
            return self.file(self.font, "font/ttf")
        if path in FONTS:
            return self.file(pathlib.Path("/usr/share/fonts/truetype/ubuntu") / FONTS[path], "font/ttf")
        if re.fullmatch(r"[a-z]+\.(js|css)", path):
            return self.file(SITE / path, "text/javascript; charset=utf-8" if path.endswith("js") else "text/css; charset=utf-8")
        self.send_error(404)

    def file(self, path, kind):
        try:
            self.give(path.read_bytes(), kind, kind == "image/png")
        except OSError:
            self.send_error(404)

    def give(self, data, kind, ever=False):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "private, max-age=31536000, immutable" if ever else "no-store")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        pass


def serve(port=0, seconds=600, world=None, skins=None, slow=0.0, font=None):
    """The server, already running in a thread that ends after SECONDS."""
    handler = type("Mine", (Handler,), {"world": world, "skins": skins, "slow": slow, "font": font, "asked": []})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    end = threading.Timer(seconds, server.shutdown)
    end.daemon = True
    end.start()
    return server


def check():
    """What a viewer does with the map, in a real browser."""
    sys.path.insert(0, str(SITE.parent / "viewer"))
    from chrome import Chrome
    server, good = serve(0, 90), True

    def same(what, got, wanted):
        nonlocal good
        good &= got == wanted
        print("ok  " if got == wanted else "BAD ", what, "" if got == wanted else f"{got!r}, not {wanted!r}", flush=True)
    with Chrome(HERE / "fake_map.html") as page:
        def until(script, seconds=15):
            end = time.time() + seconds
            while not page.run(f"Boolean({script})"):
                if time.time() > end:
                    return False
                time.sleep(0.1)
            return True

        def key(name):
            page.call("Input.dispatchKeyEvent", type="keyDown", key=name, windowsVirtualKeyCode=27 if name == "Escape" else 0)
            time.sleep(0.5)
        try:
            page.call("Page.navigate", url=f"http://127.0.0.1:{server.server_address[1]}/?scene=stand")
            same("the small map is there", until("window.map && !mini.hidden && mini.dataset.kind === 'day'"), True)
            same("half way between two points", page.run("placeAt([[0, 0, 60, 0, 350], [0.1, 1, 60, 0, 10]], 0.05)"), {"x": 0.5, "y": 60, "z": 0, "yaw": 360})
            same("nobody walks through a portal", page.run("placeAt([[0, 0, 60, 0, 0], [0.1, 900, 60, 0, 0]], 0.09).x"), 0)
            same("the time", page.run("clocks(8500, 12)"), ["Day 12, 14:30", "daytime"])
            page.run("put({y: 30})")
            same("caves below ground", until("mini.dataset.kind === 'cave 1'"), True)
            page.run("put({y: 66})")
            same("and day above it", until("mini.dataset.kind === 'day'"), True)
            page.run("before.focus(); map.open()")
            same("it opens at the player", until("full.open && full.querySelector('.jm-status').innerText.startsWith('Player')"), True)
            key("ArrowLeft")
            where = "full.querySelector('.jm-status').innerText.split('\\n')[0]"
            page.call("Input.dispatchMouseEvent", type="mouseMoved", x=900, y=500)
            time.sleep(0.3)
            old = page.run(where)
            page.call("Input.dispatchMouseEvent", type="mouseWheel", x=900, y=500, deltaX=0, deltaY=-200)
            time.sleep(1)
            page.call("Input.dispatchMouseEvent", type="mouseMoved", x=900, y=500)
            time.sleep(0.3)
            same("the wheel keeps the block under the pointer", page.run(where), old)
            key("5")
            same("caves by a key", page.run("full.querySelector('[data-type=cave]').getAttribute('aria-pressed') + full.querySelector('.jm-depth').hidden"), "truefalse")
            key("Escape")
            same("Esc closes it and gives the focus back", page.run("[full.open, document.activeElement.id]"), [False, "before"])
            same("nothing went wrong in the page", [e for e in page.events if "exceptionDetails" in e], [])
        finally:
            server.shutdown()
    return good


if __name__ == "__main__":
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--port", type=int, default=8790)
    ask.add_argument("--seconds", type=float, default=600)
    ask.add_argument("--world", type=pathlib.Path)
    ask.add_argument("--run", type=pathlib.Path)
    ask.add_argument("--skins", type=pathlib.Path)
    ask.add_argument("--font", type=pathlib.Path, help="what harness/mcfont.py has made")
    ask.add_argument("--slow", type=float, default=0.0, help="seconds that each tile takes")
    ask.add_argument("--check", action="store_true")
    args = ask.parse_args()
    if args.check:
        sys.exit(0 if check() else 1)
    server = serve(args.port, args.seconds, drawn(args.run, args.world) if args.world else None, args.skins, args.slow, args.font)
    print(f"http://127.0.0.1:{server.server_address[1]}/", flush=True)
    time.sleep(args.seconds)
