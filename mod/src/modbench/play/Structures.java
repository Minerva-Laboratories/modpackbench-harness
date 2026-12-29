package modbench.play;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.util.LinkedHashMap;
import java.util.Map;
import modbench.Items;
import net.minecraft.block.Block;
import net.minecraft.block.state.IBlockState;
import net.minecraft.init.Blocks;
import net.minecraft.item.ItemStack;

/** The structures of many blocks that the books of the mods show as pictures, for the recipe index: harness/import_jei.py makes layers from them. */
final class Structures {
    final JsonObject all = new JsonObject();

    /** One structure. The places may be anywhere; y goes up. */
    final class Layout {
        private final JsonArray blocks = new JsonArray();
        private final Map<String, Integer> count = new LinkedHashMap<>();
        private final String name;
        private JsonArray materials;
        private String note;

        private Layout(String name) {
            this.name = name;
        }

        Layout put(int x, int y, int z, String what) {
            JsonArray b = new JsonArray();
            for (int i : new int[] {x, y, z}) b.add(i);
            b.add(what);
            blocks.add(b);
            count.merge(what, 1, Integer::sum);
            return this;
        }

        Layout put(int x, int y, int z, IBlockState state) {
            return state.func_177230_c() == Blocks.field_150350_a ? this : put(x, y, z, id(state));
        }

        Layout note(String text) {
            note = text;
            return this;
        }

        Layout materials(JsonArray list) {
            materials = list;
            return this;
        }

        void done() {
            if (materials == null) {
                materials = new JsonArray();
                count.forEach((what, n) -> materials.add(n + "x " + what));
            }
            JsonObject o = new JsonObject();
            o.add("blocks", blocks);
            o.add("materials", materials);
            if (note != null) o.addProperty("note", note);
            all.add(name, o);
        }
    }

    Layout layout(String name) {
        return new Layout(name);
    }

    static String id(ItemStack s) {
        return Items.id(s) + ":" + (s.func_77960_j() == 32767 ? "*" : s.func_77960_j());
    }

    /** As look names it. */
    static String id(IBlockState state) {
        Block b = state.func_177230_c();
        return b.getRegistryName() + ":" + b.func_176201_c(state);
    }
}
