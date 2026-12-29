package net.minecraftforge.fml.client.config;

import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiButton;

/** Stands for a box to tick. */
public class GuiCheckBox extends GuiButton {
    private boolean isChecked;

    public GuiCheckBox(int id, int x, int y, String text, boolean checked) {
        super(id, x, y, 13 + 6 * text.length(), 11, text);
        isChecked = checked;
    }

    @Override
    public boolean func_146116_c(Minecraft mc, int x, int y) {
        if (!super.func_146116_c(mc, x, y)) return false;
        isChecked = !isChecked;
        return true;
    }

    public boolean isChecked() {
        return isChecked;
    }

    public void setIsChecked(boolean checked) {
        isChecked = checked;
    }
}
