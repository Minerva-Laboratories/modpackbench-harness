package modbench.core;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.function.Supplier;
import java.util.regex.Pattern;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Drawn;
import net.minecraft.client.util.ITooltipFlag;
import net.minecraft.entity.player.EntityPlayer;
import net.minecraft.inventory.ClickType;
import net.minecraft.item.ItemStack;
import net.minecraft.network.Packet;
import net.minecraft.server.MinecraftServer;
import net.minecraft.world.World;
import net.minecraftforge.fml.common.FMLCommonHandler;
import net.minecraftforge.fml.relauncher.Side;
import org.lwjgl.input.Keyboard;

/** What our own code asks of the stand-in for the client. A pack without "client" in pack.json does not have this class. */
public final class ClientSide {
    /** Why the last tooltip ended early, or null. */
    public static Throwable failed;
    /** What a tooltip says about keys that show more of it. */
    private static final Pattern HINT = Pattern.compile("(?i).*\\b(hold|holding|press|pressing)\\b.*(shift|control|ctrl|alt|key|more|details|info).*|.*[<\\[](shift|ctrl|control)[>\\]].*");

    /** What a screen wants of the player while the client works. play/Screens.java sets it for that time. */
    public interface Asked {
        /** A window of a mod. */
        void open(Object mod, int id, World world, int x, int y, int z);

        void close();

        /** A click on a slot of the open window. */
        void click(int slot, int button, ClickType type);

        /** A message to the server. */
        void send(Packet<?> packet);
    }

    /** Null while the client does not work. */
    public static volatile Asked asked;

    private ClientSide() { }

    /** Called by EntityPlayer.openGui: whether that has been a call of the client. */
    public static boolean opens(EntityPlayer player, Object mod, int id, World world, int x, int y, int z) {
        if (!now()) return false;
        asked.open(mod, id, world, x, y, z);
        return true;
    }

    /** Called by EntityPlayerMP.closeScreen. */
    public static boolean closes(EntityPlayer player) {
        if (!now()) return false;
        asked.close();
        return true;
    }

    /** Called by MinecraftServer.isCallingFromMinecraftThread: what the client wants to do later on "the main thread" happens at once. */
    public static boolean works(MinecraftServer server) {
        return now();
    }

    private static boolean now() {
        return asked != null && FMLCommonHandler.instance().getEffectiveSide() == Side.CLIENT;
    }

    /** From now on this player sits at the client. */
    public static Minecraft of(EntityPlayer player) {
        Minecraft mc = Minecraft.func_71410_x();
        mc.field_71439_g = player;
        mc.field_71441_e = player.field_70170_p;
        return mc;
    }

    /** Shift, control and alt, as long as the work lasts. */
    public static <T> T holding(Supplier<T> work, Integer... keys) {
        Keyboard.HELD.addAll(Arrays.asList(keys));
        try {
            return work.get();
        } finally {
            Keyboard.HELD.clear();
        }
    }

    /** What the item adds to its tooltip. Some swap their lines for others when a key is held; a player reads both. */
    public static List<String> tooltip(ItemStack stack, EntityPlayer player) {
        of(player);
        failed = null;
        List<String> lines = holding(() -> lines(stack, player), 42, 29, 56);
        for (String line : lines(stack, player)) if (line != null && !lines.contains(line) && !HINT.matcher(line).matches()) lines.add(line);
        return lines;
    }

    /** A text that needs more of the client than there is ends the list early. */
    private static List<String> lines(ItemStack stack, EntityPlayer player) {
        List<String> lines = new ArrayList<>();
        try {
            stack.func_77973_b().func_77624_a(stack, player.field_70170_p, lines, ITooltipFlag.TooltipFlags.NORMAL);
        } catch (RuntimeException | LinkageError e) {
            failed = e;
        }
        return lines;
    }

    /** The texts that something draws now, for example the time and energy of a recipe. */
    public static List<String> drawn(Runnable draw) {
        Drawn.start();
        try {
            draw.run();
            List<String> all = new ArrayList<>();
            for (Drawn.Text t : Drawn.texts) all.add(t.text);
            return all;
        } finally {
            Drawn.stop();
        }
    }
}
