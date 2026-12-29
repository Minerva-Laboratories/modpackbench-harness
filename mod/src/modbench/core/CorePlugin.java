package modbench.core;

import java.lang.reflect.Field;
import java.util.List;
import java.util.Map;
import net.minecraft.launchwrapper.IClassTransformer;
import net.minecraft.launchwrapper.Launch;
import net.minecraftforge.fml.relauncher.IFMLLoadingPlugin;

/** Loads ClientTransformer, after those of all mods. Only packs with "client" in pack.json have it in the manifest of our jar. */
@IFMLLoadingPlugin.Name("ModBenchClient")
@IFMLLoadingPlugin.MCVersion("1.12.2")
@IFMLLoadingPlugin.TransformerExclusions("modbench.core.")
@IFMLLoadingPlugin.SortingIndex(Integer.MAX_VALUE)
public final class CorePlugin implements IFMLLoadingPlugin {
    @Override
    public String[] getASMTransformerClass() {
        return new String[] {"modbench.core.ClientTransformer"};
    }

    @Override
    public String getModContainerClass() {
        return null;
    }

    @Override
    public String getSetupClass() {
        return null;
    }

    /** Forge removes from the classes what belongs to the client. ClientTransformer does this instead, and takes less out. */
    @Override
    @SuppressWarnings("unchecked")
    public void injectData(Map<String, Object> data) {
        try {
            Field f = Launch.classLoader.getClass().getDeclaredField("transformers");
            f.setAccessible(true);
            ((List<IClassTransformer>) f.get(Launch.classLoader)).removeIf(t -> t.getClass().getName().contains("SideTransformer"));
            f = Launch.classLoader.getClass().getDeclaredField("classLoaderExceptions");
            f.setAccessible(true);
            ((java.util.Collection<String>) f.get(Launch.classLoader)).remove("org.lwjgl.");
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }

    @Override
    public String getAccessTransformerClass() {
        return null;
    }
}
