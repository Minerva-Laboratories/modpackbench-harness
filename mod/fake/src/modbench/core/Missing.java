package modbench.core;

import io.netty.buffer.Unpooled;
import java.io.IOException;
import java.util.List;
import java.util.function.Consumer;
import net.minecraft.client.network.NetHandlerPlayClient;
import net.minecraft.client.settings.KeyBinding;
import net.minecraft.entity.Entity;
import net.minecraft.entity.player.EntityPlayer;
import net.minecraft.item.EnumDyeColor;
import net.minecraft.item.ItemRecord;
import net.minecraft.item.ItemStack;
import net.minecraft.network.Packet;
import net.minecraft.network.PacketBuffer;
import net.minecraft.network.play.client.CPacketChatMessage;
import net.minecraft.network.play.client.CPacketCloseWindow;
import net.minecraft.network.play.client.CPacketEntityAction;
import net.minecraft.network.play.client.CPacketPlayerDigging;
import net.minecraft.network.play.client.CPacketPlayerTryUseItemOnBlock;
import net.minecraft.network.play.client.CPacketUpdateSign;
import net.minecraft.potion.PotionEffect;
import net.minecraft.potion.PotionUtils;
import net.minecraft.util.EnumFacing;
import net.minecraft.util.EnumHand;
import net.minecraft.util.math.AxisAlignedBB;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.MathHelper;
import net.minecraft.util.math.Vec3d;
import net.minecraft.util.math.Vec3i;
import net.minecraft.util.text.ITextComponent;
import net.minecraft.util.text.translation.I18n;
import net.minecraft.world.World;

/**
 * What the client has in the classes of the game and a server lacks. The name of a method is that of the class and of the member that it stands
 * for, and its first argument is the object. ClientTransformer sends the calls here; all other missing members give null, zero or false. A name
 * that ends in _init fills a new object.
 */
@SuppressWarnings("deprecation")
public final class Missing {
    private Missing() { }

    private static final KeyBinding KEY = new KeyBinding("a key of this mod", 0, "key.categories.misc");

    /** A key that a mod has in its settings, also when nobody has made it. */
    public static KeyBinding key(KeyBinding key) {
        return key == null ? KEY : key;
    }

    // --- Items ---

    /** Without the attributes that the effects change. */
    public static void PotionUtils_func_185182_a(ItemStack stack, List<String> lines, float duration) {
        for (PotionEffect e : PotionUtils.func_185189_a(stack)) {
            int seconds = (int) (e.func_76459_b() * duration / 20);
            lines.add(I18n.func_74838_a(e.func_76453_d()) + (e.func_76458_c() > 0 ? " " + (e.func_76458_c() + 1) : "") + (seconds > 0 ? " (" + minutes(seconds) + ")" : ""));
        }
    }

    private static String minutes(int seconds) {
        return seconds / 60 + ":" + (seconds % 60 < 10 ? "0" : "") + seconds % 60;
    }

    public static String StringUtils_func_76337_a(int ticks) {
        return minutes(ticks / 20);
    }

    public static String StringUtils_func_76338_a(String text) {
        return text.replaceAll("(?i)\u00a7[0-9A-FK-OR]", "");
    }

    public static String EnumDyeColor_func_192396_c(EnumDyeColor colour) {
        return colour.func_176762_d();
    }

    public static String ItemRecord_func_150927_i(ItemRecord record) {
        return I18n.func_74838_a(record.func_77658_a() + ".desc");
    }

    // --- Numbers ---

    public static int MathHelper_func_76140_b(double d) {
        return (int) Math.floor(d);
    }

    public static int MathHelper_func_180183_b(float red, float green, float blue) {
        return (int) (red * 255) << 16 | (int) (green * 255) << 8 | (int) (blue * 255);
    }

    public static int MathHelper_func_181758_c(float hue, float saturation, float value) {
        return java.awt.Color.HSBtoRGB(hue, saturation, value) & 0xffffff;
    }

    public static int MathHelper_func_180184_b(int a, int b) {
        return Math.floorMod(a, b);
    }

    public static float MathHelper_func_188207_b(float a, float b) {
        return (a % b + b) % b;
    }

    public static double MathHelper_func_191273_b(double a, double b) {
        return (a % b + b) % b;
    }

    public static double MathHelper_func_181162_h(double d) {
        return d - Math.floor(d);
    }

    public static boolean MathHelper_func_180185_a(float a, float b) {
        return Math.abs(a - b) < 1e-5f;
    }

    public static long MathHelper_func_180186_a(Vec3i at) {
        return MathHelper.func_180187_c(at.func_177958_n(), at.func_177956_o(), at.func_177952_p());
    }

    public static Vec3d AxisAlignedBB_func_189972_c(AxisAlignedBB box) {
        return new Vec3d((box.field_72340_a + box.field_72336_d) / 2, (box.field_72338_b + box.field_72337_e) / 2, (box.field_72339_c + box.field_72334_f) / 2);
    }

    // --- The player ---

    public static NetHandlerPlayClient EntityPlayer_field_71174_a(EntityPlayer player) {
        return NetHandlerPlayClient.ONLY;
    }

    /** What the player types into the chat. */
    public static void EntityPlayer_func_71165_d(EntityPlayer player, String text) {
        NetHandlerPlayClient.ONLY.func_147297_a(new CPacketChatMessage(text));
    }

    public static Entity World_func_73028_b(World world, int id) {
        return world.func_73045_a(id);
    }

    // --- Messages to the server ---

    private static void fill(Packet<?> packet, Consumer<PacketBuffer> content) {
        PacketBuffer b = new PacketBuffer(Unpooled.buffer());
        content.accept(b);
        try {
            packet.func_148837_a(b);
        } catch (IOException e) {
            throw new IllegalStateException(e);
        }
    }

    public static void CPacketCloseWindow_init(CPacketCloseWindow p, int window) {
        fill(p, b -> b.writeByte(window));
    }

    public static void CPacketEntityAction_init(CPacketEntityAction p, Entity who, net.minecraft.network.play.client.CPacketEntityAction$Action action) {
        CPacketEntityAction_init(p, who, action, 0);
    }

    public static void CPacketEntityAction_init(CPacketEntityAction p, Entity who, net.minecraft.network.play.client.CPacketEntityAction$Action action, int more) {
        fill(p, b -> b.func_150787_b(who.func_145782_y()).func_179249_a(action).func_150787_b(more));
    }

    public static void CPacketPlayerDigging_init(CPacketPlayerDigging p, net.minecraft.network.play.client.CPacketPlayerDigging$Action action, BlockPos at, EnumFacing side) {
        fill(p, b -> b.func_179249_a(action).func_179255_a(at).writeByte(side.func_176745_a()));
    }

    public static void CPacketPlayerTryUseItemOnBlock_init(CPacketPlayerTryUseItemOnBlock p, BlockPos at, EnumFacing side, EnumHand hand, float x, float y, float z) {
        fill(p, b -> b.func_179255_a(at).func_179249_a(side).func_179249_a(hand).writeFloat(x).writeFloat(y).writeFloat(z));
    }

    public static void CPacketUpdateSign_init(CPacketUpdateSign p, BlockPos at, ITextComponent[] lines) {
        fill(p, b -> {
            b.func_179255_a(at);
            for (ITextComponent line : lines) b.func_180714_a(line.func_150260_c());
        });
    }
}
