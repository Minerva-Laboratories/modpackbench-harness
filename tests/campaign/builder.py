"""Building by hand with agent verbs: single blocks, and whole layouts from docs/generated/multiblocks.json.

Everything here uses only what a player has: walking, holding an item and right clicking the face of a block.
"""
from campaign import Refused

SIDES = {"down": (0, -1, 0), "up": (0, 1, 0), "north": (0, 0, -1), "south": (0, 0, 1), "west": (-1, 0, 0),
         "east": (1, 0, 0)}
OPPOSITE = {"down": "up", "up": "down", "north": "south", "south": "north", "west": "east", "east": "west"}


def add(a, b):
    return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]


def split(item):
    """"mod:name:3" or "mod:name" -> ("mod:name", meta)."""
    parts = item.split(":")
    return ":".join(parts[:2]), int(parts[2]) if len(parts) > 2 and parts[2] != "*" else 0


class Builder:
    def __init__(self, game):
        self.g = game

    def place(self, pos, item, against="down", stand=None):
        """Place an item at pos by clicking the block next to it on the side `against` (one side or several to try).

        stand: the cell to do it from, or several to try. The player sneaks, so that the click does not open the block's window.
        """
        name, meta = split(item)
        if stand:
            self.walk(stand if isinstance(stand[0], (list, tuple)) else [stand])
        self.g.hold(item=name, meta=meta)
        why = None
        for side in [against] if isinstance(against, str) else against:
            base, face = add(pos, SIDES[side]), OPPOSITE[side]
            try:
                try:
                    out = self.g.right_click(base, face=face, sneak=True)
                except Refused:
                    self.see(base, face)
                    out = self.g.right_click(base, face=face, sneak=True)
            except Refused as e:
                why = why or e
                continue
            if name in str(out.get("lost")) or self.stands(pos, name):
                return out
            why = why or out
        raise Refused(f"{item} was not placed at {pos}: {why}")

    def stands(self, pos, name):
        """True when the block is there: the count in the hand stays the same if one is picked up at that moment."""
        try:
            return self.g.inspect(pos)["id"] == name
        except Refused:
            return False

    def see(self, pos, face=None):
        """Walk to a cell from where the hands reach a block (or one face of it): try the nearest cells first."""
        def try_here():
            try:
                self.g.inspect(pos, face=face)
                eye = self.g.status()["position"]
                return sum((eye[i] + (1.62 if i == 1 else 0) - pos[i] - .5) ** 2 for i in range(3)) < 16
            except Refused:
                return False

        if try_here():
            return
        me = self.g.status()["position"]
        cells = [(x, y, z) for x in range(-3, 4) for y in range(-3, 3) for z in range(-3, 4)]
        cells.sort(key=lambda c: sum((pos[i] + c[i] - me[i]) ** 2 for i in range(3)))
        why = ""
        for c in cells:
            try:
                self.g.move(add(pos, c))
            except Refused as e:
                why = why or str(e)
                continue
            if try_here():
                return
        raise Refused(f"no place from where {pos} {face or ''} is in reach from {me}: {why}")

    def walk(self, cells):
        """Walk to the first of these cells that can be reached."""
        for cell in cells:
            try:
                return self.g.move(cell)
            except Refused as e:
                why = e
        raise why

    def layers(self, cells, filler, corner, size, log=print, fill=None):
        """Build a layout inside a room, layer by layer from the floor up.

        cells: {(x, y, z): item} relative to corner. Every other cell of a layer gets the filler, so that each
        finished layer is the floor for the next. Rows go from south to north and the player stands north of the
        block, so blocks that turn towards the player face north, as the layouts want.
        fill: fill(x, y, z) tells which cells get the filler, when the top layers do not need a whole floor.
        """
        width, _, depth = size
        for y in range(max(c[1] for c in cells) + 1):
            for z in range(depth - 1, -1, -1):
                for x in range(width) if z % 2 else range(width - 1, -1, -1):
                    if (x, y, z) not in cells and fill and not fill(x, y, z):
                        continue
                    # The last row is placed from the row behind it, which is a block higher by then.
                    row, up = (z - 1, 0) if z else (1, 1)
                    stand = [add(corner, (x + dx, y + up, row - dz)) for dx, dz in
                             ((0, 0), (-1, 0), (1, 0), (0, 1), (-2, 0), (2, 0))
                             if 0 <= x + dx < width and 0 <= row - dz]
                    sides = ("down", "south", "east", "west")
                    try:
                        self.place(add(corner, (x, y, z)), cells.get((x, y, z), filler), sides, stand)
                    except Refused:
                        if not fill:
                            raise
                        self.place(add(corner, (x, y, z)), cells.get((x, y, z), filler), sides)
            log(f"  layer {y} built")
