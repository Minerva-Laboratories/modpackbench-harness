package modbench.play;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.util.List;
import java.util.Map;
import modbench.Items;
import modbench.play.windows.WindowParts;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.inventory.ClickType;
import net.minecraft.inventory.Container;
import net.minecraft.inventory.Slot;
import net.minecraft.item.ItemStack;

/** The player's inventory and open windows. Items only move through the clicks that the game itself handles. */
final class Windows {
    private static final int OUTSIDE = -999;

    private Windows() { }

    static void register(Map<String, Verb> verbs) {
        verbs.put("inventory", (bot, a) -> Plan.now(inventory(bot)));
        verbs.put("window", (bot, a) -> Plan.now(window(bot)));
        verbs.put("click_slot", Windows::clickSlot);
        verbs.put("transfer", Windows::transfer);
        verbs.put("drop", Windows::drop);
        verbs.put("press", Windows::press);
        verbs.put("ghost", Windows::ghost);
        verbs.put("network", (bot, a) -> Plan.now(WindowParts.network(bot.player(), a.text("search", ""))));
        verbs.put("network_take", Windows::networkTake);
        verbs.put("network_craft", (bot, a) -> new Plan().run(() -> WindowParts.request(bot.player(), a.text("item"), a.integer("meta", -1, -1, 32766),
                a.has("nbt") ? a.text("nbt") : null, a.integer("count", 1, 1, Integer.MAX_VALUE))).ticks(20).end(o -> window(bot).entrySet().forEach(e -> o.add(e.getKey(), e.getValue()))));
        verbs.put("close", (bot, a) -> new Plan().run(bot::closeWindow).ticks(1));
    }

    // --- Reading -----------------------------------------------------------------------------------------

    static String title(Bot bot) {
        Container c = bot.player().field_71070_bA;
        return bot.windowTitle != null ? bot.windowTitle : c.getClass().getSimpleName();
    }

    static JsonObject item(ItemStack s) {
        JsonObject o = Items.json(s);
        o.remove("groups");
        o.addProperty("name", Names.of(s));
        if (s.func_77984_f()) o.addProperty("uses_left", s.func_77958_k() - s.func_77952_i());
        if (s.func_77942_o()) {
            String nbt = s.func_77978_p().toString();
            o.addProperty("nbt", nbt.length() > 400 ? nbt.substring(0, 400) + "..." : nbt);
        }
        return o;
    }

    private static String section(int slot) {
        return slot < 9 ? "hotbar" : slot < 36 ? "main" : slot < 40 ? "armour" : "offhand";
    }

    private static JsonObject inventory(Bot bot) {
        EntityPlayerMP p = bot.player();
        JsonArray slots = new JsonArray();
        for (int i = 0; i < p.field_71071_by.func_70302_i_(); i++) {
            ItemStack s = p.field_71071_by.func_70301_a(i);
            if (s.func_190926_b()) continue;
            JsonObject o = new JsonObject();
            o.addProperty("slot", i);
            o.addProperty("section", section(i));
            item(s).entrySet().forEach(e -> o.add(e.getKey(), e.getValue()));
            slots.add(o);
        }
        JsonObject o = new JsonObject();
        o.add("slots", slots);
        o.addProperty("held_slot", p.field_71071_by.field_70461_c);
        int free = 0;
        for (ItemStack s : p.field_71071_by.field_70462_a) if (s.func_190926_b()) free++;
        o.addProperty("free_slots", free);
        return o;
    }

    /** Press a button of the open window, or change a field or list of it. */
    private static Plan press(Bot bot, Args a) {
        String button = a.text("button");
        return new Plan().run(() -> WindowParts.press(bot.player(), button, a.json.get("value"))).ticks(2).end(o -> window(bot).entrySet().forEach(e -> o.add(e.getKey(), e.getValue())));
    }

