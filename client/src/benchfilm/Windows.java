package benchfilm;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import io.netty.buffer.Unpooled;
import java.io.BufferedInputStream;
import java.io.DataInputStream;
import java.io.EOFException;
import java.io.File;
import java.io.IOException;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.function.Consumer;
import java.util.zip.ZipFile;
import net.minecraft.block.state.IBlockState;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Gui;
import net.minecraft.client.gui.GuiScreen;
import net.minecraft.client.gui.ScaledResolution;
import net.minecraft.client.gui.inventory.GuiContainer;
import net.minecraft.client.gui.inventory.GuiInventory;
import net.minecraft.client.renderer.GlStateManager;
import net.minecraft.client.renderer.RenderHelper;
import net.minecraft.entity.player.EntityPlayer;
import net.minecraft.entity.player.InventoryPlayer;
import net.minecraft.inventory.Container;
import net.minecraft.inventory.Slot;
import net.minecraft.item.ItemStack;
import net.minecraft.network.PacketBuffer;
import net.minecraft.network.play.server.SPacketOpenWindow;
import net.minecraft.network.play.server.SPacketSetSlot;
import net.minecraft.network.play.server.SPacketWindowItems;
import net.minecraft.network.play.server.SPacketWindowProperty;
import net.minecraft.util.EnumFacing;
import net.minecraft.util.EnumHand;
import net.minecraft.util.ResourceLocation;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.RayTraceResult;
import net.minecraft.util.math.Vec3d;
import net.minecraft.util.text.TextFormatting;
import net.minecraftforge.client.ForgeHooksClient;
import net.minecraftforge.client.event.GuiOpenEvent;
import net.minecraftforge.common.MinecraftForge;
import net.minecraftforge.fml.common.Loader;
import net.minecraftforge.fml.common.ModContainer;
import net.minecraftforge.fml.common.eventhandler.EventPriority;
import net.minecraftforge.fml.common.eventhandler.SubscribeEvent;
import net.minecraftforge.fml.common.network.ByteBufUtils;
import net.minecraftforge.fml.common.network.NetworkRegistry;

/**
 * The windows of the recorded player, his hotbar, health and food, drawn over the picture.
 *
 * The Replay Mod drops the packets for these. They are read from the file here and given to the game's own windows, which belong to
 * the camera: the camera's inventory holds what the player's inventory held. Everything else that a window of a mod shows comes from
 * the tile entities, which the Replay Mod keeps up to date.
 *
 * With notes (Notes.java) for a page, that page shows the hotbar, health and food, and the picture only has them behind a window.
 *
 * When a window is on the screen is told by the job: [[from ms, to ms, "own" or "block"], ...] of the recording. The job also has what the
 * player did inside: clicks, letters, the wheel. They are done again here, on the same screen of the mod, because what a screen keeps for
 * itself (an open tab, the page of a book, a text in a field) is in no packet.
 */
class Windows {
    private static final ResourceLocation WIDGETS = new ResourceLocation("textures/gui/widgets.png");
    private static final ResourceLocation ICONS = new ResourceLocation("textures/gui/icons.png");
    private static final int CLOSE = 0x12, OPEN = 0x13, ITEMS = 0x14, FIELD = 0x15, SLOT = 0x16, MESSAGE = 0x18, HELD = 0x3a, LEVEL = 0x40, HEALTH = 0x41;

    private static final class Event {
        final int ms;
        final int id;
        final byte[] data;

        Event(int ms, int id, byte[] data) {
            this.ms = ms;
            this.id = id;
            this.data = data;
        }
    }

    private final Minecraft game = Minecraft.func_71410_x();
    private final Consumer<String> say;
    private final List<Event> events = new ArrayList<>();
    private final List<Object[]> shown = new ArrayList<>();
    private final Set<String> told = new HashSet<>();
    private int next;
    private final List<JsonObject> inputs = new ArrayList<>();
    private int nextInput;
    /** The pointer is already where the next click goes, and one picture shows it there. */
    private boolean aimed;
    /** Where the pointer was last, counted from the corner of the window, and when. Null when it was not used in this window. */
    private int[] pointer;
    private int pointedAt;
    private EntityPlayer player;
    private InventoryPlayer inventory;
    private GuiScreen window;
    /** The slots of the window. A screen that opens over a window with slots may have none of its own. */
    private Container slots;
    private GuiScreen ready;
    private int[] readyFor;
    private int readyScale;
    private GuiContainer own;
    private EntityPlayer body;
    private int windowNumber;
    private int openedAt;
    private Slot touched;
    private boolean catching;
    private boolean asked;
    private GuiScreen caught;
    private GuiScreen sent;
    private float health = 20;
    private int food = 20;
    private float progress;
    private int level;
    private String title = "";

