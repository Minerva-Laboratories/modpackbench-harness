package net.minecraft.client.gui;

/** Stands for the base of everything that is drawn. Texts are kept with their place (Drawn), pictures are not. */
public class Gui {
    protected float field_73735_i;

    public void func_73732_a(FontRenderer font, String text, int x, int y, int colour) {
        Drawn.text(text, x - font.func_78256_a(text) / 2, y);
    }

    public void func_73731_b(FontRenderer font, String text, int x, int y, int colour) {
        Drawn.text(text, x, y);
    }

    public void func_73729_b(int x, int y, int u, int v, int width, int height) { }

    public void func_175174_a(float x, float y, int u, int v, int width, int height) { }

    public static void func_73734_a(int left, int top, int right, int bottom, int colour) { }

    protected void func_73733_a(int left, int top, int right, int bottom, int from, int to) { }

    protected void func_73730_a(int from, int to, int y, int colour) { }

    protected void func_73728_b(int x, int from, int to, int colour) { }

    public static void func_146110_a(int x, int y, float u, float v, int width, int height, float wide, float high) { }

    public static void func_152125_a(int x, int y, float u, float v, int wide, int high, int width, int height, float w, float h) { }
}