    /** The picture of an item in a filter or pattern slot, dragged there from the recipe viewer. */
    private static Plan ghost(Bot bot, Args a) {
        List<Slot> slots = bot.player().field_71070_bA.field_75151_b;
        Slot slot = slots.get(a.integer("slot", 0, slots.size() - 1));
        ItemStack item = !a.has("item") ? ItemStack.field_190927_a : Items.create(a.text("item"), a.integer("meta", 0, 0, 32766), a.integer("count", 1, 1, 64));
        if (a.has("nbt")) {
            try {
                item.func_77982_d(net.minecraft.nbt.JsonToNBT.func_180713_a(a.text("nbt")));
            } catch (net.minecraft.nbt.NBTException e) {
                throw new Refused("nbt: " + e.getMessage());
            }
        }
        return new Plan().run(() -> WindowParts.ghost(bot.player(), slot, item)).ticks(1).end(o -> {
            ItemStack in = slot.func_75211_c();
            o.add("slot_now", in.func_190926_b() ? null : item(in));
        });
    }

    private static Plan networkTake(Bot bot, Args a) {
        String id = a.text("item");
        int meta = a.integer("meta", -1, -1, 32766);
        String nbt = a.has("nbt") ? a.text("nbt") : null;
        int count = a.integer("count", 1, 1, 36 * 64);
        if (!cursor(bot).func_190926_b()) throw new Refused("there is an item on the cursor; put it down first");
        int before = carried(bot.player(), id, meta);
        int[] left = {count};
        Plan p = new Plan();
        for (int i = 0; i < 40; i++) {
            p.run(() -> {
                if (left[0] <= 0) return;
                int now = carried(bot.player(), id, meta);
                left[0] -= WindowParts.take(bot.player(), id, meta, nbt, left[0]);
                for (Slot s : bot.player().field_71070_bA.field_75151_b) {
                    if (cursor(bot).func_190926_b()) break;
                    if (Slots.mine(bot.player(), s) && s.getSlotIndex() < 36
                            && (!s.func_75216_d() || ItemStack.func_179545_c(s.func_75211_c(), cursor(bot)) && ItemStack.func_77970_a(s.func_75211_c(), cursor(bot)))) {
                        click(bot, s.field_75222_d, 0, ClickType.PICKUP);
                    }
                }
                if (carried(bot.player(), id, meta) == now) left[0] = 0;  // nothing more there, no power or no room
            });
            if (i < 1 || count > 64) p.ticks(1);
        }
        return p.end(o -> o.addProperty("taken", carried(bot.player(), id, meta) - before));
    }

    private static int carried(EntityPlayerMP p, String id, int meta) {
        int n = 0;
        for (ItemStack s : p.field_71071_by.field_70462_a) if (!s.func_190926_b() && Items.id(s).equals(id) && (meta < 0 || s.func_77952_i() == meta)) n += s.func_190916_E();
        return n;
    }

    private static JsonObject window(Bot bot) {
        EntityPlayerMP p = bot.player();
        Container c = p.field_71070_bA;
        for (Part part : Parts.ALL) part.window(bot, c);
        JsonObject o = new JsonObject();
        o.addProperty("title", c == p.field_71069_bz ? "inventory" : title(bot));
        o.addProperty("type", c.getClass().getSimpleName());
        JsonArray slots = new JsonArray();
        JsonArray empty = new JsonArray();
        for (Slot s : c.field_75151_b) {
            JsonObject x = new JsonObject();
            x.addProperty("slot", s.field_75222_d);
            boolean mine = Slots.mine(p, s);
            x.addProperty("section", Craft.isGrid(s) ? "crafting grid" : Craft.isOutput(s) ? "crafting result"
                    : mine ? section(s.getSlotIndex()) : "window");
            for (Part part : Parts.ALL) {
                String accepts = part.accepts(s);
                if (accepts != null) x.addProperty("accepts", accepts);
            }
            String accepts = mine ? null : WindowParts.accepts(p, s);
            if (accepts != null) x.addProperty("accepts", accepts);
            ItemStack in = s.func_75211_c();
            if (mine && in.func_190926_b()) {
                if (s.getSlotIndex() < 36) empty.add(s.field_75222_d);
                continue;
            }
            if (!in.func_190926_b()) item(in).entrySet().forEach(e -> x.add(e.getKey(), e.getValue()));
            slots.add(x);
        }
        o.add("slots", slots);
        o.add("your_empty_slots", empty);
        ItemStack cursor = p.field_71071_by.func_70445_o();
        if (!cursor.func_190926_b()) o.add("cursor", item(cursor));
        if (!bot.windowFields.isEmpty() && c != p.field_71069_bz) {
            JsonObject f = new JsonObject();
            bot.windowFields.forEach((k, v) -> f.addProperty(String.valueOf(k), v));
            o.add("fields", f);
        }
        WindowParts.of(p).describe(o);
        return o;
    }

