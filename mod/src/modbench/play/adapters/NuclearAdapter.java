package modbench.play.adapters;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.function.UnaryOperator;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import modbench.play.Names;
import modbench.play.Refused;
import nc.radiation.RadiationHelper;
import nc.tile.ITile;
import nc.tile.dummy.TileFusionDummy;
import nc.tile.fluid.ITileFluid;
import nc.tile.generator.TileFissionController;
import nc.tile.generator.TileFusionCore;
import nc.tile.internal.fluid.Tank;
import nc.tile.internal.fluid.TankOutputSetting;
import nc.tile.internal.fluid.TankSorption;
import nc.tile.internal.inventory.ItemOutputSetting;
import nc.tile.internal.inventory.ItemSorption;
import nc.tile.inventory.ITileInventory;
import nc.tile.processor.IProcessor;
import nc.tile.processor.IUpgradable;
import nc.tile.radiation.TileGeigerCounter;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.tileentity.TileEntity;
import net.minecraft.util.EnumFacing;

/**
 * NuclearCraft 2.18w: the processors' window and side window, the fission controller, the fusion core and the geiger
 * counter. The setters are the calls of the handlers in nc.network.gui; those check nothing, so the limits here are
 * the buttons that the client's windows have (nc.gui.processor, nc.gui.generator).
 */
public final class NuclearAdapter implements Adapter {
    private static final Pattern SIDE = Pattern.compile("(slot|tank)_(\\d+)_(down|up|north|south|west|east)");
    private static final Pattern OUTPUT = Pattern.compile("(slot|tank)_(\\d+)_output");

    @Override
    public boolean handles(EntityPlayerMP player, Target t) {
        return t.tile instanceof IProcessor && t.tile instanceof ITile || t.tile instanceof TileFissionController
                || core(t.tile) != null || t.tile instanceof TileGeigerCounter;
    }

    /** The fusion core fills 3x3x3 blocks; a click on any of them opens the window of the core. */
    private static TileFusionCore core(TileEntity tile) {
        if (tile instanceof TileFusionDummy) return ((TileFusionDummy) tile).getMaster();
        return tile instanceof TileFusionCore ? (TileFusionCore) tile : null;
    }

    // --- Reading -----------------------------------------------------------------------------------------

    @Override
    public JsonObject describe(EntityPlayerMP player, Target t) {
        if (t.tile instanceof TileFissionController) return fission((TileFissionController) t.tile);
        if (core(t.tile) != null) return fusion(core(t.tile));
        JsonObject o = new JsonObject();
        if (t.tile instanceof TileGeigerCounter) {
            o.addProperty("radiation", RadiationHelper.radsPrefix(((TileGeigerCounter) t.tile).getChunkRadiationLevel(), true));
            return o;
        }
        processor(o, t.tile);
        return o;
    }

    private static void processor(JsonObject o, TileEntity tile) {
        double base = number(tile, "baseProcessTime");
        o.addProperty("processing", flag(tile, "isProcessing"));
        o.addProperty("progress", percent(number(tile, "time"), base));
        if (tile instanceof IUpgradable && ((IUpgradable) tile).hasUpgrades()) {
            IUpgradable u = (IUpgradable) tile;
            o.addProperty("speed_multiplier", round(u.getSpeedMultiplier()));
            o.addProperty("power_multiplier", round(u.getPowerMultiplier()));
            o.addProperty("process_power", round(number(tile, "baseProcessPower") * u.getPowerMultiplier()) + " RF/t");
            o.addProperty("speed_upgrade_slot", u.getSpeedUpgradeSlot());
            o.addProperty("energy_upgrade_slot", u.getEnergyUpgradeSlot());
        }
        JsonObject settings = new JsonObject();
        o.add("settings", settings);
        if (!hasSideWindow(tile)) return;
        settings.add("redstone_control", setting(((ITile) tile).getRedstoneControl(), "true, false"));
        if (tile instanceof ITileInventory) {
            ITileInventory inv = (ITileInventory) tile;
            for (int i = 0; i < inv.getSizeInventory(); i++) {
                int slot = i;
                JsonObject sides = new JsonObject();
                for (EnumFacing f : EnumFacing.values()) sides.addProperty(f.func_176610_l(), name(inv.getItemSorption(f, i)));
                settings.add("slot_" + i + "_SIDE", setting(sides, words(items(inv, i))));
                if (isItemOutput(inv, slot)) settings.add("slot_" + i + "_output",
                        setting(name(inv.getItemOutputSetting(i)), "default, void_excess, void"));
            }
        }
        if (tile instanceof ITileFluid) {
            ITileFluid fluid = (ITileFluid) tile;
            for (int i = 0; i < fluid.getTanks().size(); i++) {
                JsonObject sides = new JsonObject();
                for (EnumFacing f : EnumFacing.values()) sides.addProperty(f.func_176610_l(), name(fluid.getTankSorption(f, i)));
                settings.add("tank_" + i + "_SIDE", setting(sides, words(tanks(fluid, i))));
                if (isTankOutput(fluid, i)) settings.add("tank_" + i + "_output",
                        setting(name(fluid.getTankOutputSetting(i)), "default, void_excess, void"));
            }
            settings.add("empty_tank", setting("", "a tank number, 0 to " + (fluid.getTanks().size() - 1)));
        }
    }