    Windows(File recording, JsonArray shown, JsonArray inputs, Consumer<String> say) throws IOException {
        this.say = say;
        inputs.forEach(each -> this.inputs.add(each.getAsJsonObject()));
        for (JsonElement each : shown) {
            JsonArray three = each.getAsJsonArray();
            this.shown.add(new Object[] {three.get(0).getAsInt(), three.get(1).getAsInt(), three.get(2).getAsString().equals("own")});
        }
        try (ZipFile zip = new ZipFile(recording);
             DataInputStream in = new DataInputStream(new BufferedInputStream(zip.getInputStream(zip.getEntry("recording.tmcpr")), 1 << 16))) {
            while (true) {
                int ms;
                try {
                    ms = in.readInt();
                } catch (EOFException e) {
                    break;
                }
                byte[] data = new byte[in.readInt()];
                in.readFully(data);
                int id = buffer(data).func_150792_a();
                if (id >= CLOSE && id <= SLOT || id == HELD || id == LEVEL || id == HEALTH || id == MESSAGE && opens(data)) {
                    events.add(new Event(ms, id, data));
                }
            }
        }
        MinecraftForge.EVENT_BUS.register(this);
        say.accept("windows: " + events.size() + " packets, " + this.shown.size() + " times on the screen, " + this.inputs.size() + " inputs");
    }

    void close() {
        MinecraftForge.EVENT_BUS.unregister(this);
    }

    private static PacketBuffer buffer(byte[] data) {
        return new PacketBuffer(Unpooled.wrappedBuffer(data));
    }

    /** Forge's message for the window of a mod: number 1 on the channel FML. */
    private static boolean opens(byte[] data) {
        PacketBuffer in = buffer(data);
        in.func_150792_a();
        return in.func_150789_c(64).equals("FML") && in.readByte() == 1;
    }

    /**
     * The game wants to show the window that was asked for: keep it here, the film is on the screen. Some mods open a window with a
     * message of their own (Mekanism's Logistical Sorter). The Replay Mod plays that message, and the window would stay for the rest of
     * the film.
     */
    @SubscribeEvent(priority = EventPriority.LOWEST)
    public void caught(GuiOpenEvent event) {
        GuiScreen gui = event.getGui();
        if (catching) {
            asked = true;
            caught = gui;
            event.setCanceled(true);
        } else if (gui != null && game.field_71441_e != null && !gui.getClass().getName().matches("(net\\.minecraft|com\\.replaymod)\\..*")) {
            sent = gui;
            event.setCanceled(true);
        }
    }

    private void complain(String what, Throwable e) {
        if (told.add(what + e)) {
            say.accept("window problem: " + what + ": " + e + (e.getStackTrace().length > 0 ? " at " + e.getStackTrace()[0] : ""));
        }
    }

    /** Bring the slots and windows to this moment of the recording. */
    private void play(int ms) {
        EntityPlayer now = game.field_71439_g;
        if (now != player) {
            InventoryPlayer fresh = (InventoryPlayer) now.field_71069_bz.field_75151_b.get(36).field_75224_c;
            if (inventory != null) {
                fresh.func_70455_b(inventory);
            }
            player = now;
            inventory = fresh;
            window = null;
            slots = null;
            own = null;
        }
        while (true) {
            int packet = next < events.size() ? events.get(next).ms : Integer.MAX_VALUE;
            int input = nextInput < inputs.size() ? ms(inputs.get(nextInput)) : Integer.MAX_VALUE;
            if (Math.min(packet, input) > ms) {
                break;
            }
            if (input <= packet) {  // the packets of the same moment are the answer to it
                JsonObject what = inputs.get(nextInput);
                if (!aimed && window != null && what.has("at") && ms - input < 1000) {
                    aimed = true;
                    return;
                }
                aimed = false;
                nextInput++;
                try {
                    again(what, ms);
                } catch (Throwable e) {
                    complain(what.get("verb").getAsString() + " in " + (window == null ? "nothing" : window.getClass().getName()), e.getCause() == null ? e : e.getCause());
                }
                continue;
            }
            Event event = events.get(next++);
            try {
                handle(event);
            } catch (Throwable e) {
                complain("packet " + event.id, e);
            }
        }
        if (sent != null) {
            GuiScreen gui = sent;
            sent = null;
            openedAt = ms;
            String name = gui.getClass().getSimpleName().replaceFirst("^Gui", "").replaceAll("(?<=[a-z])(?=[A-Z])", " ");
            opened(gui, -3, name);
            title = name;
        }
    }

