package net.minecraft.client.settings;

import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiScreen;
import net.minecraftforge.client.settings.IKeyConflictContext;
import net.minecraftforge.client.settings.KeyModifier;
import org.lwjgl.input.Keyboard;

/** Stands for a key in the settings. */
public class KeyBinding implements Comparable<KeyBinding> {
    private final String description;
    private final String category;
    private final int first;
    private int code;
    private KeyModifier with = KeyModifier.NONE;
    /** Held now, and how often it has gone down since somebody asked. play/ModKeys.java presses it. */
    public boolean down;
    public int pressed;
    /** A menu that this key opened and that stays only while the key is held (Building Gadgets). The player holds it until the menu closes. */
    public GuiScreen menu;

    public KeyBinding(String description, int code, String category) {
        this.description = description;
        this.code = code;
        this.first = code;
        this.category = category;
    }

    public KeyBinding(String description, IKeyConflictContext context, int code, String category) {
        this(description, code, category);
    }

    public KeyBinding(String description, IKeyConflictContext context, KeyModifier modifier, int code, String category) {
        this(description, code, category);
        with = modifier;
    }

    public KeyModifier getKeyModifier() {
        return with;
    }

    public boolean func_151470_d() {
        return down || menu != null && menu == Minecraft.func_71410_x().field_71462_r || code != 0 && Keyboard.isKeyDown(code);
    }

    /** Counts every time that the key went down once. */
    public boolean func_151468_f() {
        if (pressed == 0) return false;
        pressed--;
        return true;
    }

    public int func_151463_i() {
        return code;
    }

    public int func_151469_h() {
        return first;
    }

    public void func_151462_b(int code) {
        this.code = code;
    }

    public String func_151464_g() {
        return description;
    }

    public String func_151466_e() {
        return category;
    }

    public String getDisplayName() {
        return GameSettings.func_74298_c(code);
    }

    public boolean isActiveAndMatches(int key) {
        return key != 0 && key == code;
    }

    @Override
    public int compareTo(KeyBinding other) {
        return description.compareTo(other.description);
    }
}
