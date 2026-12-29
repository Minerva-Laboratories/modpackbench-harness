package modbench.play;

import com.google.gson.JsonObject;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.tileentity.TileEntity;
import pokefenn.totemic.api.ceremony.Ceremony;
import pokefenn.totemic.api.music.MusicInstrument;
import pokefenn.totemic.tileentity.totem.StateCeremonyEffect;
import pokefenn.totemic.tileentity.totem.StateSelection;
import pokefenn.totemic.tileentity.totem.StateStartup;
import pokefenn.totemic.tileentity.totem.TileTotemBase;
import pokefenn.totemic.tileentity.totem.TotemState;

/** Totemic: the ceremony at a totem pole near the player. The client draws it as two bars, one for the music and one for the time. */
final class Ceremonies implements Part {
    private static final double NEAR = 64;

    @Override
    public void status(EntityPlayerMP p, JsonObject status) {
        for (TileEntity tile : p.field_70170_p.field_147482_g) {
            if (!(tile instanceof TileTotemBase) || tile.func_145837_r() || tile.func_145835_a(p.field_70165_t, p.field_70163_u, p.field_70161_v) > NEAR) continue;
            TotemState state = ((TileTotemBase) tile).getState();
            JsonObject o = new JsonObject();
            if (state instanceof StateSelection) {
                MusicInstrument first = ((StateSelection) state).getSelectors().get(0);
                o.addProperty("first_instrument", Names.translated(first.getUnlocalizedName()));
            } else if (state instanceof StateStartup) {
                StateStartup s = (StateStartup) state;
                Ceremony c = s.getCeremony();
                o.addProperty("ceremony", Names.translated(c.getUnlocalizedName()));
                o.addProperty("music_percent", 100 * s.getTotalMusic() / c.getMusicNeeded());
                o.addProperty("time_used_percent", Math.min(100, 100 * s.getTime() / c.getAdjustedMaxStartupTime(p.field_70170_p.func_175659_aa())));
            } else if (state instanceof StateCeremonyEffect) {
                StateCeremonyEffect s = (StateCeremonyEffect) state;
                o.addProperty("ceremony", Names.translated(s.getCeremony().getUnlocalizedName()));
                o.addProperty("effect_left_percent", Math.max(0, 100 - 100 * s.getTime() / Math.max(1, s.getCeremony().getEffectTime())));
            } else {
                continue;
            }
            status.add("totem", o);
        }
    }
}
