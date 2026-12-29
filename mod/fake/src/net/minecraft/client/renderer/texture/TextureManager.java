package net.minecraft.client.renderer.texture;

import net.minecraft.client.gui.Drawn;
import net.minecraft.util.ResourceLocation;

/** Stands for what loads the pictures. */
public class TextureManager {
    /** The next thing that is drawn shows this picture. */
    public void func_110577_a(ResourceLocation file) {
        Drawn.picture(file);
    }
}
