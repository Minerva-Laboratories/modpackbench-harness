package modbench.play;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.lang.reflect.Constructor;
import java.lang.reflect.Field;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.lang.reflect.Modifier;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiScreen;
import net.minecraft.client.gui.inventory.GuiContainer;
import net.minecraft.client.settings.KeyBinding;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.launchwrapper.Launch;
import net.minecraftforge.client.settings.KeyModifier;
import net.minecraftforge.fml.common.ModContainer;
import net.minecraftforge.fml.common.eventhandler.Event;
import net.minecraftforge.fml.common.gameevent.InputEvent;
import net.minecraftforge.fml.common.gameevent.TickEvent;
import net.minecraftforge.fml.relauncher.Side;
import org.lwjgl.input.Keyboard;

/**
 * The keys that mods add to the settings of the client, such as the one that opens a worn backpack. The mod itself says what a key does: its
 * class for the keyboard runs here for the moment of the press (Screens.java). The game's own keys are verbs of the player.
 */
final class ModKeys {
    /**
     * The id of a mod; how its keys come to be; and the class that listens to the keyboard. A name with a # is a static method, one with a + is a
     * class to make an object of, and one alone is a class that has the keys in its static fields.
     */
    private static final String[][] KNOWN = {
        {"roots", "epicsquid.roots.client.Keybinds#init", "epicsquid.roots.client.Keybinds"},
        {"simplybackpacks", "com.flanks255.simplybackpacks.proxy.ClientProxy", "com.flanks255.simplybackpacks.simplybackpacks$EventHandler"},
        {"baubles", "baubles.client.ClientProxy", "baubles.client.ClientEventHandler"},
        {"thaumcraft", "thaumcraft.common.lib.events.KeyHandler", "thaumcraft.common.lib.events.KeyHandler"},
        {"projecte", "moze_intel.projecte.utils.ClientKeyHelper#registerMCBindings", "moze_intel.projecte.events.KeyPressEvent"},
        {"draconicevolution", "com.brandon3055.draconicevolution.client.keybinding.KeyBindings", "com.brandon3055.draconicevolution.client.keybinding.KeyInputHandler"},
        {"draconicadditions", "net.foxmcloud.draconicadditions.client.keybinding.KeyBindings", "net.foxmcloud.draconicadditions.client.keybinding.KeyInputHandler"},
        {"simplyjetpacks", "tonius.simplyjetpacks.client.handler.KeybindHandler#setup", "tonius.simplyjetpacks.client.handler.KeybindHandler"},
        {"mekanism", "mekanism.client.MekanismKeyHandler", "mekanism.client.MekanismKeyHandler"},
        {"enderio", "crazypants.enderio.base.handler.KeyTracker", "crazypants.enderio.base.handler.KeyTracker"},
        {"cofhcore", "cofh.core.proxy.ProxyClient", "cofh.core.key.KeyHandlerCore"},
        {"danknull", "p455w0rd.danknull.init.ModKeyBindings#register", "p455w0rd.danknull.init.ModEvents"},
        {"buildinggadgets", "com.direwolf20.buildinggadgets.client.KeyBindings#init", "com.direwolf20.buildinggadgets.client.events.EventKeyInput"},
        {"enderutilities", "fi.dy.masa.enderutilities.registry.Keybindings", "fi.dy.masa.enderutilities.event.InputEventHandler"},
        {"rftools", "mcjty.rftools.keys.KeyBindings#init", "mcjty.rftools.keys.KeyInputHandler"},
        {"betterbuilderswands", "portablejim.bbw.core.client.KeyEvents+", "portablejim.bbw.core.client.KeyEvents"},
        {"erebus", "erebus.core.handler.KeyBindingHandler", "erebus.core.handler.KeyBindingHandler"},
        {"abyssalcraft", "com.shinoow.abyssalcraft.client.ClientProxy", "com.shinoow.abyssalcraft.client.handlers.AbyssalCraftClientEventHooks"},
    };

    static final class Key {
        final ModContainer mod;
        final String name;
        final KeyBinding binding;
        private final Object listener;
        private final Class<?> type;

        Key(ModContainer mod, String name, KeyBinding binding, Object listener, Class<?> type) {
            this.mod = mod;
            this.name = name;
            this.binding = binding;
            this.listener = listener;
            this.type = type;
        }
    }

    private ModKeys() { }

    static List<ModContainer> mods() {
        List<ModContainer> out = new ArrayList<>();
        for (String[] k : KNOWN) if (Proxies.mod(k[0]) != null) out.add(Proxies.mod(k[0]));
        return out;
    }

    /** The keys of one mod. This runs its code for the client. */
    static List<Key> of(ModContainer mod) throws ReflectiveOperationException {
        List<Key> out = new ArrayList<>();
        for (String[] k : KNOWN) {
            if (!k[0].equals(mod.getModId())) continue;
            Minecraft mc = Minecraft.func_71410_x();
            Set<KeyBinding> before = new HashSet<>(Arrays.asList(mc.field_71474_y.field_74324_K));
            String[] made = k[1].split("[#+]");
            Class<?> keys = type(made[0]);
            Object listener = null;
            List<KeyBinding> all = new ArrayList<>();
            if (k[1].contains("#")) {
                Method m = keys.getDeclaredMethod(made[1]);
                m.setAccessible(true);
                m.invoke(null);
            } else if (k[1].endsWith("+")) {
                listener = keys.newInstance();
            } else {
                for (Field f : keys.getDeclaredFields()) field(f, all);
            }
            for (KeyBinding b : mc.field_71474_y.field_74324_K) if (!before.contains(b) && !all.contains(b)) all.add(b);
            Class<?> type = type(k[2]);
            if (listener == null) listener = object(type);
            for (KeyBinding b : all) out.add(new Key(mod, Names.plain(Names.translated(b.func_151464_g())), b, listener, type));
        }
        return out;
    }

