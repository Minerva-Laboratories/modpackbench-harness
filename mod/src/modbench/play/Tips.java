package modbench.play;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import modbench.Items;
import modbench.core.ClientSide;
import net.minecraft.enchantment.Enchantment;
import net.minecraft.entity.ai.attributes.AttributeModifier;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.inventory.EntityEquipmentSlot;
import net.minecraft.inventory.Slot;
import net.minecraft.item.Item;
import net.minecraft.item.ItemStack;
import net.minecraft.nbt.JsonToNBT;
import net.minecraft.nbt.NBTTagCompound;
import net.minecraft.nbt.NBTTagList;

/** The tooltip of an item with shift held: what the item says about itself, its enchantments, and what the pack adds. */
public final class Tips {
    /** Without the client code of the mods, an item says nothing about itself. */
    private static final boolean CLIENT = Parts.has("modbench.core.ClientSide");

    private Tips() { }

    static void register(Map<String, Verb> verbs) {
        verbs.put("tooltip", Tips::tooltip);
    }

    private static Plan tooltip(Bot bot, Args a) {
        EntityPlayerMP p = bot.player();
        ItemStack s;
        if (a.has("item")) {
            String id = a.text("item");
            if (Item.func_111206_d(id) == null) throw new Refused("there is no item " + id);
            s = Items.create(id, a.integer("meta", 0, 0, 32766), 1);
        } else if (a.has("window_slot")) {
            int i = a.integer("window_slot");
            List<Slot> slots = p.field_71070_bA.field_75151_b;
            if (i < 0 || i >= slots.size()) throw new Refused("no slot " + i);
            s = slots.get(i).func_75211_c();
        } else {
            int i = a.has("slot") ? a.integer("slot") : p.field_71071_by.field_70461_c;
            if (i < 0 || i >= p.field_71071_by.func_70302_i_()) throw new Refused("no slot " + i);
            s = p.field_71071_by.func_70301_a(i);
        }
        if (s.func_190926_b()) throw new Refused("that slot is empty");
        JsonObject o = Windows.item(s);
        JsonArray lines = new JsonArray();
        for (String line : lines(s, p)) lines.add(line);
        o.add("tooltip", lines);
        JsonArray groups = new JsonArray();
        for (String g : Items.oreNames(s)) groups.add(g);
        if (groups.size() > 0) o.add("ore_names", groups);
        if (s.func_77942_o()) {
            String nbt = s.func_77978_p().toString();
            o.addProperty("nbt", nbt.length() > 6000 ? nbt.substring(0, 6000) + "..." : nbt);
        }
        return Plan.now(o);
    }

    /** For the item list of the pack: {"items": ["mod:name:meta{nbt}"]} gives [{"id", "name", "tip", "failed"}]. */
    static JsonObject admin(Bot bot, JsonObject a) {
        JsonArray out = new JsonArray();
        for (JsonElement e : a.getAsJsonArray("items")) {
            String id = e.getAsString();
            JsonObject o = new JsonObject();
            o.addProperty("id", id);
            try {
                int tag = id.indexOf('{');
                String[] parts = (tag < 0 ? id : id.substring(0, tag)).split(":");
                ItemStack s = Items.create(parts[0] + ":" + parts[1], Integer.parseInt(parts[2]), 1);
                if (tag >= 0) s.func_77982_d(JsonToNBT.func_180713_a(id.substring(tag)));
                o.addProperty("name", Names.of(s));
                JsonArray lines = new JsonArray();
                for (String line : lines(s, bot.player())) lines.add(line);
                if (lines.size() > 0) o.add("tip", lines);
                if (ClientSide.failed != null) {
                    StackTraceElement[] at = ClientSide.failed.getStackTrace();
                    o.addProperty("failed", ClientSide.failed + (at.length == 0 ? "" : " at " + at[0]));
                }
            } catch (Exception | LinkageError x) {
                o.addProperty("failed", x.toString());
            }
            out.add(o);
        }
        JsonObject all = new JsonObject();
        all.add("items", out);
        return all;
    }

    /** Without colour codes and empty lines. */
    @SuppressWarnings("deprecation")
    public static List<String> lines(ItemStack s, EntityPlayerMP p) {
        List<String> all = CLIENT ? Proxies.with(Proxies.mod(s.func_77973_b().getRegistryName().func_110624_b()), () -> ClientSide.tooltip(s, p)) : new ArrayList<>();
        enchantments(s.func_77986_q(), all);
        if (s.func_77973_b() == net.minecraft.init.Items.field_151134_bR) enchantments(net.minecraft.item.ItemEnchantedBook.func_92110_g(s), all);
        NBTTagCompound display = s.func_179543_a("display");
        if (display != null) {
            NBTTagList lore = display.func_150295_c("Lore", 8);
            for (int i = 0; i < lore.func_74745_c(); i++) all.add(lore.func_150307_f(i));
        }
        for (EntityEquipmentSlot slot : EntityEquipmentSlot.values()) {
            for (Map.Entry<String, AttributeModifier> e : s.func_111283_C(slot).entries()) {
                AttributeModifier m = e.getValue();
                double amount = m.func_111164_d();
                if (amount == 0) continue;
                all.add(slot.func_188450_d() + ": " + (amount > 0 ? "+" : "") + Bot.round(m.func_111169_c() == 0 ? amount : amount * 100)
                        + (m.func_111169_c() == 0 ? " " : " % ") + Names.translated("attribute.name." + e.getKey()));
            }
        }
        for (Part part : Parts.ALL) part.tooltip(p, s, all);
        try {
            if (CLIENT) TipEvents.add(s, p, all);
        } catch (RuntimeException | LinkageError e) {
            e.printStackTrace();  // the tooltip stays as it is
        }
        int burns = net.minecraft.tileentity.TileEntityFurnace.func_145952_a(s);
        if (burns > 0) all.add("Burns for " + burns + " ticks in a furnace");
        List<String> out = new ArrayList<>();
        for (String line : all) {
            if (line == null) continue;
            for (String part : Names.quest(line).split("\\n|\\\\n")) {
                String plain = Names.plain(part);
                if (!plain.isEmpty()) out.add(plain);
            }
        }
        return out;
    }

    private static void enchantments(NBTTagList list, List<String> all) {
        for (int i = 0; i < list.func_74745_c(); i++) {
            NBTTagCompound t = list.func_150305_b(i);
            Enchantment e = Enchantment.func_185262_c(t.func_74765_d("id"));
            if (e != null) all.add(e.func_77316_c(t.func_74765_d("lvl")));
        }
    }
}
