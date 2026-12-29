package modbench.play;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import li.cil.oc.Settings;
import li.cil.oc.api.internal.TextBuffer;
import li.cil.oc.common.tileentity.RobotProxy;
import li.cil.oc.common.tileentity.Screen;
import li.cil.oc.common.tileentity.traits.Computer;
import li.cil.oc.server.machine.Machine;
import modbench.ModBench;
import modbench.play.adapters.ComputerAdapter;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.inventory.Slot;
import net.minecraft.tileentity.TileEntity;
import net.minecraft.world.WorldServer;

/**
 * The screen and the keyboard of OpenComputers: the window of a screen block or a robot. Text goes the way of the
 * client's packets (PacketHandler.onKeyDown, onKeyUp, onClipboard).
 */
final class Computers implements Part {
    /** Programs run in threads of the mod. A real server gives them the 50 ms of each tick, so a tick waits that long. */
    private static final long TICK_NANOS = 50_000_000L;
    /** Ticks between two looks for new computers. */
    private static final int SEARCH_TICKS = 20;
    private static final int STILL_TICKS = 40;
    /** maxClipboard in config/opencomputers/settings.conf, a setting of the client. */
    private static final int LONGEST_PASTE = 1024;
    private static final Map<String, Integer> KEYS = new HashMap<>();
    private static final Map<Character, Integer> CODES = new HashMap<>();

    static {
        // Key codes of LWJGL, which the client sends.
        row("1234567890-=", 2);
        row("!@#$%^&*()_+", 2);
        row("qwertyuiop[]", 16);
        row("QWERTYUIOP{}", 16);
        row("asdfghjkl;'`", 30);
        row("ASDFGHJKL:\"~", 30);
        row("\\zxcvbnm,./", 43);
        row("|ZXCVBNM<>?", 43);
        CODES.put(' ', 57);
        Object[] named = {"escape", 1, "backspace", 14, "tab", 15, "enter", 28, "ctrl", 29, "shift", 42, "alt", 56, "space", 57,
            "home", 199, "up", 200, "pageup", 201, "left", 203, "right", 205, "end", 207, "down", 208, "pagedown", 209,
            "insert", 210, "delete", 211};
        for (int i = 0; i < named.length; i += 2) KEYS.put((String) named[i], (Integer) named[i + 1]);
        for (int i = 1; i <= 10; i++) KEYS.put("f" + i, 58 + i);
        KEYS.put("f12", 88);
    }

    private static void row(String keys, int first) {
        for (int i = 0; i < keys.length(); i++) CODES.put(keys.charAt(i), first + i);
    }

    /** The internet card reaches the real internet, and with it every answer about the pack. */
    @Override
    public void start() throws ReflectiveOperationException {
        for (String s : new String[] {"httpEnabled", "tcpEnabled"}) {
            ModBench.findField(Settings.class, s).setBoolean(Settings.get(), false);
        }
    }

    @Override
    public String accepts(Slot s) {
        return ComputerAdapter.accepts(s);
    }

    @Override
    public void register(Map<String, Verb> verbs) {
        verbs.put("screen", Computers::screen);
        verbs.put("type_text", Computers::type);
        verbs.put("press_key", Computers::key);
        verbs.put("paste_text", Computers::paste);
    }

    // --- Time --------------------------------------------------------------------------------------------

    private static final List<Machine> RUNNING = new ArrayList<>();
    private static int search;
    private static long lastTick;

    /** Before every tick: let the programs finish their turn, at most until a real server would tick again. */
    @Override
    public void tick(ModBench bench) {
        if (search-- <= 0) {
            search = SEARCH_TICKS;
            RUNNING.clear();
            for (WorldServer w : bench.server.field_71305_c) {
                for (TileEntity t : w.field_147482_g) {
                    if (!(t instanceof Computer) || ((Computer) t).machine() == null) continue;
                    if (((Computer) t).machine() instanceof Machine) RUNNING.add((Machine) ((Computer) t).machine());
                }
            }
        }
        waitForPrograms(RUNNING, lastTick + TICK_NANOS);
        lastTick = System.nanoTime();
    }