    private static JsonObject fission(TileFissionController c) {
        JsonObject o = new JsonObject();
        o.addProperty("structure", c.complete == 1 ? "complete" : Names.translated(c.problem));
        if (c.complete != 1 && c.problemPos != null && !c.problemPos.isEmpty()) o.addProperty("problem_at", Names.translated(c.problemPos));
        o.addProperty("size", c.getLengthX() + "*" + c.getLengthY() + "*" + c.getLengthZ());
        o.addProperty("running", c.isProcessing);
        o.addProperty("fuel", Names.translated(c.getFuelName()));
        o.addProperty("fuel_remaining", percent(c.baseProcessTime - c.time, c.baseProcessTime));
        o.addProperty("cells", c.cells);
        o.addProperty("efficiency", round(c.efficiency) + " %");
        o.addProperty("heat", round(c.heat) + "/" + c.getMaxHeat() + " H");
        o.addProperty("net_heat_gen", round(c.heatChange) + " H/t");
        o.addProperty("cooling_rate", round(c.cooling) + " H/t");
        o.addProperty("heat_multiplier", round(c.heatMult) + " %");
        o.addProperty("power_gen", round(c.processPower) + " RF/t");
        o.add("settings", new JsonObject());
        return o;
    }

    private static JsonObject fusion(TileFusionCore c) {
        JsonObject o = new JsonObject();
        o.addProperty("structure", c.complete == 1 ? "complete" : Names.translated(c.problem));
        o.addProperty("size", c.size);
        o.addProperty("running", c.isProcessing);
        // The core counts in kK; the window prints kelvin.
        o.addProperty("temperature_kK", round(c.heat));
        o.addProperty(c.isHotEnough() ? "max_temperature_kK" : "ignition_temperature_kK",
                c.isHotEnough() ? round(TileFusionCore.getMaxHeat()) : 8000);
        o.addProperty("temperature_change_kK_per_tick", Math.round(c.heatChange * 1e4) / 1e4);
        o.addProperty("active_cooling_rate_kK_per_tick", round(c.cooling));
        o.addProperty("efficiency", round(c.efficiency) + " %");
        o.addProperty("power_gen", round(c.processPower) + " RF/t");
        JsonObject s = new JsonObject();
        s.add("empty_tank", setting("", "a tank number, 0 to " + (c.getTanks().size() - 1)));
        s.add("input_tanks_separated", setting(c.getInputTanksSeparated(), "true, false"));
        s.add("void_unusable_input", setting(c.getVoidUnusableFluidInput(0), "true, false"));
        s.add("void_excess_output", setting(c.getTankOutputSetting(0) != TankOutputSetting.DEFAULT, "true, false"));
        s.add("alternate_comparator", setting(c.getAlternateComparator(), "true, false"));
        o.add("settings", s);
        return o;
    }

    // --- Setting -----------------------------------------------------------------------------------------

