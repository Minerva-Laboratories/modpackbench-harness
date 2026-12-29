package net.minecraft.client.gui;

import net.minecraft.client.Minecraft;
import net.minecraft.util.ResourceLocation;

/** Stands for a button. */
public class GuiButton extends Gui {
    protected static final ResourceLocation field_146122_a = new ResourceLocation("textures/gui/widgets.png");
    public int field_146120_f;
    public int field_146121_g;
    public int field_146128_h;
    public int field_146129_i;
    public String field_146126_j;
    public int field_146127_k;
    public boolean field_146124_l = true;
    public boolean field_146125_m = true;
    protected boolean field_146123_n;
    public int packedFGColour;

    public GuiButton() {
        this(0, 0, 0, "");
    }

    public GuiButton(int id, int x, int y, String text) {
        this(id, x, y, 200, 20, text);
    }

    public GuiButton(int id, int x, int y, int width, int height, String text) {
        field_146127_k = id;
        field_146128_h = x;
        field_146129_i = y;
        field_146120_f = width;
        field_146121_g = height;
        field_146126_j = text;
    }

    protected int func_146114_a(boolean under) {
        return !field_146124_l ? 0 : under ? 2 : 1;
    }

    private boolean under(int x, int y) {
        return x >= field_146128_h && y >= field_146129_i && x < field_146128_h + field_146120_f && y < field_146129_i + field_146121_g;
    }

    /** Draw it. */
    public void func_191745_a(Minecraft mc, int x, int y, float partial) {
        if (!field_146125_m) return;
        field_146123_n = under(x, y);
        func_146119_b(mc, x, y);
        func_73732_a(mc.field_71466_p, field_146126_j, field_146128_h + field_146120_f / 2, field_146129_i + (field_146121_g - 8) / 2, 0);
    }

    protected void func_146119_b(Minecraft mc, int x, int y) { }

    public void func_146118_a(int x, int y) { }

    /** Whether a click there is on it. */
    public boolean func_146116_c(Minecraft mc, int x, int y) {
        return field_146124_l && field_146125_m && under(x, y);
    }

    public boolean func_146115_a() {
        return field_146123_n;
    }

    public void func_146111_b(int x, int y) { }

    public int func_146117_b() {
        return field_146120_f;
    }

    public void func_175211_a(int width) {
        field_146120_f = width;
    }
}
