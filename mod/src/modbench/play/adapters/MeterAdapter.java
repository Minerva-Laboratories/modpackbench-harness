package modbench.play.adapters;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.vladmarica.energymeters.network.PacketUpdateMeterConfig;
import com.vladmarica.energymeters.network.PacketUpdateMeterSides;
import com.vladmarica.energymeters.network.PacketUpdateRateLimit;
import com.vladmarica.energymeters.tile.TileEntityEnergyMeterBase;
import com.vladmarica.energymeters.tile.config.EnumRedstoneControlState;
import modbench.play.Refused;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.util.EnumFacing;

/** Energy Meters. Its window exists only in the client, so there is no container to open. */
final class MeterAdapter implements Adapter {
    private static final String[] SIDES = {"down", "up", "north", "south", "west", "east", "none"};
    private static final String[] REDSTONE = {"active", "inverted", "ignored"};

    @Override
    public boolean handles(EntityPlayerMP player, Target target) {
        return target.tile instanceof TileEntityEnergyMeterBase;
    }

    @Override
    public JsonObject describe(EntityPlayerMP player, Target target) {
        TileEntityEnergyMeterBase t = (TileEntityEnergyMeterBase) target.tile;
        JsonObject o = new JsonObject();
        o.addProperty("rf_per_tick", t.getTransferRate());
        o.addProperty("total_rf", t.getTotalEnergyTransferred());
        o.addProperty("connected", t.isFullyConnected());
        o.addProperty("screen", name(t.getScreenSide()));
        JsonObject settings = new JsonObject();
        settings.add("input_side", Gui.setting(name(t.getInputSide()), (Object[]) SIDES));
        settings.add("output_side", Gui.setting(name(t.getOutputSide()), (Object[]) SIDES));
        settings.add("redstone", Gui.setting(REDSTONE[t.getRedstoneControlState().ordinal()], (Object[]) REDSTONE));
        settings.add("limit", Gui.setting(t.getRateLimit() < 0 ? "none" : t.getRateLimit(), "none", "RF per tick"));
        o.add("settings", settings);
        return o;
    }

    @Override
    public void set(EntityPlayerMP player, Target target, String setting, JsonElement value) {
        TileEntityEnergyMeterBase t = (TileEntityEnergyMeterBase) target.tile;
        switch (setting) {
            case "input_side":
            case "output_side":
                int i = Gui.choice(value, SIDES);
                EnumFacing side = i == 6 ? null : EnumFacing.func_82600_a(i);
                if (side != null && side == t.getScreenSide()) throw new Refused("that side is the screen");
                boolean in = setting.equals("input_side");
                EnumFacing other = in ? t.getOutputSide() : t.getInputSide();
                if (other == side) other = null;
                Gui.send(player, new PacketUpdateMeterSides.Handler(),
                        new PacketUpdateMeterSides(target.pos, in ? side : other, in ? other : side));
                return;
            case "redstone":
                int alias = t.getEnergyType().getAliases().indexOf(t.getEnergyAlias());
                Gui.send(player, new PacketUpdateMeterConfig.Handler(), new PacketUpdateMeterConfig(target.pos,
                        EnumRedstoneControlState.values()[Gui.choice(value, REDSTONE)], alias));
                return;
            case "limit":
                boolean none = value.isJsonPrimitive() && value.getAsString().equals("none");
                int limit = none ? TileEntityEnergyMeterBase.UNLIMITED_RATE : Gui.integer(value, 0, Integer.MAX_VALUE);
                Gui.send(player, new PacketUpdateRateLimit.Handler(), new PacketUpdateRateLimit(target.pos, limit));
                return;
            default: throw Gui.unknown(setting, describe(player, target));
        }
    }

    private static String name(EnumFacing f) {
        return f == null ? "none" : f.func_176610_l();
    }
}