    // --- Raw clicks --------------------------------------------------------------------------------------

    /** What the server does with a client's click (NetHandlerPlayServer.processClickWindow), without the prediction. */
    static ItemStack click(Bot bot, int slot, int button, ClickType type) {
        EntityPlayerMP p = bot.player();
        Container c = p.field_71070_bA;
        if (p.func_110143_aJ() <= 0) throw new Refused("you are dead; use respawn");
        if (slot != OUTSIDE && (slot < 0 || slot >= c.field_75151_b.size())) throw new Refused("no slot " + slot);
        p.func_143004_u();
        if (!c.func_75129_b(p) || p.func_175149_v() || !c.func_75145_c(p)) throw new Refused("the window does not react");
        ItemStack r = c.func_184996_a(slot, button, type, p);
        p.field_71137_h = true;
        c.func_75142_b();
        p.func_71113_k();
        p.field_71137_h = false;
        return r;
    }

    static ItemStack cursor(Bot bot) {
        return bot.player().field_71071_by.func_70445_o();
    }

    /** The slot of the open window that shows this inventory slot of the player. */
    static Slot shown(EntityPlayerMP p, int inventorySlot) {
        for (Slot s : p.field_71070_bA.field_75151_b) {
            if (Slots.own(p, s) == inventorySlot) return s;
        }
        throw new Refused("the open window does not show that slot; close it first");
    }

    static int find(EntityPlayerMP p, String id, int meta) {
        for (int i = 0; i < 36; i++) {
            ItemStack s = p.field_71071_by.func_70301_a(i);
            if (!s.func_190926_b() && Items.id(s).equals(id) && (meta < 0 || s.func_77960_j() == meta)) return i;
        }
        return -1;
    }

    static void swap(Bot bot, int inventorySlot, int hotbar) {
        click(bot, shown(bot.player(), inventorySlot).field_75222_d, hotbar, ClickType.SWAP);
    }

    private static Plan clickSlot(Bot bot, Args a) {
        String mode = a.text("mode", "pickup");
        ClickType type = null;
        for (ClickType t : ClickType.values()) if (t.name().equalsIgnoreCase(mode)) type = t;
        // Cloning is for creative mode; the game refuses it otherwise.
        if (type == null) throw new Refused("mode must be pickup, quick_move, swap, clone, throw, quick_craft or pickup_all");
        ClickType t = type;
        int slot = a.integer("slot");
        int button = a.integer("button", 0, 0, 10);
        return new Plan().run(() -> click(bot, slot, button, t)).ticks(1).end(o -> {
            ItemStack c = cursor(bot);
            o.add("cursor", c.func_190926_b() ? null : item(c));
            List<Slot> slots = bot.player().field_71070_bA.field_75151_b;
            if (slot >= 0 && slot < slots.size()) {
                ItemStack in = slots.get(slot).func_75211_c();
                o.add("slot_now", in.func_190926_b() ? null : item(in));
            }
        });
    }

    /** Put what is on the cursor back into the slot, or else into any slot of the player. */
    static void putBack(Bot bot, int slot) {
        if (cursor(bot).func_190926_b()) return;
        click(bot, slot, 0, ClickType.PICKUP);
        EntityPlayerMP p = bot.player();
        for (Slot s : p.field_71070_bA.field_75151_b) {
            if (cursor(bot).func_190926_b()) return;
            if (!Slots.mine(p, s) || s.getSlotIndex() >= 36) continue;
            ItemStack in = s.func_75211_c();
            if (in.func_190926_b() || ItemStack.func_179545_c(in, cursor(bot)) && ItemStack.func_77970_a(in, cursor(bot))) {
                click(bot, s.field_75222_d, 0, ClickType.PICKUP);
            }
        }
    }

