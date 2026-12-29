package net.minecraft.client.renderer;

import net.minecraft.client.gui.inventory.GuiContainer;
import net.minecraft.inventory.Container;

/** Stands for the window that shows the effects of potions beside the player's inventory. status has them here. */
public abstract class InventoryEffectRenderer extends GuiContainer {
    protected boolean field_147045_u;

    public InventoryEffectRenderer(Container window) {
        super(window);
    }

    protected void func_175378_g() { }
}