    @Override
    public void set(EntityPlayerMP player, Target t, String setting, JsonElement value) {
        if (core(t.tile) != null) {
            fusion(core(t.tile), setting, value);
            return;
        }
        if (!hasSideWindow(t.tile)) throw new Refused("this block's window has no buttons");
        ITile tile = (ITile) t.tile;
        Matcher side = SIDE.matcher(setting);
        Matcher output = OUTPUT.matcher(setting);
        if (setting.equals("redstone_control")) {
            tile.setRedstoneControl(bool(value));
            t.tile.func_70296_d();
        } else if (setting.equals("empty_tank") && t.tile instanceof ITileFluid) {
            empty((ITileFluid) t.tile, value);
        } else if (side.matches() && side.group(1).equals("slot")) {
            ITileInventory inv = inventory(t.tile);
            int slot = index(side.group(2), inv.getSizeInventory(), "slot");
            inv.setItemSorption(EnumFacing.func_176739_a(side.group(3)), slot, choose(value, items(inv, slot)));
            tile.markDirtyAndNotify();
        } else if (side.matches()) {
            ITileFluid fluid = fluid(t.tile);
            int tank = index(side.group(2), fluid.getTanks().size(), "tank");
            fluid.setTankSorption(EnumFacing.func_176739_a(side.group(3)), tank, choose(value, tanks(fluid, tank)));
            tile.markDirtyAndNotify();
        } else if (output.matches() && output.group(1).equals("slot")) {
            ITileInventory inv = inventory(t.tile);
            int slot = index(output.group(2), inv.getSizeInventory(), "slot");
            if (!isItemOutput(inv, slot)) throw new Refused("slot " + slot + " is not an output");
            ItemOutputSetting s = choose(value, java.util.Arrays.asList(ItemOutputSetting.values()));
            inv.setItemOutputSetting(slot, s);
            if (s == ItemOutputSetting.VOID) inv.setInventorySlotContents(slot, net.minecraft.item.ItemStack.field_190927_a);
            tile.markDirtyAndNotify();
        } else if (output.matches()) {
            ITileFluid fluid = fluid(t.tile);
            int tank = index(output.group(2), fluid.getTanks().size(), "tank");
            if (!isTankOutput(fluid, tank)) throw new Refused("tank " + tank + " is not an output");
            TankOutputSetting s = choose(value, java.util.Arrays.asList(TankOutputSetting.values()));
            fluid.setTankOutputSetting(tank, s);
            if (s == TankOutputSetting.VOID) fluid.clearTank(tank);
            tile.markDirtyAndNotify();
        } else {
            throw new Refused("no setting " + setting + "; replace SIDE by down, up, north, south, west or east");
        }
    }

    /** The three void buttons of this window work on all tanks at once. */
    private static void fusion(TileFusionCore c, String setting, JsonElement value) {
        switch (setting) {
            case "empty_tank":
                empty(c, value);
                return;
            case "input_tanks_separated":
                c.setInputTanksSeparated(bool(value));
                break;
            case "void_unusable_input":
                boolean v = bool(value);
                for (int i = 0; i < c.getTanks().size(); i++) c.setVoidUnusableFluidInput(i, v);
                break;
            case "void_excess_output":
                TankOutputSetting s = bool(value) ? TankOutputSetting.VOID_EXCESS : TankOutputSetting.DEFAULT;
                for (int i = 0; i < c.getTanks().size(); i++) c.setTankOutputSetting(i, s);
                break;
            case "alternate_comparator":
                c.setAlternateComparator(bool(value));
                break;
            default:
                throw new Refused("no setting " + setting);
        }
        c.func_70296_d();
    }

    private static void empty(ITileFluid fluid, JsonElement value) {
        fluid.clearTank(index(value.isJsonPrimitive() ? value.getAsString() : "", fluid.getTanks().size(), "tank"));
        ((TileEntity) fluid).func_70296_d();
    }

    // --- Slots and tanks -----------------------------------------------------------------------------------

    /** The nuclear furnace is the one processor without these buttons. */
    private static boolean hasSideWindow(TileEntity tile) {
        return tile instanceof IProcessor && tile instanceof IUpgradable && tile instanceof ITile
                && ((IUpgradable) tile).hasUpgrades();
    }