    private static int ms(JsonObject input) {
        return input.get("ms").getAsInt();
    }

    private static int number(JsonObject of, String name) {
        return of.has(name) ? of.get(name).getAsInt() : 0;
    }

    private static boolean flag(JsonObject of, String name, boolean otherwise) {
        return of.has(name) ? of.get(name).getAsBoolean() : otherwise;
    }

    /** Do on the screen what the player did there. */
    private void again(JsonObject what, int ms) throws Exception {
        String verb = what.get("verb").getAsString();
        boolean use = verb.equals("gui_use");
        GuiScreen gui = window;
        if (gui == null && !use) {
            return;
        }
        int scale = game.field_71474_y.field_74335_Z;
        GuiScreen before = game.field_71462_r;
        catching = true;
        asked = false;
        caught = null;
        try {
            if (use) {
                openedAt = ms;
                use(what);
            } else {
                game.field_71462_r = gui;
                game.field_71474_y.field_74335_Z = scale();
                fit(gui);
                if (what.has("at")) {
                    pointer = place(what.getAsJsonArray("at"));
                    pointedAt = ms;
                }
                input(gui, verb, what);
            }
        } finally {
            catching = false;
            game.field_71462_r = before;
            game.field_71474_y.field_74335_Z = scale;
        }
        if (asked && caught == null) {
            shut();
        } else if (asked) {
            Container under = use ? null : slots;
            int number = use ? -3 : windowNumber;
            int[] at = pointer;
            String name = title;
            opened(caught, number, caught.getClass().getSimpleName());
            if (slots == null && under != null) {
                slots = under;
                player.field_71070_bA = under;
            }
            pointer = use ? null : at;
            title = use ? body == null ? "" : body.func_184614_ca().func_82833_r() : name;
        } else if (use) {
            complain("gui_use", new IllegalStateException("no screen came up"));
        }
    }

    private static int[] place(JsonArray at) {
        return new int[] {at.get(0).getAsInt(), at.get(1).getAsInt()};
    }

    /** The recording counts from the corner of a window with slots, and in the middle of a screen of 640 x 480 for all others. */
    private static int[] on(GuiScreen gui, int[] at) {
        if (gui instanceof GuiContainer) {
            return new int[] {((GuiContainer) gui).getGuiLeft() + at[0], ((GuiContainer) gui).getGuiTop() + at[1]};
        }
        return new int[] {gui.field_146294_l / 2 + at[0] - 320, gui.field_146295_m / 2 + at[1] - 240};
    }

