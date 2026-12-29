package modbench.play.adapters;

import cofh.api.tileentity.IRedstoneControl;
import cofh.core.block.TileAugmentableSecure;
import cofh.core.block.TileCore;
import cofh.core.block.TilePowered;
import cofh.core.block.TileReconfigurable;
import cofh.core.gui.container.ContainerTileAugmentable;
import cofh.core.gui.container.ICustomInventory;
import cofh.core.network.PacketBase;
import cofh.core.network.PacketCore;
import cofh.core.network.PacketTileInfo;
import cofh.core.util.core.SideConfig;
import cofh.thermalexpansion.block.device.TileFactorizer;
import cofh.thermalexpansion.block.device.TileFluidBuffer;
import cofh.thermalexpansion.block.device.TileItemBuffer;
import cofh.thermalexpansion.block.dynamo.TileDynamoBase;
import cofh.thermalexpansion.block.machine.TileCrafter;
import cofh.thermalexpansion.block.machine.TileInsolator;
import cofh.thermalexpansion.block.machine.TileSmelter;
import cofh.thermalexpansion.block.machine.TileTransposer;
import cofh.thermalexpansion.block.storage.TileCache;
import cofh.thermalexpansion.block.storage.TileCell;
import cofh.thermalexpansion.block.storage.TileStrongbox;
import cofh.thermalexpansion.block.storage.TileTank;
import cofh.thermalexpansion.gui.container.machine.ContainerCrafter;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import io.netty.buffer.ByteBuf;
import io.netty.buffer.Unpooled;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.Set;
import modbench.Items;
import modbench.ModBench;
import modbench.play.Refused;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.inventory.InventoryCrafting;
import net.minecraft.item.ItemStack;
import net.minecraft.util.EnumFacing;

/**
 * Thermal Expansion machines, devices, dynamos and storage. The window of a client changes its own copy of the block
 * and sends the new values; here the same packet is built and given to the mod's handler.
 */
final class ThermalAdapter implements Adapter {
    private static final String[] REDSTONE = {"ignored", "low", "high"};
    private static final String[] SIDE_TYPES = {"none", "input", "output_primary", "output_secondary", "output",
        "input_primary", "input_secondary", "open", "omni"};
    /** What the buttons of the buffers can reach: items and mB. */
    private static final int MOST_ITEMS = 64;
    private static final int MOST_FLUID = 8000;

    @Override
    public boolean handles(EntityPlayerMP player, Target target) {
        return target.tile instanceof TileAugmentableSecure
                && target.tile.getClass().getName().startsWith("cofh.thermalexpansion.");
    }

    // --- Reading -----------------------------------------------------------------------------------------------

    @Override
    public JsonObject describe(EntityPlayerMP player, Target target) {
        TileAugmentableSecure t = (TileAugmentableSecure) target.tile;
        JsonObject o = new JsonObject();
        JsonObject settings = new JsonObject();
        o.addProperty("level", t.getLevel());
        o.addProperty("active", t.isActive);
        if (t instanceof TileCache || t instanceof TileTank || t instanceof TileStrongbox) {
            // Caches and tanks have no window, and the one of a strongbox shows only its slots.
            o.add("settings", settings);
            return o;
        }
        if (t instanceof TilePowered) {
            o.addProperty("rf_per_tick", ((TilePowered) t).getInfoEnergyPerTick());
            o.addProperty("max_rf_per_tick", ((TilePowered) t).getInfoMaxEnergyPerTick());
        }
        ItemStack[] augments = t.getAugmentSlots();
        if (augments.length > 0) {
            JsonArray a = new JsonArray();
            for (ItemStack s : augments) if (!s.func_190926_b()) a.add(new com.google.gson.JsonPrimitive(Items.id(s) + ":" + s.func_77960_j()));
            o.add("augments", a);
            o.addProperty("augment_slots", augments.length);
            o.addProperty("first_augment_slot", 0);
        }
        if (t instanceof TileReconfigurable) {
            TileReconfigurable r = (TileReconfigurable) t;
            o.addProperty("front", EnumFacing.func_82600_a(r.getFacing()).func_176610_l());
            String[] types = sideNames(r);
            Set<String> allowed = new LinkedHashSet<>(Arrays.asList(types));
            for (EnumFacing f : EnumFacing.values()) {
                if (f.func_176745_a() == r.getFacing() && !(t instanceof TileCell)) continue;
                settings.add("side_" + f.func_176610_l(), Gui.setting(types[r.sideCache[f.func_176745_a()]], allowed.toArray()));
            }
        }
        // Dynamos and cells answer with the default here; they have no items to move.
        boolean moves = !(t instanceof TileCell || t instanceof TileDynamoBase);
        if (moves && t.hasTransferIn()) settings.add("auto_input", Gui.setting(t.getTransferIn(), true, false));
        if (moves && t.hasTransferOut()) settings.add("auto_output", Gui.setting(t.getTransferOut(), true, false));
        if (t.hasRedstoneControl()) {
            settings.add("redstone", Gui.setting(REDSTONE[t.getControl().ordinal()], (Object[]) REDSTONE));
        }
        if (t instanceof TileTransposer) {
            settings.add("mode", Gui.setting(flag(t, "extractMode") ? "extract" : "fill", "fill", "extract"));
        }
        if (t instanceof TileFactorizer) {
            settings.add("mode", Gui.setting(flag(t, "recipeMode") ? "split" : "combine", "combine", "split"));
        }
        if (t instanceof TileSmelter || t instanceof TileInsolator) {
            settings.add("lock_slots", Gui.setting(flag(t, "lockPrimary"), true, false));
        }
        if (choosesProduct(t)) settings.add("product", Gui.setting(product(t), products(t).toArray()));
        if (t instanceof TileCrafter) settings.add("recipe", Gui.setting("the grid of the open window", "set"));
        int most = mostAmount(t);
        if (most > 0) {
            settings.add(amountIn(t), Gui.setting(number(t, amountField(t, true)), 0, most));
            settings.add(amountOut(t), Gui.setting(number(t, amountField(t, false)), 0, most));
        }
        if (t instanceof TileFluidBuffer) {
            for (int i = 0; i < 3; i++) settings.add("lock_tank_" + i, Gui.setting(((TileFluidBuffer) t).locks[i], true, false));
        }
        o.add("settings", settings);
        return o;
    }

