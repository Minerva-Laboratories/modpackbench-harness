package net.minecraft.client.gui;

import java.util.ArrayList;
import java.util.List;
import net.minecraft.client.Minecraft;
import net.minecraft.client.resources.I18n;

/** Stands for a label of several lines. */
public class GuiLabel extends Gui {
    public int field_146162_g;
    public int field_146174_h;
    public boolean field_146172_j = true;
    private final List<String> lines = new ArrayList<>();

    public GuiLabel(FontRenderer font, int id, int x, int y, int width, int height, int colour) {
        field_146162_g = x;
        field_146174_h = y;
    }

    public void func_175202_a(String key) {
        lines.add(I18n.func_135052_a(key));
    }

    public GuiLabel func_175203_a() {
        return this;
    }

    public void func_146159_a(Minecraft mc, int x, int y) {
        if (field_146172_j) for (int i = 0; i < lines.size(); i++) Drawn.text(lines.get(i), field_146162_g, field_146174_h + 10 * i);
    }
}