    private void input(GuiScreen gui, String verb, JsonObject what) throws Exception {
        int[] at = what.has("at") ? on(gui, pointer) : null;
        if (verb.equals("gui_click")) {
            boolean shift = flag(what, "shift", false);
            boolean ctrl = flag(what, "ctrl", false);
            Fingers.hold(42, shift);
            Fingers.hold(29, ctrl);
            try {
                Fingers.click(gui, at[0], at[1], number(what, "button"));
            } finally {
                Fingers.hold(42, false);
                Fingers.hold(29, false);
            }
        } else if (verb.equals("gui_scroll")) {
            Fingers.scroll(gui, at[0], at[1], number(what, "steps"));
        } else if (verb.equals("gui_drag")) {
            pointer = new int[] {number(what, "to_x"), number(what, "to_y")};
            int[] to = on(gui, pointer);
            Fingers.drag(gui, at[0], at[1], to[0], to[1]);
        } else if (verb.equals("gui_draw")) {
            Fingers.hold(42, true);
            try {
                for (JsonElement each : what.getAsJsonArray("lines")) {
                    JsonArray n = each.getAsJsonArray();
                    int[] from = on(gui, place(n));
                    int[] to = on(gui, new int[] {n.get(2).getAsInt(), n.get(3).getAsInt()});
                    Fingers.drag(gui, from[0], from[1], to[0], to[1]);
                }
            } finally {
                Fingers.hold(42, false);
            }
        } else if (verb.equals("gui_key")) {
            Fingers.key(gui, what.get("key").getAsString());
        } else if (verb.equals("gui_type")) {
            if (flag(what, "clear", true)) {
                Fingers.key(gui, "end");
                for (int i = 0; i < 100; i++) {
                    Fingers.key(gui, "backspace");
                }
            }
            for (char letter : what.get("text").getAsString().toCharArray()) {
                Fingers.key(gui, String.valueOf(letter));
            }
            if (flag(what, "enter", false)) {
                Fingers.key(gui, "enter");
            }
        }
    }

    /** A right click that opens a screen on the client alone: books and tablets, or a block that he clicks with them. */
    private void use(JsonObject what) {
        int hand = inventory.field_70461_c;
        ItemStack before = inventory.field_70462_a.get(hand);
        ItemStack held = body == null ? before : body.func_184614_ca();
        inventory.field_70462_a.set(hand, held.func_77946_l());
        try {
            if (what.has("x")) {
                BlockPos at = new BlockPos(number(what, "x"), number(what, "y"), number(what, "z"));
                IBlockState block = game.field_71441_e.func_180495_p(at);
                block.func_177230_c().func_180639_a(game.field_71441_e, at, block, player, EnumHand.MAIN_HAND, EnumFacing.UP, 0.5F, 1, 0.5F);
            } else {
                player.func_184614_ca().func_77957_a(game.field_71441_e, player, EnumHand.MAIN_HAND);
            }
        } finally {
            inventory.field_70462_a.set(hand, before);
        }
    }

    private void handle(Event event) throws IOException {
        PacketBuffer in = buffer(event.data);
        in.func_150792_a();
        if (event.id == OPEN || event.id == MESSAGE) {
            openedAt = event.ms;
            shut();  // also when the new one cannot be shown: the old one is gone
        }
        if (event.id == OPEN) {
            SPacketOpenWindow packet = new SPacketOpenWindow();
            packet.func_148837_a(in);
            catching = true;
            caught = null;
            try {
                game.func_147114_u().func_147265_a(packet);
            } finally {
                catching = false;
            }
            opened(caught, packet.func_148901_c(), packet.func_148902_e());
            title = packet.func_179840_c().func_150260_c();
        } else if (event.id == MESSAGE) {
            in.func_150789_c(64);
            in.readByte();
            int number = in.readInt();
            String mod = ByteBufUtils.readUTF8String(in);
            int which = in.readInt();
            ModContainer container = Loader.instance().getIndexedModList().get(mod);
            BlockPos at = new BlockPos(in.readInt(), in.readInt(), in.readInt());
            Object gui = NetworkRegistry.INSTANCE.getLocalGuiContainer(container, player, which, game.field_71441_e, at.func_177958_n(), at.func_177956_o(), at.func_177952_p());
            opened(gui, number, mod + " " + which);
            title = name(at, container.getName());
        } else if (event.id == CLOSE) {
            shut();
        } else if (event.id == ITEMS) {
            SPacketWindowItems packet = new SPacketWindowItems();
            packet.func_148837_a(in);
            Container to = container(packet.func_148911_c());
            if (to != null) {
                List<ItemStack> items = packet.func_148910_d();
                for (int i = 0; i < items.size() && i < to.field_75151_b.size(); i++) {
                    to.func_75141_a(i, items.get(i));
                }
            }
        } else if (event.id == SLOT) {
            SPacketSetSlot packet = new SPacketSetSlot();
            packet.func_148837_a(in);
            int slot = packet.func_149173_d();
            if (packet.func_149175_c() == -1) {
                inventory.func_70437_b(packet.func_149174_e());
            } else if (packet.func_149175_c() == -2) {
                inventory.func_70299_a(slot, packet.func_149174_e());
            } else {
                Container to = container(packet.func_149175_c());
                if (to != null && slot >= 0 && slot < to.field_75151_b.size()) {
                    boolean same = ItemStack.func_77989_b(to.field_75151_b.get(slot).func_75211_c(), packet.func_149174_e());
                    to.func_75141_a(slot, packet.func_149174_e());
                    // a new window gets all its slots, twice; only a change after that is something he did
                    if (!same && (to != player.field_71069_bz || window == null) && event.ms > openedAt) {
                        touched = to.field_75151_b.get(slot);
                    }
                }
            }
        } else if (event.id == FIELD) {
            SPacketWindowProperty packet = new SPacketWindowProperty();
            packet.func_148837_a(in);
            Container to = container(packet.func_149182_c());
            if (to != null) {
                to.func_75137_b(packet.func_149181_d(), packet.func_149180_e());
            }
        } else if (event.id == HELD) {
            inventory.field_70461_c = Math.max(0, Math.min(8, in.readByte()));
        } else if (event.id == LEVEL) {
            progress = in.readFloat();
            level = in.func_150792_a();
        } else if (event.id == HEALTH) {
            health = in.readFloat();
            food = in.func_150792_a();
        }
    }

