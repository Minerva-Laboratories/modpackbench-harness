package modbench.play.windows;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.util.ArrayList;
import java.util.List;
import modbench.play.Parts;
import modbench.play.Refused;
import modbench.play.adapters.Adapter;
import modbench.play.adapters.Gui;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.inventory.Container;
import net.minecraft.inventory.Slot;
import net.minecraft.item.ItemStack;

/** The table of the mods whose windows have buttons. */
public final class WindowParts {
    /** A class of ours, and a class of its mod that shows that the mod is there. */
    private static final String[][] KNOWN = {
        {"AppliedWindows", "appeng.container.AEBaseContainer"},
        {"TinkerWindows", "slimeknights.tconstruct.tools.common.inventory.ContainerToolStation"},
    };
    private static final List<WindowPart> ALL = new ArrayList<>();

    static {
        for (String[] known : KNOWN) {
            if (!Parts.has(known[1])) continue;
            try {
                ALL.add((WindowPart) Class.forName("modbench.play.windows." + known[0]).getDeclaredConstructor().newInstance());
                Parts.loaded(known[0]);
            } catch (ReflectiveOperationException | LinkageError e) {
                Parts.failed(known[0], e);
            }
        }
    }

    private WindowParts() { }

    /** Loads this class, and with it the parts. */
    public static void load() { }

    /** What the open window has now. */
    public static Buttons of(EntityPlayerMP p) {
        Buttons b = new Buttons();
        if (p.field_71070_bA == p.field_71069_bz) return b;
        for (WindowPart part : ALL) {
            try {
                if (part.add(p, p.field_71070_bA, b)) break;
            } catch (LinkageError | RuntimeException e) {
                e.printStackTrace();
                b.show("failed", "this window could not be read in full: " + e);
                break;
            }
        }
        return b;
    }

    public static void press(EntityPlayerMP p, String button, JsonElement value) {
        if (p.field_71070_bA == p.field_71069_bz) throw new Refused("no window is open");
        of(p).press(button, value);
    }

    public static String accepts(EntityPlayerMP p, Slot slot) {
        for (WindowPart part : ALL) {
            String s = part.accepts(p.field_71070_bA, slot);
            if (s != null) return s;
        }
        return null;
    }

    public static void ghost(EntityPlayerMP p, Slot slot, ItemStack item) {
        for (WindowPart part : ALL) if (part.ghost(p, p.field_71070_bA, slot, item)) return;
        throw new Refused("slot " + slot.field_75222_d + " does not take the picture of an item from the recipe viewer; click it with the item on the cursor");
    }

    public static JsonObject network(EntityPlayerMP p, String search) {
        for (WindowPart part : ALL) {
            JsonObject o = part.network(p, search);
            if (o != null) return o;
        }
        throw new Refused("open a terminal of a storage network first");
    }

    public static int take(EntityPlayerMP p, String id, int meta, String nbt, int count) {
        for (WindowPart part : ALL) {
            int n = part.take(p, id, meta, nbt, count);
            if (n >= 0) return n;
        }
        throw new Refused("open a terminal of a storage network first");
    }

    public static void request(EntityPlayerMP p, String id, int meta, String nbt, int count) {
        for (WindowPart part : ALL) if (part.request(p, id, meta, nbt, count)) return;
        throw new Refused("open a terminal of a storage network first");
    }

    /** Open the window of a block, press a button and close it. */
    public static void press(EntityPlayerMP p, Adapter.Target t, String button, JsonElement value) {
        Gui.with(p, t, Container.class, null, c -> press(p, button, value));
    }
}