    static Class<?> type(String name) throws ClassNotFoundException {
        return Class.forName(name, true, Launch.classLoader);
    }

    /** Takes the keys out of a static field. One that only the start of a client fills gets a key with the name of the field. */
    private static void field(Field f, List<KeyBinding> all) throws IllegalAccessException {
        if (!Modifier.isStatic(f.getModifiers())) return;
        f.setAccessible(true);
        Object value = f.get(null);
        if (value == null && f.getType() == KeyBinding.class && !Modifier.isFinal(f.getModifiers())) f.set(null, value = new KeyBinding(f.getName().replaceFirst("^key(?=[A-Z])", ""), 0, ""));
        if (value instanceof KeyBinding && !((KeyBinding) value).func_151466_e().startsWith("key.categories.movement")) all.add((KeyBinding) value);
        if (value instanceof KeyBinding[]) all.addAll(Arrays.asList((KeyBinding[]) value));
        if (value != null && f.getDeclaringClass().isEnum() && value.getClass() == f.getDeclaringClass()) {
            for (Field own : f.getDeclaringClass().getDeclaredFields()) {
                if (own.getType() != KeyBinding.class) continue;
                own.setAccessible(true);
                all.add((KeyBinding) own.get(value));
            }
        }
    }

    /** The one that the mod uses, or a new one. Not needed for static methods. */
    static Object object(Class<?> type) throws IllegalAccessException {
        for (Field f : type.getDeclaredFields()) {
            if (!Modifier.isStatic(f.getModifiers()) || f.getType() != type) continue;
            f.setAccessible(true);
            if (f.get(null) != null) return f.get(null);
        }
        try {
            Constructor<?> c = type.getDeclaredConstructor();
            c.setAccessible(true);
            return c.newInstance();
        } catch (ReflectiveOperationException e) {
            return null;
        }
    }

    /** Press a key and let it go. */
    static void press(Key key, EntityPlayerMP p) throws ReflectiveOperationException {
        KeyBinding b = key.binding;
        int modifier = b.getKeyModifier() == KeyModifier.SHIFT ? 42 : b.getKeyModifier() == KeyModifier.CONTROL ? 29 : b.getKeyModifier() == KeyModifier.ALT ? 56 : 0;
        if (b.func_151463_i() == 0) b.func_151462_b(200 + Math.floorMod(b.func_151464_g().hashCode(), 50));  // some mods ask the keyboard for the number
        if (modifier != 0) Keyboard.HELD.add(modifier);
        if (p.func_70093_af()) Keyboard.HELD.add(42);
        b.down = true;
        b.pressed = 1;
        Keyboard.press('\0', b.func_151463_i());
        try {
            events(key, p);
        } finally {
            Keyboard.release();
            Keyboard.HELD.clear();
            b.down = false;
            b.pressed = 0;
        }
        hold(b);
        events(key, p);
        hold(b);  // Building Gadgets opens its menu a second time while the key is held
    }

    /** A menu that stays only while the key is held: the key counts as held until this menu closes. */
    private static void hold(KeyBinding b) {
        GuiScreen menu = Minecraft.func_71410_x().field_71462_r;
        b.menu = menu instanceof GuiContainer ? null : menu;
    }

    /** What the class of the mod would hear from Forge. */
    private static void events(Key key, EntityPlayerMP p) throws ReflectiveOperationException {
        for (Method m : key.type.getMethods()) {
            if (m.getParameterCount() != 1 || !Event.class.isAssignableFrom(m.getParameterTypes()[0])) continue;
            if (key.listener == null && !Modifier.isStatic(m.getModifiers())) continue;
            Class<?> event = m.getParameterTypes()[0];
            List<Event> all = new ArrayList<>();
            if (event == InputEvent.class || event == InputEvent.KeyInputEvent.class) all.add(new InputEvent.KeyInputEvent());
            if (event == TickEvent.ClientTickEvent.class) for (TickEvent.Phase phase : TickEvent.Phase.values()) all.add(new TickEvent.ClientTickEvent(phase));
            if (event == TickEvent.PlayerTickEvent.class) {
                for (TickEvent.Phase phase : TickEvent.Phase.values()) {
                    TickEvent.PlayerTickEvent e = new TickEvent.PlayerTickEvent(phase, p);
                    Field side = TickEvent.class.getDeclaredField("side");
                    side.setAccessible(true);
                    side.set(e, Side.CLIENT);
                    all.add(e);
                }
            }
            for (Event e : all) {
                try {
                    m.invoke(Modifier.isStatic(m.getModifiers()) ? null : key.listener, e);
                } catch (InvocationTargetException x) {
                    if (x.getCause() instanceof RuntimeException) throw (RuntimeException) x.getCause();
                    throw x;
                }
            }
        }
    }

    static JsonArray describe(List<Key> keys) {
        JsonArray out = new JsonArray();
        for (Key k : keys) {
            JsonObject o = new JsonObject();
            o.addProperty("mod", k.mod.getModId());
            o.addProperty("key", k.name);
            out.add(o);
        }
        return out;
    }
}
