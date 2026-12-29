package benchfilm;

import java.io.IOException;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.nio.ByteBuffer;
import java.util.HashMap;
import java.util.Map;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiScreen;
import org.lwjgl.input.Keyboard;
import org.lwjgl.input.Mouse;

/**
 * The mouse and the keyboard as the code of a screen sees them, for what the recorded player did there. Screens ask LWJGL itself, so its
 * fields say for that moment what they would say if a hand had done it. The mod for the server does the same with its stand-in
 * (mod/src/modbench/play/Screens.java).
 */
final class Fingers {
    private static final Map<String, Integer> KEYS = new HashMap<>();

    static {
        Object[] codes = {"enter", 28, "escape", 1, "tab", 15, "backspace", 14, "delete", 211, "up", 200, "down", 208, "left", 203, "right", 205, "home", 199, "end", 207,
            "page_up", 201, "page_down", 209, "space", 57};
        for (int i = 0; i < codes.length; i += 2) {
            KEYS.put((String) codes[i], (Integer) codes[i + 1]);
        }
        for (int i = 1; i <= 12; i++) {
            KEYS.put("f" + i, i <= 10 ? 58 + i : 76 + i);
        }
    }

    private Fingers() { }

    private static Field field(Class<?> of, String name) throws ReflectiveOperationException {
        Field f = of.getDeclaredField(name);
        f.setAccessible(true);
        return f;
    }

    private static void mouse(String name, Object value) throws ReflectiveOperationException {
        field(Mouse.class, name).set(null, value);
    }

    private static void down(int button, boolean now) throws ReflectiveOperationException {
        ByteBuffer buttons = (ByteBuffer) field(Mouse.class, "buttons").get(null);
        if (buttons != null && button < buttons.capacity()) {
            buttons.put(button, (byte) (now ? 1 : 0));
        }
    }

    /** Shift or control stays down, or not. */
    static void hold(int key, boolean now) throws ReflectiveOperationException {
        ((ByteBuffer) field(Keyboard.class, "keyDownBuffer").get(null)).put(key, (byte) (now ? 1 : 0));
    }

    /** The pointer is at this place of the screen. LWJGL counts pixels from the lower left corner. */
    static void point(GuiScreen gui, int x, int y) throws ReflectiveOperationException {
        Minecraft game = Minecraft.func_71410_x();
        int px = (int) ((x + 0.5) * game.field_71443_c / gui.field_146294_l);
        int py = (int) ((gui.field_146295_m - y - 0.5) * game.field_71440_d / gui.field_146295_m);
        mouse("x", px);
        mouse("y", py);
        mouse("event_x", px);
        mouse("event_y", py);
    }

    private static void event(GuiScreen gui, int button, boolean pressed) throws ReflectiveOperationException, IOException {
        mouse("eventButton", button);
        mouse("eventState", pressed);
        gui.func_146274_d();
    }

    static void click(GuiScreen gui, int x, int y, int button) throws ReflectiveOperationException, IOException {
        point(gui, x, y);
        down(button, true);
        try {
            event(gui, button, true);
        } finally {
            down(button, false);
        }
        event(gui, button, false);
        rest();
    }

    static void drag(GuiScreen gui, int x, int y, int toX, int toY) throws ReflectiveOperationException, IOException {
        point(gui, x, y);
        down(0, true);
        try {
            event(gui, 0, true);
            for (int i = 1; i <= 4; i++) {
                point(gui, x + (toX - x) * i / 4, y + (toY - y) * i / 4);
                event(gui, -1, false);
            }
        } finally {
            down(0, false);
        }
        event(gui, 0, false);
        rest();
    }

    static void scroll(GuiScreen gui, int x, int y, int steps) throws ReflectiveOperationException, IOException {
        point(gui, x, y);
        try {
            for (int i = 0; i < Math.min(200, Math.abs(steps)); i++) {
                mouse("event_dwheel", steps > 0 ? 120 : -120);
                mouse("dwheel", steps > 0 ? 120 : -120);
                event(gui, -1, false);
            }
        } finally {
            mouse("event_dwheel", 0);
            mouse("dwheel", 0);
        }
    }

    private static void rest() throws ReflectiveOperationException {
        mouse("eventButton", -1);
        mouse("eventState", false);
    }

    /** The name of a key or a single letter. */
    static void key(GuiScreen gui, String key) throws ReflectiveOperationException {
        Integer code = KEYS.get(key);
        char letter = code == null ? key.charAt(0) : key.equals("enter") ? '\r' : key.equals("backspace") ? '\b' : key.equals("tab") ? '\t' : key.equals("space") ? ' ' : '\0';
        Method typed = GuiScreen.class.getDeclaredMethod("func_73869_a", char.class, int.class);
        typed.setAccessible(true);
        typed.invoke(gui, letter, code == null ? Keyboard.getKeyIndex(String.valueOf(letter).toUpperCase(java.util.Locale.ROOT)) : code);
    }
}
