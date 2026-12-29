"""Play Compact Claustrophobia: one method per action of the player.

    from campaign import Game, Refused
    game = Game()
    print(game.status())

Game time only passes when an action takes ticks (20 ticks are one second). Positions are block coordinates in the
dimension you are in. Items are "mod:name" plus a meta number. An action that the game does not allow raises Refused
with the reason. Actions that take time return "ticks", "gained" and "lost" with the changes of your inventory, and
"health" and "hurt_by" if you were hurt: [{"by": a creature, or fall, lava, starve and so on, "damage", "entity", "at"}].

Every method returns a dict (messages() a list, count() a number). The main ones:

    status()     {"position": [771.5, 123.0, 258.5], "block": [771, 123, 258], "dimension": 0, "health": 20.0, "food": 20,
                  "held_slot": 0, "held": {item} or None, "game_mode", "window": title or None, "effects": [...], ...}
    inventory()  {"slots": [{"slot": 0, "item": "minecraft:torch", "meta": 0, "count": 1, "name": "Torch"}, ...],
                  "free_slots": 33}; empty slots are left out
    look()       {"walls": [{"id", "count", "from": [x, y, z], "to": [x, y, z]}],   # plain walls, only as a summary
                  "blocks": [{"pos": [x, y, z], "id", "meta", "name"}],
                  "items": [{"entity": 12, "item", "count", "at": [x, y, z]}],       # lying on the floor
                  "entities": [{"entity": 13, "name", "type", "at", "health"}]}      # "kind" leaves parts out
    window()     {"title", "slots": [{"slot": 0, "section", "item", "count"}, ...]}; its slot numbers are not those of
                 inventory(). An empty slot has no "item". Your own empty slots are only in "your_empty_slots"
    quests()     {"quests": [{"id", "name", "state", "chapter"}], "totals": {...}}
    quest(id)    {"state", "text", "needs", "tasks": [{"type", "done", "items", "progress"}], "rewards"}
    craft()      {"made": 1, ...}, right_click() {"used": true or false, "block_now", ...}
    #[chunks
    chunks()     your claimed chunks. Land that you are far away from stands still, with every machine on it, unless its chunk is kept loaded
    #]
    #[waypoints
    waypoints()  the places that you marked with waypoint(), the nearest first. They stay for the whole run
    #]

Wherever you see an {item} (inventory, windows, contents of a block, what you hold), it also has "uses_left" if it wears out, and "nbt" if it
has a tag: the raw data as text, such as {Energy:0,Level:0b}. A tag of more than 400 characters is cut there and ends in "...".

Positions with a fraction are rounded down to their block, so the "at" of an item can go to move().
"""
import http.client
import json
import math
import os
import socket
import urllib.parse

# What the pictures in the books show, in words.
PICTURES = "/game/sdk/pictures.json"


#[waypoints
WAYPOINTS = os.path.join("/work" if os.path.isdir("/work") else os.getcwd(), "waypoints.json")


#]
class Refused(Exception):
    """The game did not allow the action. The message says why."""


class _SocketConnection(http.client.HTTPConnection):
    def __init__(self, path, timeout):
        super().__init__("localhost", timeout=timeout)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


