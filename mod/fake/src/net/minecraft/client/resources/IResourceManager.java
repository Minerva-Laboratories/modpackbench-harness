package net.minecraft.client.resources;

import java.io.IOException;
import java.util.List;
import java.util.Set;
import net.minecraft.util.ResourceLocation;

/** Finds the files of the mods and of the pack. */
public interface IResourceManager {
    Set<String> func_135055_a();

    IResource func_110536_a(ResourceLocation file) throws IOException;

    List<IResource> func_135056_b(ResourceLocation file) throws IOException;
}
