package modbench.play;

import com.mjr.planetprogression.handlers.capabilities.CapabilityStatsHandler;
import com.mjr.planetprogression.handlers.capabilities.IStatsCapability;
import micdoodle8.mods.galacticraft.api.galaxies.CelestialBody;
import micdoodle8.mods.galacticraft.api.galaxies.GalaxyRegistry;
import micdoodle8.mods.galacticraft.api.galaxies.Moon;
import net.minecraft.entity.player.EntityPlayerMP;

/** Planet Progression: its map of the planets leaves out those that the player's telescope has not found. Only the map in the client does so. */
final class Discoveries implements Part {
    @Override
    public boolean mayTravel(EntityPlayerMP p, int dimension) {
        IStatsCapability stats = p.getCapability(CapabilityStatsHandler.PP_STATS_CAPABILITY, null);
        CelestialBody body = GalaxyRegistry.getCelestialBodyFromDimensionID(dimension);
        if (stats == null || body == null) return true;
        return stats.getUnlockedPlanets().contains(body) && (!(body instanceof Moon) || stats.getUnlockedPlanets().contains(((Moon) body).getParentPlanet()));
    }
}
