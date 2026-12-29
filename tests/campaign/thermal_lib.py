"""Scenes of test_thermal.py. The referee gives items and makes a room; the rest is done with agent verbs."""
import json

from forge_lib import Lab, Refused, add, near  # noqa: F401  (forge_lib sets the import path)

CELL = "thermalexpansion:cell"
# What the creative catalogue has for the creative energy cell: it gives any amount of energy and never empties.
CREATIVE = '{Creative:1b,Level:4b,Energy:25000000,Facing:3b,RSControl:0b,SideCache:[B;1b,1b,1b,1b,1b,1b],Recv:0,Send:25000}'
MACHINE = "thermalexpansion:machine"


class Bench(Lab):
    def room(self, kind):
        """referee: as in Lab, but returns only the corner. Snow would cover the floor, so the weather is cleared."""
        self.cmd("weather clear 1000000")
        try:
            super().room(kind)
        except Refused:
            # The first fill can come before the land is loaded.
            super().room(kind)
        return self.low

    def slot(self, item, meta=None, section=None):
        """The number of a window slot with this item, in the player's part unless a section is given."""
        for s in self.g.window()["slots"]:
            mine = s["section"] != "window"
            if s.get("item") == item and meta in (None, s.get("meta")) and (s["section"] == section if section else mine):
                return s["slot"]
        raise AssertionError(f"no {item} in the window")

    def open(self, pos):
        self.g.empty_hand()
        return self.click_face(pos)

    def put(self, pos, *items):
        """Open a block and move items into its slots: ("mod:name", slot, count, meta), the last two optional."""
        self.open(pos)
        for i in items:
            item, to, count, meta = (*i, None, None)[:4] if len(i) == 2 else (*i, None)[:4]
            self.g.transfer(self.slot(item, meta), to=to, count=count)
        self.g.close()

    def take(self, pos, *slots):
        """Shift-click slots of a block, all of its own ones without slots."""
        self.open(pos)
        out = {}
        for s in self.g.window()["slots"]:
            if s["section"] == "window" and s.get("item") and (not slots or s["slot"] in slots):
                r = self.g.transfer(s["slot"])
                for k, v in r.get("gained", {}).items():
                    out[k] = out.get(k, 0) + v
        self.g.close()
        return out

    def craft(self, table, *crafts):
        """Craft (item, meta, count) at a crafting station."""
        self.open(table)
        for item, meta, count in crafts:
            try:
                self.g.craft(item, meta=meta, count=count)
            except Refused as e:
                self.g.close()
                raise AssertionError(f"{item}:{meta}: {e}") from e
        self.g.close()

    def near(self, pos):
        self.g.move(pos, near=3.5)

    def set(self, pos, setting, value):
        self.near(pos)
        return self.g.configure(pos, setting, value)["details"]

    def power(self, pos, *sides):
        """A creative cell, a stand-in for the generators of earlier quests, that feeds these sides."""
        self.give((CELL, 1, 0, CREATIVE))
        self.place(pos, CELL)
        for side in sides:
            self.set(pos, "side_" + side, "output")

    def wait_for(self, pos, slot, count, ticks=2400):
        """Wait until a slot of a machine holds this many items."""
        for _ in range(ticks // 40):
            items = self.g.inspect(pos).get("contents", [])
            if sum(i["count"] for i in items if i["slot"] == slot) >= count:
                return True
            self.g.advance(40)
        return False

    def done(self, quest):
        """The quest book finds the quest finished, by itself or with its check button."""
        if quest in self.stale:
            print(f"     Q{quest} was already complete before this scene")
            return False
        for wait in (20, 60, 100):
            self.g.advance(wait)
            if self.g.quest(quest)["state"] in ("completed", "unclaimed"):
                return True
            self.g.quest_check(quest)
        return self.g.quest(quest)["state"] in ("completed", "unclaimed")

    def open_quests(self, *quests):
        needs = sorted({n for q in quests for n in self.needs[q]} - set(quests))
        self.s.admin("campaign_complete", name=self.name, quests=needs)
        self.g.advance(220)  # the book looks for newly opened quests every 200 ticks
        # A quest that something else completed before proves nothing.
        self.stale = {q for q in quests if self.g.quest(q)["state"] in ("completed", "unclaimed")}


def short(o, n=300):
    return json.dumps(o)[:n]
