package net.minecraft.client.resources;

import java.util.List;

public interface IReloadableResourceManager extends IResourceManager {
    void func_110541_a(List<IResourcePack> packs);

    void func_110542_a(IResourceManagerReloadListener listener);
}