    private static int inputs(Object tile, String field) {
        try {
            return tile.getClass().getField(field).getInt(tile);
        } catch (ReflectiveOperationException e) {
            return 0;
        }
    }

    private static boolean isItemOutput(ITileInventory inv, int slot) {
        int in = inputs(inv, "itemInputSize");
        return slot >= in && slot < in + inputs(inv, "itemOutputSize");
    }

    private static boolean isTankOutput(ITileFluid fluid, int tank) {
        return tank >= inputs(fluid, "fluidInputSize");
    }

    private static List<ItemSorption> items(ITileInventory inv, int slot) {
        ItemSorption.Type type = isItemOutput(inv, slot) ? ItemSorption.Type.OUTPUT : ItemSorption.Type.INPUT;
        return cycle(isItemOutput(inv, slot) ? ItemSorption.OUT : ItemSorption.IN, s -> s.next(type, true));
    }

    private static List<TankSorption> tanks(ITileFluid fluid, int tank) {
        TankSorption.Type type = isTankOutput(fluid, tank) ? TankSorption.Type.OUTPUT : TankSorption.Type.INPUT;
        return cycle(isTankOutput(fluid, tank) ? TankSorption.OUT : TankSorption.IN, s -> s.next(type, true));
    }

    /** The values that repeated clicks on a button go through. */
    private static <T> List<T> cycle(T first, UnaryOperator<T> next) {
        List<T> all = new ArrayList<>();
        for (T s = first; !all.contains(s); s = next.apply(s)) all.add(s);
        return all;
    }

    private static ITileInventory inventory(TileEntity tile) {
        if (tile instanceof ITileInventory) return (ITileInventory) tile;
        throw new Refused("this machine has no slots");
    }

    private static ITileFluid fluid(TileEntity tile) {
        if (tile instanceof ITileFluid) return (ITileFluid) tile;
        throw new Refused("this machine has no tanks");
    }

    // --- Values ------------------------------------------------------------------------------------------

    private static int index(String text, int size, String what) {
        int i = text.matches("\\d{1,3}") ? Integer.parseInt(text) : -1;
        if (i < 0 || i >= size) throw new Refused("no such " + what + "; there are 0 to " + (size - 1));
        return i;
    }

    private static boolean bool(JsonElement value) {
        String s = value.isJsonPrimitive() ? value.getAsString() : "";
        if (!s.equals("true") && !s.equals("false")) throw new Refused("the value must be true or false");
        return s.equals("true");
    }

    private static <T extends Enum<T>> T choose(JsonElement value, List<T> allowed) {
        String s = value.isJsonPrimitive() ? value.getAsString().toLowerCase(Locale.ROOT) : "";
        for (T t : allowed) if (name(t).equals(s)) return t;
        throw new Refused("the value must be one of " + words(allowed));
    }

    private static String name(Enum<?> e) {
        return e == TankSorption.NON || e == ItemSorption.NON ? "none" : e.name().toLowerCase(Locale.ROOT);
    }

    private static <T extends Enum<T>> String words(List<T> all) {
        List<String> names = new ArrayList<>();
        for (T t : all) names.add(name(t));
        return String.join(", ", names);
    }

    private static JsonObject setting(Object value, String allowed) {
        JsonObject o = new JsonObject();
        if (value instanceof JsonElement) o.add("value", (JsonElement) value);
        else if (value instanceof Boolean) o.addProperty("value", (Boolean) value);
        else o.addProperty("value", String.valueOf(value));
        o.addProperty("allowed", allowed);
        return o;
    }

    private static double number(Object tile, String field) {
        try {
            return ((Number) tile.getClass().getField(field).get(tile)).doubleValue();
        } catch (ReflectiveOperationException e) {
            return 0;
        }
    }

    private static boolean flag(Object tile, String field) {
        try {
            return tile.getClass().getField(field).getBoolean(tile);
        } catch (ReflectiveOperationException e) {
            return false;
        }
    }

    private static String percent(double part, double all) {
        return all <= 0 ? "0 %" : Math.round(1000 * Math.max(0, part) / all) / 10.0 + " %";
    }

    private static double round(double d) {
        return Math.round(d * 100) / 100.0;
    }
}
