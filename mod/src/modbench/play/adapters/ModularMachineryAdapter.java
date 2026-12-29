package modbench.play.adapters;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import hellfirepvp.modularmachinery.common.machine.DynamicMachine;
import hellfirepvp.modularmachinery.common.tiles.TileMachineController;
import modbench.play.Names;
import modbench.play.Refused;
import net.minecraft.entity.player.EntityPlayerMP;

/** Modular Machinery: what the window of a machine controller shows. It has a blueprint slot and no buttons. */
public final class ModularMachineryAdapter implements Adapter {
    @Override
    public boolean handles(EntityPlayerMP player, Target t) {
        return t.tile instanceof TileMachineController;
    }

    @Override
    public JsonObject describe(EntityPlayerMP player, Target t) {
        TileMachineController c = (TileMachineController) t.tile;
        JsonObject o = new JsonObject();
        if (c.func_145831_w().func_175687_A(t.pos) > 0) {
            o.addProperty("status", Names.translated("gui.controller.status.redstone_stopped"));
            return o;
        }
        o.addProperty("blueprint", name(c.getBlueprintMachine(), "none"));
        o.addProperty("structure", name(c.getFoundMachine(), "not found"));
        o.addProperty("status", Names.translated(c.getCraftingStatus().getUnlocMessage()));
        float progress = c.getCurrentActiveRecipeProgress(0);  // 0 without a recipe
        if (progress > 0) o.addProperty("progress", Math.round(100 * progress) + " %");
        return o;
    }

    /** The name in the machine's file; the method for it exists only on the client. */
    private static String name(DynamicMachine m, String none) {
        if (m == null) return none;
        try {
            java.lang.reflect.Field f = DynamicMachine.class.getDeclaredField("localizedName");
            f.setAccessible(true);
            if (f.get(m) != null) return (String) f.get(m);
        } catch (ReflectiveOperationException e) {
            e.printStackTrace();
        }
        return m.getRegistryName().func_110623_a();
    }

    @Override
    public void set(EntityPlayerMP player, Target t, String setting, JsonElement value) {
        throw new Refused("a machine controller has no buttons");
    }
}
