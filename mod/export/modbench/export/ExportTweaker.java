package modbench.export;

import net.minecraftforge.fml.common.launcher.FMLServerTweaker;

/** Starts Forge as for a server, with ExportAll in place of the game. */
public final class ExportTweaker extends FMLServerTweaker {
    @Override
    public String getLaunchTarget() {
        return "modbench.export.ExportAll";
    }
}
