package modbench.play.adapters;

import com.enderio.core.common.util.DyeColor;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import crazypants.enderio.base.conduit.ConnectionMode;
import crazypants.enderio.base.conduit.IConduit;
import crazypants.enderio.base.conduit.IConduitBundle;
import crazypants.enderio.base.conduit.IExtractor;
import crazypants.enderio.base.conduit.IServerConduit;
import crazypants.enderio.base.machine.modes.RedstoneControlMode;
import crazypants.enderio.conduits.conduit.item.IItemConduit;
import crazypants.enderio.conduits.conduit.liquid.EnderLiquidConduit;
import crazypants.enderio.conduits.conduit.liquid.ILiquidConduit;
import crazypants.enderio.conduits.conduit.power.IPowerConduit;
import crazypants.enderio.conduits.conduit.redstone.IRedstoneConduit;
import modbench.play.Refused;
import net.minecraft.block.state.IBlockState;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.util.EnumFacing;

/**
 * The connection window of EnderIO conduits. A setting is named "side.kind.what", such as "west.item.mode". Each one does
 * what the handler of its packet does (PacketConnectionMode, PacketExtractMode, PacketRedstoneConduitSignalColor).
 */
public final class ConduitAdapter implements Adapter {
    @Override
    public boolean handles(EntityPlayerMP player, Target t) {
        return t.tile instanceof IConduitBundle;
    }

    private static String kind(IConduit c) {
        return c instanceof IItemConduit ? "item" : c instanceof IPowerConduit ? "power" : c instanceof ILiquidConduit ? "fluid"
                : c instanceof IRedstoneConduit ? "redstone" : c.getClass().getSimpleName().toLowerCase();
    }

    @Override
    public JsonObject describe(EntityPlayerMP player, Target t) {
        JsonObject o = new JsonObject();
        JsonObject settings = new JsonObject();
        JsonObject kinds = new JsonObject();
        for (IServerConduit c : ((IConduitBundle) t.tile).getServerConduits()) {
            kinds.addProperty(kind(c), "to conduits " + c.getConduitConnections() + ", to blocks " + c.getExternalConnections());
            for (EnumFacing f : c.getExternalConnections()) {
                String name = f.func_176610_l() + "." + kind(c);
                settings.addProperty(name + ".mode", word(c, c.getConnectionMode(f)) + "; " + modes(c));
                if (c instanceof IExtractor) {
                    settings.addProperty(name + ".extract_when", lower(((IExtractor) c).getExtractionRedstoneMode(f))
                            + "; ignore, on, off or never");
                }
                if (c instanceof IRedstoneConduit) {
                    IRedstoneConduit r = (IRedstoneConduit) c;
                    settings.addProperty(name + ".read_color", r.getInputSignalColor(f).name().toLowerCase() + "; a dye colour");
                    settings.addProperty(name + ".emit_color", r.getOutputSignalColor(f).name().toLowerCase() + "; a dye colour");
                    settings.addProperty(name + ".strong", r.isOutputStrong(f) + "; true or false");
                }
            }
        }
        o.add("conduits", kinds);
        o.add("settings", settings);
        return o;
    }

    private static String lower(Object o) {
        return String.valueOf(o).toLowerCase();
    }

    /** The window calls it "insert" when the conduit gives to the block, which the code calls OUTPUT. */
    /** A redstone conduit gives its signal to a block in the mode INPUT, and reads the block in the mode OUTPUT. */
    private static String word(IServerConduit c, ConnectionMode m) {
        boolean redstone = c instanceof IRedstoneConduit;
        switch (m) {
            case IN_OUT: return "both";
            case INPUT: return redstone ? "emit" : "extract";
            case OUTPUT: return redstone ? "read" : "insert";
            case DISABLED: return "disabled";
            default: return lower(m);
        }
    }

    private static String modes(IServerConduit c) {
        return c instanceof IRedstoneConduit ? "read, emit, both or disabled" : "extract, insert, both or disabled";
    }

    private static DyeColor color(JsonElement value) {
        for (DyeColor c : DyeColor.values()) if (c.name().equalsIgnoreCase(value.getAsString())) return c;
        throw new Refused("no such dye colour; there are " + java.util.Arrays.stream(DyeColor.values()).map(d -> d.name().toLowerCase()).collect(java.util.stream.Collectors.joining(", ")));
    }

    @Override
    public void set(EntityPlayerMP player, Target t, String setting, JsonElement value) {
        String[] part = setting.split("\\.");
        EnumFacing side = part.length == 3 ? EnumFacing.func_176739_a(part[0]) : null;
        if (side == null) throw new Refused("no such setting here: " + setting);
        for (IServerConduit c : ((IConduitBundle) t.tile).getServerConduits()) {
            if (!kind(c).equals(part[1])) continue;
            if (!c.getExternalConnections().contains(side)) throw new Refused("the " + part[1] + " conduit has no connection there");
            change(c, side, part[2], value);
            IBlockState s = t.tile.func_145831_w().func_180495_p(t.pos);
            t.tile.func_145831_w().func_184138_a(t.pos, s, s, 3);
            return;
        }
        throw new Refused("there is no " + part[1] + " conduit here");
    }

    private static void change(IServerConduit c, EnumFacing side, String what, JsonElement value) {
        String v = value.getAsString();
        if (what.equals("mode")) {
            for (ConnectionMode m : ConnectionMode.values()) {
                if (m == ConnectionMode.NOT_SET || !word(c, m).equals(v)) continue;
                if (c instanceof IRedstoneConduit) ((IRedstoneConduit) c).forceConnectionMode(side, m);
                else c.setConnectionMode(side, m);
                return;
            }
            throw new Refused("mode must be " + modes(c));
        } else if (what.equals("extract_when") && c instanceof IExtractor) {
            for (RedstoneControlMode m : RedstoneControlMode.values()) {
                if (!lower(m).equals(v)) continue;
                ((IExtractor) c).setExtractionRedstoneMode(m, side);
                return;
            }
            throw new Refused("extract_when must be ignore, on, off or never");
        } else if (what.equals("read_color") && c instanceof IRedstoneConduit) {
            ((IRedstoneConduit) c).setInputSignalColor(side, color(value));
        } else if (what.equals("emit_color") && c instanceof IRedstoneConduit) {
            ((IRedstoneConduit) c).setOutputSignalColor(side, color(value));
        } else if (what.equals("strong") && c instanceof IRedstoneConduit) {
            ((IRedstoneConduit) c).setOutputStrength(side, v.equals("true"));
        } else {
            throw new Refused("no such setting: " + what);
        }
    }
}
