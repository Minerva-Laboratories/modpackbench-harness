package modbench.play;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import io.netty.buffer.ByteBuf;
import io.netty.channel.ChannelHandler;
import io.netty.channel.ChannelHandlerContext;
import io.netty.channel.ChannelOutboundHandlerAdapter;
import io.netty.channel.ChannelPipeline;
import io.netty.channel.ChannelPromise;
import io.netty.channel.embedded.EmbeddedChannel;
import java.io.IOException;
import java.lang.reflect.Field;
import java.lang.reflect.Modifier;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.UUID;
import java.util.regex.Pattern;
import modbench.Items;
import modbench.core.ClientSide;
import net.minecraft.block.state.IBlockState;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Drawn;
import net.minecraft.client.gui.GuiButton;
import net.minecraft.client.gui.GuiScreen;
import net.minecraft.client.gui.GuiTextField;
import net.minecraft.client.gui.inventory.GuiContainer;
import net.minecraft.client.network.NetHandlerPlayClient;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.entity.player.InventoryPlayer;
import net.minecraft.inventory.ClickType;
import net.minecraft.inventory.Container;
import net.minecraft.inventory.Slot;
import net.minecraft.item.ItemStack;
import net.minecraft.launchwrapper.Launch;
import net.minecraft.network.EnumPacketDirection;
import net.minecraft.network.NetworkManager;
import net.minecraft.network.Packet;
import net.minecraft.network.PacketBuffer;
import net.minecraft.network.play.INetHandlerPlayClient;
import net.minecraft.network.play.client.CPacketCustomPayload;
import net.minecraft.util.EnumFacing;
import net.minecraft.util.EnumHand;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.RayTraceResult;
import net.minecraft.util.math.Vec3d;
import net.minecraft.world.World;
import net.minecraftforge.fml.common.FMLCommonHandler;
import net.minecraftforge.fml.common.ModContainer;
import net.minecraftforge.fml.common.network.ByteBufUtils;
import net.minecraftforge.fml.common.network.FMLEmbeddedChannel;
import net.minecraftforge.fml.common.network.IGuiHandler;
import net.minecraftforge.fml.common.network.NetworkRegistry;
import net.minecraftforge.fml.common.network.handshake.NetworkDispatcher;
import net.minecraftforge.fml.common.network.internal.FMLProxyPacket;
import net.minecraftforge.fml.common.thread.SidedThreadGroups;
import net.minecraftforge.fml.relauncher.Side;
import org.lwjgl.input.Keyboard;
import org.lwjgl.input.Mouse;
import org.objectweb.asm.ClassReader;
import org.objectweb.asm.Opcodes;
import org.objectweb.asm.tree.AbstractInsnNode;
import org.objectweb.asm.tree.ClassNode;
import org.objectweb.asm.tree.FieldInsnNode;
import org.objectweb.asm.tree.MethodInsnNode;
import org.objectweb.asm.tree.MethodNode;

/**
 * The screens of mods, as a client shows them. The class of the screen comes from the mod itself and runs on the stand-in for the client
 * (mod/fake): it draws its texts and buttons, takes clicks and letters, and sends its own messages to the server. So every window works without
 * code for its mod.
 *
 * All that belongs to the client happens in one go while the game waits: in a thread that Forge takes for the client's, in a world that says it is
 * the client's, and with the client's proxies of the mod. What the screen sends to the server goes there afterwards.
 */
final class Screens implements Part {
    /** The pointer goes over a window in steps of so many pixels, to find texts that only show under it. */
    private static final int STEP = 8;
    /** Tabs beside the window. */
    private static final int BESIDE = 32;
    private static final long LONGEST_LOOK = 1500;
    private static final int MOST_SPOTS = 150;
    private static final long LONGEST_BOOK = 120000;
    private static final Map<String, Integer> KEYS = new HashMap<>();
    /**
     * Channels of mods whose screens show what the server tells them. The other mods' screens read their blocks, and here those are the server's own,
     * so their messages would only tell the server's blocks what they know.
     */
    private static final Set<String> TOLD = new HashSet<>(Arrays.asList("AE2", "XU2", "rftools", "rftoolsdim"));
    /** Screens whose parts have to come to rest, with the answers of the server in between. */
    private static final Pattern MOVING = Pattern.compile("\\.GuiResearchTable$");
    /** Messages of all other mods with such a name reach the client's code too: they open a screen or fill it. */
    private static final Pattern OPENS = Pattern.compile("(?i)gui|open|showbag|screen");
    private static final int MOST_TOLD = 4000;
    /** Screens that have failed once: one stack trace in the log is enough. */
    private static final Set<String> REPORTED = new HashSet<>();
    private static final Field REMOTE = field(World.class, "field_72995_K");

    static {
        Object[] codes = {"enter", 28, "escape", 1, "tab", 15, "backspace", 14, "delete", 211, "up", 200, "down", 208, "left", 203, "right", 205, "home", 199, "end", 207,
            "page_up", 201, "page_down", 209, "space", 57};
        for (int i = 0; i < codes.length; i += 2) KEYS.put((String) codes[i], (Integer) codes[i + 1]);
        for (int i = 1; i <= 12; i++) KEYS.put("f" + i, i <= 10 ? 58 + i : 76 + i);
    }

    /** What the server has told the client to open. */
    private static final class Opened {
        final int window;
        final String mod;
        final int id;
        final int x;
        final int y;
        final int z;

        Opened(ByteBuf b) {
            window = b.readInt();
            mod = ByteBufUtils.readUTF8String(b);
            id = b.readInt();
            x = b.readInt();
            y = b.readInt();
            z = b.readInt();
        }
    }

    /** A message of a mod to the client. */
    private static final class Told {
        final String channel;
        final ByteBuf data;

        Told(String channel, ByteBuf data) {
            this.channel = channel;
            this.data = data;
        }
    }

    private static final class Screen {
        /** The window of the server, or null for a screen without slots such as a book. */
        Container window;
        GuiScreen gui;
        /** The mod that it belongs to. */
        ModContainer mod;
        /** What it sends does not reach the server. */
        boolean quiet;
    }

    private interface Work<T> {
        T run() throws Exception;
    }

    private final Map<UUID, Opened> opened = new HashMap<>();
    private final Map<UUID, Screen> shown = new HashMap<>();
    /** Since the last window opened. */
    private final Map<UUID, List<Told>> told = new HashMap<>();
    private final Map<UUID, Set<String>> channels = new HashMap<>();
    private NetworkDispatcher line;
    private final Map<Class<?>, Boolean> plain = new HashMap<>();

