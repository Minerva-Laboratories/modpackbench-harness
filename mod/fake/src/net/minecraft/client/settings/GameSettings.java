package net.minecraft.client.settings;

/** Stands for the settings of the client, with the usual keys. */
public class GameSettings {
    public KeyBinding field_74351_w = new KeyBinding("key.forward", 17, "key.categories.movement");
    public KeyBinding field_74370_x = new KeyBinding("key.left", 30, "key.categories.movement");
    public KeyBinding field_74368_y = new KeyBinding("key.back", 31, "key.categories.movement");
    public KeyBinding field_74366_z = new KeyBinding("key.right", 32, "key.categories.movement");
    public KeyBinding field_74314_A = new KeyBinding("key.jump", 57, "key.categories.movement");
    public KeyBinding field_74311_E = new KeyBinding("key.sneak", 42, "key.categories.movement");
    public KeyBinding field_151444_V = new KeyBinding("key.sprint", 29, "key.categories.movement");
    public KeyBinding field_151445_Q = new KeyBinding("key.inventory", 18, "key.categories.inventory");
    public KeyBinding field_74313_G = new KeyBinding("key.use", -99, "key.categories.gameplay");
    public KeyBinding field_74316_C = new KeyBinding("key.drop", 16, "key.categories.gameplay");
    public KeyBinding field_74312_F = new KeyBinding("key.attack", -100, "key.categories.gameplay");
    public KeyBinding field_74322_I = new KeyBinding("key.pickItem", -98, "key.categories.gameplay");
    public KeyBinding[] field_74324_K = {field_74351_w, field_74370_x, field_74368_y, field_74366_z, field_74314_A, field_74311_E, field_151444_V,
            field_151445_Q, field_74313_G, field_74316_C, field_74312_F, field_74322_I};
    public boolean field_82882_x;
    public String field_74363_ab = "en_us";
    public int field_74335_Z = 1;
    public float field_74341_c = 0.5f;

    public static boolean func_100015_a(KeyBinding key) {
        return key.func_151470_d();
    }

    public static String func_74298_c(int code) {
        return code == -100 ? "Left Click" : code == -99 ? "Right Click" : code == -98 ? "Middle Click" : code < 0 ? "Button " + (code + 101) : org.lwjgl.input.Keyboard.getKeyName(code);
    }
}