    /** What the block at this place is called. */
    private String name(BlockPos at, String otherwise) {
        try {
            IBlockState block = game.field_71441_e.func_180495_p(at);
            ItemStack item = block.func_177230_c().getPickBlock(block, new RayTraceResult(new Vec3d(at), EnumFacing.UP, at), game.field_71441_e, at, player);
            if (!item.func_190926_b()) {
                return item.func_82833_r();
            }
        } catch (Throwable e) {
            complain("name of a block", e);
        }
        return otherwise;
    }

    private Container container(int number) {
        return number == 0 ? player.field_71069_bz : window != null && number == windowNumber ? slots : null;
    }

    private void opened(Object gui, int number, String name) {
        shut();
        if (!(gui instanceof GuiScreen)) {
            complain(name, new IllegalStateException("no window but " + (gui == null ? "nothing" : gui.getClass().getName())));
            return;
        }
        window = (GuiScreen) gui;
        windowNumber = number;
        if (gui instanceof GuiContainer) {
            slots = ((GuiContainer) gui).field_147002_h;
            slots.field_75152_c = number;
            player.field_71070_bA = slots;
        }
        if (told.add(name)) {
            say.accept("window " + name + " " + gui.getClass().getName());
        }
    }

    private void shut() {
        window = null;
        slots = null;
        pointer = null;
        touched = null;
        player.field_71069_bz.field_75152_c = 0;
        player.field_71070_bA = player.field_71069_bz;
    }

    /** Draw what the player has on his screen at this moment. The picture of the world is finished. */
    void draw(int ms, float part, EntityPlayer body, Notes notes) {
        this.body = body;
        // While the film shows his own view, the camera has the inventory that others see of him.
        InventoryPlayer lent = game.field_71439_g.field_71071_by;
        try {
            game.field_71439_g.field_71071_by = (InventoryPlayer) game.field_71439_g.field_71069_bz.field_75151_b.get(36).field_75224_c;
            play(ms);
            over(ms, part, notes);
        } finally {
            game.field_71439_g.field_71071_by = lent;
        }
    }

    /**
     * The chosen slot of the hotbar. The game never tells a player what he chose himself, so it is the slot with the item that others see
     * in his hand.
     */
    private void hand() {
        ItemStack seen = body.func_184614_ca();
        int best = -1;
        int points = 0;
        for (int i = 0; i < 9; i++) {
            ItemStack here = inventory.field_70462_a.get(i);
            if (here.func_77973_b() != seen.func_77973_b()) {
                continue;
            }
            int now = 1 + (here.func_77960_j() == seen.func_77960_j() ? 4 : 0) + (here.func_190916_E() == seen.func_190916_E() ? 2 : 0)
                + (i == inventory.field_70461_c ? 1 : 0);
            if (now > points) {
                points = now;
                best = i;
            }
        }
        if (best >= 0) {
            inventory.field_70461_c = best;
        }
    }

