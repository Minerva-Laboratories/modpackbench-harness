package net.minecraft.client.gui;

import com.google.common.base.Predicate;
import net.minecraft.util.ChatAllowedCharacters;

/** Stands for a field that takes text. */
public class GuiTextField extends Gui {
    public final int field_175208_g;
    public int field_146209_f;
    public int field_146210_g;
    public int field_146218_h;
    public int field_146219_i;
    private String text = "";
    private int most = 32;
    private int cursor;
    private boolean focused;
    private boolean enabled = true;
    private boolean visible = true;
    private Predicate<String> valid = t -> true;

    public GuiTextField(int id, FontRenderer font, int x, int y, int width, int height) {
        field_175208_g = id;
        field_146209_f = x;
        field_146210_g = y;
        field_146218_h = width;
        field_146219_i = height;
    }

    public String func_146179_b() {
        return text;
    }

    public void func_146180_a(String t) {
        if (!valid.apply(t)) return;
        text = t.length() > most ? t.substring(0, most) : t;
        func_146202_e();
    }

    /** Write at the cursor. */
    public void func_146191_b(String t) {
        String made = text.substring(0, cursor) + ChatAllowedCharacters.func_71565_a(t) + text.substring(cursor);
        if (made.length() > most || !valid.apply(made)) return;
        int now = cursor + made.length() - text.length();
        text = made;
        cursor = now;
    }

    /** Delete letters, to the left with a negative number. */
    public void func_146175_b(int n) {
        int from = Math.max(0, Math.min(cursor, cursor + n));
        int to = Math.min(text.length(), Math.max(cursor, cursor + n));
        String made = text.substring(0, from) + text.substring(to);
        if (!valid.apply(made)) return;
        text = made;
        cursor = from;
    }

    /** A key: the left arrow, delete, backspace and so on, or a letter. */
    public boolean func_146201_a(char letter, int key) {
        if (!focused || !enabled) return false;
        switch (key) {
            case 14: func_146175_b(-1); return true;
            case 199: cursor = 0; return true;
            case 203: cursor = Math.max(0, cursor - 1); return true;
            case 205: cursor = Math.min(text.length(), cursor + 1); return true;
            case 207: func_146202_e(); return true;
            case 211: func_146175_b(1); return true;
            default:
                if (!ChatAllowedCharacters.func_71566_a(letter)) return false;
                func_146191_b(String.valueOf(letter));
                return true;
        }
    }

    public boolean func_146192_a(int x, int y, int button) {
        boolean on = x >= field_146209_f && x < field_146209_f + field_146218_h && y >= field_146210_g && y < field_146210_g + field_146219_i;
        func_146195_b(on);
        return on && button == 0;
    }

    public void func_146194_f() {
        if (visible) Drawn.field(this);
    }

    public void func_146178_a() { }

    public void func_146203_f(int n) {
        most = n;
        if (text.length() > n) text = text.substring(0, n);
    }

    public int func_146208_g() {
        return most;
    }

    public int func_146198_h() {
        return cursor;
    }

    public void func_146190_e(int n) {
        cursor = Math.max(0, Math.min(n, text.length()));
    }

    public void func_146196_d() {
        cursor = 0;
    }

    public void func_146202_e() {
        cursor = text.length();
    }

    public void func_146195_b(boolean on) {
        focused = on;
    }

    public boolean func_146206_l() {
        return focused;
    }

    public void func_146184_c(boolean on) {
        enabled = on;
    }

    public boolean func_146176_q() {
        return visible;
    }

    public void func_146189_e(boolean on) {
        visible = on;
    }

    public int func_146200_o() {
        return field_146218_h;
    }

    public void func_175205_a(Predicate<String> p) {
        valid = p;
    }

    /** Whether it can be written in now. Not a method of the game. */
    public boolean writable() {
        return enabled && visible;
    }
}
