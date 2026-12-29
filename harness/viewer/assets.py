"""How blocks and items look in the viewer: textures and models from the mod jars, hand-made ones for the vanilla game.

The jars hold the assets of the mods but not those of Minecraft itself, which only come with a client. A block becomes a list of
quads. A model that cannot be read (OBJ files, models made by code) becomes the block's bounding box with the texture whose name
fits best, or its colour on a map.
"""
import collections
import io
import json
import pathlib
import random
import re
import zipfile
import zlib

from PIL import Image

T = 16
SIDES = ("down", "up", "north", "south", "west", "east")
STEP = {(0, -1, 0): 0, (0, 1, 0): 1, (0, 0, -1): 2, (0, 0, 1): 3, (-1, 0, 0): 4, (1, 0, 0): 5}

# --- Vanilla: colours and patterns by hand ---------------------------------------------------------------------------

DYES = {"white": "e4e7e8", "orange": "e8781a", "magenta": "b845ad", "light_blue": "46a9d6", "yellow": "f0bf2c", "lime": "71b41b",
        "pink": "e98fac", "gray": "46494d", "silver": "92928a", "cyan": "178a93", "purple": "7a2fac", "blue": "383a9f",
        "brown": "74492a", "green": "566f1f", "red": "a42c27", "black": "1b1b20"}
WOODS = {"oak": ("a98653", "6b5231"), "spruce": ("77552f", "3d2714"), "birch": ("c9b87d", "d6d5cb"), "jungle": ("a87857", "57431c"),
         "acacia": ("ad5d34", "68625a"), "dark_oak": ("472d15", "3a2b17")}
LEAVES = {"oak": "4c8a2c", "spruce": "44694a", "birch": "6c8c45", "jungle": "3f9a24", "acacia": "71932b", "dark_oak": "47802a"}
# block: (colour, pattern, second colour)
PLAIN = {
    "stone": ("7f7f7f", "noise"), "grass": ("67a243", "noise"), "dirt": ("86603f", "noise"), "cobblestone": ("7d7d7d", "cobble"),
    "mossy_cobblestone": ("6e7a62", "cobble"), "bedrock": ("565656", "rough"), "sand": ("dbd0a2", "noise"), "gravel": ("857f7d", "rough"),
    "gold_block": ("f6d743", "frame"), "iron_block": ("dcdcdc", "frame"), "diamond_block": ("66dcd6", "frame"), "coal_block": ("171717", "noise"),
    "emerald_block": ("43cf6a", "frame"), "lapis_block": ("2849a5", "frame"), "redstone_block": ("a91c0b", "frame"), "obsidian": ("18121f", "rough"),
    "glowstone": ("d6a45a", "rough"), "netherrack": ("6d3231", "rough"), "soul_sand": ("53402f", "rough"), "clay": ("9fa4b1", "noise"),
    "ice": ("8db4f8", "noise"), "packed_ice": ("9cb8e8", "noise"), "snow": ("f2f9f9", "noise"), "snow_layer": ("f2f9f9", "noise"),
    "sandstone": ("d9cd9c", "bands"), "red_sandstone": ("b1601f", "bands"), "brick_block": ("96604f", "bricks", "a9a29a"),
    "stonebrick": ("7a7a7a", "bricks", "5a5a5a"), "nether_brick": ("2e171b", "bricks", "1c0d10"), "red_nether_brick": ("470709", "bricks", "280305"),
    "end_stone": ("dcdfa0", "rough"), "end_bricks": ("dde3a4", "bricks", "b9bf85"), "quartz_block": ("ece8e2", "noise"), "bookshelf": ("a98653", "books"),
    "crafting_table": ("9a7447", "crafting"), "furnace": ("757575", "furnace"), "lit_furnace": ("757575", "furnace_lit"), "chest": ("a0702a", "chest"),
    "trapped_chest": ("a0702a", "chest"), "ender_chest": ("1f3034", "chest"), "hopper": ("4a4a4c", "noise"), "anvil": ("47474a", "noise"),
    "tnt": ("c23b22", "tnt"), "sponge": ("c5c44c", "cobble"), "melon_block": ("7f9b27", "bands"), "pumpkin": ("c8781b", "bands"),
    "cactus": ("567f2b", "bands"), "hay_block": ("b2941d", "bands"), "sea_lantern": ("b2cfc6", "frame"), "prismarine": ("639d92", "cobble"),
    "noteblock": ("6b4631", "frame"), "jukebox": ("6b4631", "frame"), "dispenser": ("757575", "dispenser"), "dropper": ("757575", "dispenser"),
    "piston": ("8a7a58", "piston"), "sticky_piston": ("7c9a58", "piston"), "piston_head": ("a98653", "planks"), "observer": ("5f5f5f", "furnace"),
    "redstone_lamp": ("6b4226", "frame"), "lit_redstone_lamp": ("dba463", "frame"), "slime": ("7bc864", "clear"), "glass": ("d2ecef", "glass"),
    "glass_pane": ("d2ecef", "glass"), "iron_bars": ("9a9a9a", "bars"), "web": ("e8e8e8", "web"), "ladder": ("9b7a48", "ladder"),
    "rail": ("9a8f7a", "rail"), "golden_rail": ("d8a830", "rail"), "detector_rail": ("9a5a4a", "rail"), "activator_rail": ("a03028", "rail"),
    "water": ("3560d8", "water"), "flowing_water": ("3560d8", "water"), "lava": ("e06510", "lava"), "flowing_lava": ("e06510", "lava"),
    "fire": ("f29a1c", "fire"), "torch": ("ffd36b", "torch"), "redstone_torch": ("ff3a1c", "torch"), "unlit_redstone_torch": ("5c1a10", "torch"),
    "mycelium": ("6f6365", "noise"), "farmland": ("5f3f22", "bands"), "grass_path": ("947940", "noise"), "vine": ("3f7a24", "leaves"),
    "waterlily": ("2b7a26", "noise"), "cauldron": ("3c3c3c", "frame"), "brewing_stand": ("7c6a50", "noise"), "enchanting_table": ("4a1a20", "frame"),
    "beacon": ("74ddd7", "frame"), "mob_spawner": ("1e2d38", "bars"), "magma": ("8a3f1c", "rough"), "portal": ("6a22c4", "clear"),
    "end_portal": ("0a1a20", "rough"), "end_portal_frame": ("5b7c60", "frame"), "redstone_wire": ("b01505", "wire"), "tripwire": ("d8d8d8", "wire"),
    "lever": ("7a6a50", "noise"), "bone_block": ("dcd8bf", "bands"), "purpur_block": ("a57ba5", "bricks", "8e648e"), "command_block": ("b2866a", "frame"),
    "hardened_clay": ("975d43", "noise"), "nether_wart_block": ("770c0c", "rough"), "flower_pot": ("7a4234", "noise"), "cake": ("e6dcd2", "noise"),
    "skull": ("c4c4c4", "noise"), "bed": ("a42c27", "noise"), "monster_egg": ("7f7f7f", "noise"), "standing_sign": ("a98653", "planks"),
    "wall_sign": ("a98653", "planks"), "daylight_detector": ("83745e", "frame"), "red_mushroom_block": ("b52321", "noise"),
    "brown_mushroom_block": ("937054", "noise"), "cocoa": ("8a5a24", "noise"), "dragon_egg": ("0d090f", "noise"),
}
ORES = {"coal": "2a2a2a", "iron": "d8af93", "gold": "fcee4b", "diamond": "5decf5", "emerald": "17dd62", "lapis": "2a52c8", "redstone": "e8140c",
        "lit_redstone": "ff3020", "quartz": "ece6dd"}