    private void over(int ms, float part, Notes notes) {
        if (body != null) {
            hand();
        }
        int scale = game.field_71474_y.field_74335_Z;
        GuiScreen before = game.field_71462_r;
        GuiScreen gui = null;
        int until = 0;
        for (Object[] each : shown) {
            if ((int) each[0] <= ms && ms < (int) each[1]) {
                gui = (boolean) each[2] ? own() : window;
                until = (int) each[1];
            }
        }
        if (notes != null) {
            notes.look(player, inventory, health, food, level, progress, gui == null ? null : gui == own ? "Inventory" : TextFormatting.func_110646_a(title));
            if (gui == null) {
                return;
            }
        }
        try {
            game.field_71474_y.field_74335_Z = scale();
            GlStateManager.func_179094_E();
            game.field_71460_t.func_78478_c();
            plain();
            bar(new ScaledResolution(game), body);
            if (gui != null) {
                show(gui, part, ms, until);
            }
        } catch (Throwable e) {
            complain(gui == null ? "hotbar" : gui.getClass().getName(), e);
        } finally {
            game.field_71462_r = before;
            game.field_71474_y.field_74335_Z = scale;
            GlStateManager.func_179121_F();
            plain();
        }
    }

    private GuiContainer own() {
        if (own == null) {
            own = new GuiInventory(player) {
                @Override
                protected void func_146976_a(float part, int x, int y) {
                    GlStateManager.func_179131_c(1, 1, 1, 1);
                    field_146297_k.func_110434_K().func_110577_a(field_147001_a);
                    func_73729_b(field_147003_i, field_147009_r, 0, 0, field_146999_f, field_147000_g);
                    if (body != null) {  // the game would draw its own player, which is the camera
                        func_147046_a(field_147003_i + 51, field_147009_r + 75, 30, 20, 10, body);
                    }
                }
            };
        }
        return own;
    }

    private int scale() {
        return Math.max(2, game.field_71440_d / 225);
    }

    /** Give the screen its size, once: with every new size it forgets its open tabs and the texts in its fields. */
    private void fit(GuiScreen gui) {
        int wanted = game.field_71474_y.field_74335_Z;
        int[] now = {wanted, game.field_71443_c, game.field_71440_d};
        if (gui == ready && java.util.Arrays.equals(now, readyFor)) {
            game.field_71474_y.field_74335_Z = readyScale;
        } else {
            ScaledResolution size = new ScaledResolution(game);
            gui.func_146280_a(game, size.func_78326_a(), size.func_78328_b());
            while (gui instanceof GuiContainer && game.field_71474_y.field_74335_Z > 1
                   && (((GuiContainer) gui).getYSize() > size.func_78328_b() - 2 || ((GuiContainer) gui).getXSize() > size.func_78326_a() - 4)) {
                game.field_71474_y.field_74335_Z--;
                size = new ScaledResolution(game);
                gui.func_146280_a(game, size.func_78326_a(), size.func_78328_b());
            }
            ready = gui;
            readyFor = now;
            readyScale = game.field_71474_y.field_74335_Z;
        }
        if (readyScale != wanted) {
            game.field_71460_t.func_78478_c();
        }
    }

    /** Where the pointer is now on its way to the next click, or null when he does not use it in this window. */
    private int[] pointer(GuiScreen gui, int ms, int until) {
        if (gui != window) {
            return null;
        }
        JsonObject next = nextInput < inputs.size() ? inputs.get(nextInput) : null;
        boolean more = next != null && next.has("at") && ms(next) <= until;
        if (!more) {
            return pointer == null ? null : on(gui, pointer);
        }
        int[] to = on(gui, place(next.getAsJsonArray("at")));
        int[] from = pointer == null ? new int[] {gui.field_146294_l / 2, gui.field_146295_m * 3 / 4} : on(gui, pointer);
        int start = pointer == null ? openedAt : pointedAt;
        double way = aimed || ms(next) <= start ? 1 : Math.max(0, Math.min(1, (ms - start) / (0.7 * (ms(next) - start))));
        way = way * way * (3 - 2 * way);
        return new int[] {(int) Math.round(from[0] + (to[0] - from[0]) * way), (int) Math.round(from[1] + (to[1] - from[1]) * way)};
    }

