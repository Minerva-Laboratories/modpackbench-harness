package modbench.play;

import java.lang.reflect.Field;
import java.util.HashMap;
import java.util.Map;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.entity.player.InventoryPlayer;
import net.minecraft.inventory.Slot;
import net.minecraft.item.ItemStack;
import net.minecraftforge.items.IItemHandler;
import net.minecraftforge.items.wrapper.CombinedInvWrapper;
import net.minecraftforge.items.wrapper.InvWrapper;
import net.minecraftforge.items.wrapper.RangedWrapper;

/** Which slots of a window belong to the player. Many mods do not name the player's inventory in them but a wrapper around it. */
final class Slots {
    private static final Map<Class<?>, Field> HANDLERS = new HashMap<>();

    private Slots() { }

    /** The number of the slot in the player's inventory, or -1. */
    static int own(EntityPlayerMP p, Slot s) {
        int i = s.getSlotIndex();
        if (s.field_75224_c == p.field_71071_by) return i;
        IItemHandler handler = handler(s);
        if (handler == null || i < 0 || i >= p.field_71071_by.func_70302_i_()) return -1;
        ItemStack in = s.func_75211_c();
        // The same object on both sides, so that a wrong guess about a wrapper cannot do harm.
        return wraps(handler, p.field_71071_by) && (in.func_190926_b() || in == p.field_71071_by.func_70301_a(i)) ? i : -1;
    }

    static boolean mine(EntityPlayerMP p, Slot s) {
        return own(p, s) >= 0;
    }

    private static boolean wraps(IItemHandler h, InventoryPlayer inventory) {
        if (h instanceof InvWrapper) return ((InvWrapper) h).getInv() == inventory;
        for (Class<?> c = h.getClass(); c != null && c != Object.class; c = c.getSuperclass()) {
            for (Field f : c.getDeclaredFields()) {
                boolean inner = IItemHandler.class.isAssignableFrom(f.getType()) || IItemHandler[].class.isAssignableFrom(f.getType());
                if (!inner && !f.getType().isAssignableFrom(InventoryPlayer.class) || f.getType().isPrimitive()) continue;
                try {
                    f.setAccessible(true);
                    Object x = f.get(h);
                    if (x == inventory) return true;
                    if (x instanceof IItemHandler[] && h instanceof CombinedInvWrapper && ((IItemHandler[]) x).length > 0) return wraps(((IItemHandler[]) x)[0], inventory);
                    if (x instanceof IItemHandler && x != h && (h instanceof RangedWrapper || c.getName().contains("Player"))) return wraps((IItemHandler) x, inventory);
                } catch (IllegalAccessException e) {
                    throw new IllegalStateException(e);
                }
            }
        }
        return false;
    }

    private static IItemHandler handler(Slot s) {
        Field f = HANDLERS.computeIfAbsent(s.getClass(), type -> {
            for (Class<?> c = type; c != null && c != Slot.class; c = c.getSuperclass()) {
                for (Field x : c.getDeclaredFields()) {
                    if (IItemHandler.class.isAssignableFrom(x.getType())) {
                        x.setAccessible(true);
                        return x;
                    }
                }
            }
            return null;
        });
        try {
            return f == null ? null : (IItemHandler) f.get(s);
        } catch (IllegalAccessException e) {
            throw new IllegalStateException(e);
        }
    }
}