    private static Plan transfer(Bot bot, Args a) {
        List<Slot> slots = bot.player().field_71070_bA.field_75151_b;
        int from = a.integer("from", 0, slots.size() - 1);
        ItemStack have = slots.get(from).func_75211_c().func_77946_l();
        if (have.func_190926_b()) throw new Refused("slot " + from + " is empty");
        if (!cursor(bot).func_190926_b()) throw new Refused("there is an item on the cursor; put it down first");
        Plan p = new Plan();
        if (!a.has("to")) {
            if (a.has("count")) throw new Refused("count needs a target slot: give to");
            p.run(() -> click(bot, from, 0, ClickType.QUICK_MOVE)).ticks(1);
        } else {
            int to = a.integer("to", 0, slots.size() - 1);
            int count = a.integer("count", have.func_190916_E(), 1, have.func_190916_E());
            if (to == from) throw new Refused("from and to are the same slot");
            if (!slots.get(to).func_75214_a(have)) throw new Refused("slot " + to + " does not take this item");
            int rest = have.func_190916_E() - count;
            p.run(() -> click(bot, from, 0, ClickType.PICKUP)).ticks(1);
            // Drop single items with the right button on the side that needs fewer clicks.
            boolean back = rest < count && slots.get(from).func_75214_a(have);
            for (int i = 0; rest > 0 && i < (back ? rest : count); i++) {
                p.run(() -> click(bot, back ? from : to, 1, ClickType.PICKUP)).ticks(1);
            }
            if (rest == 0 || back) p.run(() -> click(bot, to, 0, ClickType.PICKUP)).ticks(1);
            p.run(() -> putBack(bot, from)).ticks(1);
            // Some tables only look at their grid when a stack is put into it, not when it grows: take it up and put it back.
            if (count > 1 && Craft.isGrid(slots.get(to))) {
                for (int i = 0; i < 2; i++) p.run(() -> click(bot, to, 0, ClickType.PICKUP)).ticks(1);
            }
        }
        return p.end(o -> {
            ItemStack left = bot.player().field_71070_bA.field_75151_b.get(from).func_75211_c();
            int moved = have.func_190916_E() - (Items.id(left).equals(Items.id(have)) ? left.func_190916_E() : 0);
            o.addProperty("moved", moved);
            if (moved == 0) throw new Refused("nothing moved: " + stuck(bot, from, a.has("to") ? a.integer("to") : -1, have));
        });
    }

    /** Why an item stayed where it was, as far as a player sees it in the window. */
    private static String stuck(Bot bot, int from, int to, ItemStack item) {
        EntityPlayerMP p = bot.player();
        Container c = p.field_71070_bA;
        if (to >= 0) return "slot " + to + " has no room for it";
        if (c == p.field_71069_bz) return "the other part of your inventory has no room for it";
        if (!Slots.mine(p, c.func_75139_a(from))) {
            for (int i = 0; i < 36; i++) {
                if (room(p.field_71071_by.func_70301_a(i), item)) return "the window does not let it go with a shift-click";
            }
            return "your inventory has no room for it";
        }
        boolean takes = false;
        for (Slot s : c.field_75151_b) {
            if (Slots.mine(p, s) || Craft.isGrid(s) || Craft.isOutput(s) || !s.func_75214_a(item)) continue;
            if (room(s.func_75211_c(), item)) return "a shift-click does not put it into this window; give to";
            takes = true;
        }
        return takes ? "the window has no room for it" : "no slot of the window takes this item";
    }

    private static boolean room(ItemStack in, ItemStack item) {
        return in.func_190926_b() || in.func_190916_E() < in.func_77976_d() && ItemStack.func_179545_c(in, item)
                && ItemStack.func_77970_a(in, item);
    }

    private static Plan drop(Bot bot, Args a) {
        EntityPlayerMP p = bot.player();
        int slot = a.integer("slot", p.field_71071_by.field_70461_c, 0, 40);
        ItemStack s = p.field_71071_by.func_70301_a(slot);
        if (s.func_190926_b()) throw new Refused("slot " + slot + " is empty");
        int count = a.integer("count", s.func_190916_E(), 1, s.func_190916_E());
        Plan plan = new Plan();
        int window = shown(p, slot).field_75222_d;
        if (!cursor(bot).func_190926_b()) throw new Refused("there is an item on the cursor; put it down first");
        if (a.has("x")) {
            float[] aim = Throw.aim(p, a.pos());
            plan.run(() -> Move.look(bot.player(), aim[0], aim[1])).ticks(1);
        }
        if (count == s.func_190916_E()) return plan.run(() -> click(bot, window, 1, ClickType.THROW)).ticks(2);
        for (int i = 0; i < count; i++) plan.run(() -> click(bot, window, 0, ClickType.THROW)).ticks(1);
        return plan.ticks(1);
    }
}
