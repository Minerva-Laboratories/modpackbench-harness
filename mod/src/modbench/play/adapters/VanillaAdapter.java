package modbench.play.adapters;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import modbench.ModBench;
import modbench.play.Refused;
import net.minecraft.block.BlockAnvil;
import net.minecraft.block.BlockEnchantmentTable;
import net.minecraft.enchantment.Enchantment;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.inventory.Container;

/**
 * The buttons of the enchanting table and the name field of the anvil. Both work on what lies in the open window.
 * The two window classes are not among the exported ones, so they are named by text.
 */
final class VanillaAdapter implements Adapter {
    /** The field in the client takes no more. */
    private static final int LONGEST_NAME = 35;

    @Override
    public boolean handles(EntityPlayerMP player, Target target) {
        return enchants(target) || target.state.func_177230_c() instanceof BlockAnvil;
    }

    private static boolean is(Container c, String type) {
        return c.getClass().getSimpleName().equals(type);
    }

    private static int[] numbers(Container c, String field) {
        try {
            return (int[]) ModBench.findField(c.getClass(), field).get(c);
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }

    private static boolean enchants(Target target) {
        return target.state.func_177230_c() instanceof BlockEnchantmentTable;
    }

    @Override
    public JsonObject describe(EntityPlayerMP player, Target target) {
        JsonObject o = new JsonObject();
        JsonObject settings = new JsonObject();
        if (!enchants(target)) {
            settings.add("name", Gui.setting("", "a new name for the item in the open window"));
        } else {
            settings.add("enchant", Gui.setting("", 1, 2, 3));
            if (is(player.field_71070_bA, "ContainerEnchantment")) o.add("offers", offers(player.field_71070_bA));
        }
        o.add("settings", settings);
        return o;
    }

    /** The three buttons with the levels they need and the one enchantment that the tooltip gives away. */
    private static JsonArray offers(Container c) {
        JsonArray all = new JsonArray();
        int[] levels = numbers(c, "field_75167_g");
        int[] clue = numbers(c, "field_185001_h");
        int[] strength = numbers(c, "field_185002_i");
        for (int i = 0; i < 3; i++) {
            JsonObject x = new JsonObject();
            x.addProperty("enchant", i + 1);
            x.addProperty("levels_needed", levels[i]);
            Enchantment e = Enchantment.func_185262_c(clue[i]);
            if (e != null && levels[i] > 0) x.addProperty("gives_at_least", e.getRegistryName() + " " + strength[i]);
            all.add(x);
        }
        return all;
    }

    @Override
    public void set(EntityPlayerMP player, Target target, String setting, JsonElement value) {
        Container c = player.field_71070_bA;
        if (enchants(target) && setting.equals("enchant")) {
            int button = Gui.integer(value, 1, 3) - 1;
            if (!is(c, "ContainerEnchantment") || !c.func_75145_c(player)) {
                throw new Refused("open the table with right_click and put the item and lapis lazuli into its window first");
            }
            // NetHandlerPlayServer.processEnchantItem
            if (!c.func_75140_a(player, button)) throw new Refused("that button is dark: it needs an item, lapis lazuli and levels");
            c.func_75142_b();
        } else if (!enchants(target) && setting.equals("name")) {
            String name = (value.isJsonPrimitive() ? value.getAsString() : "").replaceAll("[\\u00a7\\p{Cntrl}]", "");
            if (name.length() > LONGEST_NAME) throw new Refused("a name has at most " + LONGEST_NAME + " characters");
            if (!is(c, "ContainerRepair") || !c.func_75145_c(player)) {
                throw new Refused("open the anvil with right_click and put the item into its window first");
            }
            try {
                c.getClass().getMethod("func_82850_a", String.class).invoke(c, name);
            } catch (ReflectiveOperationException e) {
                throw new IllegalStateException(e);
            }
            c.func_75142_b();
        } else {
            throw Gui.unknown(setting, describe(player, target));
        }
    }
}