    Screens() {
        @SuppressWarnings("unchecked")
        Map<Side, Map<String, FMLEmbeddedChannel>> channels = (Map<Side, Map<String, FMLEmbeddedChannel>>) value(field(NetworkRegistry.class, "channels"), NetworkRegistry.INSTANCE);
        for (FMLEmbeddedChannel c : channels.get(Side.CLIENT).values()) {
            ChannelPipeline p = c.pipeline();
            if (p.get("modbench") != null) p.remove("modbench");
            if (p.get("fml:outbound") != null) p.addAfter("fml:outbound", "modbench", new Out());
        }
    }

    private static Field field(Class<?> type, String name) {
        try {
            Field f = type.getDeclaredField(name);
            f.setAccessible(true);
            return f;
        } catch (NoSuchFieldException e) {
            throw new IllegalStateException(e);
        }
    }

    private static Object value(Field f, Object of) {
        try {
            return f.get(of);
        } catch (IllegalAccessException e) {
            throw new IllegalStateException(e);
        }
    }

    // --- The client's side ---

    /** Catches what the client's code sends through a channel of its mod. */
    @ChannelHandler.Sharable
    private final class Out extends ChannelOutboundHandlerAdapter {
        @Override
        public void write(ChannelHandlerContext context, Object message, ChannelPromise promise) throws Exception {
            if (ClientSide.asked == null || !(message instanceof FMLProxyPacket)) {
                super.write(context, message, promise);
                return;
            }
            ClientSide.asked.send(((FMLProxyPacket) message).toC17Packet());
            promise.trySuccess();
        }
    }

    /** Do the client's part of something. What it sends goes to the server afterwards. */
    private <T> T client(Bot bot, Screen s, Work<T> work) {
        EntityPlayerMP p = bot.player();
        World w = p.field_70170_p;
        Minecraft mc = ClientSide.of(p);
        List<Runnable> after = new ArrayList<>();
        Object[] result = new Object[1];
        Throwable[] failed = new Throwable[1];
        mc.field_71462_r = s.gui;
        Thread t = new Thread(SidedThreadGroups.CLIENT, () -> {
            result[0] = Proxies.with(s.mod, () -> {
                try {
                    ClientStart.player(s.mod, p);
                    ModContainer by = shown.get(id(bot)) == s ? tell(bot) : null;
                    if (by != null) s.mod = by;
                    return work.run();
                } catch (Throwable e) {
                    failed[0] = e;
                    return null;
                }
            });
        }, "Client");
        t.setContextClassLoader(Launch.classLoader);
        Runnable own = ClientStart.keep(s.gui, s.window);
        Object server = ClientStart.side(null);
        try {
            REMOTE.setBoolean(w, true);
            ClientSide.asked = new ClientSide.Asked() {
                @Override
                public void open(Object mod, int id, World world, int x, int y, int z) {
                    s.mod = FMLCommonHandler.instance().findContainerFor(mod);
                    mc.func_147108_a(make(p, s.mod, id, world, x, y, z, null));
                }

                @Override
                public void close() {
                    if (!s.quiet) after.add(bot::closeWindow);
                    s.gui = null;
                }

                @Override
                public void click(int slot, int button, ClickType type) {
                    if (!s.quiet) after.add(() -> Windows.click(bot, slot, button, type));
                }

                @Override
                public void send(Packet<?> packet) {
                    if (!s.quiet) after.add(() -> arrive(p, packet));
                }
            };
            t.start();
            t.join(20000);
            if (t.isAlive()) {
                failed[0] = new IllegalStateException("the client hangs at " + Arrays.toString(t.getStackTrace()));
                t.interrupt();
            }
        } catch (InterruptedException | IllegalAccessException e) {
            throw new IllegalStateException(e);
        } finally {
            ClientSide.asked = null;
            ClientStart.side(server);
            try {
                REMOTE.setBoolean(w, false);
            } catch (IllegalAccessException e) {
                throw new IllegalStateException(e);
            }
        }
        own.run();
        if (s.gui != null || mc.field_71462_r != null) s.gui = mc.field_71462_r;  // a button can open another screen
        for (Runnable r : after) r.run();
        if (failed[0] instanceof Refused) throw (Refused) failed[0];
        if (failed[0] != null) {
            failed[0].printStackTrace();
            StackTraceElement[] at = failed[0].getStackTrace();
            throw new Broken("the screen fails here: " + failed[0] + (at.length == 0 ? "" : " at " + at[0]));
        }
        @SuppressWarnings("unchecked")
        T r = (T) result[0];
        return r;
    }

    /** The code of the screen needs more of the client than there is. */
    static final class Broken extends Refused {
        Broken(String why) {
            super(why);
        }
    }

    /** A message from the client reaches the server. */
    @SuppressWarnings({"unchecked", "rawtypes"})
    private static void arrive(EntityPlayerMP p, Packet packet) {
        FMLProxyPacket own = packet instanceof FMLProxyPacket ? (FMLProxyPacket) packet
                : packet instanceof CPacketCustomPayload && NetworkRegistry.INSTANCE.hasChannel(((CPacketCustomPayload) packet).func_149559_c(), Side.SERVER)
                ? new FMLProxyPacket((CPacketCustomPayload) packet) : null;
        if (own != null) {
            own.setTarget(Side.SERVER);
            own.setDispatcher(NetworkDispatcher.get(p.field_71135_a.field_147371_a));
            own.func_148833_a(p.field_71135_a);
        } else {
            packet.func_148833_a(p.field_71135_a);
        }
    }

    // --- Opening and closing ---

    @Override
    public void fromServer(Bot bot, String channel, ByteBuf data) {
        UUID id = id(bot);
        if (channel.equals("FML")) {
            if (data.readableBytes() == 0 || data.readByte() != 1) return;
            opened.put(id, new Opened(data));
            told.put(id, new ArrayList<>());
            channels.put(id, new HashSet<>());
        } else if (opened.containsKey(id)) {
            channels.get(id).add(channel);
            if ((TOLD.contains(channel) || opens(channel, data)) && told.get(id).size() < MOST_TOLD) told.get(id).add(new Told(channel, data.copy()));
        }
    }

    private static boolean opens(String channel, ByteBuf data) {
        Class<?> message = Bot.message(channel, data);
        return message != null && OPENS.matcher(message.getName().substring(message.getName().lastIndexOf('.') + 1)).find();
    }