class Game:
    def __init__(self, url=None, token=None, socket_path=None, timeout=3600):
        self._socket = socket_path or (None if url else os.environ.get("MODBENCH_SOCKET"))
        self._url = url or os.environ.get("MODBENCH_URL", "http://127.0.0.1:25600")
        self._token = token or os.environ.get("MODBENCH_TOKEN", "")
        self._timeout = timeout

    def act(self, verb, **args):
        """Send one action. The methods below are shorthands for it."""
        body = json.dumps({"verb": verb, **{k: v for k, v in args.items() if v is not None}})
        if self._socket:
            conn = _SocketConnection(self._socket, self._timeout)
        else:
            conn = http.client.HTTPConnection(urllib.parse.urlsplit(self._url).netloc, timeout=self._timeout)
        try:
            conn.request("POST", "/agent", body.encode(), {"X-Token": self._token})
            reply = conn.getresponse()
            text = reply.read().decode()
        finally:
            conn.close()
        if reply.status != 200 or text.startswith("ERROR"):
            raise RuntimeError(f"HTTP {reply.status}: {text[:2000]}")
        out = json.loads(text)
        if "error" in out:
            raise Refused(out["error"])
        return out

    # --- Seeing ---------------------------------------------------------------------------------------------

    def status(self):
        """Position, dimension, health, food, effects, held item, open window, tick, the score at the side of the screen.

        #[screens
        Near a totem pole "totem" has the ceremony: its music and the time, as the bars on the screen.
        #]
        "head_inside" is the block that your head is stuck in, if it is; that takes your breath.
        #[nuclearcraft
        With a geiger counter in the inventory also "radiation": your dose and the level around you.
        #]
        """
        return {"held": None, **self.act("status")}

    #[performance
    def performance(self):
        """How hard the game's server and its computer work: {"ms_per_tick", "slowest_ms", "tps", "ticks_measured": the last ticks, at most 100,
        "dimensions": [{"dimension", "name", "chunks", "entities", "machines": blocks that work every tick, "ms_per_tick"}] that are loaded,
        and the first times are those of all dimensions together,
        "game_memory": {"used_mb", "max_mb"}, "computer": {"free_memory_mb", "memory_mb", "processors", "busy_processors"}}. Takes no time.

        A tick may take 50 ms; a server that needs more falls under 20 ticks per second. Here the game time does not suffer from that, but all that
        you do takes longer, also until the timeout of your program, and a game that runs out of memory stops. Loaded chunks, creatures, dropped
        items and many small machines cost the most.
        """
        return self.act("performance")

    #]
    #[!open_world
    def look(self, radius=None, kind=None, block=None):
        """Blocks, dropped items and entities around you, the nearest blocks first; radius up to 64 (default 16).

        kind: all, blocks, walls, entities or items. block: only blocks with this text in their id, e.g. "log".
        """
        return self.act("look", radius=radius, kind=kind, block=block)

    #]
    #[open_world
    def look(self, radius=None, kind=None, block=None, every=None):
        """Blocks, dropped items and entities around you, the nearest first; radius up to 64 (default 16).

        kind: all, blocks, walls, entities or items; the reply only has the parts of that kind. block: only blocks with this text in
        their id, e.g. "log". "walls" sums up the ground (stone, dirt, sand and so on), unless you ask for it with block.
        "groups" sums up every other kind with more than 8 blocks in sight: {"id", "name", "count", "nearest": up to 3 positions,
        "from", "to"}. "blocks" lists the rest one by one, and always those with contents. every=True lists all of them one by
        one, up to 600: use it with block or a small radius.
        """
        return self.act("look", radius=radius, kind=kind, block=block, every=every)

    def map(self, radius=None, step=None, heights=None):
        """The map mod: the surface around you from above, north at the top, one letter per cell and one cell every `step` blocks.

        {"x0", "z0": the first cell of the first row, "step", "legend": {letter: block}, "rows": [text, ...],
        "biomes": {name: {"nearest": [x, z], "away", "cells"}}}; heights=True adds "heights", a row of numbers for each row.
        radius up to 160 (default 64), step 1 to 32 (default 8), at most 65 cells in a row. " " is land that is not loaded.
        Grass and flowers are left out. Under a roof, as in the Nether, it shows the level where you are. Takes no time.
        """
        return self.act("map", radius=radius, step=step, heights=heights)

    #]

    def inspect(self, pos, face=None):
        """One block in sight, up to 6 blocks away:
        #[the_one_probe
        state, The One Probe, contents, settings.
        #]
        #[!the_one_probe
        state, "probe" (the overlay that mods show for it), contents, settings.
        #]
        """
        return self.act("inspect", **_xyz(pos), face=face)

    #[tooltips
    def inspect_entity(self, entity):
        """What the overlay says about an entity in sight. entity: the number from look()."""
        return self.act("inspect_entity", entity=entity)

    def tooltip(self, item=None, meta=None, slot=None, window_slot=None):
        """The tooltip of an item with shift held, also its ore dictionary names and "nbt", its tag with up to 6,000 characters.

        Any item of the game by id and meta, as in the recipe viewer, or the stack in an inventory slot (default: the held
        item) or in a slot of the open window. The texts of the pack are there too: how to get something, what is locked.
        """
        return self.act("tooltip", item=item, meta=meta, slot=slot, window_slot=window_slot)

    #]
    def messages(self):
        """Chat and title messages since the last call. "links" are the parts you can click: run_command goes to chat()."""
        return self.act("messages")["messages"]

    # --- Moving ---------------------------------------------------------------------------------------------

    def move(self, pos, near=None, sprint=None, max_drop=None):
        """Walk, climb, swim, or fly if you are flying, to a cell.

        #[!open_world
        With near: until the block is at most that far from your eyes (you reach 4.5). sprint: run on straight parts.
        #]
        #[open_world
        With near: until the block is at most that far from your eyes (you reach 4.5), if possible where you see it.
        sprint: run on straight parts. It finds ways of 100 blocks and more through the land that is loaded around you. Go in
        stages when it is further; map() has the heights. The way keeps clear of lava and fire. You stop when half of your
        health is gone meanwhile.
        #]
        max_drop: the deepest fall on the way, in blocks (default 3, which does not hurt). Falls into water can be deeper.
        """
        return self.act("move", **_xyz(pos), near=near, sprint=sprint, max_drop=max_drop)

    def jump_to(self, pos):
        """Jump to a cell, with a run-up and sprinting if that is needed. Refused if no jump from around here gets there."""
        return self.act("jump_to", **_xyz(pos))

    def walk(self, ticks, yaw=None, forward=None, strafe=None, sprint=None, jump=None):
        """Hold the movement keys for some ticks: forward and strafe (positive is left) from -1 to 1. Nothing stops you
        at an edge unless you sneak. yaw turns you first."""
        return self.act("walk", ticks=ticks, yaw=yaw, forward=forward, strafe=strafe, sprint=sprint, jump=jump)

    def fly(self, on=True):
        """Start or stop flying, if something lets you fly. In flight, move goes through the air."""
        return self.act("fly", on=on)

    def sneak(self, on=True):
        """Hold or release the sneak key. It stays that way.
        #[elevator
        On an elevator block, pressing it takes you down.
        #]
        #[veinminer

        While you sneak, some tools break all connected blocks of a kind at once (VeinMiner, see mine()).
        #]
        """
        return self.act("sneak", on=on)

    def jump(self, times=None):
        """Jump on the spot, up to 100 times.
        #[elevator
        On an elevator block it takes you up; landing on a squeezer presses its plate.
        #]
        """
        return self.act("jump", times=times)

    def turn(self, yaw=None, pitch=None, pos=None):
        """Look in a direction, or at a point (whole numbers: the middle of that block)."""
        return self.act("turn", x=pos[0], y=pos[1], z=pos[2]) if pos is not None else self.act("turn", yaw=yaw, pitch=pitch)

    def advance(self, ticks):
        """Wait, up to 24000 ticks.
        #[open_world
        It ends early, with "stopped", when a creature hits you or half of your health is gone.
        #]
        """
        return self.act("advance", ticks=ticks)

    def respawn(self):
        """Press the respawn button after death.
        #[waypoints
        The map mod marks the place where you died, as "Death 1" and so on.
        #]
        """
        #[waypoints
        s = self.status()
        if s.get("health") == 0:
            deaths = sum(w["kind"] == "death" for w in self._places().values())
            self.waypoint(f"Death {deaths + 1}", s["block"], s["dimension"], {"tick": s["tick"]}, "death")
        #]
        return self.act("respawn")

    # --- Hands ----------------------------------------------------------------------------------------------

    def hold(self, slot=None, item=None, meta=None):
        """Take an inventory slot (0-8 is the hotbar) or an item in hand. Closes an open window."""
        return self.act("hold", slot=slot, item=item, meta=meta)

    def empty_hand(self):
        """Hold an empty hotbar slot. Picked up items fill the first free slot, so this takes the last one.

        With a full hotbar it first shift-clicks a stack into the main inventory. Close other windows before. Refused if
        the whole inventory is full.
        """
        used = {s["slot"] for s in self.inventory()["slots"]}
        free = [i for i in range(9) if i not in used]
        if not free:
            self.transfer(36 + 6)
            free = [6]
        return self.hold(slot=free[-1])

    def left_click(self, pos, face=None, times=None, ticks=None):
        """Hit a block, once every `ticks` (default 8), up to 1000 times. What it drops lies on the floor, see pick_up().

        Returns "health": some hits hurt. mine() is for breaking a block."""
        return self.act("left_click", **_xyz(pos), face=face, times=times, ticks=ticks)

    def mine(self, pos, face=None):
        """Hold the left button until the block breaks. The drops lie on the floor, see pick_up().
        #[open_world
        You let go when half of your health is gone meanwhile.
        #]
        #[veinminer

        VeinMiner: with a diamond or iron hammer, a diamond or golden pickaxe, a steel or diamond axe, most shovels, shears
        and some other tools, breaking a block while you sneak also
        breaks the blocks of the same kind that touch it, one per tick after the first. Each wears the tool.
        #]
        """
        return self.act("mine", **_xyz(pos), face=face)

    #[ore_excavation
    def excavate(self, pos, face=None, shape=None):
        """Mine a block with the key of Ore Excavation held: the blocks of its kind that touch it break too, up to 127.

        For veins, trees and tunnels. It costs hunger and wears the tool for every block, and needs a tool that harvests the
        block. shape: "connected" (default), or a shape through the side `face` of the block, such as "1x2", "3x3" or "5x5".
        """
        return self.act("excavate", **_xyz(pos), face=face, shape=shape)

    #]
    def right_click(self, pos, face=None, hit=None, sneak=None, times=None, ticks=None):
        """Use a block, or use or place the held item on it, up to 1000 times. hit: [x, y, z] on the block, 0 to 1.

        A placed block goes to the side `face` (up, down, north, south, east, west) of the block you click. You cannot
        place one where you stand: "used" is then false."""
        return self.act("right_click", **_xyz(pos), face=face, hit=hit, sneak=sneak, times=times, ticks=ticks)

    def use(self, ticks=None, sneak=None):
        """Right click in the air with the held item: eat, drink, put armour on, open a bag, or pour where you look. A book opens with gui_use()."""
        return self.act("use", ticks=ticks, sneak=sneak)

    def swap_hands(self):
        """Exchange the held item with the one in the other hand, for example to carry a shield there."""
        return self.act("swap_hands")

    def attack(self, entity, times=None):
        """Hit an entity in reach (3 blocks), each time when the weapon has recovered. entity: the number from look."""
        return self.act("attack", entity=entity, times=times)

    def fight(self, entity, ticks=None, stop_health=None, follow=None):
        """Follow an entity and hit it, for up to `ticks` (default 200), until it is dead or your health is at most
        stop_health (default 6). A shield in the other hand is held up between the hits."""
        return self.act("fight", entity=entity, ticks=ticks, stop_health=stop_health, follow=follow)

    def shoot(self, entity, ticks=None):
        """Draw the bow in your hand for `ticks` (default 20, a full draw), aim at an entity and let go."""
        return self.act("shoot", entity=entity, ticks=ticks)

    #[controls
    def scan(self, radius=None):
        """What moves around you, short and fast, for loops that react within ticks. Takes no game time. radius up to 64 (default 32).

        {"tick",
         "me": {"at": your feet, "eyes": their height above it, "speed": blocks in the last tick, "yaw", "pitch", "health", "absorption",
                "on_ground", "weapon": how far it has recovered, 1 is a full strike, "uses": {"item", "ticks"} while the right button is down,
                "main_hand_blocked", "other_hand_blocked": the part of its cooldown that is left, "food", "sneaking"},
         "entities": the nearest first, only those in sight: [{"entity": its number, "name", "type", "at": its feet, "size": [width, height],
                "speed", "distance": from your eyes to its box, "yaw": where it looks, "hostile", "health", "max_health", "holds",
                "uses": what it draws or raises and since when, "red": ticks since a hit in which another one does little,
                "signs": what else can be seen of it, such as swings, aims, swells, or a state that its mod draws, "part_of"}],
         "projectiles": [{"entity", "name", "type", "at", "size", "speed", "distance", "yours"}],
         "boss_bars": [{"name", "full": from 0 to 1}]}
        Some mods draw a bar of their own: see hud()."""
        return self.act("scan", radius=radius)

    def step(self, ticks=None, forward=None, strafe=None, jump=None, sneak=None, sprint=None, look=None, yaw=None, pitch=None,
             attack=None, use=None, stop_on_hit=None):
        """Hold several keys together for some ticks (default 1, up to 200), then let go. What you do not name is not pressed.

        forward and strafe (positive is left): from -1 to 1. sneak stays as it is unless you give it. look: the number of an entity, which
        you then keep in view, or a point [x, y, z]; or yaw and pitch. An entity that is dead or out of sight by now is Refused.
        attack: one left click, in the first tick, on what the crosshair is on: an entity up to 3 blocks away. use: the right button, down
        for all these ticks. As long as the next step holds it too, it was never released: so a bow is drawn over several steps and shoots
        when a step comes without it, and a shield stays up. While an item is in use a left click does nothing; it comes a tick after the release.
        stop_on_hit: end early when you lose health.
        Returns "ticks", "at", "speed", "health", "on_ground", "weapon", "uses", "struck": what each left click was on, "lost_health": who else
        lost health meanwhile, "hurt_by", and "stopped" with the reason if it ended early. Nothing keeps you from edges."""
        at = {} if look is None else {"entity": look} if isinstance(look, int) else dict(zip("xyz", look))
        return self.act("step", ticks=ticks, forward=forward, strafe=strafe, jump=jump, sneak=sneak, sprint=sprint, yaw=yaw, pitch=pitch,
                        attack=attack, use=use, stop_on_hit=stop_on_hit, **at)

    #]
    def interact(self, entity):
        return self.act("interact", entity=entity)

    # --- Items and windows ------------------------------------------------------------------------------------

    def inventory(self):
        """Your slots: 0-8 hotbar, 9-35 main, 36-39 boots to helmet, 40 offhand."""
        return self.act("inventory")

    def count(self, item, meta=None):
        """How many of an item you carry."""
        return sum(s["count"] for s in self.inventory()["slots"]
                   if s["item"] == item and (meta is None or s["meta"] == meta))

    def pick_up(self, radius=8):
        """Walk to the items on the floor around you, one after the other, and return {"gained": ..., "left": ..., "free_slots": ...}.

        Items are picked up by walking over them, not before half a second (hits) or two seconds (thrown) have passed. With
        0 free slots only what fits on a stack that you have is picked up; the rest stays on the floor and is gone after 5 minutes.
        """
        self.advance(10)
        before = _totals(self.inventory())
        for i in self.look(radius=radius, kind="items")["items"]:
            try:
                self.move(i["at"])
            except Refused:  # not a place to stand on, for example the top of a plant: go near it
                try:
                    self.move(i["at"], near=2)
                except Refused:
                    pass
        self.advance(40 if self.look(radius=radius, kind="items")["items"] else 1)
        now = self.inventory()
        after = _totals(now)
        return {"gained": {k: n - before.get(k, 0) for k, n in after.items() if n > before.get(k, 0)},
                "left": self.look(radius=radius, kind="items")["items"], "free_slots": now.get("free_slots")}

    def drop(self, slot=None, count=None, into=None):
        """Throw items away in the direction you look: the held stack, or an inventory slot, or `count` of it one by one.

        into: [x, y, z] of a basin, cauldron or fluid, and it aims so that the items fall in. Best from one block
        higher right beside it. One in four or so still lands on the rim: look(kind="items") shows it, pick it up and throw again."""
        return self.act("drop", slot=slot, count=count, **(_xyz(into) if into else {}))

    def window(self):
        """The open window (or your own inventory window) with its slot numbers.
        #[opencomputers

        "accepts" says what a slot of a computer or assembler takes, or that it is a "filter" for set_filter.
        #]
        """
        return self.act("window")

    def click_slot(self, slot, button=None, mode=None):
        """A raw click. mode: pickup, quick_move, swap, throw, quick_craft or pickup_all; slot -999 is outside."""
        return self.act("click_slot", slot=slot, button=button, mode=mode)

    def transfer(self, slot, to=None, count=None):
        """Shift-click a window slot, or move a number of items from it to another window slot."""
        return self.act("transfer", **{"from": slot}, to=to, count=count)

    #[screens
    def gui(self):
        """What the open window of a mod shows besides its slots. window() has the slots.

        Every place "at" is [x, y] in pixels from the upper left corner of the window.
        "buttons" and "fields" for text; "off" means that it cannot be used now.
        "texts" that are always there; with "step" they have several lines, and each is that many pixels below the one before.
        "pictures" of items outside the slots.
        "slot_rows": the numbers of the slots of window() as they stand there, from top to bottom and from left to right.
        "spots": where a text comes up under the pointer. These are bars, tanks, tabs and icons, and you can click many of them.
        """
        return self.act("gui")

    def gui_click(self, name=None, at=None, slot=None, button=0, shift=None, ctrl=None):
        """Click on the screen, and return it as gui() does.

        name: what the button or spot says, on it or under the pointer. Or give at=[x, y], or slot, the number of a slot in window():
        only the click of the screen does something special that the mod has for that slot. button: 0 left, 1 right.
        """
        return self.act("gui_click", name=name, slot=slot, button=button, shift=shift, ctrl=ctrl, **_at(at))

    def gui_type(self, text, clear=None, enter=None):
        """Write into the text field that has the focus; click on a field first. clear (True unless you say so): replace what is there."""
        return self.act("gui_type", text=text, clear=clear, enter=enter)

    def gui_key(self, key):
        """Press a letter or enter, escape, tab, backspace, delete, up, down, left, right, home, end, page_up, page_down, f1 to f12."""
        return self.act("gui_key", key=key)

    def gui_scroll(self, at, steps):
        """Turn the wheel of the mouse with the pointer there: steps up, or down with a negative number."""
        return self.act("gui_scroll", steps=steps, **_at(at))

    def gui_drag(self, at, to):
        """Hold the left button from one place to another, for sliders."""
        return self.act("gui_drag", to_x=to[0], to_y=to[1], **_at(at))

    def gui_draw(self, lines):
        """Draw lines with the left button, [[x, y, to_x, to_y], ...], while shift stays down. For the constellations of Astral Sorcery.

        Their screens show "stars": [{"points": [[x, y], ...], "lines": [[i, j], ...]}], the bigger stars that belong together; "lines"
        joins points by their number, and it is there on papers and for what you have discovered. Draw all lines in one call.
        What the looking glass and the observatory show depends on where you look: turn() while the screen is open, then gui().
        "cut" means that some stars are still outside of the frame.
        """
        return self.act("gui_draw", lines=lines)

    def gui_use(self, pos=None):
        """Right click with the item in your hand, or on a block with it, where that only opens a screen: books and tablets."""
        return self.act("gui_use", **_xyz(pos)) if pos else self.act("gui_use")

    def read_book(self, search=None):
        """The pages of the book or manual in your hand. It turns the pages for you and changes nothing.

        Each page: {"path": what leads there, "text", and what it draws: "structures" of blocks as layers, "items", "pictures" in words}.
        search: only pages with these words. A large book has more than 100,000 letters, so do not print all of it.
        Some books hide what you have not learned yet, as they do for everybody.
        """
        known = {}
        if os.path.exists(PICTURES):
            with open(PICTURES, encoding="utf-8") as f:
                known = json.load(f)
        out = self.act("read_book")
        pages = out["pages"]
        if out.get("problems"):
            print(f"({len(out['problems'])} pages of this book could not be opened.)")
        for p in pages:
            pictures = [known[x] for x in p.pop("pictures", []) if x in known]
            if pictures:
                p["pictures"] = pictures
        words = (search or "").lower().split()
        return [p for p in pages if all(w in json.dumps(p, ensure_ascii=False).lower() for w in words)]

    def mod_keys(self):
        """The keys that mods add to the settings: [{"mod", "key"}]. Most do something with what you hold or wear."""
        return self.act("mod_keys")["keys"]

    def mod_key(self, key, mod=None):
        """Press one of mod_keys(), for example "Open Spell Library". If a window or screen opens, you get what gui() shows.

        To press it with shift, sneak(True) first. mod: its id, when two mods have a key with this name.
        """
        return self.act("mod_key", key=key, mod=mod)


    def hud(self):
        """What mods draw over the game for what you look at (turn(pos=...) first), hold and wear, while no window is open:
        {"looks_at", "mods": [{"mod", "texts", "pictures": items}]}. For example the recipe that lies on a pyre, the result of a runic
        altar, the setting of a tool. Many of them want the tool of their mod in your hand. Bars without a text are not in it.
        """
        return self.act("hud")
    #]
    #[window_buttons
    def press(self, button, value=None):
        """Press a button of the open window, choose from a list or fill a field, and return the window.

        window() lists them under "buttons" with their values, and under "shows" what the window displays besides its slots.
        configure(pos, button, value) does the same with a block in reach whose window is not open.
        """
        return self.act("press", button=button, value=value)

    def ghost(self, slot, item=None, meta=None, count=None, nbt=None):
        """Put the picture of an item into a filter or pattern slot, as when you drag it there from the recipe viewer.

        window() marks such slots with "accepts": "ghost". Nothing is used up. Without item the slot is emptied.
        """
        return self.act("ghost", slot=slot, item=item, meta=meta, count=count, nbt=nbt)

    #]
    #[storage_network
    def network(self, search=None):
        """What the storage network holds whose terminal is open: up to 200 kinds, the largest amounts first.

        search: words of the name or id. "craftable" items can be asked for with network_craft(). To put something in,
        shift-click it: transfer(slot). "nbt" is cut after 200 characters here.
        """
        return self.act("network", search=search)

    def network_take(self, item, count=1, meta=None, nbt=None):
        """Take items out of the network whose terminal is open. nbt: a text that the tag must contain."""
        return self.act("network_take", item=item, count=count, meta=meta, nbt=nbt)

    def network_craft(self, item, count=1, meta=None, nbt=None):
        """Ask the network to craft something, and return the window with the plan.

        "shows" has what it takes and what is missing; press("start") starts the job. If the plan is still being
        calculated, look again with window().
        """
        return self.act("network_craft", item=item, count=count, meta=meta, nbt=nbt)

    #]
    def close(self):
        return self.act("close")

    def craft(self, item=None, count=None, meta=None, recipe=None, nbt=None):
        """Craft in the open window's grid, or in the 2x2 grid of your inventory. count: how many items you want.

        nbt: a text that the tag of the result must contain, for items that differ only in their tag.
        #[refined_storage
        It takes the result with a shift-click. In the crafting station a shift-click leaves out what some items get when
        they are crafted, such as the energy tag of a Refined Storage controller; a click on the result slot does not.
        #]
        #[!refined_storage
        It takes the result with a shift-click.
        #]
        """
        return self.act("craft", item=item, count=count, meta=meta, recipe=recipe, nbt=nbt)

    def configure(self, pos, setting, value):
        """Press a button or fill a field in a machine's window. inspect() lists the settings under "details".

        It opens the window with an empty hand and closes it again, so you need a free hotbar slot and the block in
        reach and in sight. A window you already opened stays open. Examples of settings: side_up, auto_output,
        #[opencomputers
        redstone, mode and product (Thermal Expansion), click and speed (auto clicker), quest (submission station),
        input_side and limit (energy meter), enter (Compact Machine).
        OpenComputers: assemble (assembler), power (case, robot). Refined Storage: type, mode, compare, redstone_mode,
        access_type, priority, processing_pattern, create_pattern and more. EnderIO conduits: "west.item.mode",
        #]
        #[!opencomputers
        redstone, mode and product (Thermal Expansion), quest (submission station). EnderIO conduits: "west.item.mode",
        #]
        "west.item.extract_when", "west.redstone.mode", "west.redstone.read_color", "west.redstone.emit_color".
        EnderIO machines and capacitor banks: side_up, side_down, side_north and so on, to none, pull, push, push_pull or
        disabled. Their own window shows the sides on a model that turns, which you cannot see.
        Sequential Fabricator: open it, put ghosts of the held item in its crafting grid with click_slot, then set
        recipe to "set" while the window is open. Augments go into the window slots from first_augment_slot on.
        #[nuclearcraft
        NuclearCraft machines: redstone_control (true, false); slot_N_SIDE and tank_N_SIDE with SIDE down, up, north,
        south, west or east, to in, out or none; slot_N_output and tank_N_output to default, void_excess or void
        ("void" also destroys what is in there); empty_tank N destroys the content of tank N. Their upgrades go in
        through the window or with a right click: one per click, the whole stack when you sneak. Fusion core:
        input_tanks_separated, void_unusable_input, void_excess_output, alternate_comparator (true, false), empty_tank.
        #]
        Modular Machinery controllers have no buttons; inspect() shows the structure, status and progress.
        Enchanting table: open it, put the item and lapis lazuli in with transfer, read the "offers" of inspect(), then
        set enchant to 1, 2 or 3. Anvil: open it, put the item in, set name, take the result.
        """
        return self.act("configure", **_xyz(pos), setting=setting, value=value)

    #[opencomputers
    # --- Computers (OpenComputers): pos is a screen block or a robot in reach -----------------------------------
    # There is no internet: an internet card opens no connection.

    def screen(self, pos, wait=None, until=None):
        """Read the text of a screen: "lines", its size, and "running" for a robot.

        wait: wait up to so many ticks, until the text `until` is on the screen, or without it until the screen has
        not changed for 40 ticks. A computer switched off shows no lines.
        """
        return self.act("screen", **_xyz(pos), wait=wait, until=until)

    def type_text(self, pos, text):
        """Type on the keyboard, 2 ticks per letter. A line break in the text presses Enter."""
        return self.act("type_text", **_xyz(pos), text=text)

    def press_key(self, pos, key, times=None):
        """Press a key: a character, enter, backspace, tab, up, down, left, right, home, end, pageup, pagedown,
        insert, delete, f1 to f12, or a combination such as "ctrl+s"."""
        return self.act("press_key", **_xyz(pos), key=key, times=times)

    def paste_text(self, pos, text):
        """Paste up to 1024 characters at once, 5 ticks."""
        return self.act("paste_text", **_xyz(pos), text=text)

    #]
    #[refined_storage
    # --- Refined Storage: these work in the window you opened -----------------------------------------------------

    def grid(self, search=None):
        """What the open grid lists. "craftable" items can be ordered with grid_craft; count 0 means none is stored.

        To store items, shift-click them in the grid's window: transfer(slot) without a target.
        """
        return self.act("grid", search=search)

    def grid_take(self, item, count=None, meta=None, nbt=None):
        """Take items from the open grid into your inventory. One tick per stack, and per item of a smaller rest."""
        return self.act("grid_take", item=item, count=count, meta=meta, nbt=nbt)

    def grid_craft(self, item, count=None, meta=None):
        """Order autocrafting in the open grid. It starts only when the "preview" shows nothing missing."""
        return self.act("grid_craft", item=item, count=count, meta=meta)

    def grid_recipe(self, item=None, meta=None, recipe=None, inputs=None, outputs=None):
        """Put a recipe in the open crafting grid or pattern grid, like the plus button of JEI.

        A crafting grid takes the ingredients from the storage and your inventory; click the "crafting result" slot to
        craft. A pattern grid only writes them down. With its setting processing_pattern on, give inputs and outputs
        as lists of {"item", "meta", "count"} or {"fluid", "mB"} instead of an item.
        """
        return self.act("grid_recipe", item=item, meta=meta, recipe=recipe, inputs=inputs, outputs=outputs)

    def set_filter(self, slot, item=None, meta=None, count=None, fluid=None):
        """Set a slot of the open window that window() marks as "filter" or "fluid filter". Without item: empty it."""
        return self.act("set_filter", slot=slot, item=item, meta=meta, count=count, fluid=fluid)

    #]
    #[integrated_dynamics
    # --- Integrated Dynamics and Integrated Tunnels: these work in the window you opened ------------------------------
    # Click a part on a cable with right_click(pos, face=its side) to open it.

    def logic(self, search=None):
        """Read the open window: the aspects of a part with their card slots, its settings, or a logic programmer's elements."""
        return self.act("logic", search=search)

    def logic_program(self, element=None, value=None, label=None):
        """Logic programmer: choose an element, fill in its text field, name the card.

        Then put variable cards in the "input_slots" and an empty one in the "write_slot" with transfer. "problem" says
        what is still missing.
        """
        return self.act("logic_program", element=element, value=value, label=label)

    def logic_settings(self, aspect=None):
        """Open the settings of the part, or of one of its aspects."""
        return self.act("logic_settings", aspect=aspect)

    def logic_set(self, setting, value):
        """Change a value in the settings window. logic() lists the settings."""
        return self.act("logic_set", setting=setting, value=value)

    #]
    #[galacticraft
    # --- Galacticraft ---------------------------------------------------------------------------------------------

    def space(self):
        """The Galacticraft displays: oxygen in both tanks, temperature, and the rocket or lander you sit in.

        A rocket shows phase, countdown and fuel. With the planet map open, "destinations" lists where you can go.
        inspect() shows the buttons of Galacticraft machines as settings for configure(): "enabled" for machines with
        a switch, and "page" and "unlock" for the pages of the NASA Workbench.
        """
        return self.act("space")

    def space_gear(self):
        """Open the Galacticraft tab of the inventory. Its slots: 40 mask, 41 oxygen gear, 42 and 43 oxygen tanks,
        44 parachute, 45 frequency module, 46-49 thermal padding from helmet to boots, 50 shield controller."""
        return self.act("space_gear")

    def vehicle_window(self):
        """Open the cargo window of the rocket you sit in. interact() with a landed, empty lander opens that one."""
        return self.act("vehicle_window")

    def launch(self):
        """Press space in a rocket. Read messages() after it. The countdown takes 400 ticks, then it flies by itself."""
        return self.act("launch")

    def travel(self, to):
        """Choose one of the "destinations" of space() on the planet map. The map opens above the atmosphere."""
        return self.act("travel", to=to)

    def land(self, x=None, z=None, thrust=None, ticks=None):
        """Hold the keys of a lander until it stands on the ground or `ticks` are over; call it again to go on.

        thrust (default True) holds space, which brakes. x and z: fly towards that place on the way down (only the
        Moon lander can be steered). On the ground, sneak() gets you out.
        """
        return self.act("land", x=x, z=z, thrust=thrust, ticks=ticks)

    def survey(self, radius=None, step=None):
        """Look over the land from where you are: a grid of ground heights, one row per z, `step` blocks per cell.

        "highest" and "lowest" are the heights of the highest and lowest ground you can see in the cell, null where
        nothing is in sight. "top_blocks" counts what the ground is made of. Takes no time.
        """
        return self.act("survey", radius=radius, step=step)

    #]
    #[chunks
    # --- Claimed chunks (FTB Utilities) ------------------------------------------------------------------------

    def chunks(self):
        """The screen with the claimed chunks: {"chunk": [x, z] where you are, "claimed", "max_claimed", "loaded", "max_loaded", "mine": [{"chunk",
        "dimension", "loaded"}] in all dimensions, "x0", "z0": the first chunk of the first row, "rows": 15 rows of 15 chunks around you, north at
        the top}. "." is free, "C" claimed by you, "L" claimed and kept loaded, "x" somebody else's. Takes no time.

        A chunk is 16 by 16 blocks from the bottom to the top of the world; its numbers are those of a block divided by 16 and rounded down.
        Only what is near you or in a loaded chunk goes on: machines, plants, creatures. All chunks of a factory must be loaded, also those that
        its pipes and cables cross.
        """
        return self.act("chunks")

    def chunks_set(self, action, chunks=None):
        """action: claim, unclaim, load (keep loaded while you are away; it claims the chunk first if it is free) or unload.

        chunks: a list of [x, z] in chunk numbers, up to 7 chunks from yours; without it the chunk where you stand. Returns the counts and rows
        of chunks(), and "refused" with the chunks for which the mod did not do it, mostly because the maximum is reached.

        From any distance chat("/chunks unload_all") stops loading all your chunks and chat("/chunks unclaim_all") gives them all back; with the
        number of a dimension behind it only those of that dimension.
        """
        if chunks is None:
            x, _, z = self.status()["block"]
            chunks = [[x // 16, z // 16]]
        return self.act("chunks_set", action=action, chunks=[list(c) for c in chunks])

    #]
    #[waypoints
    # --- Waypoints of the map mod ------------------------------------------------------------------------------

    def _places(self):
        try:
            with open(WAYPOINTS, encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return {}

    def _keep_places(self, places):
        with open(WAYPOINTS + ".new", "w", encoding="utf-8") as f:
            json.dump(places, f, indent=1)
        os.replace(WAYPOINTS + ".new", WAYPOINTS)

    def waypoint(self, name, pos=None, dimension=None, note=None, kind="place"):
        """Mark a place on the map, by default the block where you stand. The same name again replaces the old one. Takes no time.

        note: text, or any lists and dicts, for what you want to know when you are far away. A register of your bases can be waypoints of
        kind "base" with a note of what stands and is stored there. kind is any word of yours; waypoints(kind) lists one kind.
        """
        if pos is None or dimension is None:
            s = self.status()
            pos, dimension = s["block"] if pos is None else pos, s["dimension"] if dimension is None else dimension
        places = self._places()
        places[name] = {"pos": list(_xyz(pos).values()), "dimension": dimension, "kind": kind, "note": note}
        self._keep_places(places)
        return {"name": name, **places[name]}

    def waypoints(self, kind=None, dimension=None):
        """The marked places: [{"name", "pos", "dimension", "kind", "note", "away": blocks from you, None in another dimension}], nearest first."""
        s = self.status()
        out = []
        for name, w in self._places().items():
            if kind in (None, w["kind"]) and dimension in (None, w["dimension"]):
                away = round(math.dist(s["position"], w["pos"])) if w["dimension"] == s["dimension"] else None
                out.append({"name": name, **w, "away": away})
        return sorted(out, key=lambda w: (w["away"] is None, w["away"] or 0, w["dimension"], w["name"]))

    def waypoint_delete(self, name):
        """Take a mark off the map."""
        places = self._places()
        if name not in places:
            raise Refused(f"there is no waypoint {name!r}")
        del places[name]
        self._keep_places(places)

    #]
    # --- Quest book and chat ------------------------------------------------------------------------------------

    def quests(self, state=None):
        """The quest book. state: open (default), all, locked, unlocked, unclaimed, completed or repeatable.

        A quest that wants items completes by itself, a few seconds after you carry them all with no window open, unless
        they must be handed in. It is then "unclaimed" until quest_claim(), or "completed" if it has no reward.
        A repeatable quest can be done again some time after its reward was claimed; quest() shows the ticks left.
        """
        return self.act("quests", state=state)

    def quest(self, quest_id):
        """One quest: text, tasks with progress, and rewards. "choose_one" lists rewards of which you get one."""
        return self.act("quest", id=quest_id)

    def quest_claim(self, quest_id, choice=None):
        """Take the reward of a completed quest. choice: the number of the item under "choose_one"."""
        return self.act("quest_claim", id=quest_id, choice=choice)

    def quest_check(self, quest_id):
        """Press the quest's button: tick its checkbox, or detect or hand in what it wants. Refused if it is complete."""
        return self.act("quest_check", id=quest_id)

    def chat(self, command):
        """Send a chat line, or a command with a slash. The answer has the messages of the next second.

        #[veinminer
        The commands you may use: /teamislands myisland (back to the place where you started), /veinminer mode sneak or
        no_sneak (when VeinMiner works), /trash_can (a window that destroys what you leave in it), /foodlist,
        /gamestage info, and a command behind a link that a quest gives you, see messages().
        #]
        #[!veinminer
        The commands you may use: {{commands}}.
        #]
        """
        return self.act("chat", command=command)


def _at(place):
    return {} if place is None else {"x": place[0], "y": place[1]}


def _xyz(pos):
    x, y, z = (math.floor(v) for v in pos)
    return {"x": x, "y": y, "z": z}


def _totals(inventory):
    out = {}
    for s in inventory["slots"]:
        key = f"{s['item']}:{s['meta']}"
        out[key] = out.get(key, 0) + s["count"]
    return out
