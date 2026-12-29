package net.minecraft.client.renderer;

import net.minecraft.client.gui.Drawn;

/** Stands for the state of the graphics. Only the place of the origin matters here. */
public class GlStateManager {
    public static void func_179094_E() {
        Drawn.push();
    }

    public static void func_179121_F() {
        Drawn.pop();
    }

    public static void func_179109_b(float x, float y, float z) {
        Drawn.move(x, y);
    }

    public static void func_179137_b(double x, double y, double z) {
        Drawn.move(x, y);
    }

    public static void func_179152_a(float x, float y, float z) {
        Drawn.scale(x, y);
    }

    public static void func_179139_a(double x, double y, double z) {
        Drawn.scale(x, y);
    }
}
