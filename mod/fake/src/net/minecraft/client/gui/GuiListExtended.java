package net.minecraft.client.gui;

import net.minecraft.client.Minecraft;

/** Stands for a list that scrolls and whose rows take the clicks themselves. */
public abstract class GuiListExtended extends GuiSlot {
    public GuiListExtended(Minecraft mc, int width, int height, int top, int bottom, int row) {
        super(mc, width, height, top, bottom, row);
    }

    public abstract IGuiListEntry func_148180_b(int row);

    @Override
    protected void func_148144_a(int row, boolean twice, int x, int y) {
    }

    @Override
    protected boolean func_148131_a(int row) {
        return false;
    }

    @Override
    protected void func_148123_a() {
    }

    @Override
    protected void func_192637_a(int row, int x, int y, int height, int mouseX, int mouseY, float part) {
        func_148180_b(row).func_192634_a(row, x, y, func_148139_c(), height, mouseX, mouseY,
                func_148141_e(mouseY) && func_148124_c(mouseX, mouseY) == row, part);
    }

    @Override
    protected void func_192639_a(int row, int x, int y, float part) {
        func_148180_b(row).func_192633_a(row, x, y, part);
    }

    private int left(int x) {
        return x - (field_148152_e + field_148155_a / 2 - func_148139_c() / 2 + 2);
    }

    private int above(int row, int y) {
        return y - (field_148153_b + 4 - func_148148_g() + row * field_148149_f + field_148160_j);
    }

    /** A button goes down. */
    public boolean func_148179_a(int x, int y, int button) {
        int row = func_148141_e(y) ? func_148124_c(x, y) : -1;
        if (row < 0 || !func_148180_b(row).func_148278_a(row, x, y, button, left(x), above(row, y))) return false;
        func_148143_b(false);
        return true;
    }

    /** It goes up again. */
    public boolean func_148181_b(int x, int y, int button) {
        for (int row = 0; row < func_148127_b(); row++) func_148180_b(row).func_148277_b(row, x, y, button, left(x), above(row, y));
        func_148143_b(true);
        return false;
    }

    /** A row of the list. */
    public interface IGuiListEntry {
        void func_192633_a(int row, int x, int y, float part);

        void func_192634_a(int row, int x, int y, int width, int height, int mouseX, int mouseY, boolean under, float part);

        boolean func_148278_a(int row, int x, int y, int button, int left, int above);

        void func_148277_b(int row, int x, int y, int button, int left, int above);
    }
}
