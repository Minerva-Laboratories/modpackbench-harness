package modbench.play;

import com.google.gson.JsonObject;
import nc.capability.radiation.entity.IEntityRads;
import nc.config.NCConfig;
import nc.radiation.RadiationHelper;
import net.minecraft.entity.player.EntityPlayerMP;

/** NuclearCraft: the radiation bar that the client draws while the player carries a geiger counter. */
final class Radiation implements Part {
    @Override
    public void status(EntityPlayerMP p, JsonObject status) {
        if (!NCConfig.radiation_enabled_public || !RadiationHelper.shouldShowHUD(p)) return;
        IEntityRads rads = p.getCapability(IEntityRads.CAPABILITY_ENTITY_RADS, null);
        if (rads == null) return;
        JsonObject o = new JsonObject();
        o.addProperty("dose", percent(rads.getTotalRads(), rads.getMaxRads()));
        o.addProperty("level", rads.isRadiationNegligible() ? "0 Rads/t" : RadiationHelper.radsPrefix(rads.getRadiationLevel(), true));
        status.add("radiation", o);
    }

    private static String percent(double part, double all) {
        return all <= 0 ? "0 %" : Math.round(1000 * Math.max(0, part) / all) / 10.0 + " %";
    }
}