    /**
     * The messages reach the client's code of their mods. Messages of several mods can come together, and each needs the client's part of its
     * own mod. Returns the mod whose message has opened a screen, or null.
     */
    private ModContainer tell(Bot bot) {
        List<Told> all = told.get(id(bot));
        if (all == null || all.isEmpty()) return null;
        List<Told> now = new ArrayList<>(all);
        all.clear();
        ModContainer opener = null;
        for (Told t : now) {
            GuiScreen before = Minecraft.func_71410_x().field_71462_r;
            try {
                ModContainer mod = NetworkRegistry.INSTANCE.getChannel(t.channel, Side.CLIENT).attr(NetworkRegistry.MOD_CONTAINER).get();
                ClientStart.prepare(mod);
                Proxies.with(mod, () -> {
                    FMLProxyPacket p = new FMLProxyPacket(new PacketBuffer(t.data), t.channel);
                    p.setTarget(Side.CLIENT);
                    p.setDispatcher(line());
                    p.func_148833_a(NetHandlerPlayClient.ONLY);
                    return null;
                });
                GuiScreen after = Minecraft.func_71410_x().field_71462_r;
                if (after != null && after != before) opener = mod;
            } catch (RuntimeException | LinkageError e) {
                if (REPORTED.add(t.channel + e)) e.printStackTrace();
            }
        }
        return opener;
    }

    /** The client's end of the connection, for mods that ask where a message comes from. */
    private NetworkDispatcher line() {
        if (line != null) return line;
        NetworkManager wire = new NetworkManager(EnumPacketDirection.CLIENTBOUND);
        new EmbeddedChannel(wire);
        wire.func_150719_a((INetHandlerPlayClient) java.lang.reflect.Proxy.newProxyInstance(Launch.classLoader, new Class<?>[] {INetHandlerPlayClient.class},
                (self, method, args) -> method.getName().equals("hashCode") ? (Object) 1 : method.getName().equals("equals") ? (Object) (self == args[0]) : null));
        line = NetworkDispatcher.allocAndSet(wire);
        return line;
    }

    private static UUID id(Bot bot) {
        return bot.player().func_110124_au();
    }

