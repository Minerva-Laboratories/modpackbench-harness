package net.minecraft.client.gui.inventory;

import java.io.IOException;
import net.minecraft.client.gui.GuiButton;
import net.minecraft.client.renderer.InventoryEffectRenderer;
import net.minecraft.entity.EntityLivingBase;
import net.minecraft.entity.player.EntityPlayer;

/** Stands for the player's inventory. Mods read the private fields by name. */
public class GuiInventory extends InventoryEffectRenderer {
    private float field_147048_u;
    private float field_147047_v;

    public GuiInventory(EntityPlayer player) {
        super(player.field_71069_bz);
    }

    public static void func_147046_a(int x, int y, int scale, float mouseX, float mouseY, EntityLivingBase who) { }

    @Override
    protected void func_146284_a(GuiButton button) throws IOException {
        super.func_146284_a(button);
    }

    @Override
    protected void func_146976_a(float part, int mouseX, int mouseY) { }
}
