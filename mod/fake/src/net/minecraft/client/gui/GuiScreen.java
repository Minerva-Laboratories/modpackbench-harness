package net.minecraft.client.gui;

import java.io.IOException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import net.minecraft.client.Minecraft;
import net.minecraft.client.renderer.RenderItem;
import net.minecraft.client.util.ITooltipFlag;
import net.minecraft.item.ItemStack;
import org.lwjgl.input.Keyboard;
import org.lwjgl.input.Mouse;

/** Stands for a screen: its buttons and labels, the pointer and the keys. */
public abstract class GuiScreen extends Gui {
    /** Large enough for every window, so that the lists in them are long. */
    public static final int WIDTH = 640;
    public static final int HEIGHT = 480;

    public Minecraft field_146297_k;
    protected RenderItem field_146296_j;
    public int field_146294_l;
    public int field_146295_m;
    protected List<GuiButton> field_146292_n = new ArrayList<>();
    protected List<GuiLabel> field_146293_o = new ArrayList<>();
    public boolean field_146291_p;
    protected FontRenderer field_146289_q;
    protected GuiButton field_146290_a;
    /** The button of the mouse that is down. */
    private int held = -1;

    /** Draw everything, with the pointer at a point. */
    public void func_73863_a(int x, int y, float partial) {
        for (GuiButton b : new ArrayList<>(field_146292_n)) Drawn.part(() -> b.func_191745_a(field_146297_k, x, y, partial));
        for (GuiLabel l : new ArrayList<>(field_146293_o)) Drawn.part(() -> l.func_146159_a(field_146297_k, x, y));
    }

    /** A key: the letter and the code. Escape closes the screen. */
    protected void func_73869_a(char letter, int key) throws IOException {
        if (key != 1) return;
        field_146297_k.func_147108_a(null);
    }

    protected <T extends GuiButton> T func_189646_b(T button) {
        field_146292_n.add(button);
        return button;
    }

    /** A click. */
    protected void func_73864_a(int x, int y, int button) throws IOException {
        if (button != 0) return;
        for (GuiButton b : new ArrayList<>(field_146292_n)) {
            if (!b.func_146116_c(field_146297_k, x, y)) continue;
            field_146290_a = b;
            func_146284_a(b);
            break;  // the list can be another one now
        }
    }

    /** The button of the mouse goes up. */
    protected void func_146286_b(int x, int y, int button) {
        if (field_146290_a == null || button != 0) return;
        field_146290_a.func_146118_a(x, y);
        field_146290_a = null;
    }

    protected void func_146273_a(int x, int y, int button, long time) { }

    protected void func_146284_a(GuiButton button) throws IOException { }

    /** The game shows this screen. */
    public void func_146280_a(Minecraft mc, int width, int height) {
        field_146297_k = mc;
        field_146296_j = mc.func_175599_af();
        field_146289_q = mc.field_71466_p;
        field_146294_l = width;
        field_146295_m = height;
        field_146292_n.clear();
        func_73866_w_();
    }

    public void func_183500_a(int width, int height) {
        field_146294_l = width;
        field_146295_m = height;
    }

    public void func_73866_w_() { }

    /** Every tick. */
    public void func_73876_c() { }

    /** The screen closes. */
    public void func_146281_b() { }

    public boolean func_73868_f() {
        return true;
    }

    public void func_146276_q_() { }

    /** A box with text at the pointer. */
    public void func_146283_a(List<String> lines, int x, int y) {
        Drawn.box(lines);
    }

    protected void drawHoveringText(List<String> lines, int x, int y, FontRenderer font) {
        Drawn.box(lines);
    }

    public void func_146279_a(String text, int x, int y) {
        Drawn.box(Arrays.asList(text));
    }

    protected void func_146285_a(ItemStack item, int x, int y) {
        Drawn.box(func_191927_a(item));
    }

    public List<String> func_191927_a(ItemStack item) {
        return item.func_82840_a(field_146297_k.field_71439_g, ITooltipFlag.TooltipFlags.NORMAL);
    }

    public static boolean func_146271_m() {
        return Keyboard.isKeyDown(29);
    }

    public static boolean func_146272_n() {
        return Keyboard.isKeyDown(42);
    }

    public static boolean func_175283_s() {
        return Keyboard.isKeyDown(56);
    }

    public static String func_146277_j() {
        return "";
    }

    /** Something has happened to the mouse: a button, a move or the wheel. */
    public void func_146274_d() throws IOException {
        int x = Mouse.getEventX() * field_146294_l / field_146297_k.field_71443_c;
        int y = field_146295_m - Mouse.getEventY() * field_146295_m / field_146297_k.field_71440_d - 1;
        int button = Mouse.getEventButton();
        if (button >= 0 && Mouse.getEventButtonState()) {
            held = button;
            func_73864_a(x, y, button);
        } else if (button >= 0) {
            held = -1;
            func_146286_b(x, y, button);
        } else if (held >= 0) {
            func_146273_a(x, y, held, 50);
        }
    }

    /** Something has happened to a key. */
    public void func_146282_l() throws IOException {
        if (Keyboard.getEventKeyState()) func_73869_a(Keyboard.getEventCharacter(), Keyboard.getEventKey());
    }

    // --- For play/Screens.java, which is in another package. Not a method of the game. ---

    public List<GuiButton> buttons() {
        return field_146292_n;
    }


    public void func_146269_k() throws IOException { }
}
