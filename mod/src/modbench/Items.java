package modbench;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.TreeMap;
import net.minecraft.creativetab.CreativeTabs;
import net.minecraft.item.Item;
import net.minecraft.item.ItemStack;
import net.minecraft.network.EnumPacketDirection;
import net.minecraft.network.NetHandlerPlayServer;
import net.minecraft.network.NetworkManager;
import net.minecraft.network.Packet;
import net.minecraft.tileentity.TileEntity;
import net.minecraft.util.EnumActionResult;
import net.minecraft.util.EnumFacing;
import net.minecraft.util.EnumHand;
import net.minecraft.util.NonNullList;
import net.minecraft.util.math.BlockPos;
import net.minecraft.world.WorldServer;
import net.minecraftforge.common.capabilities.Capability;
import net.minecraftforge.common.util.FakePlayer;
import net.minecraftforge.common.util.FakePlayerFactory;
import net.minecraftforge.items.CapabilityItemHandler;
import net.minecraftforge.items.IItemHandler;
import net.minecraftforge.oredict.OreDictionary;

/** Item stacks, inventories and the simulated player. */
public final class Items {
    private Items() { }

    /** The game talks to a player's client in many places. The simulated player has none to answer. */
    private static final class NoClient extends NetHandlerPlayServer {
        NoClient(FakePlayer player) {
            super(player.field_71133_b, new NetworkManager(EnumPacketDirection.SERVERBOUND), player);
        }

        @Override
        public void func_147359_a(Packet<?> packet) { }
    }

    public static String id(ItemStack stack) {
        return String.valueOf(stack.func_77973_b().getRegistryName());
    }

    /**
     * The item as the creative catalogue lists it. Crafted machines carry default NBT that a bare
     * id + metadata stack lacks, and some machines behave differently without it.
     */
    public static ItemStack create(String id, int meta, int count) {
        Item item = Item.func_111206_d(id);
        if (item == null) throw new IllegalArgumentException("unknown item " + id);
        NonNullList<ItemStack> listed = NonNullList.func_191196_a();
        item.func_150895_a(CreativeTabs.field_78027_g, listed);
        ItemStack result = new ItemStack(item, 1, meta);
        for (ItemStack s : listed) {
            if (s.func_77952_i() == meta) {
                result = s.func_77946_l();
                break;
            }
        }
        result.func_190920_e(count);
        return result;
    }

    public static JsonObject json(ItemStack stack) {
        JsonObject o = new JsonObject();
        o.addProperty("item", id(stack));
        o.addProperty("meta", stack.func_77952_i());
        o.addProperty("count", stack.func_190916_E());
        o.addProperty("name", stack.func_82833_r());
        JsonArray groups = new JsonArray();
        for (String g : oreNames(stack)) groups.add(g);
        if (groups.size() > 0) o.add("groups", groups);
        return o;
    }

    /** Ore dictionary names: machines treat most items that share an ore, ingot or dust name as the same. */
    public static List<String> oreNames(ItemStack stack) {
        List<String> out = new ArrayList<>();
        if (stack.func_190926_b()) return out;
        for (int id : OreDictionary.getOreIDs(stack)) out.add(OreDictionary.getOreName(id));
        Collections.sort(out);
        return out;
    }

    /** The inventory a player would see, or the one of any side that has one. */
    public static IItemHandler handler(TileEntity tile) {
        if (tile == null) return null;
        IItemHandler h = part(tile, CapabilityItemHandler.ITEM_HANDLER_CAPABILITY, null);
        for (int i = 0; h == null && i < 6; i++) {
            h = part(tile, CapabilityItemHandler.ITEM_HANDLER_CAPABILITY, EnumFacing.func_82600_a(i));
        }
        return h;
    }

    /** What a block offers at a side, or null. Some mods fail when they are asked without a side (LightningCraft, the filter of RFTools). */
    public static <T> T part(TileEntity tile, Capability<T> what, EnumFacing side) {
        try {
            return tile.getCapability(what, side);
        } catch (RuntimeException e) {
            return null;
        }
    }

    static String summary(TileEntity tile) {
        IItemHandler h = handler(tile);
        if (h == null) return "none";
        TreeMap<String, Integer> totals = new TreeMap<>();
        for (int i = 0; i < h.getSlots(); i++) {
            ItemStack s = h.getStackInSlot(i);
            if (!s.func_190926_b()) totals.merge(id(s), s.func_190916_E(), Integer::sum);
        }
        StringBuilder sb = new StringBuilder();
        totals.forEach((id, n) -> sb.append(sb.length() == 0 ? "" : " ").append(id).append('=').append(n));
        return sb.toString();
    }

    /** A simulated player whose eyes are at the given point. */
    static FakePlayer player(WorldServer world, double x, double y, double z, float yaw, float pitch) {
        FakePlayer p = FakePlayerFactory.getMinecraft(world);
        if (p.field_71135_a == null) new NoClient(p);
        p.field_70177_z = yaw;
        p.field_70125_A = pitch;
        p.func_70107_b(x, y - p.func_70047_e(), z);
        p.func_70095_a(false);
        return p;
    }

    /** Place a block at an empty cell, as if clicking the given side of the neighbouring block. */
    static EnumActionResult place(WorldServer world, BlockPos pos, ItemStack stack, EnumFacing face,
                                  EnumFacing looking) {
        // Stand two blocks back from the cell, so that blocks which face the player turn the right way.
        float pitch = looking == EnumFacing.UP ? -90 : looking == EnumFacing.DOWN ? 90 : 0;
        float yaw = looking.func_96559_d() != 0 ? 0 : looking.func_185119_l();
        FakePlayer p = player(world, pos.func_177958_n() + 0.5 - 2 * looking.func_82601_c(),
                pos.func_177956_o() + 0.5 - 2 * looking.func_96559_d(),
                pos.func_177952_p() + 0.5 - 2 * looking.func_82599_e(), yaw, pitch);
        p.func_184611_a(EnumHand.MAIN_HAND, stack);
        EnumActionResult r = stack.func_179546_a(p, world, pos, EnumHand.MAIN_HAND, face, 0.5f, 0.5f, 0.5f);
        p.field_71071_by.func_174888_l();
        return r;
    }
}
