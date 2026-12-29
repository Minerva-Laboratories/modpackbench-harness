package net.minecraft.client.gui;

import net.minecraft.client.Minecraft;
import org.lwjgl.input.Mouse;

/** Stands for a list that scrolls, such as the biomes of a compass. It draws only the rows that are in sight, as nothing covers the others here.
 * It draws no header: none of the mods has one. */
public abstract class GuiSlot {
    protected final Minecraft field_148161_k;
    public int field_148155_a;
    public int field_148158_l;
    public int field_148153_b;
    public int field_148154_c;
    public int field_148151_d;
    public int field_148152_e;
    public final int field_148149_f;
    /** Where the pointer was when the list was drawn last. */
    protected int field_148150_g;
    protected int field_148162_h;
    protected boolean field_148163_i = true;
    protected int field_148157_o = -2;
    protected float field_148170_p;
    protected float field_148169_q;
    protected int field_148168_r = -1;
    protected long field_148167_s;
    protected boolean field_178041_q = true;
    protected boolean field_148166_t = true;
    protected boolean field_148165_u;
    public int field_148160_j;
    private boolean enabled = true;

    public GuiSlot(Minecraft mc, int width, int height, int top, int bottom, int row) {
        field_148161_k = mc;
        field_148149_f = row;
        func_148122_a(width, height, top, bottom);
    }

    public void func_148122_a(int width, int height, int top, int bottom) {
        field_148155_a = width;
        field_148158_l = height;
        field_148153_b = top;
        field_148154_c = bottom;
        field_148152_e = 0;
        field_148151_d = width;
    }

    public void func_193651_b(boolean shown) {
        field_148166_t = shown;
    }

    protected void func_148133_a(boolean header, int padding) {
        field_148165_u = header;
        field_148160_j = header ? padding : 0;
    }

    /** How many rows there are. */
    protected abstract int func_148127_b();

    protected abstract void func_148144_a(int row, boolean twice, int x, int y);

    protected abstract boolean func_148131_a(int row);

    protected abstract void func_148123_a();

    protected abstract void func_192637_a(int row, int x, int y, int height, int mouseX, int mouseY, float part);

    protected int func_148138_e() {
        return func_148127_b() * field_148149_f + field_148160_j;
    }

    protected void func_192639_a(int row, int x, int y, float part) {
    }

    protected void func_148132_a(int x, int y) {
    }

    protected void func_148142_b(int x, int y) {
    }

    private int from() {
        return field_148152_e + field_148155_a / 2 - func_148139_c() / 2;
    }

    /** The row at this place, or -1. */
    public int func_148124_c(int x, int y) {
        int down = y - field_148153_b - field_148160_j + (int) field_148169_q - 4;
        int row = down / field_148149_f;
        return x < func_148137_d() && x >= from() && x <= from() + func_148139_c() && down >= 0 && row < func_148127_b() ? row : -1;
    }

    public void func_148134_d(int up, int down) {
    }

    /** Not further than the rows go. */
    protected void func_148121_k() {
        field_148169_q = Math.max(0, Math.min(field_148169_q, func_148135_f()));
    }

    public int func_148135_f() {
        return Math.max(0, func_148138_e() - (field_148154_c - field_148153_b - 4));
    }

    public int func_148148_g() {
        return (int) field_148169_q;
    }

    public boolean func_148141_e(int y) {
        return y >= field_148153_b && y <= field_148154_c && field_148150_g >= field_148152_e && field_148150_g <= field_148151_d;
    }

    public void func_148145_f(int more) {
        field_148169_q += more;
        func_148121_k();
        field_148157_o = -2;
    }

    public void func_148147_a(GuiButton button) {
    }

    public void func_148128_a(int x, int y, float part) {
        if (!field_178041_q) return;
        field_148150_g = x;
        field_148162_h = y;
        func_148123_a();
        func_148121_k();
        int left = from() + 2;
        int top = field_148153_b + 4 - (int) field_148169_q;
        func_192638_a(left, top, x, y, part);
        func_148142_b(x, y);
    }

    /** What the mouse does over the list: a click on a row, the wheel, and pulling the list with the button held. */
    public void func_178039_p() {
        boolean down = Mouse.isButtonDown(0) && enabled;
        if (func_148141_e(field_148162_h)) {
            int row = func_148124_c(field_148150_g, field_148162_h);
            if (Mouse.getEventButton() == 0 && Mouse.getEventButtonState() && row >= 0) {
                long now = System.currentTimeMillis();
                func_148144_a(row, row == field_148168_r && now - field_148167_s < 250, field_148150_g, field_148162_h);
                field_148168_r = row;
                field_148167_s = now;
                field_148157_o = field_148162_h;
            } else if (Mouse.getEventButton() == 0 && Mouse.getEventButtonState()) {
                func_148132_a(field_148150_g - from(), field_148162_h - field_148153_b + (int) field_148169_q - 4);
                field_148157_o = field_148162_h;
            } else if (down && field_148157_o >= 0) {
                boolean bar = field_148150_g >= func_148137_d() && field_148150_g <= func_148137_d() + 6;
                float much = bar ? -(float) func_148138_e() / Math.max(1, field_148154_c - field_148153_b) : 1;
                field_148169_q -= (field_148162_h - field_148157_o) * much;
                field_148157_o = field_148162_h;
            }
            int wheel = Integer.signum(Mouse.getEventDWheel());
            if (wheel != 0) field_148169_q -= wheel * field_148149_f / 2f;
        }
        if (!down) field_148157_o = -1;
    }

    public void func_148143_b(boolean on) {
        enabled = on;
    }

    public boolean func_148125_i() {
        return enabled;
    }

    /** How wide a row is. */
    public int func_148139_c() {
        return 220;
    }

    protected void func_192638_a(int x, int y, int mouseX, int mouseY, float part) {
        for (int row = 0; row < func_148127_b(); row++) {
            int at = y + row * field_148149_f + field_148160_j;
            int high = field_148149_f - 4;
            if (at > field_148154_c || at + high < field_148153_b) func_192639_a(row, x, at, part);
            else func_192637_a(row, x, at, high, mouseX, mouseY, part);
        }
    }

    /** Where the bar for scrolling is. */
    protected int func_148137_d() {
        return field_148155_a / 2 + 124;
    }

    protected void func_148136_c(int top, int bottom, int a, int b) {
    }

    public void func_148140_g(int left) {
        field_148152_e = left;
        field_148151_d = left + field_148155_a;
    }

    public int func_148146_j() {
        return field_148149_f;
    }
}
