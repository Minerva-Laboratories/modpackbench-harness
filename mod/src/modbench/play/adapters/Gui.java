package modbench.play.adapters;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonPrimitive;
import java.lang.reflect.Constructor;
import java.util.ArrayList;
import java.util.List;
import java.util.function.Consumer;
import modbench.ModBench;
import modbench.play.Refused;
import net.minecraft.block.properties.IProperty;
import net.minecraft.block.state.IBlockState;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.inventory.Container;
import net.minecraft.network.INetHandler;
import net.minecraft.util.EnumFacing;
import net.minecraft.util.EnumHand;
import net.minecraftforge.fml.common.network.simpleimpl.IMessage;
import net.minecraftforge.fml.common.network.simpleimpl.IMessageHandler;
import net.minecraftforge.fml.common.network.simpleimpl.MessageContext;
import net.minecraftforge.fml.relauncher.Side;

/** What adapters share: opening the window of a block, sending a mod's own packet, reading values. */
public final class Gui {
    private Gui() { }

    /**
     * Do something with the window of a block. When the player already has it open it stays open; otherwise it is
     * opened with an empty hand, as a player must, and closed again. tileField names the field with
     * the container's block; null when there is none.
     */
    public static <T extends Container> void with(EntityPlayerMP p, Adapter.Target t, Class<T> type, String tileField,
            Consumer<T> action) {
        if (type.isInstance(p.field_71070_bA) && shows(p.field_71070_bA, tileField, t)) {
            action.accept(type.cast(p.field_71070_bA));
            return;
        }
        if (p.field_71070_bA != p.field_71069_bz) throw new Refused("another window is open; close it first");
        int held = p.field_71071_by.field_70461_c;
        int hand = emptyHand(p);
        p.field_71071_by.field_70461_c = hand;
        p.field_71134_c.func_187251_a(p, p.field_70170_p, p.func_184614_ca(), EnumHand.MAIN_HAND, t.pos, EnumFacing.UP,
                0.5f, 1, 0.5f);
        p.field_71071_by.field_70461_c = held;
        if (!type.isInstance(p.field_71070_bA) || p.field_71070_bA == p.field_71069_bz) {
            if (p.field_71070_bA != p.field_71069_bz) p.func_71053_j();
            throw new Refused("the window of this block does not open; try without sneaking");
        }
        try {
            action.accept(type.cast(p.field_71070_bA));
        } finally {
            p.func_71053_j();
        }
    }

    /** A bucket or tool would act on the block instead of opening it, so the player takes an empty hand for it. */
    private static int emptyHand(EntityPlayerMP p) {
        for (int i = 8; i >= 0; i--) if (p.field_71071_by.func_70301_a(i).func_190926_b()) return i;
        throw new Refused("you need an empty hotbar slot to open the window with an empty hand");
    }

    private static boolean shows(Container c, String tileField, Adapter.Target t) {
        if (tileField == null) return true;
        try {
            return ModBench.findField(c.getClass(), tileField).get(c) == t.tile;
        } catch (ReflectiveOperationException e) {
            return false;
        }
    }

    /** Hand a packet to the mod's own handler, as when it arrives from this player's client. */
    public static <Q extends IMessage> void send(EntityPlayerMP p, IMessageHandler<Q, ?> handler, Q message) {
        try {
            Constructor<MessageContext> c = MessageContext.class.getDeclaredConstructor(INetHandler.class, Side.class);
            c.setAccessible(true);
            handler.onMessage(message, c.newInstance(p.field_71135_a, Side.SERVER));
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }

    /** The value of a block state property by name, or null. */
    public static String property(IBlockState state, String name) {
        for (IProperty<?> p : state.func_177227_a()) {
            if (p.func_177701_a().equals(name)) return String.valueOf(state.func_177229_b(p));
        }
        return null;
    }

    // --- Settings ------------------------------------------------------------------------------------------

    /** An entry of "settings": the present value and what is allowed. */
    public static JsonObject setting(Object value, Object... allowed) {
        JsonObject o = new JsonObject();
        o.add("value", json(value));
        JsonArray a = new JsonArray();
        for (Object x : allowed) a.add(json(x));
        o.add("allowed", a);
        return o;
    }

    private static JsonElement json(Object o) {
        if (o instanceof JsonElement) return (JsonElement) o;
        if (o instanceof Boolean) return new JsonPrimitive((Boolean) o);
        if (o instanceof Number) return new JsonPrimitive((Number) o);
        return new JsonPrimitive(String.valueOf(o));
    }

    public static int integer(JsonElement value, int min, int max) {
        try {
            double d = value.getAsDouble();
            if (d == Math.rint(d) && d >= min && d <= max) return (int) d;
        } catch (RuntimeException e) {
            // The message below fits.
        }
        throw new Refused("the value must be a whole number from " + min + " to " + max);
    }

    public static boolean flag(JsonElement value) {
        String s = value.isJsonPrimitive() ? value.getAsString() : "";
        if (!s.equals("true") && !s.equals("false")) throw new Refused("the value must be true or false");
        return s.equals("true");
    }

    /** The index of the value in the list of names. */
    public static int choice(JsonElement value, String... names) {
        String s = value.isJsonPrimitive() ? value.getAsString() : "";
        for (int i = 0; i < names.length; i++) if (names[i].equalsIgnoreCase(s)) return i;
        throw new Refused("the value must be one of " + String.join(", ", names));
    }

    public static Refused unknown(String setting, JsonObject details) {
        List<String> names = new ArrayList<>();
        details.getAsJsonObject("settings").entrySet().forEach(e -> names.add(e.getKey()));
        return new Refused("no setting " + setting + "; there are " + names);
    }
}