    /** The mod's own screen for a window. */
    private GuiScreen make(EntityPlayerMP p, ModContainer mod, int id, World w, int x, int y, int z, Container window) {
        @SuppressWarnings("unchecked")
        IGuiHandler handler = ((Map<ModContainer, IGuiHandler>) value(field(NetworkRegistry.class, "clientGuiHandlers"), NetworkRegistry.INSTANCE)).get(mod);
        if (handler == null) throw new Refused(mod.getName() + " has no screens");
        ClientStart.prepare(mod);
        Object gui;
        try {
            gui = ClientStart.screen(handler, p, w, x, y, z, window);
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e.getCause() == null ? e : e.getCause());
        }
        if (gui == null) gui = ((IGuiHandler) Proxies.client(mod, handler)).getClientGuiElement(id, p, w, x, y, z);
        if (!(gui instanceof GuiScreen)) throw new Refused(mod.getName() + " has no screen for this window");
        return (GuiScreen) gui;
    }

    /** The screen shows the window that the server has, not one of its own. */
    private static void adopt(GuiScreen gui, Container real) {
        if (!(gui instanceof GuiContainer)) return;
        Container own = ((GuiContainer) gui).field_147002_h;
        if (own == null) ((GuiContainer) gui).field_147002_h = real;
        if (own == null || own == real) return;
        own.field_75152_c = real.field_75152_c;
        if (own.getClass() != real.getClass()) return;
        // Also the parts of its window that the screen keeps, such as an inventory.
        Map<Object, Object> same = new IdentityHashMap<>();
        for (Class<?> c = own.getClass(); c != Object.class; c = c.getSuperclass()) {
            for (Field f : c.getDeclaredFields()) {
                if (Modifier.isStatic(f.getModifiers()) || f.getType().isPrimitive()) continue;
                f.setAccessible(true);
                Object of = value(f, own);
                if (of != null && value(f, real) != null && of != value(f, real)) same.put(of, value(f, real));
            }
        }
        same.put(own, real);
        for (Class<?> c = gui.getClass(); c != GuiScreen.class; c = c.getSuperclass()) {
            for (Field f : c.getDeclaredFields()) {
                if (Modifier.isStatic(f.getModifiers()) || f.getType().isPrimitive()) continue;
                f.setAccessible(true);
                Object now = same.get(value(f, gui));
                try {
                    if (now != null && f.getType().isInstance(now)) f.set(gui, now);
                } catch (IllegalAccessException e) {
                    throw new IllegalStateException(e);
                }
            }
        }
    }

    /** ProjectE: only the client works out which items the table offers. */
    @Override
    public void window(Bot bot, Container window) {
        if (!window.getClass().getName().equals("moze_intel.projecte.gameObjs.container.TransmutationContainer")) return;
        Screen s = current(bot);
        client(bot, s, () -> {
            offers(window);
            return null;
        });
    }

    private static void offers(Container window) throws ReflectiveOperationException {
        Object all = window.getClass().getField("transmutationInventory").get(window);
        all.getClass().getMethod("updateClientTargets").invoke(all);
    }

    private Screen current(Bot bot) {
        EntityPlayerMP p = bot.player();
        Container window = p.field_71070_bA == p.field_71069_bz ? null : p.field_71070_bA;
        Screen s = shown.get(id(bot));
        if (s != null && s.gui != null && s.window == window) return s;
        if (s != null) leave(bot, s);
        if (window == null) throw new Refused("no screen is open");
        Opened o = opened.get(id(bot));
        Screen made = new Screen();
        made.window = window;
        if (o == null || o.window != window.field_75152_c) {
            byMessage(bot, made);
            shown.put(id(bot), made);
            return made;
        }
        made.mod = Proxies.mod(o.mod);
        client(bot, made, () -> {
            GuiScreen gui = make(p, made.mod, o.id, p.field_70170_p, o.x, o.y, o.z, window);
            adopt(gui, window);
            Minecraft.func_71410_x().func_147108_a(gui);
            tell(bot);
            return null;
        });
        shown.put(id(bot), made);
        return made;
    }

    /** Some mods have a message of their own that opens a screen. */
    private void byMessage(Bot bot, Screen made) {
        if (told.getOrDefault(id(bot), new ArrayList<>()).isEmpty()) throw new Refused("this window is one of the game itself; window shows all of it");
        client(bot, made, () -> {
            made.mod = tell(bot);
            GuiScreen gui = Minecraft.func_71410_x().field_71462_r;
            if (gui == null) throw new Refused("this window is one of the game itself; window shows all of it");
            adopt(gui, made.window);
            return null;
        });
    }

    /** The screen may want to send something when it goes. */
    private void leave(Bot bot, Screen s) {
        shown.remove(id(bot));
        if (s.gui == null) return;
        try {
            client(bot, s, () -> {
                s.gui.func_146281_b();
                return null;
            });
        } catch (Broken e) {
            // It is gone anyway.
        }
        s.gui = null;
    }

    @Override
    public void closing(Bot bot) {
        Screen s = shown.get(id(bot));
        if (s != null) leave(bot, s);
    }

    // --- Looking ---

    private static int left(GuiScreen g) {
        return g instanceof GuiContainer ? ((GuiContainer) g).getGuiLeft() : 0;
    }

    private static int top(GuiScreen g) {
        return g instanceof GuiContainer ? ((GuiContainer) g).getGuiTop() : 0;
    }

    private static int width(GuiScreen g) {
        return g instanceof GuiContainer ? ((GuiContainer) g).getXSize() : GuiScreen.WIDTH;
    }

    private static int height(GuiScreen g) {
        return g instanceof GuiContainer ? ((GuiContainer) g).getYSize() : GuiScreen.HEIGHT;
    }

    private static void point(int x, int y) {
        Mouse.x = x;
        Mouse.y = GuiScreen.HEIGHT - y - 1;
    }

    /** Keys and buttons go through the same methods as the real ones, because many screens look at them there. */
    private static void click(GuiScreen g, int x, int y, int button) throws IOException {
        point(x, y);
        draw(g, x, y);  // the lists of the game learn only from a picture where the pointer is
        Mouse.press(button);
        try {
            g.func_146274_d();
            if (Minecraft.func_71410_x().field_71462_r == g) draw(g, x, y);  // and the lists of Forge look at the button only while they are drawn
        } finally {
            Mouse.release();
        }
        g.func_146274_d();
        Mouse.event = -1;
    }

    private static void key(GuiScreen g, char letter, int code) throws IOException {
        Keyboard.press(letter, code);
        try {
            g.func_146282_l();
        } finally {
            Keyboard.release();
        }
    }

    private static void draw(GuiScreen g, int x, int y) {
        point(x, y);
        Drawn.start();
        Drawn.part(() -> g.func_73863_a(x, y, 1));
    }

    private static List<String> clean(List<String> lines) {
        List<String> out = new ArrayList<>();
        for (String l : lines) {
            String plain = l == null ? "" : Names.plain(l);
            if (!plain.isEmpty()) out.add(plain);
        }
        return out;
    }

    private static JsonArray at(int... n) {
        JsonArray a = new JsonArray();
        for (int i : n) a.add(i);
        return a;
    }

    static JsonArray texts(List<String> lines) {
        JsonArray a = new JsonArray();
        lines.forEach(a::add);
        return a;
    }

    /** The values that the server sends to a window are for the client's copy of it. Here both are one, so only a window that just keeps them gets them. */
    private void values(Bot bot, Container c) {
        if (bot.windowFields.isEmpty() || !plain.computeIfAbsent(c.getClass(), Screens::keeps)) return;
        new HashMap<>(bot.windowFields).forEach(c::func_75137_b);
    }

    /** Whether updateProgressBar of a window only writes into fields of the window. */
    private static boolean keeps(Class<?> type) {
        try {
            for (Class<?> c = type; c != Container.class; c = c.getSuperclass()) {
                byte[] b = Launch.classLoader.getClassBytes(c.getName());
                if (b == null) return false;
                ClassNode n = new ClassNode();
                new ClassReader(b).accept(n, ClassReader.SKIP_DEBUG | ClassReader.SKIP_FRAMES);
                for (MethodNode m : n.methods) {
                    if (!m.name.equals("func_75137_b")) continue;
                    for (AbstractInsnNode i = m.instructions.getFirst(); i != null; i = i.getNext()) {
                        if (i.getOpcode() == Opcodes.PUTFIELD && !((FieldInsnNode) i).owner.equals(n.name)) return false;
                        if (i instanceof MethodInsnNode && !((MethodInsnNode) i).owner.startsWith("java/lang/") && !((MethodInsnNode) i).name.equals("func_75137_b")) return false;
                    }
                    return true;
                }
            }
        } catch (IOException e) {
            return false;
        }
        return false;
    }

    /** Everything that a player sees and can find with the pointer. Places are counted from the upper left corner of the window. */
    private JsonObject look(Bot bot, Screen s, boolean hover) {
        if (s.window != null) window(bot, s.window);
        for (int i = 0; i < 40 && s.gui != null && MOVING.matcher(s.gui.getClass().getName()).find(); i++) {
            client(bot, s, () -> {
                draw(s.gui, -1000, -1000);
                Drawn.stop();
                return null;
            });
        }
        return client(bot, s, () -> {
            GuiScreen g = s.gui;
            if (s.window != null) values(bot, s.window);
            for (int i = 0; i < 3; i++) g.func_73876_c();
            int left = left(g);
            int top = top(g);
            JsonObject o = new JsonObject();
            o.addProperty("screen", g.getClass().getSimpleName());
            o.add("size", at(width(g), height(g)));
            draw(g, -1000, -1000);
            if (Drawn.failed != null) {
                if (REPORTED.add(g.getClass().getName())) Drawn.failed.printStackTrace();
                o.addProperty("incomplete", "a part of this screen cannot be shown here: " + Drawn.failed);
            }
            List<Drawn.Text> texts = Drawn.texts;
            List<Drawn.Item> items = Drawn.items;
            List<GuiTextField> fields = Drawn.fields;
            List<Drawn.Stars> stars = Drawn.stars;
            Set<String> still = new HashSet<>();
            for (Drawn.Text t : texts) still.add(Names.plain(t.text));
            List<ClientStart.Region> regions = hover ? hover(g, still) : new ArrayList<>();

            regions.addAll(ClientStart.popups(g));
            for (ClientStart.Region r : ClientStart.areas(g)) {
                if (regions.stream().noneMatch(o2 -> r.near((o2.x0 + o2.x1) / 2, (o2.y0 + o2.y1) / 2, 0))) regions.add(r);
            }
            JsonArray rows = s.window == null ? new JsonArray() : rows(s.window);
            if (rows.size() > 0) o.add("slot_rows", rows);
            JsonArray buttons = new JsonArray();
            for (GuiButton b : new ArrayList<>(g.buttons())) {
                if (!b.field_146125_m) continue;
                JsonObject x = new JsonObject();
                x.addProperty("button", b.field_146127_k);
                String text = Names.plain(Names.translated(String.valueOf(b.field_146126_j)));
                if (!text.isEmpty() && b.field_146126_j != null) x.addProperty("text", text);
                int[] middle = ClientStart.middle(b);
                int cx = middle[0];
                int cy = middle[1];
                if (hover) {
                    draw(g, cx, cy);
                    List<String> lines = under(still);
                    if (!lines.isEmpty()) x.add("hover", texts(lines));
                    regions.removeIf(r -> r.lines.equals(lines) && r.x0 >= b.field_146128_h - STEP && r.x1 <= b.field_146128_h + b.field_146120_f + STEP
                            && r.y0 >= b.field_146129_i - STEP && r.y1 <= b.field_146129_i + b.field_146121_g + STEP);
                }
                x.add("at", at(cx - left, cy - top));
                if (!b.field_146124_l || ClientStart.off(b)) x.addProperty("off", true);
                buttons.add(x);
                texts.removeIf(t -> Names.plain(t.text).equals(text) && Math.abs(t.y + 4 - cy) <= b.field_146121_g / 2 + 4 && t.x >= b.field_146128_h - 2 - 3 * text.length()
                        && t.x <= b.field_146128_h + b.field_146120_f);
            }
            if (buttons.size() > 0) o.add("buttons", buttons);
            JsonArray a = new JsonArray();
            for (GuiTextField f : fields) {
                JsonObject x = new JsonObject();
                x.addProperty("text", f.func_146179_b());
                x.add("at", at(f.field_146209_f + f.field_146218_h / 2 - left, f.field_146210_g + f.field_146219_i / 2 - top));
                if (f.func_146206_l()) x.addProperty("focused", true);
                if (!f.writable()) x.addProperty("off", true);
                a.add(x);
            }
            if (a.size() > 0) o.add("fields", a);
            a = paragraphs(texts, left, top);
            if (a.size() > 0) o.add("texts", a);
            a = new JsonArray();
            for (Drawn.Item i : items) {
                JsonObject x = Items.json(i.item);
                x.remove("groups");
                x.add("at", at(i.x + 8 - left, i.y + 8 - top));
                a.add(x);
            }
            if (a.size() > 0) o.add("pictures", a);
            a = new JsonArray();
            for (Drawn.Stars c : stars) {
                JsonObject x = new JsonObject();
                JsonArray points = new JsonArray();
                for (int[] n : c.points) points.add(at(n[0] - left, n[1] - top));
                x.add("points", points);
                JsonArray lines = new JsonArray();
                for (int[] n : c.lines) lines.add(at(n));
                if (lines.size() > 0) x.add("lines", lines);
                if (c.cut) x.addProperty("cut", true);
                if (!a.contains(x)) a.add(x);
            }
            if (a.size() > 0) o.add("stars", a);
            a = new JsonArray();
            for (ClientStart.Region r : regions) {
                JsonObject x = new JsonObject();
                x.add("hover", texts(r.lines));
                x.add("at", at((r.x0 + r.x1) / 2 - left, (r.y0 + r.y1) / 2 - top));
                a.add(x);
            }
            if (a.size() > 0) o.add("spots", a);
            Drawn.stop();
            return o;
        });
    }

    /** The numbers of the slots besides the player's own, as they stand in the window: from top to bottom, and in a row from left to right. */
    private static JsonArray rows(Container window) {
        Map<Integer, Map<Integer, Integer>> all = new TreeMap<>();
        for (Slot slot : window.field_75151_b) {
            if (slot.field_75224_c instanceof InventoryPlayer || !slot.func_111238_b() || slot.field_75223_e < -999) continue;
            all.computeIfAbsent(slot.field_75221_f, y -> new TreeMap<>()).put(slot.field_75223_e, slot.field_75222_d);
        }
        JsonArray out = new JsonArray();
        for (Map<Integer, Integer> row : all.values()) {
            JsonArray a = new JsonArray();
            row.values().forEach(a::add);
            out.add(a);
        }
        return out;
    }

    /** Every text with its place. Lines below each other with the same distance are one text, and "step" says how far apart they are. */
    private static JsonArray paragraphs(List<Drawn.Text> texts, int left, int top) {
        List<Drawn.Text> all = new ArrayList<>();
        Set<String> had = new HashSet<>();
        for (Drawn.Text t : texts) {
            if (!Names.plain(t.text).isEmpty() && had.add(t.x + " " + t.y + " " + Names.plain(t.text))) all.add(t);
        }
        JsonArray out = new JsonArray();
        for (int i = 0, end; i < all.size(); i = end) {
            Drawn.Text first = all.get(i);
            end = i + 1;
            int step = end < all.size() ? all.get(end).y - first.y : 0;
            while (step >= 4 && step <= 14 && end < all.size() && all.get(end).x == first.x && all.get(end).y - all.get(end - 1).y == step) end++;
            if (end - i < 3) end = i + 1;
            List<String> lines = new ArrayList<>();
            for (Drawn.Text t : all.subList(i, end)) lines.add(Names.plain(t.text));
            JsonObject x = new JsonObject();
            x.addProperty("text", String.join("\n", lines));
            x.add("at", at(first.x - left, first.y - top));
            if (lines.size() > 1) x.addProperty("step", step);
            out.add(x);
        }
        return out;
    }

    /** The boxes under the pointer in what has just been drawn. Some mods draw them as plain texts, which are not there without the pointer. */
    private static List<String> under(Set<String> still) {
        List<String> lines = new ArrayList<>();
        for (List<String> box : Drawn.boxes) lines.addAll(box);
        for (Drawn.Text t : Drawn.texts) if (!still.contains(Names.plain(t.text))) lines.add(t.text);
        return clean(lines);
    }

    /** The boxes with text that come up under the pointer, except those of the items in the slots. */
    private static List<ClientStart.Region> hover(GuiScreen g, Set<String> still) {
        List<ClientStart.Region> out = new ArrayList<>();
        boolean window = g instanceof GuiContainer;
        int step = window ? STEP : 2 * STEP;
        int x0 = window ? left(g) - BESIDE : 0;
        int y0 = top(g);
        int x1 = window ? left(g) + width(g) + BESIDE : width(g);
        int y1 = y0 + height(g);
        long end = System.currentTimeMillis() + LONGEST_LOOK;
        for (int y = y0 + step / 2; y < y1; y += step) {
            for (int x = x0 + step / 2; x < x1; x += step) {
                if (System.currentTimeMillis() > end || out.size() >= MOST_SPOTS) return out;
                if (window && inSlot((GuiContainer) g, x, y)) continue;
                draw(g, x, y);
                List<String> lines = under(still);
                if (lines.isEmpty()) continue;
                ClientStart.Region in = null;
                for (ClientStart.Region r : out) if (r.near(x, y, step) && r.lines.equals(lines)) in = r;
                if (in == null) {
                    out.add(new ClientStart.Region(lines, x, y));
                } else {
                    in.x0 = Math.min(in.x0, x);
                    in.x1 = Math.max(in.x1, x);
                    in.y1 = Math.max(in.y1, y);
                }
            }
        }
        return out;
    }

    private static boolean inSlot(GuiContainer g, int x, int y) {
        for (Slot s : g.field_147002_h.field_75151_b) {
            int dx = x - g.getGuiLeft() - s.field_75223_e;
            int dy = y - g.getGuiTop() - s.field_75221_f;
            if (dx >= -1 && dx < 17 && dy >= -1 && dy < 17 && s.func_75216_d()) return true;
        }
        return false;
    }

    // --- Verbs ---

    @Override
    public void register(Map<String, Verb> verbs) {
        verbs.put("gui", (bot, a) -> Plan.now(look(bot, current(bot), true)));
        verbs.put("gui_click", this::click);
        verbs.put("gui_drag", (bot, a) -> act(bot, s -> {
            int left = left(s.gui);
            int top = top(s.gui);
            drag(s.gui, a.integer("x") + left, a.integer("y") + top, a.integer("to_x") + left, a.integer("to_y") + top);
        }));
        verbs.put("gui_draw", this::lines);
        verbs.put("gui_scroll", (bot, a) -> act(bot, s -> {
            int steps = a.integer("steps", -200, 200);
            point(a.integer("x") + left(s.gui), a.integer("y") + top(s.gui));
            Mouse.wheel = steps > 0 ? 120 : -120;
            try {
                for (int i = 0; i < Math.abs(steps); i++) s.gui.func_146274_d();
            } finally {
                Mouse.wheel = 0;
            }
        }));
        verbs.put("gui_type", this::type);
        verbs.put("gui_key", (bot, a) -> act(bot, s -> press(s.gui, a.text("key"))));
        verbs.put("gui_use", this::use);
        verbs.put("read_book", (bot, a) -> read(bot));
        verbs.put("mod_keys", (bot, a) -> Plan.now("keys", ModKeys.describe(keys(bot))));
        verbs.put("mod_key", this::key);
        verbs.put("hud", (bot, a) -> Plan.now(hud(bot)));
    }

    private static void drag(GuiScreen g, int x, int y, int toX, int toY) throws IOException {
        point(x, y);
        Mouse.press(0);
        try {
            g.func_146274_d();
            Mouse.event = -1;
            for (int i = 1; i <= 4; i++) {
                point(x + (toX - x) * i / 4, y + (toY - y) * i / 4);
                g.func_146274_d();
            }
            Mouse.event = 0;
        } finally {
            Mouse.release();
        }
        g.func_146274_d();
        Mouse.event = -1;
    }

    /** Several strokes while shift stays down. The screens where the mouse turns the head keep still with it. */
    private Plan lines(Bot bot, Args a) {
        List<int[]> lines = new ArrayList<>();
        try {
            for (JsonElement e : a.json.getAsJsonArray("lines")) {
                JsonArray n = e.getAsJsonArray();
                lines.add(new int[] {n.get(0).getAsInt(), n.get(1).getAsInt(), n.get(2).getAsInt(), n.get(3).getAsInt()});
            }
        } catch (RuntimeException e) {
            throw new Refused("lines must be a list of [x, y, to_x, to_y]");
        }
        if (lines.isEmpty() || lines.size() > 100) throw new Refused("give 1 to 100 lines");
        return act(bot, s -> {
            Keyboard.HELD.add(42);
            try {
                draw(s.gui, lines.get(0)[0] + left(s.gui), lines.get(0)[1] + top(s.gui));
                Drawn.stop();
                for (int[] l : lines) {
                    if (s.gui != null) drag(s.gui, l[0] + left(s.gui), l[1] + top(s.gui), l[2] + left(s.gui), l[3] + top(s.gui));
                }
            } finally {
                Keyboard.HELD.clear();
            }
        });
    }

    private interface Act {
        void on(Screen s) throws Exception;
    }

    /** Do something on the open screen and say how it looks then. */
    private Plan act(Bot bot, Act what) {
        return new Plan().run(() -> {
            Screen s = current(bot);
            client(bot, s, () -> {
                what.on(s);
                return null;
            });
        }).ticks(2).end(o -> after(bot, o));
    }

    private void after(Bot bot, JsonObject o) {
        Screen s = shown.get(id(bot));
        EntityPlayerMP p = bot.player();
        if (p.field_71070_bA == p.field_71069_bz && (s == null || s.window != null || s.gui == null)) {
            o.addProperty("closed", true);
            return;
        }
        look(bot, current(bot), true).entrySet().forEach(e -> o.add(e.getKey(), e.getValue()));
    }

    /** At a place, on a slot, or on what has this text on it or under the pointer. */
    private Plan click(Bot bot, Args a) {
        int button = a.integer("button", 0, 0, 2);
        List<Integer> held = new ArrayList<>();
        if (a.flag("shift", false)) held.add(42);
        if (a.flag("ctrl", false)) held.add(29);
        int[] at = new int[2];
        if (a.has("name")) {
            find(look(bot, current(bot), true), a.text("name"), at);
        } else if (!a.has("slot")) {
            at[0] = a.integer("x");
            at[1] = a.integer("y");
        }
        return act(bot, s -> {
            if (a.has("slot")) {
                List<Slot> slots = ((GuiContainer) s.gui).field_147002_h.field_75151_b;
                Slot slot = slots.get(a.integer("slot", 0, slots.size() - 1));
                at[0] = slot.field_75223_e + 8;
                at[1] = slot.field_75221_f + 8;
            }
            if (bot.client.recorder != null) bot.client.recorder.clicked(at[0], at[1]);
            int x = at[0] + left(s.gui);
            int y = at[1] + top(s.gui);
            draw(s.gui, x, y);  // some buttons only take a click where the pointer has been drawn
            Drawn.stop();
            Keyboard.HELD.addAll(held);
            try {
                click(s.gui, x, y, button);
            } finally {
                Keyboard.HELD.clear();
            }
        });
    }

    private static void find(JsonObject look, String name, int[] at) {
        List<JsonObject> exact = new ArrayList<>();
        List<JsonObject> part = new ArrayList<>();
        String wanted = name.toLowerCase(java.util.Locale.ROOT);
        for (String kind : new String[] {"buttons", "spots", "texts"}) {
            if (!look.has(kind) || !exact.isEmpty()) continue;
            boolean first = part.isEmpty();
            look.getAsJsonArray(kind).forEach(e -> {
                JsonObject o = e.getAsJsonObject();
                if (o.has("step")) {
                    String[] lines = o.get("text").getAsString().split("\n");
                    for (int i = 0; i < lines.length; i++) {
                        JsonObject line = new JsonObject();
                        line.addProperty("text", lines[i]);
                        line.add("at", at(o.getAsJsonArray("at").get(0).getAsInt(), o.getAsJsonArray("at").get(1).getAsInt() + i * o.get("step").getAsInt()));
                        if (lines[i].equalsIgnoreCase(name)) exact.add(line);
                        else if (first && lines[i].toLowerCase(java.util.Locale.ROOT).contains(wanted)) part.add(line);
                    }
                    return;
                }
                List<String> all = new ArrayList<>();
                if (o.has("text")) all.add(o.get("text").getAsString());
                if (o.has("hover")) o.getAsJsonArray("hover").forEach(l -> all.add(l.getAsString()));
                boolean same = false;
                boolean in = false;
                for (String t : all) {
                    same |= t.equalsIgnoreCase(name);
                    in |= t.toLowerCase(java.util.Locale.ROOT).contains(wanted);
                }
                if (same) exact.add(o);
                else if (in && first) part.add(o);
            });
        }
        List<JsonObject> found = exact.isEmpty() ? part : exact;
        if (found.isEmpty()) throw new Refused("nothing on the screen says " + name);
        if (found.size() > 1) throw new Refused("more than one place says " + name + "; give x and y: " + found);
        JsonArray xy = found.get(0).getAsJsonArray("at");
        at[0] = xy.get(0).getAsInt();
        at[1] = xy.get(1).getAsInt();
    }

    private static void press(GuiScreen g, String key) throws IOException {
        Integer code = KEYS.get(key);
        if (code != null) {
            key(g, key.equals("enter") ? '\r' : key.equals("backspace") ? '\b' : key.equals("tab") ? '\t' : key.equals("space") ? ' ' : '\0', code);
        } else if (key.length() == 1) {
            letter(g, key.charAt(0));
        } else {
            throw new Refused("no key " + key + "; there are single letters and " + KEYS.keySet());
        }
    }

    private static void letter(GuiScreen g, char c) throws IOException {
        key(g, c, Keyboard.getKeyIndex(String.valueOf(c).toUpperCase(java.util.Locale.ROOT)));
    }

    private Plan type(Bot bot, Args a) {
        String text = a.text("text");
        boolean clear = a.flag("clear", true);
        boolean enter = a.flag("enter", false);
        return act(bot, s -> {
            if (clear) {
                draw(s.gui, -1000, -1000);
                int most = 0;
                for (GuiTextField f : Drawn.fields) if (f.func_146206_l()) most = Math.max(most, f.func_146179_b().length());
                Drawn.stop();
                press(s.gui, "end");
                for (int i = 0; i < most; i++) press(s.gui, "backspace");
            }
            for (char c : text.toCharArray()) letter(s.gui, c);
            if (enter) press(s.gui, "enter");
        });
    }

    /** What the mods draw over the game, for what the player looks at now. */
    private JsonObject hud(Bot bot) {
        EntityPlayerMP p = bot.player();
        if (p.field_71070_bA != p.field_71069_bz || shown.containsKey(id(bot))) throw new Refused("a window is open");
        Vec3d eyes = p.func_174824_e(1);
        RayTraceResult sees = p.field_70170_p.func_147447_a(eyes, eyes.func_178787_e(p.func_70676_i(1).func_186678_a(Hands.reach(p))), false, false, true);
        JsonArray mods = new JsonArray();
        List<String> problems = new ArrayList<>();
        for (ModContainer mod : Displays.mods()) {
            Screen s = new Screen();
            s.mod = mod;
            try {
                JsonObject o = client(bot, s, () -> {
                    ClientStart.prepare(mod);
                    ClientSide.of(p).field_71476_x = sees;
                    return Displays.of(mod, problems);
                });
                if (o != null) mods.add(o);
            } catch (Broken e) {
                problems.add(mod.getModId() + ": " + e.getMessage());
            }
        }
        JsonObject o = new JsonObject();
        if (sees != null && sees.func_178782_a() != null && "BLOCK".equals(String.valueOf(sees.field_72313_a))) o.add("looks_at", Look.pos(sees.func_178782_a()));
        o.add("mods", mods);
        if (!problems.isEmpty()) System.out.println("[modbench] hud: " + problems);
        return o;
    }

    private List<ModKeys.Key> keys;

    private List<ModKeys.Key> keys(Bot bot) {
        if (keys != null) return keys;
        List<ModKeys.Key> all = new ArrayList<>();
        for (ModContainer mod : ModKeys.mods()) {
            Screen s = new Screen();
            s.mod = mod;
            try {
                all.addAll(client(bot, s, () -> ModKeys.of(mod)));
            } catch (Broken e) {
                System.out.println("[modbench] no keys of " + mod.getModId() + ": " + e.getMessage());
            }
        }
        return keys = all;
    }

    /** Press a key of a mod. It can open a screen or a window. */
    private Plan key(Bot bot, Args a) {
        String name = a.text("key");
        String mod = a.text("mod", "");
        List<ModKeys.Key> found = new ArrayList<>();
        for (ModKeys.Key k : keys(bot)) if (k.name.equalsIgnoreCase(name) && (mod.isEmpty() || k.mod.getModId().equals(mod))) found.add(k);
        if (found.size() != 1) throw new Refused((found.isEmpty() ? "no mod has the key " : "more than one mod has the key ") + name + "; mod_keys() lists them");
        return new Plan().run(() -> {
            Screen s = new Screen();
            s.mod = found.get(0).mod;
            client(bot, s, () -> {
                ClientStart.prepare(s.mod);
                ModKeys.press(found.get(0), bot.player());
                return null;
            });
            if (s.gui != null) shown.put(id(bot), s);
        }).ticks(2).end(o -> {
            if (shown.containsKey(id(bot)) || bot.player().field_71070_bA != bot.player().field_71069_bz) after(bot, o);
        });
    }

    /** What only the client does for a right click: open a book, or a screen that the server does not know. The item itself stays as it is. */
    private Plan use(Bot bot, Args a) {
        EntityPlayerMP p = bot.player();
        BlockPos pos = a.has("x") ? new BlockPos(a.integer("x"), a.integer("y"), a.integer("z")) : null;
        if (pos != null && p.func_174831_c(pos) > 36) throw new Refused("that block is out of reach");
        return new Plan().run(() -> {
            bot.closeWindow();
            Screen s = new Screen();
            open(bot, s, pos);
            if (s.gui == null) throw new Refused("no screen opens");
            shown.put(id(bot), s);
        }).ticks(2).end(o -> after(bot, o));
    }

    /** All pages of the book in the hand. */
    private Plan read(Bot bot) {
        Screen s = new Screen();
        JsonObject[] pages = new JsonObject[1];
        return new Plan().run(() -> {
            bot.closeWindow();
            pages[0] = book(bot, s);
        }).ticks(2).end(o -> pages[0].entrySet().forEach(e -> o.add(e.getKey(), e.getValue())));
    }

    private JsonObject book(Bot bot, Screen s) {
        Runnable back = ClientStart.atTheTitle(Proxies.mod(Items.id(bot.player().func_184614_ca()).split(":")[0]));
        try {
            open(bot, s, null);
            if (s.gui == null || s.window != null) throw new Refused("no book opens; hold one");
            s.quiet = true;
            return pages(bot, s);
        } finally {
            back.run();
        }
    }

    private JsonObject pages(Bot bot, Screen s) {
        Reader reader = new Reader(new Reader.Hand() {
            @Override
            public void click(GuiScreen g, int x, int y, int button) throws IOException {
                Screens.click(g, x, y, button);
            }

            @Override
            public void draw(GuiScreen g) {
                Screens.draw(g, -1000, -1000);
            }
        }, s.gui);
        long end = System.currentTimeMillis() + LONGEST_BOOK;
        while (!reader.done() && System.currentTimeMillis() < end) {
            client(bot, s, () -> {
                reader.read(5000);
                Drawn.stop();
                return null;
            });
        }
        return reader.result();
    }

    private void open(Bot bot, Screen s, BlockPos pos) {
        EntityPlayerMP p = bot.player();
        int hand = p.field_71071_by.field_70461_c;
        ItemStack held = p.func_184614_ca();
        IBlockState state = pos == null ? null : p.field_70170_p.func_180495_p(pos);
        String id = pos == null ? Items.id(held) : String.valueOf(state.func_177230_c().getRegistryName());
        s.mod = Proxies.mod(id.split(":")[0]);
        try {
            p.field_71071_by.field_70462_a.set(hand, held.func_77946_l());
            client(bot, s, () -> {
                ClientStart.prepare(s.mod);
                if (pos == null && ClientStart.opened(p.func_184614_ca(), p)) return null;
                if (pos != null) state.func_177230_c().func_180639_a(p.field_70170_p, pos, state, p, EnumHand.MAIN_HAND, EnumFacing.UP, 0.5f, 1, 0.5f);
                else p.func_184614_ca().func_77957_a(p.field_70170_p, p, EnumHand.MAIN_HAND);
                return null;
            });
        } finally {
            p.field_71071_by.field_70462_a.set(hand, held);
        }
    }

    // --- For the tests ---

    private JsonObject use(Bot bot, String id) {
        EntityPlayerMP p = bot.player();
        JsonObject o = new JsonObject();
        String[] n = id.split(":");
        try {
            p.field_71071_by.field_70462_a.set(p.field_71071_by.field_70461_c, Items.create(n[0] + ":" + n[1], Integer.parseInt(n[2]), 1));
            p.func_184614_ca().func_77957_a(p.field_70170_p, p, EnumHand.MAIN_HAND);
            Screen s = new Screen();
            if (p.field_71070_bA != p.field_71069_bz) {
                o.addProperty("window", p.field_71070_bA.getClass().getName());
                s = current(bot);
            } else {
                s.mod = Proxies.mod(n[0]);
                p.field_71071_by.field_70462_a.set(p.field_71071_by.field_70461_c, Items.create(n[0] + ":" + n[1], Integer.parseInt(n[2]), 1));
                open(bot, s, null);
            }
            if (s.gui != null) look(bot, s, true).entrySet().forEach(x -> o.add(x.getKey(), x.getValue()));
        } catch (Broken x) {
            o.addProperty("broken", x.getMessage());
        } catch (Refused x) {
            o.addProperty("refused", x.getMessage());
        } catch (RuntimeException | LinkageError x) {
            x.printStackTrace();
            o.addProperty("error", x.toString());
        }
        shown.remove(id(bot));
        bot.closeWindow();
        p.field_71071_by.field_70462_a.set(p.field_71071_by.field_70461_c, ItemStack.field_190927_a);
        return o;
    }

    /**
     * {"blocks": ["mod:name:meta"], "x", "y", "z"}: put each block there, open it with an empty hand and look at its screen.
     * {"items": ["mod:name:meta"]}: use each item in the air and look at its screen.
     * {"read": true}: read the book in the hand.
     */
    @Override
    public JsonObject admin(String verb, Bot bot, JsonObject args) {
        if (!verb.equals("campaign_screens")) return null;
        EntityPlayerMP p = bot.player();
        World w = p.field_70170_p;
        JsonObject out = new JsonObject();
        if (args.has("read")) {
            return book(bot, new Screen());
        }
        if (args.has("items")) {
            args.getAsJsonArray("items").forEach(e -> out.add(e.getAsString(), use(bot, e.getAsString())));
            return out;
        }
        BlockPos pos = new BlockPos(args.get("x").getAsInt(), args.get("y").getAsInt(), args.get("z").getAsInt());
        args.getAsJsonArray("blocks").forEach(e -> {
            JsonObject o = new JsonObject();
            out.add(e.getAsString(), o);
            try {
                String[] n = e.getAsString().split(":");
                ItemStack item = Items.create(n[0] + ":" + n[1], Integer.parseInt(n[2]), 1);
                net.minecraft.block.Block block = net.minecraft.block.Block.func_149634_a(item.func_77973_b());
                IBlockState state = block.getStateForPlacement(w, pos, EnumFacing.UP, 0.5f, 0, 0.5f, item.func_77960_j(), p, EnumHand.MAIN_HAND);
                w.func_180501_a(pos, state, 3);
                block.func_180633_a(w, pos, state, p, item);
                w.func_180495_p(pos).func_177230_c().func_180639_a(w, pos, w.func_180495_p(pos), p, EnumHand.MAIN_HAND, EnumFacing.UP, 0.5f, 1, 0.5f);
                if (p.field_71070_bA != p.field_71069_bz) {
                    o.addProperty("window", p.field_71070_bA.getClass().getName());
                    p.field_71070_bA.func_75142_b();
                    Opened from = opened.get(id(bot));
                    if (from != null && from.window == p.field_71070_bA.field_75152_c && !channels.get(id(bot)).isEmpty()) o.addProperty("channels", String.valueOf(channels.get(id(bot))));
                    long start = System.nanoTime();
                    JsonObject look = look(bot, current(bot), true);
                    o.addProperty("ms", (System.nanoTime() - start) / 1000000);
                    look.entrySet().forEach(x -> o.add(x.getKey(), x.getValue()));
                }
            } catch (Broken x) {
                o.addProperty("broken", x.getMessage());
            } catch (Refused x) {
                o.addProperty("refused", x.getMessage());
            } catch (RuntimeException | LinkageError x) {
                x.printStackTrace();
                o.addProperty("error", x.toString());
            }
            try {
                bot.closeWindow();
                shown.remove(id(bot));
                w.func_175713_t(pos);
                w.func_175698_g(pos);
            } catch (RuntimeException | LinkageError x) {
                o.addProperty("error_at_the_end", x.toString());
            }
        });
        return out;
    }
}