    private static String[] sideNames(TileReconfigurable t) {
        // transferEnergy and receiveEnergy of the cell use 2 and 1.
        if (t instanceof TileCell) return new String[] {"none", "input", "output"};
        int[] types = ((SideConfig) get(t, "sideConfig")).sideTypes;
        String[] out = new String[types.length];
        for (int i = 0; i < types.length; i++) out[i] = types[i] < SIDE_TYPES.length ? SIDE_TYPES[types[i]] : "type_" + types[i];
        return out;
    }

    private static boolean choosesProduct(TileCore t) {
        String n = t.getClass().getSimpleName();
        return n.equals("TilePrecipitator") || n.equals("TileExtruder");
    }

    private static String product(TileCore t) {
        return name(((ICustomInventory) t).getInventorySlots(0)[0]);
    }

    /** The products of the arrow buttons, in their order. */
    private static Set<String> products(TileCore t) {
        String manager = t.getClass().getSimpleName().replace("Tile", "") + "Manager";
        Set<String> out = new LinkedHashSet<>();
        try {
            Class<?> c = Class.forName("cofh.thermalexpansion.util.managers.machine." + manager);
            boolean sedimentary = c.getSimpleName().startsWith("Extruder") && flag(t, "augmentSedimentary");
            boolean extruder = c.getSimpleName().startsWith("Extruder");
            int size = (Integer) (extruder ? c.getMethod("getOutputListSize", boolean.class).invoke(null, sedimentary)
                    : c.getMethod("getOutputListSize").invoke(null));
            for (int i = 0; i < size; i++) {
                out.add(name((ItemStack) (extruder ? c.getMethod("getOutput", int.class, boolean.class).invoke(null, i, sedimentary)
                        : c.getMethod("getOutput", int.class).invoke(null, i))));
            }
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
        return out;
    }

    private static String name(ItemStack s) {
        return s.func_190926_b() ? "none" : Items.id(s) + ":" + s.func_77960_j();
    }

    private static int mostAmount(TileCore t) {
        if (t instanceof TileItemBuffer) return MOST_ITEMS;
        if (t instanceof TileFluidBuffer) return MOST_FLUID;
        return t instanceof TileCell ? TileCell.RECV[((TileCell) t).getLevel()] : 0;
    }

    private static String amountIn(TileCore t) {
        return t instanceof TileCell ? "max_input" : "input_amount";
    }

    private static String amountOut(TileCore t) {
        return t instanceof TileCell ? "max_output" : "output_amount";
    }

    private static String amountField(TileCore t, boolean in) {
        return t instanceof TileCell ? in ? "amountRecv" : "amountSend" : in ? "amountInput" : "amountOutput";
    }

    // --- Setting ----------------------------------------------------------------------------------------------

    @Override
    public void set(EntityPlayerMP player, Target target, String setting, JsonElement value) {
        TileAugmentableSecure t = (TileAugmentableSecure) target.tile;
        JsonObject known = describe(player, target);
        if (!known.getAsJsonObject("settings").has(setting)) throw Gui.unknown(setting, known);
        Gui.with(player, target, ContainerTileAugmentable.class, "baseTile", c -> press(player, t, setting, value));
    }

    private static void press(EntityPlayerMP p, TileAugmentableSecure t, String setting, JsonElement value) {
        if (setting.startsWith("side_")) {
            side(p, (TileReconfigurable) t, EnumFacing.func_176739_a(setting.substring(5)), value);
            return;
        }
        switch (setting) {
            case "auto_input": transfer(p, t, Gui.flag(value), t.getTransferOut()); return;
            case "auto_output": transfer(p, t, t.getTransferIn(), Gui.flag(value)); return;
            case "redstone":
                int mode = Gui.choice(value, REDSTONE);
                deliver(p, coords(PacketCore.getPacket(PacketCore.PacketTypes.RS_CONFIG_UPDATE), t).addByte(mode), new PacketCore());
                return;
            case "mode":
                boolean transposer = t instanceof TileTransposer;
                boolean second = Gui.choice(value, transposer ? "fill" : "combine", transposer ? "extract" : "split") == 1;
                mode(p, t, transposer ? "extractMode" : "recipeMode", second);
                return;
            case "lock_slots": mode(p, t, "lockPrimary", Gui.flag(value)); return;
            case "product": product(p, t, value); return;
            case "recipe":
                Gui.choice(value, "set");
                pattern(p, (TileCrafter) t, ((ContainerCrafter) p.field_71070_bA).craftMatrix);
                return;
            default:
                if (setting.startsWith("lock_tank_")) {
                    boolean[] locks = ((TileFluidBuffer) t).locks.clone();
                    locks[setting.charAt(10) - '0'] = Gui.flag(value);
                    mode(p, t, "locks", locks);
                } else {
                    mode(p, t, amountField(t, setting.equals(amountIn(t))), Gui.integer(value, 0, mostAmount(t)));
                }
        }
    }

    private static void side(EntityPlayerMP p, TileReconfigurable t, EnumFacing side, JsonElement value) {
        String[] names = sideNames(t);
        int config = Gui.choice(value, names);
        int s = side.func_176745_a();
        if (t.sideCache[s] == config) return;
        byte[] before = t.sideCache.clone();
        boolean ok = t.setSide(s, config);
        PacketBase packet = t.getConfigPacket();
        System.arraycopy(before, 0, t.sideCache, 0, before.length);
        if (!ok) throw new Refused("the " + side.func_176610_l() + " side cannot be changed");
        deliver(p, packet, new PacketTileInfo());
    }

    private static void transfer(EntityPlayerMP p, TileAugmentableSecure t, boolean in, boolean out) {
        deliver(p, coords(PacketCore.getPacket(PacketCore.PacketTypes.TRANSFER_UPDATE), t).addBool(in).addBool(out), new PacketCore());
    }

    private static void product(EntityPlayerMP p, TileCore t, JsonElement value) {
        Set<String> names = products(t);
        String wanted = names.toArray(new String[0])[Gui.choice(value, names.toArray(new String[0]))];
        for (int i = 0; i < names.size() && !product(t).equals(wanted); i++) mode(p, t, "direction", (byte) 1);
        if (!product(t).equals(wanted)) throw new Refused("the machine does not offer that now");
    }

    /** The button copies the grid of the window into the client's machine, whose packet then carries it. */
    private static void pattern(EntityPlayerMP p, TileCrafter t, InventoryCrafting grid) {
        ItemStack[] before = t.inventory.clone();
        for (int i = 0; i < grid.func_70302_i_(); i++) {
            t.inventory[TileCrafter.SLOT_CRAFTING_START + i] = grid.func_70301_a(i).func_77946_l();
        }
        PacketBase packet = t.getModePacket();
        System.arraycopy(before, 0, t.inventory, 0, before.length);
        deliver(p, packet, new PacketTileInfo());
    }

    /** The mode packet carries the client's value of a field; the server's copy only changes when it arrives. */
    private static void mode(EntityPlayerMP p, TileCore t, String field, Object value) {
        Object before = get(t, field);
        put(t, field, value);
        PacketBase packet = t.getModePacket();
        put(t, field, before);
        deliver(p, packet, new PacketTileInfo());
    }

    private static PacketBase coords(PacketBase packet, TileCore t) {
        return packet.addCoords(t.func_174877_v().func_177958_n(), t.func_174877_v().func_177956_o(), t.func_174877_v().func_177952_p());
    }

    /** Write the packet as the client does and read it as the server does. */
    private static void deliver(EntityPlayerMP p, PacketBase sent, PacketBase arrived) {
        ByteBuf wire = Unpooled.buffer();
        sent.encodeInto(null, wire);
        arrived.decodeInto(null, wire);
        arrived.handleServerSide(p);
    }

    // --- Fields that the mod does not offer ---------------------------------------------------------------------

    private static Object get(TileCore t, String field) {
        try {
            return ModBench.findField(t.getClass(), field).get(t);
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }

    private static void put(TileCore t, String field, Object value) {
        try {
            ModBench.findField(t.getClass(), field).set(t, value);
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }

    private static boolean flag(TileCore t, String field) {
        return (Boolean) get(t, field);
    }

    private static int number(TileCore t, String field) {
        return (Integer) get(t, field);
    }
}
