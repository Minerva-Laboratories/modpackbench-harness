package net.minecraftforge.client;

import net.minecraft.util.BlockRenderLayer;

/** Stands for what Forge does while the client draws. The real one asks the graphics as soon as somebody names it. */
public class ForgeHooksClient {
    /** Which layer of the blocks is drawn now. A mod reads it and sets it back. */
    public static ThreadLocal<BlockRenderLayer> renderLayer = new ThreadLocal<>();

    public static void setRenderLayer(BlockRenderLayer layer) {
        renderLayer.set(layer);
    }
}
