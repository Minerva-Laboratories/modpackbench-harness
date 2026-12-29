package net.minecraft.client.resources;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Set;
import net.minecraft.client.resources.data.IMetadataSection;
import net.minecraft.util.ResourceLocation;
import net.minecraftforge.fml.common.Loader;

/** Stands for what finds the files of the client: first in the resource folder of the pack, then in the jars of the mods. */
public class SimpleReloadableResourceManager implements IReloadableResourceManager {
    /** The folder is the one that harness/server.py names for the texts of the pack. */
    private static InputStream open(ResourceLocation file) throws IOException {
        String folder = System.getProperty("modbench.lang");
        File own = folder == null ? null : new File(folder, file.func_110624_b() + "/" + file.func_110623_a());
        if (own != null && own.isFile()) return new FileInputStream(own);
        InputStream in = SimpleReloadableResourceManager.class.getResourceAsStream("/assets/" + file.func_110624_b() + "/" + file.func_110623_a());
        if (in == null) throw new FileNotFoundException(file.toString());
        return in;
    }

    @Override
    public Set<String> func_135055_a() {
        return Loader.instance().getIndexedModList().keySet();
    }

    @Override
    public IResource func_110536_a(ResourceLocation file) throws IOException {
        InputStream in = open(file);
        return new IResource() {
            @Override
            public ResourceLocation func_177241_a() {
                return file;
            }

            @Override
            public InputStream func_110527_b() {
                return in;
            }

            @Override
            public boolean func_110528_c() {
                return false;
            }

            @Override
            public <T extends IMetadataSection> T func_110526_a(String name) {
                return null;
            }

            @Override
            public String func_177240_d() {
                return "Default";
            }

            @Override
            public void close() throws IOException {
                in.close();
            }
        };
    }

    @Override
    public List<IResource> func_135056_b(ResourceLocation file) throws IOException {
        return Collections.singletonList(func_110536_a(file));
    }

    @Override
    public void func_110541_a(List<IResourcePack> packs) { }

    private final List<IResourceManagerReloadListener> listeners = new ArrayList<>();

    /** A real one calls the listener right away. Most want to load models and pictures, so here only tell() does it. */
    @Override
    public synchronized void func_110542_a(IResourceManagerReloadListener listener) {
        listeners.add(listener);
    }

    /** Call the listeners that this has added: the texts of some books are loaded by one. */
    public synchronized void tell(ThrowingRunnable adds) throws ReflectiveOperationException {
        int before = listeners.size();
        adds.run();
        for (IResourceManagerReloadListener l : new ArrayList<>(listeners.subList(before, listeners.size()))) l.func_110549_a(this);
    }

    /** Something that calls the code of a mod by its name. */
    public interface ThrowingRunnable {
        void run() throws ReflectiveOperationException;
    }
}
