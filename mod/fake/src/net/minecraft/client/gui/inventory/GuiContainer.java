package net.minecraft.client.gui.inventory;

import java.io.IOException;
import java.util.ArrayList;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Drawn;
import net.minecraft.client.gui.GuiScreen;
import net.minecraft.inventory.ClickType;
import net.minecraft.inventory.Container;
import net.minecraft.inventory.Slot;
import net.minecraft.item.ItemStack;

/** Stands for a window with slots. */
public abstract class GuiContainer extends GuiScreen {
    protected int field_146999_f = 176;
    protected int field_147000_g = 166;
    public Container field_147002_h;
    protected int field_147003_i;
    protected int field_147009_r;
    private Slot under;

    public GuiContainer() {
        this(null);
    }

    public GuiContainer(Container container) {
        field_147002_h = container;
    }

    @Override
    public void func_73866_w_() {
        super.func_73866_w_();
        field_147003_i = (field_146294_l - field_146999_f) / 2;
        field_147009_r = (field_146295_m - field_147000_g) / 2;
    }

    @Override
    public void func_73863_a(int x, int y, float partial) {
        Drawn.part(() -> func_146976_a(partial, x, y));
        super.func_73863_a(x, y, partial);
        under = func_146975_c(x, y);
        Drawn.push();
        Drawn.move(field_147003_i, field_147009_r);
        Drawn.part(() -> func_146979_b(x, y));
        Drawn.pop();
    }

    /** The box of the item under the pointer. */
    protected void func_191948_b(int x, int y) {
        if (under != null && under.func_75216_d()) func_146285_a(under.func_75211_c(), x, y);
    }

    protected void func_146979_b(int x, int y) { }

    /** Not abstract, because the windows of the game itself have only stand-ins. */
    protected void func_146976_a(float partial, int x, int y) { }

    protected Slot func_146975_c(int x, int y) {
        if (field_147002_h == null) return null;
        for (Slot s : new ArrayList<>(field_147002_h.field_75151_b)) if (s.func_111238_b() && func_146981_a(s, x, y)) return s;
        return null;
    }

    private boolean func_146981_a(Slot s, int x, int y) {
        return func_146978_c(s.field_75223_e, s.field_75221_f, 16, 16, x, y);
    }

    protected boolean func_146978_c(int left, int top, int width, int height, int x, int y) {
        int inX = x - field_147003_i;
        int inY = y - field_147009_r;
        return inX >= left - 1 && inX < left + width + 1 && inY >= top - 1 && inY < top + height + 1;
    }

    @Override
    protected void func_73864_a(int x, int y, int button) throws IOException {
        super.func_73864_a(x, y, button);
        Slot slot = func_146975_c(x, y);
        // Not like the game: a click beside the window would drop what is on the cursor.
        if (slot != null) func_184098_a(slot, slot.field_75222_d, button, button == 2 ? ClickType.CLONE : func_146272_n() ? ClickType.QUICK_MOVE : ClickType.PICKUP);
    }

    /** A click on a slot. */
    protected void func_184098_a(Slot slot, int number, int button, ClickType type) {
        int n = slot == null ? number : slot.field_75222_d;
        field_146297_k.field_71442_b.func_187098_a(field_147002_h.field_75152_c, n, button, type, field_146297_k.field_71439_g);
    }

    @Override
    protected void func_73869_a(char letter, int key) throws IOException {
        if (key == 1 || key == field_146297_k.field_71474_y.field_151445_Q.func_151463_i()) field_146297_k.field_71439_g.func_71053_j();
    }

    protected boolean func_146983_a(int key) {
        return false;
    }

    protected void func_146977_a(Slot slot) { }

    @Override
    public void func_146280_a(Minecraft mc, int width, int height) {
        super.func_146280_a(mc, width, height);
    }

    public Slot getSlotUnderMouse() {
        return under;
    }

    public int getGuiLeft() {
        return field_147003_i;
    }

    public int getGuiTop() {
        return field_147009_r;
    }

    public int getXSize() {
        return field_146999_f;
    }

    public int getYSize() {
        return field_147000_g;
    }
}
