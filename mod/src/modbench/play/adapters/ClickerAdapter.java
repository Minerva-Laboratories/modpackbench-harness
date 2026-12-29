package modbench.play.adapters;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.minecraft.entity.player.EntityPlayerMP;
import shadows.click.ClickMachineConfig;
import shadows.click.block.TileAutoClick;
import shadows.click.block.gui.ContainerAutoClick;
import shadows.click.net.MessageButtonClick;

/** Click Machine: the buttons of the auto clicker. */
final class ClickerAdapter implements Adapter {
    private static final int SNEAK = 9;
    private static final int LEFT = 10;
    private static final int RIGHT = 11;

    @Override
    public boolean handles(EntityPlayerMP player, Target target) {
        return target.tile instanceof TileAutoClick;
    }

    @Override
    public JsonObject describe(EntityPlayerMP player, Target target) {
        TileAutoClick t = (TileAutoClick) target.tile;
        JsonObject settings = new JsonObject();
        settings.add("click", Gui.setting(t.isRightClicking() ? "right" : "left", "left", "right"));
        settings.add("sneak", Gui.setting(t.isSneaking(), true, false));
        settings.add("speed", Gui.setting(t.getSpeedIndex(), 0, 1, 2, 3, 4, 5, 6, 7, 8));
        JsonObject o = new JsonObject();
        o.addProperty("faces", Gui.property(target.state, "facing"));
        o.addProperty("ticks_per_click", ClickMachineConfig.speeds[t.getSpeedIndex()]);
        o.addProperty("rf_per_tick", ClickMachineConfig.powerPerSpeed[t.getSpeedIndex()]);
        o.add("settings", settings);
        return o;
    }

    @Override
    public void set(EntityPlayerMP player, Target target, String setting, JsonElement value) {
        TileAutoClick t = (TileAutoClick) target.tile;
        int button;
        switch (setting) {
            case "speed": button = Gui.integer(value, 0, 8); break;
            case "click": button = Gui.choice(value, "left", "right") == 0 ? LEFT : RIGHT; break;
            // One button switches sneaking on and off.
            case "sneak": button = Gui.flag(value) == t.isSneaking() ? -1 : SNEAK; break;
            default: throw Gui.unknown(setting, describe(player, target));
        }
        if (button < 0) return;
        Gui.with(player, target, ContainerAutoClick.class, "tile",
                c -> Gui.send(player, new MessageButtonClick.ButtonClickHandler(), new MessageButtonClick(button)));
    }
}
