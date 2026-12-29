package net.minecraftforge.fml.client.config;

import java.util.List;
import net.minecraft.client.gui.Drawn;
import net.minecraft.client.gui.FontRenderer;
import net.minecraft.item.ItemStack;

/** Stands for what Forge draws. */
public class GuiUtils {
    public static void drawHoveringText(List<String> lines, int x, int y, int width, int height, int most, FontRenderer font) {
        Drawn.box(lines);
    }

    public static void drawHoveringText(ItemStack item, List<String> lines, int x, int y, int width, int height, int most, FontRenderer font) {
        Drawn.box(lines);
    }
}
