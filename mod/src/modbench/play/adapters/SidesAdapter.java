package modbench.play.adapters;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import crazypants.enderio.base.machine.interfaces.IIoConfigurable;
import crazypants.enderio.base.machine.modes.IoMode;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import modbench.play.Refused;
import net.minecraft.block.state.IBlockState;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.util.EnumFacing;

/**
 * The sides of the machines and capacitor banks of Ender IO. Their window shows them on a turning model of the machine, without
 * a word, so a player who reads the window cannot see them. Each setting does what the packet of a click does (PacketIoMode).
 */
public final class SidesAdapter implements Adapter {
    @Override
    public boolean handles(EntityPlayerMP player, Target t) {
        return t.tile instanceof IIoConfigurable;
    }

    @Override
    public boolean takes(String setting) {
        return setting.startsWith("side_");
    }

    private static String word(IoMode m) {
        return m.name().toLowerCase(Locale.ROOT);
    }

    @Override
    public JsonObject describe(EntityPlayerMP player, Target t) {
        IIoConfigurable machine = (IIoConfigurable) t.tile;
        JsonObject o = new JsonObject();
        JsonObject settings = new JsonObject();
        for (EnumFacing f : EnumFacing.values()) {
            List<String> can = new ArrayList<>();
            for (IoMode m : IoMode.values()) if (machine.supportsMode(f, m)) can.add(word(m));
            settings.addProperty("side_" + f.func_176610_l(), word(machine.getIoMode(f)) + "; " + String.join(", ", can));
        }
        o.add("settings", settings);
        return o;
    }

    @Override
    public void set(EntityPlayerMP player, Target t, String setting, JsonElement value) {
        IIoConfigurable machine = (IIoConfigurable) t.tile;
        EnumFacing side = EnumFacing.func_176739_a(setting.substring("side_".length()));
        if (side == null) throw new Refused("no such side; there are down, up, north, south, west and east");
        for (IoMode m : IoMode.values()) {
            if (!word(m).equals(value.getAsString())) continue;
            if (!machine.supportsMode(side, m)) break;
            machine.setIoMode(side, m);
            IBlockState s = t.tile.func_145831_w().func_180495_p(t.pos);
            t.tile.func_145831_w().func_184138_a(t.pos, s, s, 3);
            return;
        }
        throw new Refused("this side does not take " + value.getAsString() + "; inspect() lists what it takes");
    }
}