    private void show(GuiScreen gui, float part, int ms, int until) {
        game.field_71462_r = gui;
        fit(gui);
        if (gui == window && slots != null) {
            player.field_71070_bA = slots;
        }
        gui.func_73876_c();
        int x = -1000;
        int y = -1000;
        int[] at = pointer(gui, ms, until);
        if (at != null) {
            x = at[0];
            y = at[1];
        } else if (touched != null && gui instanceof GuiContainer && ((GuiContainer) gui).field_147002_h.field_75151_b.contains(touched)) {
            x = ((GuiContainer) gui).getGuiLeft() + touched.field_75223_e + 8;
            y = ((GuiContainer) gui).getGuiTop() + touched.field_75221_f + 8;
        }
        GlStateManager.func_179126_j();
        ForgeHooksClient.drawScreen(gui, x, y, part);
        if (at != null) {
            plain();
            GlStateManager.func_179097_i();
            for (int i = 0; i < 11; i++) {  // an arrow, black with a white inside
                int wide = i < 8 ? i + 1 : 11 - i;
                Gui.func_73734_a(x, y + i, x + wide, y + i + 1, 0xFF000000);
                if (i > 1 && wide > 2) {
                    Gui.func_73734_a(x + 1, y + i, x + wide - 1, y + i + 1, 0xFFFFFFFF);
                }
            }
            GlStateManager.func_179126_j();
        }
    }

    static void plain() {
        GlStateManager.func_179138_g(net.minecraft.client.renderer.OpenGlHelper.field_77476_b);
        GlStateManager.func_179090_x();
        GlStateManager.func_179138_g(net.minecraft.client.renderer.OpenGlHelper.field_77478_a);
        GlStateManager.func_179098_w();
        RenderHelper.func_74518_a();
        GlStateManager.func_179140_f();
        GlStateManager.func_179106_n();
        GlStateManager.func_179131_c(1, 1, 1, 1);
        GlStateManager.func_179141_d();
        GlStateManager.func_179147_l();
        GlStateManager.func_179120_a(770, 771, 1, 0);
    }

    private void bar(ScaledResolution size, EntityPlayer body) {
        Gui gui = new Gui();
        int middle = size.func_78326_a() / 2;
        int bottom = size.func_78328_b();
        GlStateManager.func_179097_i();
        game.func_110434_K().func_110577_a(WIDGETS);
        gui.func_73729_b(middle - 91, bottom - 22, 0, 0, 182, 22);
        gui.func_73729_b(middle - 92 + inventory.field_70461_c * 20, bottom - 23, 0, 22, 24, 22);
        game.func_110434_K().func_110577_a(ICONS);
        gui.func_73729_b(middle - 91, bottom - 29, 0, 64, 182, 5);
        gui.func_73729_b(middle - 91, bottom - 29, 0, 69, (int) (progress * 183), 5);
        int most = body == null ? 20 : Math.min(40, Math.round(body.func_110138_aP()));
        for (int i = 0; i < (most + 1) / 2; i++) {
            int x = middle - 91 + i % 10 * 8;
            int y = bottom - 39 - i / 10 * 10;
            gui.func_73729_b(x, y, 16, 0, 9, 9);
            half(gui, x, y, 52, 0, health - 2 * i);
        }
        for (int i = 0; i < 10; i++) {
            int x = middle + 82 - i * 8;
            gui.func_73729_b(x, bottom - 39, 16, 27, 9, 9);
            half(gui, x, bottom - 39, 52, 27, food - 2 * i);
        }
        if (level > 0) {
            String text = String.valueOf(level);
            int x = middle - game.field_71466_p.func_78256_a(text) / 2;
            game.field_71466_p.func_175065_a(text, x, bottom - 35, 0x80FF20, true);
        }
        GlStateManager.func_179126_j();
        RenderHelper.func_74520_c();
        for (int i = 0; i < 9; i++) {
            ItemStack item = inventory.field_70462_a.get(i);
            game.func_175599_af().func_180450_b(item, middle - 88 + i * 20, bottom - 19);
            game.func_175599_af().func_175030_a(game.field_71466_p, item, middle - 88 + i * 20, bottom - 19);
        }
        plain();
    }

    private static void half(Gui gui, int x, int y, int u, int v, float left) {
        if (left > 0) {
            gui.func_73729_b(x, y, left > 1 ? u : u + 9, v, 9, 9);
        }
    }
}
