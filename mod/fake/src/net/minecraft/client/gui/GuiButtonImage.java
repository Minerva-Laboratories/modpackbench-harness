package net.minecraft.client.gui;

import net.minecraft.client.Minecraft;
import net.minecraft.util.ResourceLocation;

/** Stands for a button with a picture and no text. */
public class GuiButtonImage extends GuiButton {
    public GuiButtonImage(int id, int x, int y, int width, int height, int u, int v, int below, ResourceLocation picture) {
        super(id, x, y, width, height, "");
    }

    public void func_191746_c(int x, int y) {
        field_146128_h = x;
        field_146129_i = y;
    }

    @Override
    public void func_191745_a(Minecraft mc, int x, int y, float partial) {
        super.func_191745_a(mc, x, y, partial);
    }
}
