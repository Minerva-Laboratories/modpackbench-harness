package net.minecraft.client.gui;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import net.minecraft.client.renderer.texture.TextureManager;
import net.minecraft.client.resources.IResourceManager;
import net.minecraft.client.resources.IResourceManagerReloadListener;
import net.minecraft.client.settings.GameSettings;
import net.minecraft.util.ResourceLocation;

/** Stands for the font. Every letter is six pixels wide. Texts that somebody draws are kept. */
public class FontRenderer implements IResourceManagerReloadListener {
    public int field_78288_b = 9;
    /** The colours behind the signs in a text. The manual of Immersive Engineering puts its own ones there. */
    public int[] field_78285_g = new int[32];

    public FontRenderer() { }

    public FontRenderer(GameSettings settings, ResourceLocation file, TextureManager textures, boolean unicode) { }

    @Override
    public void func_110549_a(IResourceManager files) { }

    public int func_78256_a(String text) {
        return text == null ? 0 : 6 * text.replaceAll("\u00a7.|[\ue000-\uf8ff]", "").length();
    }

    /** How many letters of a text fit into a width, up to the last space. */
    protected int func_78259_e(String text, int width) {
        int wide = 0;
        int space = -1;
        for (int i = 0; i < text.length(); i++) {
            char c = text.charAt(i);
            if (c == '\n') return i;
            if (c == '\u00a7') {
                i++;
                continue;
            }
            if (c >= '\ue000' && c <= '\uf8ff') continue;
            if (c == ' ') space = i;
            wide += 6;
            if (wide > width && i > 0) return space > 0 ? space : i;
        }
        return text.length();
    }

    public int func_78263_a(char c) {
        return 6;
    }

    public List<String> func_78271_c(String text, int width) {
        List<String> lines = new ArrayList<>();
        for (String part : text.split("\n", -1)) lines.addAll(wrap(part, width));
        return lines;
    }

    private List<String> wrap(String text, int width) {
        if (func_78256_a(text) <= width || width < 12) return Arrays.asList(text);
        List<String> lines = new ArrayList<>();
        StringBuilder line = new StringBuilder();
        for (String word : text.split(" ")) {
            if (line.length() > 0 && func_78256_a(line + " " + word) > width) {
                lines.add(line.toString());
                line.setLength(0);
            }
            if (line.length() > 0) line.append(' ');
            line.append(word);
        }
        lines.add(line.toString());
        return lines;
    }

    public String func_78269_a(String text, int width) {
        return func_78262_a(text, width, false);
    }

    public String func_78262_a(String text, int width, boolean fromTheEnd) {
        int n = Math.max(0, Math.min(text.length(), width / 6));
        return fromTheEnd ? text.substring(text.length() - n) : text.substring(0, n);
    }

    public int func_78267_b(String text, int width) {
        return field_78288_b * func_78271_c(text, width).size();
    }

    public int func_78276_b(String text, int x, int y, int colour) {
        return func_175065_a(text, x, y, colour, false);
    }

    public int func_175063_a(String text, float x, float y, int colour) {
        return func_175065_a(text, x, y, colour, true);
    }

    public int func_175065_a(String text, float x, float y, int colour, boolean shadow) {
        Drawn.text(text, x, y);
        return (int) x + func_78256_a(text);
    }

    public void func_78279_b(String text, int x, int y, int width, int colour) {
        Drawn.text(text, x, y);
    }
}
