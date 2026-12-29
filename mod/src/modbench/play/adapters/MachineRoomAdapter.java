package modbench.play.adapters;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import modbench.play.Refused;
import net.minecraft.entity.player.EntityPlayerMP;
import org.dave.compactmachines3.gui.machine.GuiMachineContainer;
import org.dave.compactmachines3.network.MessageRequestMachineAction;
import org.dave.compactmachines3.network.MessageRequestMachineActionHandler;
import org.dave.compactmachines3.tile.TileEntityMachine;

/** The window of a Compact Machine: its button to go inside. */
final class MachineRoomAdapter implements Adapter {
    @Override
    public boolean handles(EntityPlayerMP player, Target target) {
        return target.tile instanceof TileEntityMachine;
    }

    @Override
    public JsonObject describe(EntityPlayerMP player, Target target) {
        TileEntityMachine t = (TileEntityMachine) target.tile;
        JsonObject o = new JsonObject();
        o.addProperty("size", t.getSize().func_176610_l());
        o.addProperty("room", t.coords < 0 ? "not visited yet" : "number " + t.coords);
        JsonObject settings = new JsonObject();
        settings.add("enter", Gui.setting(false, true));
        o.add("settings", settings);
        return o;
    }

    @Override
    public void set(EntityPlayerMP player, Target target, String setting, JsonElement value) {
        if (!setting.equals("enter")) throw Gui.unknown(setting, describe(player, target));
        if (!Gui.flag(value)) throw new Refused("the value must be true");
        TileEntityMachine t = (TileEntityMachine) target.tile;
        if (t.coords < 0) throw new Refused("the machine has no room yet; a shrinking device makes it");
        Gui.with(player, target, GuiMachineContainer.class, null, c -> Gui.send(player, new MessageRequestMachineActionHandler(),
                new MessageRequestMachineAction(t.coords, MessageRequestMachineAction.Action.TRY_TO_ENTER)));
    }
}
