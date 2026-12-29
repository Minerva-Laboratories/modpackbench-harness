package modbench.play.windows;

import com.google.gson.JsonObject;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.inventory.Container;
import net.minecraft.inventory.Slot;
import net.minecraft.item.ItemStack;

/** The buttons of the windows of one mod. A press must do no more than the server does when the real button is clicked. */
public interface WindowPart {
    /** Adds what this window has. Returns whether the window belongs to this mod. */
    boolean add(EntityPlayerMP player, Container open, Buttons buttons);

    /** What a slot of such a window is for, or null. */
    default String accepts(Container open, Slot slot) {
        return null;
    }

    /** Put the picture of an item into a filter or pattern slot, or empty it. False when the slot is not of that kind. */
    default boolean ghost(EntityPlayerMP player, Container open, Slot slot, ItemStack item) {
        return false;
    }

    // --- Windows of a storage network. All of them do nothing when the open window is not one of this mod. ---

    /** What the network has, or null. */
    default JsonObject network(EntityPlayerMP player, String search) {
        return null;
    }

    /** Take up to a stack into the inventory or onto the cursor. Returns how many were asked for, or -1. meta -1 and nbt null fit all. */
    default int take(EntityPlayerMP player, String id, int meta, String nbt, int count) {
        return -1;
    }

    /** Ask the network to craft something. The window then shows the plan. */
    default boolean request(EntityPlayerMP player, String id, int meta, String nbt, int count) {
        return false;
    }
}