PLANTS = {"red_flower": "d63a2f", "yellow_flower": "f1e430", "tallgrass": "5f9a3c", "deadbush": "8a6a30", "double_plant": "5f9a3c", "sapling": "4c8a2c",
          "brown_mushroom": "a47c5c", "red_mushroom": "d02a28", "wheat": "c8b04a", "carrots": "4f9a28", "potatoes": "5a9a38", "beetroots": "5a8a38",
          "nether_wart": "9a1c1c", "reeds": "8fc068", "pumpkin_stem": "6fa03a", "melon_stem": "6fa03a"}


def rgb(text):
    return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))


def shade(c, f):
    return tuple(max(0, min(255, round(v * f))) for v in c[:3]) + (255,)


def draw(color, pattern, second=None):
    """A 16 x 16 picture. The same arguments always give the same picture."""
    c = rgb(color) if isinstance(color, str) else color
    d = rgb(second) if isinstance(second, str) else second or shade(c, 0.6)[:3]
    r = random.Random(zlib.crc32(f"{c}{pattern}".encode()))
    out = Image.new("RGBA", (T, T))
    spread = {"rough": 0.3, "cobble": 0.12, "plain": 0.0, "frame": 0.05, "books": 0.05}.get(pattern, 0.09)
    centres = [(r.random() * T, r.random() * T, r.uniform(0.75, 1.15)) for _ in range(11)]
    specks = [(r.randrange(2, 14), r.randrange(2, 14)) for _ in range(6)]
    for y in range(T):
        for x in range(T):
            f = 1 + r.uniform(-spread, spread)
            p = shade(c, f)
            edge = x in (0, 15) or y in (0, 15)
            if pattern == "planks" and y % 4 == 3 or pattern == "bands" and y % 5 == 4:
                p = shade(c, 0.72)
            elif pattern == "planks" and x == (y // 4 * 7 + 3) % 16:
                p = shade(c, 0.78)
            elif pattern == "bricks" and (y % 4 == 3 or x % 8 == (3 if y // 4 % 2 else 7)):
                p = shade(d, f)
            elif pattern == "cobble":
                near = sorted(min(abs(x - a), T - abs(x - a)) ** 2 + min(abs(y - b), T - abs(y - b)) ** 2 for a, b, _ in centres)
                who = min(centres, key=lambda e: min(abs(x - e[0]), T - abs(x - e[0])) ** 2 + min(abs(y - e[1]), T - abs(y - e[1])) ** 2)
                p = shade(c, 0.6 if near[1] - near[0] < 5 else who[2] * f)
            elif pattern == "bark":
                p = shade(c, (0.78 if x % 4 == 0 else 1.05) * f)
            elif pattern == "rings":
                k = max(abs(x - 7.5), abs(y - 7.5))
                p = shade(d, f) if k > 7 else shade(c, 0.82 if int(k) % 2 else 1.0)
            elif pattern == "ore" and any(abs(x - a) + abs(y - b) < 2 for a, b in specks):
                p = shade(d, 1 + r.uniform(-0.1, 0.1))
            elif pattern in ("frame", "chest") and edge:
                p = shade(c, 0.7)
            elif pattern == "chest" and y == 6:
                p = shade(c, 0.45)
            elif pattern == "books" and y % 8 not in (0, 7):
                p = shade(rgb(("8a2f25", "2f5a8a", "3c7a3c", "8a7a2f", "5a3a7a")[(x // 2 * 7 + y // 8) % 5]), 1 if x % 2 else 0.75)
            elif pattern == "crafting_top" and (edge or x in (5, 10) or y in (5, 10)):
                p = shade(c, 0.6)
            elif pattern == "crafting" and (y < 3 or (3 < x < 12 and 5 < y < 12 and (x + y) % 5 == 0)):
                p = shade(c, 0.6)
            elif pattern.startswith("furnace") and 8 <= y < 14 and 3 <= x < 13:
                p = shade(rgb("f08a24"), r.uniform(0.7, 1.15)) if pattern.endswith("lit") and y > 9 else (28, 28, 28, 255)
            elif pattern == "dispenser" and (x - 7.5) ** 2 + (y - 7.5) ** 2 < 12:
                p = (28, 28, 28, 255)
            elif pattern == "tnt" and 5 <= y < 11:
                p = (225, 225, 225, 255) if (x % 5 or y in (5, 10)) else (40, 40, 40, 255)
            elif pattern == "glass":
                p = shade(c, 1) if edge or x + y in (9, 10) and x < 7 else c + (0,)
            elif pattern == "stained":
                p = c + (235 if edge else 110,)
            elif pattern == "clear":
                p = shade(c, f)[:3] + (150,)
            elif pattern == "water":
                p = shade(c, 1 + 0.08 * ((x + y * 3) % 7 < 2))[:3] + (165,)
            elif pattern == "lava":
                p = shade(rgb("f7b32b") if (x * 5 + y * 3) % 17 < 4 else c, f)
            elif pattern == "leaves":
                p = c + (0,) if r.random() < 0.13 else shade(c, r.uniform(0.7, 1.15))
            elif pattern == "bars":
                p = shade(c, 0.8 + 0.2 * (x % 4 == 1)) if x % 4 in (1, 2) or y in (0, 15) else c + (0,)
            elif pattern == "web":
                p = shade(c, 1) if x == y or x + y == 15 or x in (4, 11) or y in (4, 11) else c + (0,)
            elif pattern == "ladder":
                p = shade(c, 0.85) if x in (2, 3, 12, 13) else shade(c, 1) if y % 4 == 1 else c + (0,)
            elif pattern == "rail":
                p = shade(c, 1.2) if x in (3, 12) else shade(rgb("6b5231"), 1) if y % 4 in (1, 2) and 1 < x < 14 else c + (0,)
            elif pattern == "wire":
                p = shade(c, f) if x in (7, 8) or y in (7, 8) else c + (0,)
            elif pattern == "fire":
                top = 3 + abs(x * 5 % 7 - 3) * 2
                p = shade(rgb("ffe27a") if y > top + 6 else c, 1) if y >= top else c + (0,)
            elif pattern == "torch":
                p = shade(c, 1) if y < 9 else shade(rgb("8a6a3c"), 0.9 + 0.1 * (x % 2))
            elif pattern == "torch_item":
                p = shade(c if y < 6 else rgb("8a6a3c"), 1 if x < 8 else 0.85) if 7 <= x <= 8 and 3 <= y < 14 or 6 <= x <= 9 and 3 <= y < 6 else c + (0,)
            elif pattern == "plant":
                stem, head = abs(x - 7.5) < 1 and y > 5, (x - 7.5) ** 2 + (y - 5) ** 2 < 13
                leaf = y > 8 and abs(abs(x - 7.5) - (15 - y) * 0.7) < 1.2
                p = shade(c, f) if head else (74, 128, 44, 255) if stem or leaf else c + (0,)
            elif pattern == "blades":
                tall = (3, 9, 1, 6, 0, 4, 8, 2)[x // 2]
                p = shade(c, 0.75 + 0.4 * (T - y) / T) if x % 2 == y // 6 % 2 and y >= tall else c + (0,)
            out.putpixel((x, y), p)
    return out


def item_picture(name):
    """A simple picture for a vanilla item, from words in its name."""
    words = name.replace("minecraft:", "").split("_")
    colours = {"iron": "d8d8d8", "gold": "f4d447", "golden": "f4d447", "diamond": "5fe0da", "wooden": "9b7a48", "stone": "8a8a8a", "coal": "2a2a2a",
               "redstone": "c01808", "emerald": "2ccf62", "lapis": "2849a5", "bone": "e6e3cf", "string": "e8e8e8", "leather": "a0592c", "bread": "b8842c",
               "apple": "d62a22", "book": "8a5a2c", "paper": "eeeeee", "feather": "eeeeee", "flint": "3a3a3a", "clay": "9fa4b1", "brick": "a55a44",
               "stick": "8a6a3c", "bowl": "7a5230", "bucket": "c8c8c8", "seeds": "4fa02a", "slime": "7bc864", "gunpowder": "6a6a6a", "beef": "a83a30",
               "porkchop": "e88a80", "chicken": "e8c0a0", "egg": "e2d5a8", "sugar": "f4f4f4", "blaze": "f2a01c", "ender": "1c6a5a", "ghast": "e8f0f0",
               "quartz": "ece6dd", "glowstone": "e8c050", "potato": "d0a048", "carrot": "f08a1c", "wheat": "c8b04a", "rotten": "a0522c", "dye": "8a8a8a"}
    c = rgb(next((colours[w] for w in words if w in colours), None) or f"{zlib.crc32(name.encode()) & 0x7f7f7f | 0x505050:06x}")
    out = Image.new("RGBA", (T, T))
    tool = next((w for w in ("pickaxe", "axe", "shovel", "sword", "hoe") if w in words), None)
    for y in range(T):
        for x in range(T):
            on = None
            along, across = x - y, x + y - 15  # the handle runs from the bottom left to the top right
            if tool or "stick" in words or "rod" in words:
                if tool == "sword" and abs(across) < 2 and along > -5:
                    on = c
                elif tool in ("pickaxe", "axe", "hoe") and 6 <= along <= 9 and abs(across) < (8 if tool == "pickaxe" else 6):
                    on = c
                elif tool == "shovel" and along > 7 and abs(across) < 3:
                    on = c
                elif abs(across) < 1.5 and 1 < x < 14:
                    on = rgb("8a6a3c") if tool else c
            elif "ingot" in words or words[-1] in ("brick", "netherbrick"):
                on = c if 5 <= y <= 11 and 2 + (11 - y) / 3 <= x <= 13 - (y - 5) / 6 else None
            elif words[-1] in ("dust", "redstone", "gunpowder", "sugar", "powder", "seeds"):
                on = c if y > 5 and abs(x - 7.5) < (y - 4) * 0.7 and y < 14 and (x * 7 + y * 5) % 4 else None
            elif words[0] in ("bucket",) or words[-1] == "bucket":
                fill = {"water": "3560d8", "lava": "e06510", "milk": "f4f4f4"}.get(words[0])
                on = (rgb(fill) if fill and y < 6 else rgb("c8c8c8")) if 3 <= y <= 13 and abs(x - 7.5) < 6 - (y - 3) * 0.25 else None
            else:
                on = c if (x - 7.5) ** 2 + (y - 7.5) ** 2 < 32 else None
            if on:
                out.putpixel((x, y), shade(on, 1.12 if x + y < 14 else 0.88))
    return out


# --- Models of the vanilla game that mods build on -------------------------------------------------------------------

def _cube(**faces):
    return {"elements": [{"from": [0, 0, 0], "to": [16, 16, 16], "faces": {s: {"texture": t, "cullface": s} for s, t in faces.items()}}]}


def _box(a, b, side="#side", top="#top", bottom="#bottom"):
    return {"from": a, "to": b, "faces": {s: {"texture": top if s == "up" else bottom if s == "down" else side} for s in SIDES}}


_all = {s: "#" + s for s in SIDES}
_cross = {"elements": [{"from": a, "to": b, "rotation": {"origin": [8, 8, 8], "axis": "y", "angle": 45}, "faces": {s: {"texture": "#cross"} for s in f}}
                       for a, b, f in (([0.8, 0, 8], [15.2, 16, 8], ("north", "south")), ([8, 0, 0.8], [8, 16, 15.2], ("west", "east")))]}
MODELS = {
    "cube": _cube(**_all),
    "cube_all": _cube(**{s: "#all" for s in SIDES}),
    "leaves": _cube(**{s: "#all" for s in SIDES}),
    "cube_column": _cube(**{s: "#end" if s in ("up", "down") else "#side" for s in SIDES}),
    "cube_bottom_top": _cube(**{**{s: "#side" for s in SIDES}, "up": "#top", "down": "#bottom"}),
    "cube_top": _cube(**{**{s: "#side" for s in SIDES}, "up": "#top"}),
    "orientable": _cube(**{**{s: "#side" for s in SIDES}, "up": "#top", "down": "#top", "north": "#front"}),
    "orientable_with_bottom": _cube(**{**{s: "#side" for s in SIDES}, "up": "#top", "down": "#bottom", "north": "#front"}),
    "orientable_vertical": _cube(**{**{s: "#side" for s in SIDES}, "up": "#front"}),
    "half_slab": {"elements": [_box([0, 0, 0], [16, 8, 16])]},
    "upper_slab": {"elements": [_box([0, 8, 0], [16, 16, 16])]},
    "stairs": {"elements": [_box([0, 0, 0], [16, 8, 16]), _box([8, 8, 0], [16, 16, 16])]},
    "inner_stairs": {"elements": [_box([0, 0, 0], [16, 8, 16]), _box([8, 8, 0], [16, 16, 16]), _box([0, 8, 8], [8, 16, 16])]},
    "outer_stairs": {"elements": [_box([0, 0, 0], [16, 8, 16]), _box([8, 8, 8], [16, 16, 16])]},
    "cross": _cross, "tinted_cross": _cross,
    "torch": {"elements": [_box([7, 0, 7], [9, 10, 9], "#torch", "#torch", "#torch")]},
    "torch_wall": {"elements": [_box([0, 3, 7], [2, 13, 9], "#torch", "#torch", "#torch")]},
    "fence_post": {"elements": [_box([6, 0, 6], [10, 16, 10], "#texture", "#texture", "#texture")]},
    "fence_side": {"elements": [_box([7, 12, 0], [9, 15, 9], "#texture", "#texture", "#texture"),
                                _box([7, 6, 0], [9, 9, 9], "#texture", "#texture", "#texture")]},
}
# Machines whose model is made by code: the folder and name of their textures.
THERMAL = {"machine": ("machine/machine", True), "device": ("device/device", True), "apparatus": ("apparatus/apparatus", False)}


CASING = "4d8e91"  # general-casing-color in config/modularmachinery/modularmachinery.cfg


class Quads(list):
    """Quads (points in 1/16 block, uv, tile, cull side or -1) of one state."""


def corners(side, a, b):
    (x1, y1, z1), (x2, y2, z2) = a, b
    return {
        "up": [(x1, y2, z1), (x1, y2, z2), (x2, y2, z2), (x2, y2, z1)], "down": [(x1, y1, z2), (x1, y1, z1), (x2, y1, z1), (x2, y1, z2)],
        "north": [(x2, y2, z1), (x2, y1, z1), (x1, y1, z1), (x1, y2, z1)], "south": [(x1, y2, z2), (x1, y1, z2), (x2, y1, z2), (x2, y2, z2)],
        "west": [(x1, y2, z1), (x1, y1, z1), (x1, y1, z2), (x1, y2, z2)], "east": [(x2, y2, z2), (x2, y1, z2), (x2, y1, z1), (x2, y2, z1)]}[side]


def default_uv(side, a, b):
    (x1, y1, z1), (x2, y2, z2) = a, b
    return {"up": (x1, z1, x2, z2), "down": (x1, 16 - z2, x2, 16 - z1), "north": (16 - x2, 16 - y2, 16 - x1, 16 - y1),
            "south": (x1, 16 - y2, x2, 16 - y1), "west": (z1, 16 - y2, z2, 16 - y1), "east": (16 - z2, 16 - y2, 16 - z1, 16 - y1)}[side]


def spin(p, axis, degrees, origin=(8, 8, 8), rescale=False):
    import math
    x, y, z = (v - o for v, o in zip(p, origin))
    s, c = math.sin(math.radians(degrees)), math.cos(math.radians(degrees))
    k = 1 / max(abs(c), abs(s)) if rescale else 1
    if axis == "x":
        y, z = (y * c - z * s) * k, (y * s + z * c) * k
    elif axis == "y":
        x, z = (x * c + z * s) * k, (z * c - x * s) * k
    else:
        x, y = (x * c - y * s) * k, (x * s + y * c) * k
    return tuple(round(v + o, 4) for v, o in zip((x, y, z), origin))


class Assets:
    def __init__(self, server, pack, names):
        """server: the folder with mods/. pack: harness/viewer/pack.json. names: display name by item id."""
        self.blocks, self.names = pack["blocks"], names
        self.files = {}  # path -> jar
        for jar in sorted((pathlib.Path(server) / "mods").glob("*.jar")):
            z = zipfile.ZipFile(jar)
            for n in z.namelist():
                if n.startswith("assets/") and n.endswith((".png", ".json")):
                    self.files.setdefault(n.lower(), (z, n))
        self.pictures = collections.defaultdict(list)  # mod -> [(kind, path, words)]
        for n in self.files:
            m = re.fullmatch(r"assets/([^/]+)/textures/(blocks?|items?)/(.+)\.png", n)
            if m:
                self.pictures[m[1]].append((m[2][:4] == "item", f"{m[1]}:{m[2]}/{m[3]}", set(re.split(r"[/_]", m[3]))))
        self.tiles, self.numbers, self.flat = [], {}, {}
        self.tile("white", lambda: Image.new("RGBA", (T, T), (255, 255, 255, 255)))
        self.missing, self.shapeless = collections.Counter(), []

    # --- Tiles ---

    def tile(self, key, make):
        """The number of a picture; equal pictures share one."""
        if key not in self.numbers:
            image = make()
            data = image.tobytes()
            if data not in self.flat:
                self.flat[data] = len(self.tiles)
                self.tiles.append(image)
            self.numbers[key] = self.flat[data]
        return self.numbers[key]

    def json(self, path):
        found = self.files.get(path.lower())
        if not found:
            return None
        try:
            return json.loads(found[0].read(found[1]).decode("utf-8-sig"), strict=False)
        except ValueError:
            return None

    def picture(self, where):
        """The tile of a texture name such as mod:blocks/name, None if there is no such file."""
        mod, _, path = where.rpartition(":")
        mod = mod or "minecraft"
        found = self.files.get(f"assets/{mod}/textures/{path}.png".lower())
        if not found:
            return self.vanilla(path) if mod == "minecraft" else None

        def make():
            image = Image.open(io.BytesIO(found[0].read(found[1]))).convert("RGBA")
            w, h = image.size
            if h > w:
                image = image.crop((0, 0, w, w))  # the first picture of an animation
            return image if image.size == (T, T) else image.resize((T, T), Image.BOX if w > T else Image.NEAREST)
        try:
            return self.tile(where, make)
        except OSError:
            return None

    def vanilla(self, path):
        """A hand-made tile for a vanilla texture that a mod uses."""
        name = path.split("/")[-1]
        if path.startswith("item"):
            return self.tile("i:" + name, lambda: item_picture(name))
        for wood, (light, dark) in WOODS.items():
            for key, look in ((f"planks_{wood}", (light, "planks")), (f"log_{wood}_top", (light, "rings", dark)), (f"log_{wood}", (dark, "bark")),
                              (f"leaves_{wood}", (LEAVES[wood], "leaves"))):
                if name == key:
                    return self.look(*look)
        for dye, c in DYES.items():
            if name.endswith("_" + dye):
                return self.look(c, "stained" if name.startswith("glass") else "noise")
        for key in (name, name + "_block", name.removesuffix("_still").removesuffix("_flow"), "_".join(reversed(name.split("_"))), name.rsplit("_", 1)[0],
                    name.split("_")[0]):
            if key in PLAIN:
                return self.look(*PLAIN[key])
            if key.removesuffix("_ore") in ORES and "ore" in key:
                return self.look("7f7f7f", "ore", ORES[key.removesuffix("_ore")])
        return None

    def look(self, *args):
        return self.tile("v:" + "|".join(map(str, args)), lambda: draw(*args))

    def tinted(self, tile, colour):
        def make():
            image = self.tiles[tile].copy()
            image.putdata([(*(v * c // 255 for v, c in zip(p, rgb(colour))), p[3]) for p in image.getdata()])
            return image
        return self.tile(f"{tile} in {colour}", make)

    def solid(self, tile):
        return self.tiles[tile].getchannel("A").getextrema()[0] >= 250

    def misty(self, tile):
        """Is much of it half transparent?"""
        return sum(self.tiles[tile].getchannel("A").histogram()[25:235]) > 60

    # --- Models ---

    @staticmethod
    def fits(key, state):
        """How well a variant's name fits the state: number of equal properties, None if one differs."""
        n = 0
        for part in key.split(","):
            if part in ("", "normal"):
                continue
            k, eq, v = part.partition("=")
            if not eq or state.get(k.strip()) != v.strip():
                return None
            n += 1
        return n

    def variants(self, name, state):
        """[(model, textures, x, y)] of a block state; model can be None."""
        mod, _, path = name.partition(":")
        d = self.json(f"assets/{mod}/blockstates/{path}.json")
        if not d:
            return []
        out = []

        def add(*parts):
            merged = {"textures": {}, "submodel": {}}
            for p in parts:
                p = p[0] if isinstance(p, list) and p else p
                if not isinstance(p, dict):
                    continue
                for k, v in p.items():
                    if k in ("textures", "submodel"):
                        merged[k].update(v if isinstance(v, dict) else {"one": {"model": v}} if k == "submodel" else {})
                    elif k == "rotation" and isinstance(v, dict):
                        merged.update({a: b for a, b in v.items() if a in "xy"})
                    else:
                        merged[k] = v
            out.append((merged.get("model"), merged["textures"], merged.get("x", 0), merged.get("y", 0)))
            for sub in merged["submodel"].values():
                sub = sub[0] if isinstance(sub, list) and sub else sub
                if isinstance(sub, dict):
                    out.append((sub.get("model"), {**merged["textures"], **sub.get("textures", {})}, sub.get("x", merged.get("x", 0)), sub.get("y", merged.get("y", 0))))

        if "multipart" in d:
            for part in d["multipart"]:
                when = part.get("when", {})
                options = when["OR"] if "OR" in when else [when]
                if any(all(state.get(k) in str(v).lower().split("|") for k, v in o.items()) for o in options):
                    add(part.get("apply"))
            return out
        variants = d.get("variants") or {}
        base, single = [], []
        for key, value in variants.items():
            if isinstance(value, dict) and value and all(isinstance(v, (dict, list)) for v in value.values()) and "=" not in key and key in state:
                single.append(value.get(state[key], {}))
        full = [(n, key) for key in variants if (n := self.fits(key, state)) is not None]
        if full:
            base.append(variants[max(full)[1]])
        elif not single and variants and "defaults" not in d:
            return []
        add(d.get("defaults", {}), *base, *single)
        return out

    def model(self, name):
        """(textures, elements) with parents merged in; elements is None when there are no plain boxes."""
        textures, elements = {}, None
        for _ in range(12):
            mod, _, path = name.rpartition(":")
            mod = mod or "minecraft"
            path = path if path.startswith(("block/", "item/")) else "block/" + path
            d = self.json(f"assets/{mod}/models/{path}.json") or (MODELS.get(path.split("/")[-1]) if mod == "minecraft" else None)
            if d is None:
                break
            textures = {**d.get("textures", {}), **textures}
            if elements is None:
                elements = d.get("elements")
            if "parent" not in d:
                break
            name = d["parent"]
        return textures, elements

    def quads(self, name, state):
        out, seen = Quads(), {}
        for model, textures, rx, ry in self.variants(name, state):
            own, elements = self.model(model) if model and not model.endswith((".obj", ".b3d")) else ({}, None)
            textures = {**own, **{k: v for k, v in textures.items() if isinstance(v, str)}}
            seen.update(textures)
            for e in elements or []:
                self.element(out, e, textures, rx, ry)
        return out, seen

    def element(self, out, e, textures, rx, ry):
        a, b, turn = e["from"], e["to"], e.get("rotation")
        for side, face in e.get("faces", {}).items():
            where = face.get("texture", "")
            for _ in range(8):
                if not where.startswith("#"):
                    break
                where = textures.get(where[1:], "")
            tile = self.picture(where) if where else None
            if tile is not None and "tintindex" in face and where.startswith("modularmachinery:"):
                tile = self.tinted(tile, CASING)
            if tile is None:
                tile = self.look("9a9a9a", "noise")
                self.missing[where or "a face without a texture"] += 1
            points = corners(side, a, b)
            if turn:
                points = [spin(p, turn["axis"], turn["angle"], turn["origin"], turn.get("rescale")) for p in points]
            points = [spin(spin(p, "x", -rx), "y", -ry) for p in points]
            u0, v0, u1, v1 = face.get("uv") or default_uv(side, a, b)
            uv = [(u0, v0), (u0, v1), (u1, v1), (u1, v0)]
            k = int(face.get("rotation", 0)) // 90
            out.append((points, uv[k:] + uv[:k], tile, -1))

    def boxes(self, box, tiles):
        """Quads of a box; tiles by side."""
        out = Quads()
        a, b = [v * 16 for v in box[:3]], [v * 16 for v in box[3:]]
        for side in SIDES:
            u = default_uv(side, a, b)
            out.append((corners(side, a, b), [(u[0], u[1]), (u[0], u[3]), (u[2], u[3]), (u[2], u[1])], tiles[side], -1))
        return out

    def best(self, mod, words, item=False):
        """The texture of the mod whose name shares most words with these."""
        words, best = {w for w in words if w}, (0, None)
        for is_item, where, have in self.pictures.get(mod, ()):
            if is_item == item:
                common = len(words & have)
                extra = len(have - words - {"side", "front", "off", "block", "0"}) + (not have & {"side"}) * 0.2
                if common and common * 2 - extra > best[0]:
                    best = (common * 2 - extra, where)
        return best[1]

    def block(self, name, meta):
        """{name, quads, solid, misty, front?} of a block number."""
        mod, _, path = name.partition(":")
        info = self.blocks.get(name, {}).get(str(meta)) or next(iter(self.blocks.get(name, {}).values()), {})
        state = dict(p.split("=", 1) for p in info.get("state", "").split(",") if "=" in p)
        label = self.names.get(f"{name}:{meta}") or self.names.get(f"{name}:0") or path.replace("_", " ").capitalize()
        out = {"name": label, "quads": Quads(), "solid": False, "misty": False}
        if info.get("render") == "INVISIBLE" and path not in ("piston_extension",) or path in ("air", "barrier", "structure_void"):
            return out
        box = info.get("box") or [0, 0, 0, 1, 1, 1]
        if min(b - a for a, b in zip(box, box[3:])) < 0.01:
            box = [max(0, min(v, 0.96)) if i < 3 else max(0.04, v) for i, v in enumerate(box)]
        if mod == "minecraft":
            out["quads"] = self.vanilla_block(path, state, box, info)
        elif info.get("liquid"):
            out["quads"] = self.liquid(mod, path, info)
        elif mod == "thermalexpansion" and path in THERMAL:
            base, topped = THERMAL[path]
            at = f"thermalexpansion:blocks/{base}_"
            side, top, bottom = (self.picture(at + s) for s in ("side", "top" if topped else "side", "bottom" if topped else "side"))
            out["quads"] = self.boxes(box, {s: top if s == "up" else bottom if s == "down" else side for s in SIDES})
            front = self.picture(f"{at}face_{state.get('type')}")
            if front is not None:
                out["front"] = front
        else:
            try:
                quads, textures = self.quads(name, state)
            except (AttributeError, KeyError, TypeError, ValueError, IndexError):  # a file that does not follow the usual form
                quads, textures = [], {}
            if not quads:
                self.shapeless.append(f"{name}:{meta}")
                if not info.get("opaque") and "box" not in info and not re.search("glass|quartz", path):
                    box = [0.15, 0, 0.15, 0.85, 0.85, 0.85]  # its real size is only known to its tile entity
                quads = self.boxes(box, self.guess(mod, path, state, textures, info))
            out["quads"] = quads
        q = out["quads"]
        # Mark faces that lie on the border of the block, so that a neighbour can hide them.
        for i, (points, uv, tile, _) in enumerate(q):
            for axis, (low, high) in enumerate(((4, 5), (0, 1), (2, 3))):
                values = {round(p[axis], 2) for p in points}
                if values in ({0}, {16}):
                    q[i] = (points, uv, tile, low if values == {0} else high)
        covered = {c for points, _, t, c in q if c >= 0 and self.solid(t) and self.area(points) > 255}
        out["solid"] = len(covered) == 6
        out["misty"] = any(self.misty(t) for _, _, t, _ in q)
        return out

    @staticmethod
    def area(points):
        size = [max(p[i] for p in points) - min(p[i] for p in points) for i in range(3)]
        size.sort()
        return size[1] * size[2]

    def guess(self, mod, path, state, textures, info):
        """Six tiles for a block without a model we can read."""
        def of(*keys):
            for k in keys:
                where = textures.get(k)
                if where and not where.startswith("#") and (t := self.picture(where)) is not None:
                    return t
        side = of("side", "sides", "all", "texture", "particle", "north", "wall", "base", "0") or of(*textures)
        if side is None and (where := self.best(mod, path.split("_") + "_".join(state.values()).split("_"))):
            side = self.picture(where)
        if side is None or len(self.tiles[side].getcolors(300) or []) > 120 or not self.solid(side):
            # An unwrapped picture of a whole model, or none at all: only its colour is of use.
            side = self.look(self.mean(side) if side is not None else self.map_colour(path, info), "frame")
        return {s: of("top", "up", "end") or side if s == "up" else of("bottom", "down", "end") or side if s == "down" else side for s in SIDES}

    def mean(self, tile):
        pixels = [p for p in self.tiles[tile].getdata() if p[3] > 100] or [(150, 150, 150, 255)]
        return tuple(sum(p[i] for p in pixels) // len(pixels) for i in range(3))

    @staticmethod
    def map_colour(path, info):
        n = info.get("color", 0)
        return (n >> 16, n >> 8 & 255, n & 255) if n else tuple(90 + (zlib.crc32(path.encode()) >> s & 127) for s in (0, 8, 16))

    def liquid(self, mod, path, info):
        where = self.best(mod, path.split("_") + ["still"])
        c = self.mean(self.picture(where)) if where else self.map_colour(path, info)
        tile = self.look(c, "water")
        return self.boxes([0, 0, 0, 1, 0.9, 1], {s: tile for s in SIDES})

    def vanilla_block(self, path, state, box, info):
        def cube(side, top=None, bottom=None, front=None, facing=None):
            top = side if top is None else top
            tiles = {s: top if s == "up" else (top if bottom is None else bottom) if s == "down" else side for s in SIDES}
            if front is not None:
                tiles[facing if facing in SIDES else "north"] = front
            return self.boxes(box, tiles)

        wood = state.get("variant", state.get("type", ""))
        wood = wood if wood in WOODS else next((w for w in ("dark_oak", *WOODS) if path.startswith(w)), "oak")
        light, dark = WOODS[wood]
        dye = state.get("color") or next((d for d in ("light_blue", *DYES) if path.startswith(d + "_")), None)
        if path in PLANTS:
            blades = path in ("tallgrass", "double_plant", "wheat", "carrots", "potatoes", "beetroots", "reeds", "deadbush", "nether_wart")
            return self.cross(self.look(PLANTS[path], "blades" if blades else "plant"))
        if path in ("web", "fire"):
            return self.cross(self.look(*PLAIN[path]))
        if path in ("log", "log2"):
            axis = state.get("axis", "y")
            ends = {"x": ("west", "east"), "y": ("up", "down"), "z": ("north", "south")}.get(axis, ())
            return self.boxes(box, {s: self.look(light, "rings", dark) if s in ends else self.look(dark, "bark") for s in SIDES})
        if path in ("leaves", "leaves2"):
            return cube(self.look(LEAVES[wood], "leaves"))
        if path.endswith("stairs"):
            stone = {"stone_stairs": "cobblestone", "brick_stairs": "brick_block", "stone_brick_stairs": "stonebrick", "nether_brick_stairs": "nether_brick",
                     "sandstone_stairs": "sandstone", "red_sandstone_stairs": "red_sandstone", "quartz_stairs": "quartz_block", "purpur_stairs": "purpur_block"}
            tile = self.look(*PLAIN[stone[path]]) if path in stone else self.look(light, "planks")
            y = 0.5 if state.get("half") == "top" else 0
            step = {"east": (0.5, 0, 1, 1), "west": (0, 0, 0.5, 1), "south": (0, 0.5, 1, 1), "north": (0, 0, 1, 0.5)}[state.get("facing", "north")]
            each = {s: tile for s in SIDES}
            return Quads(self.boxes([0, y, 0, 1, y + 0.5, 1], each) + self.boxes([step[0], 0.5 - y, step[1], step[2], 1 - y, step[3]], each))
        if path.endswith("slab") or path in ("stone_slab2", "double_stone_slab", "double_stone_slab2"):
            kinds = {"cobblestone": "cobblestone", "brick": "brick_block", "stone_brick": "stonebrick", "nether_brick": "nether_brick", "quartz": "quartz_block",
                     "sandstone": "sandstone", "red_sandstone": "red_sandstone"}
            return cube(self.look(light, "planks") if "wooden" in path else self.look(*PLAIN[kinds.get(state.get("variant"), "stone")]))
        if dye and path not in ("bed",):
            return cube(self.look(DYES.get(dye, "e4e7e8"), "stained" if "glass" in path else "frame" if "shulker" in path or "glazed" in path else "noise"))
        if path.endswith("_ore"):
            ore = path.removesuffix("_ore")
            return cube(self.look("6d3231" if ore == "quartz" else "7f7f7f", "ore", ORES.get(ore, "ffffff")))
        if path in ("planks", "fence", "fence_gate", "trapdoor", "wooden_door", "wooden_button", "wooden_pressure_plate") or \
                path.endswith(("_fence", "_fence_gate", "_door")) and "iron" not in path and "nether" not in path:
            return cube(self.look(light, "planks"))
        if path == "grass":
            dirt = self.look(*PLAIN["dirt"])

            def side():
                image = self.tiles[dirt].copy()
                top = draw("67a243", "noise")
                for x in range(T):
                    for y in range(3 + (x * 7 % 5 == 0)):
                        image.putpixel((x, y), top.getpixel((x, y)))
                return image
            return cube(self.tile("v:grass side", side), self.look(*PLAIN["grass"]), dirt)
        if path == "stone" and state.get("variant", "stone") != "stone":
            return cube(self.look({"g": "99705f", "d": "bcbcbe", "a": "858687"}[re.sub("smooth_", "", state["variant"])[0]], "noise"))
        if path in ("dirt", "sand") and state.get("variant") in ("podzol", "coarse_dirt", "red_sand"):
            return cube(self.look({"podzol": "5a3d1c", "coarse_dirt": "77553a", "red_sand": "be6621"}[state["variant"]], "rough"))
        if path in ("water", "flowing_water", "lava", "flowing_lava"):
            level = int(state.get("level", 0))
            tile = self.look(*PLAIN[path])
            return self.boxes([0, 0, 0, 1, 1 if level > 7 else 0.89 * (8 - level) / 8, 1], {s: tile for s in SIDES})
        stone = {"cobblestone_wall": "cobblestone", "nether_brick_fence": "nether_brick", "stone_button": "stone", "stone_pressure_plate": "stone",
                 "iron_door": "iron_block", "iron_trapdoor": "iron_block", "lit_pumpkin": "pumpkin", "heavy_weighted_pressure_plate": "iron_block",
                 "light_weighted_pressure_plate": "gold_block"}.get(path, path)
        look = PLAIN.get(stone)
        if look is None:
            return cube(self.look(self.map_colour(path, info), "noise"))
        if look[1] in ("furnace", "furnace_lit", "dispenser", "piston", "chest", "crafting", "books", "tnt"):
            plain = self.look(look[0], "frame" if look[1] == "chest" else "planks" if look[1] in ("crafting", "books") else "noise")
            if look[1] == "crafting":
                return cube(self.look(*look), self.look(look[0], "crafting_top"), plain)
            if look[1] in ("books", "tnt"):
                return cube(self.look(*look), plain)
            front = self.look(look[0] if look[1] != "piston" else "a98653", look[1] if look[1] != "piston" else "planks")
            return cube(plain, front=front, facing=state.get("facing"))
        return cube(self.look(*look))

    def cross(self, tile):
        out = Quads()
        for a, b, side in (((0.8, 0, 8), (15.2, 16, 8), "south"), ((0.8, 0, 8), (15.2, 16, 8), "north"),
                           ((8, 0, 0.8), (8, 16, 15.2), "east"), ((8, 0, 0.8), (8, 16, 15.2), "west")):
            points = [spin(p, "y", 45) for p in corners(side, a, b)]
            out.append((points, [(0, 0), (0, 16), (16, 16), (16, 0)], tile, -1))
        return out

    # --- Items ---

    def item(self, name, meta):
        """{name, tile} or, for a block, {name, block: meta}."""
        label = self.names.get(f"{name}:{meta}") or self.names.get(f"{name}:0") or name.partition(":")[2].replace("_", " ").capitalize()
        mod, _, path = name.partition(":")
        if name.endswith("torch"):
            c = PLAIN[path][0] if mod == "minecraft" and path in PLAIN else "ffd36b"
            return {"name": label, "tile": self.look(c, "torch_item")}
        if name in self.blocks and (str(meta) in self.blocks[name] or path not in ("wheat",)):
            return {"name": label, "block": meta if str(meta) in self.blocks[name] else int(next(iter(self.blocks[name]), 0))}
        if mod == "minecraft":
            return {"name": label, "tile": self.tile("i:" + label.lower().replace(" ", "_"), lambda: item_picture(label.lower().replace(" ", "_")))}
        textures, _ = self.model(f"{mod}:item/{path}")
        where = next((v for k, v in sorted(textures.items()) if k.startswith("layer") and ":" in v), None)
        tile = self.picture(where) if where and not where.startswith("minecraft:") else None
        if tile is None:
            words = re.split(r"[^a-z0-9]+", label.lower()) + path.split("_")
            found = self.best(mod, words, True) or self.best(mod, words)
            tile = self.picture(found) if found else None
        if tile is None:
            tile = self.tile("i:" + label, lambda: item_picture(label.lower().replace(" ", "_")))
        return {"name": label, "tile": tile}
