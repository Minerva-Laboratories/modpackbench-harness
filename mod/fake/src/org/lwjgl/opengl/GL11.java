package org.lwjgl.opengl;

import net.minecraft.client.gui.Drawn;

/** Stands for the graphics. Only the place of the origin matters here. */
public class GL11 {
    public static void glPushMatrix() {
        Drawn.push();
    }

    public static void glPopMatrix() {
        Drawn.pop();
    }

    public static void glTranslatef(float x, float y, float z) {
        Drawn.move(x, y);
    }

    public static void glTranslated(double x, double y, double z) {
        Drawn.move(x, y);
    }

    private static final int SCISSOR_TEST = 3089;

    public static void glEnable(int what) {
        if (what == SCISSOR_TEST) Drawn.framed(true);
    }

    public static void glDisable(int what) {
        if (what == SCISSOR_TEST) Drawn.framed(false);
    }

    public static void glScissor(int x, int y, int width, int height) {
        Drawn.frame(x, y, width, height);
    }

    public static void glScalef(float x, float y, float z) {
        Drawn.scale(x, y);
    }

    public static void glScaled(double x, double y, double z) {
        Drawn.scale(x, y);
    }
}
