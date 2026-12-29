package org.lwjgl.input;

import java.util.HashSet;
import java.util.Set;

/** Stands for the keyboard. */
public class Keyboard {
    /** The keys that are held now: 42 is shift, 29 is control, 56 is alt. */
    public static final Set<Integer> HELD = new HashSet<>();
    private static char letter;
    private static int key;
    private static boolean pressed;
    private static final String[] NAMES = {"NONE", "ESCAPE", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "MINUS", "EQUALS", "BACK", "TAB", "Q", "W", "E", "R", "T", "Y",
        "U", "I", "O", "P", "LBRACKET", "RBRACKET", "RETURN", "LCONTROL", "A", "S", "D", "F", "G", "H", "J", "K", "L", "SEMICOLON", "APOSTROPHE", "GRAVE", "LSHIFT", "BACKSLASH",
        "Z", "X", "C", "V", "B", "N", "M", "COMMA", "PERIOD", "SLASH", "RSHIFT", "MULTIPLY", "LMENU", "SPACE"};

    public static boolean isKeyDown(int key) {
        return HELD.contains(key == 54 ? 42 : key == 157 ? 29 : key == 184 ? 56 : key);
    }

    public static void press(char c, int code) {
        letter = c;
        key = code;
        pressed = true;
        HELD.add(code);
    }

    public static void release() {
        HELD.remove(key);
        pressed = false;
    }

    public static char getEventCharacter() {
        return letter;
    }

    public static int getEventKey() {
        return key;
    }

    public static boolean getEventKeyState() {
        return pressed;
    }

    public static boolean isCreated() {
        return true;
    }

    public static String getKeyName(int key) {
        return key >= 0 && key < NAMES.length ? NAMES[key] : "KEY " + key;
    }

    public static int getKeyIndex(String name) {
        for (int i = 0; i < NAMES.length; i++) if (NAMES[i].equals(name)) return i;
        return 0;
    }
}