    private static void waitForPrograms(List<Machine> machines, long deadline) {
        try {
            for (Machine m : machines) {
                while (busy(m) && System.nanoTime() < deadline) Thread.sleep(0, 200_000);
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }

    /** The program runs, or its thread is about to start. In every other state it waits for a game tick. */
    private static boolean busy(Machine m) {
        scala.collection.mutable.Stack<?> states = m.state();
        synchronized (states) {
            if (states.isEmpty()) return false;
            String top = String.valueOf(states.top());
            return top.equals("Yielded") || top.equals("SynchronizedReturn") || top.equals("Running");
        }
    }

    // --- The window --------------------------------------------------------------------------------------

    private static final class Display {
        TextBuffer buffer;
        boolean keyboard;
        Machine machine;
    }

    /** The screen at the block, which the player must reach and see. */
    private static Display display(Bot bot, Args a) {
        EntityPlayerMP p = bot.player();
        Hands.aim(bot, a.pos(), null, null, Hands.reach(p));
        TileEntity t = bot.world().func_175625_s(a.pos());
        Display d = new Display();
        if (t instanceof Screen) {
            Screen s = ((Screen) t).origin();
            d.buffer = s.buffer();
            d.keyboard = s.hasKeyboard();
        } else if (t instanceof RobotProxy) {
            for (scala.Option<?> part : ((RobotProxy) t).robot().components()) {
                if (part == null || part.isEmpty()) continue;
                if (part.get() instanceof TextBuffer && d.buffer == null) d.buffer = (TextBuffer) part.get();
                if (part.get() instanceof li.cil.oc.api.internal.Keyboard) d.keyboard = true;
            }
            if (((RobotProxy) t).machine() instanceof Machine) d.machine = (Machine) ((RobotProxy) t).machine();
        } else {
            throw new Refused("this block is not a screen or a robot");
        }
        if (d.buffer == null) throw new Refused("this robot has no screen");
        return d;
    }

    private static Display keyboard(Bot bot, Args a) {
        Display d = display(bot, a);
        if (!d.keyboard) throw new Refused("this screen has no keyboard");
        return d;
    }

    private static List<String> lines(TextBuffer b) {
        List<String> out = new ArrayList<>();
        if (!b.getPowerState()) return out;
        for (int y = 0; y < b.getViewportHeight(); y++) {
            StringBuilder line = new StringBuilder();
            for (int x = 0; x < b.getViewportWidth(); x++) line.append(b.get(x, y));
            out.add(line.toString().replace('\0', ' ').replaceAll("\\s+$", ""));
        }
        return out;
    }

    private static void show(JsonObject o, Display d) {
        if (d.machine != null) {
            waitForPrograms(java.util.Collections.singletonList(d.machine), System.nanoTime() + TICK_NANOS);
            o.addProperty("running", d.machine.isRunning());
        }
        List<String> lines = lines(d.buffer);
        o.addProperty("size", d.buffer.getViewportWidth() + "x" + d.buffer.getViewportHeight());
        o.addProperty("keyboard", d.keyboard);
        int last = lines.size();
        while (last > 0 && lines.get(last - 1).isEmpty()) last--;
        JsonArray text = new JsonArray();
        for (String s : lines.subList(0, last)) text.add(s);
        o.add("lines", text);
    }

    private static Plan screen(Bot bot, Args a) {
        Display d = display(bot, a);
        int most = a.integer("wait", 0, 0, 12000);
        String until = a.text("until", null);
        Plan p = new Plan();
        if (most > 0) {
            int[] still = {0};
            Object[] before = {null};
            p.until(() -> {
                List<String> now = lines(d.buffer);
                if (until != null) return String.join("\n", now).contains(until);
                still[0] = now.equals(before[0]) ? still[0] + 1 : 0;
                before[0] = now;
                return still[0] >= STILL_TICKS;
            }, most);
        }
        return p.end(o -> {
            show(o, d);
            if (until != null) o.addProperty("found", String.join("\n", lines(d.buffer)).contains(until));
        });
    }

    // --- Keys --------------------------------------------------------------------------------------------

    /** Press and release, one tick each. */
    private static void stroke(Bot bot, Plan plan, Display d, char c, int code) {
        plan.run(() -> d.buffer.keyDown(c, code, bot.player())).ticks(1);
        plan.run(() -> d.buffer.keyUp(c, code, bot.player())).ticks(1);
    }

    private static Plan type(Bot bot, Args a) {
        Display d = keyboard(bot, a);
        String text = a.text("text");
        if (text.length() > 2000) throw new Refused("at most 2000 letters at once");
        Plan p = new Plan();
        for (char c : text.toCharArray()) {
            if (c == '\n') stroke(bot, p, d, '\r', 28);
            else if (c == '\t') stroke(bot, p, d, '\t', 15);
            else if (CODES.containsKey(c)) stroke(bot, p, d, c, CODES.get(c));
            else throw new Refused("the keyboard has no key for '" + c + "'; paste it");
        }
        return p.ticks(1).end(o -> show(o, d));
    }

    private static Plan key(Bot bot, Args a) {
        Display d = keyboard(bot, a);
        String[] parts = a.text("key").toLowerCase().split("\\+");
        int times = a.integer("times", 1, 1, 200);
        if (parts.length == 0) throw new Refused("missing argument key");
        String name = parts[parts.length - 1];
        boolean ctrl = false;
        List<Integer> held = new ArrayList<>();
        for (int i = 0; i < parts.length - 1; i++) {
            if (!parts[i].matches("ctrl|shift|alt")) throw new Refused("only ctrl, shift and alt can be held");
            ctrl |= parts[i].equals("ctrl");
            held.add(KEYS.get(parts[i]));
        }
        Integer code = KEYS.get(name);
        char c = 0;
        if (code == null && name.length() == 1 && CODES.containsKey(name.charAt(0))) {
            code = CODES.get(name.charAt(0));
            c = name.charAt(0);
            // The character that comes with Ctrl and a letter.
            if (ctrl && c >= 'a' && c <= 'z') c = (char) (c - 'a' + 1);
            else if (held.contains(42)) c = Character.toUpperCase(c);
        } else if (code == null) {
            throw new Refused("no such key; there are single characters and " + new java.util.TreeSet<>(KEYS.keySet()));
        } else {
            c = name.equals("enter") ? '\r' : name.equals("backspace") ? '\b' : name.equals("tab") ? '\t'
                    : name.equals("space") ? ' ' : name.equals("escape") ? (char) 27 : name.equals("delete") ? (char) 127 : 0;
        }
        if (code == 1) throw new Refused("escape closes the window");
        Plan p = new Plan();
        for (int h : held) p.run(() -> d.buffer.keyDown((char) 0, h, bot.player())).ticks(1);
        for (int i = 0; i < times; i++) stroke(bot, p, d, c, code);
        for (int h : held) p.run(() -> d.buffer.keyUp((char) 0, h, bot.player()));
        return p.ticks(1).end(o -> show(o, d));
    }

    private static Plan paste(Bot bot, Args a) {
        Display d = keyboard(bot, a);
        String text = a.text("text");
        if (text.isEmpty() || text.length() > LONGEST_PASTE) throw new Refused("a paste has 1 to " + LONGEST_PASTE + " characters");
        return new Plan().run(() -> d.buffer.clipboard(text, bot.player())).ticks(5).end(o -> show(o, d));
    }
}
