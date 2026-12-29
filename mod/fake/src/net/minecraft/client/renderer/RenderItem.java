package net.minecraft.client.renderer;

import net.minecraft.client.gui.Drawn;
import net.minecraft.client.gui.FontRenderer;
import net.minecraft.entity.EntityLivingBase;
import net.minecraft.item.ItemStack;

/** Stands for what draws items. They are kept with their place. */
public class RenderItem {
    public float field_77023_b;

    public void func_180450_b(ItemStack item, int x, int y) {
        Drawn.item(item, x, y);
    }

    public void func_175042_a(ItemStack item, int x, int y) {
        Drawn.item(item, x, y);
    }

    public void func_184391_a(EntityLivingBase who, ItemStack item, int x, int y) {
        Drawn.item(item, x, y);
    }

    public void func_175030_a(FontRenderer font, ItemStack item, int x, int y) { }

    public void func_180453_a(FontRenderer font, ItemStack item, int x, int y, String text) { }
}
