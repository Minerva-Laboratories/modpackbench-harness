package modbench.play;

import com.google.common.collect.BiMap;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import io.netty.buffer.ByteBuf;
import io.netty.buffer.Unpooled;
import java.io.File;
import java.io.IOException;
import java.lang.reflect.Constructor;
import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;
import modbench.ModBench;
import net.minecraft.entity.Entity;
import net.minecraft.entity.EntityLivingBase;
import net.minecraft.entity.EntityTrackerEntry;
import net.minecraft.entity.player.EntityPlayer;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.inventory.Container;
import net.minecraft.inventory.EntityEquipmentSlot;
import net.minecraft.item.ItemStack;
import net.minecraft.network.EnumConnectionState;
import net.minecraft.network.EnumPacketDirection;
import net.minecraft.network.Packet;
import net.minecraft.network.PacketBuffer;
import net.minecraft.network.play.server.*;
import net.minecraft.potion.PotionEffect;
import net.minecraft.scoreboard.ScoreObjective;
import net.minecraft.scoreboard.ScorePlayerTeam;
import net.minecraft.scoreboard.ServerScoreboard;
import net.minecraft.server.management.PlayerChunkMap;
import net.minecraft.util.DamageSource;
import net.minecraft.util.IntHashMap;
import net.minecraft.util.ResourceLocation;
import net.minecraft.util.SoundCategory;
import net.minecraft.util.SoundEvent;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.ChunkPos;
import net.minecraft.world.IWorldEventListener;
import net.minecraft.world.World;
import net.minecraft.world.WorldServer;
import net.minecraft.world.chunk.Chunk;
import net.minecraftforge.common.DimensionManager;
import net.minecraftforge.fml.common.Loader;
import net.minecraftforge.fml.common.ModContainer;
import net.minecraftforge.fml.common.network.NetworkRegistry;
import net.minecraftforge.fml.common.network.internal.FMLProxyPacket;
import net.minecraftforge.fml.relauncher.Side;
import net.minecraftforge.registries.ForgeRegistry;
import net.minecraftforge.registries.RegistryManager;

/**
 * Writes what the player's client would receive to disk, in the format of the Replay Mod. See docs/recording.md.
 * It only reads the game. A fault in here is counted and printed, and never reaches the game.
 */
final class Recorder {
    /** Keeps the settings across campaign_reload, followed by the player's name. */
    private static final String PROPERTY = "modbench.recording.";
    private static final int BATCH = 65536;
    private static final EntityEquipmentSlot[] SLOTS = EntityEquipmentSlot.values();

    private final Bot bot;
    private final Path folder;
    private final long base;
    private final int segmentTicks;
    private final int thin;
    private final int waitAfter;
    private final RecordWriter writer;

    /** A server that is told to end by a signal does not log the players out. */
    private final Thread atExit = new Thread(() -> stop("exit"), "modbench-recorder-exit");

    private int segment;
    private long segmentStart;
    private String segmentName;
    private boolean cut;
    private boolean stopped;
    private List<Packet<?>> handshake;
    private final Set<String> modsWithIds = new TreeSet<>();
    private JsonArray markers = new JsonArray();
    private final PacketBuffer out = new PacketBuffer(Unpooled.buffer(BATCH * 2));

    // The player's own body as the recording knows it. Null: it has to appear first.
    private Entity body;
    private double x;
    private double y;
    private double z;
    private byte yaw;
    private byte pitch;
    private byte head;
    private final ItemStack[] equipment = new ItemStack[SLOTS.length];
    private final List<ItemStack> shownInventory = new ArrayList<>();
    private final List<ItemStack> shownWindow = new ArrayList<>();
    private Container shownContainer;
    private ItemStack shownCursor = ItemStack.field_190927_a;
    private boolean dead;

    // The verb that is running, and since when nothing but waiting happens (-1: the agent does something).
    private JsonObject verb;
    private long waitingSince;
    private final Set<Integer> staleEntities = new LinkedHashSet<>();
    private final Map<Object, Packet<?>> latest = new LinkedHashMap<>();
    private long lastFlush;
    private final List<Packet<?>> carried = new ArrayList<>();

    private final Set<Integer> questsDone = new TreeSet<>();
    private World heard;
    private final Ears ears = new Ears();

    private long packets;
    private long bytes;
    private long thinned;
    private long errors;
    private String firstError;
    private long nanos;
    private final boolean verify;
    private long verified;
    private long randomChanges;

    // --- Control -----------------------------------------------------------------------------------------

    /** The admin verb campaign_record: {on, folder, tick_base?, segment_ticks?, thin?, wait_after?}; without "on" the state. */
    static JsonObject control(Bot bot, JsonObject a) throws IOException {
        Recorder now = bot.client.recorder;
        if (a.has("on")) {
            if (now != null) now.stop("switched off");
            System.clearProperty(PROPERTY + bot.name);
            if (a.get("on").getAsBoolean()) {
                now = new Recorder(bot, a);
                System.setProperty(PROPERTY + bot.name, a.toString());
            }
        }
        JsonObject o = now == null ? new JsonObject() : now.status();
        o.addProperty("on", bot.client.recorder != null);
        return o;
    }

    /** After campaign_reload: go on as before. */
    static void again(Bot bot) {
        String settings = System.getProperty(PROPERTY + bot.name);
        if (settings == null) return;
        try {
            new Recorder(bot, new JsonParser().parse(settings).getAsJsonObject());
        } catch (IOException | RuntimeException e) {
            // The login goes on without a recording.
            e.printStackTrace();
        }
    }

    private Recorder(Bot bot, JsonObject a) throws IOException {
        this.bot = bot;
        folder = new File(a.get("folder").getAsString()).toPath();
        if (!folder.isAbsolute()) throw new IllegalArgumentException("the folder must be an absolute path");
        Files.createDirectories(folder);
        segmentTicks = number(a, "segment_ticks", 12000);
        thin = number(a, "thin", 20);
        waitAfter = number(a, "wait_after", 100);
        verify = a.has("verify") && a.get("verify").getAsBoolean();
        base = a.has("tick_base") ? a.get("tick_base").getAsLong() : lastTick() - bot.bench.ticks();
        segment = lastSegment();
        writer = new RecordWriter(folder.resolve("index.jsonl"));
        waitingSince = bot.bench.ticks();
        quests(false);
        JsonObject line = line("recording");
        line.addProperty("player", bot.name);
        line.addProperty("segment_ticks", segmentTicks);
        line.addProperty("thin", thin);
        line.addProperty("wait_after", waitAfter);
        writer.line(line);
        // Some mods send from threads of their own. Their packets have to wait until the start is written.
        synchronized (this) {
            bot.client.recorder = this;
            guard(() -> open("start"));
        }
        Runtime.getRuntime().addShutdownHook(atExit);
    }

    private static int number(JsonObject a, String key, int normal) {
        return a.has(key) ? a.get(key).getAsInt() : normal;
    }

    private int lastSegment() throws IOException {
        int last = 0;
        try (java.nio.file.DirectoryStream<Path> files = Files.newDirectoryStream(folder, "segment-*")) {
            for (Path f : files) last = Math.max(last, Integer.parseInt(f.getFileName().toString().substring(8, 14)));
        }
        return last;
    }

    /** The tick where an earlier recording in this folder ended. */
    private long lastTick() throws IOException {
        Path index = folder.resolve("index.jsonl");
        long last = 0;
        if (!Files.exists(index)) return bot.bench.ticks();
        for (String s : Files.readAllLines(index, StandardCharsets.UTF_8)) {
            try {
                JsonObject o = new JsonParser().parse(s).getAsJsonObject();
                last = Math.max(last, o.get(o.has("end_tick") ? "end_tick" : "tick").getAsLong());
            } catch (RuntimeException e) {
                // A line that was cut off when a server died.
            }
        }
        return last > 0 ? last : bot.bench.ticks();
    }

    synchronized void stop(String reason) {
        if (stopped) return;
        guard(() -> close(reason));
        listen(null);
        stopped = true;
        bot.client.recorder = null;
        writer.finish();
        try {
            Runtime.getRuntime().removeShutdownHook(atExit);
        } catch (IllegalStateException e) {
            // This is the exit.
        }
    }

    synchronized JsonObject status() {
        JsonObject o = new JsonObject();
        o.addProperty("folder", folder.toString());
        o.addProperty("segment", segment);
        o.addProperty("tick", now());
        o.addProperty("packets", packets);
        o.addProperty("raw_bytes", bytes);
        o.addProperty("thinned", thinned);
        o.addProperty("server_ms", nanos / 1000000);
        o.addProperty("waited_for_disk_ms", writer.waitedMs());
        o.addProperty("errors", errors);
        if (verify) {
            o.addProperty("verified_calls", verified);
            o.addProperty("random_changes", randomChanges);
        }
        if (firstError != null) o.addProperty("first_error", firstError);
        if (writer.error() != null) o.addProperty("disk_error", writer.error());
        return o;
    }

    private long now() {
        return base + bot.bench.ticks();
    }

    private interface Step {
        void run() throws Exception;
    }

    /** Nothing that goes wrong here may reach the game. */
    private void guard(Step step) {
        if (stopped) return;
        long t = System.nanoTime();
        long[] random = verify ? random() : null;
        try {
            step.run();
        } catch (Throwable e) {
            if (partial >= 0) out.writerIndex(partial);
            partial = -1;
            errors++;
            if (firstError == null) firstError = e.toString();
            if (errors <= 20) e.printStackTrace();
        }
        nanos += System.nanoTime() - t;
        if (verify) {
            verified++;
            if (!java.util.Arrays.equals(random, random())) randomChanges++;
        }
    }

    /** For tests: the random numbers to come, of the world, its block ticks, the player and Math.random, and the next entity. */
    private long[] random() {
        try {
            World w = bot.world();
            Object math = ModBench.findField(Class.forName("java.lang.Math$RandomNumberGeneratorHolder"),
                    "randomNumberGenerator").get(null);
            return new long[] {seed(Bot.field(w, "field_73012_v")), (Integer) Bot.field(w, "field_73005_l"),
                seed(Bot.field(bot.player(), "field_70146_Z")), seed(math),
                ModBench.findField(Entity.class, "field_70152_a").getInt(null)};
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }

    private static long seed(Object random) {
        return ((java.util.concurrent.atomic.AtomicLong) Bot.field(random, "seed")).get();
    }

    // --- Index -------------------------------------------------------------------------------------------

    private JsonObject line(String type) {
        JsonObject o = new JsonObject();
        EntityPlayerMP p = bot.player();
        o.addProperty("type", type);
        o.addProperty("tick", now());
        o.addProperty("segment", segment);
        o.addProperty("ms", (now() - segmentStart) * 50);
        o.addProperty("time", System.currentTimeMillis());
        o.addProperty("dimension", p.field_71093_bK);
        o.add("position", Bot.vec(new net.minecraft.util.math.Vec3d(p.field_70165_t, p.field_70163_u, p.field_70161_v)));
        return o;
    }

    /** The agent's verb starts. */
    synchronized void begin(JsonObject request) {
        guard(() -> {
            JsonObject args = new JsonObject();
            for (Map.Entry<String, JsonElement> e : request.entrySet()) {
                if (!e.getKey().equals("verb")) args.add(e.getKey(), e.getValue());
            }
            String name = request.has("verb") ? request.get("verb").toString().replace("\"", "") : "";
            verb = line("verb");
            verb.addProperty("verb", name);
            verb.add("args", args);
            if (name.equals("advance")) {
                waitingSince = bot.bench.ticks();
            } else {
                settle();
                waitingSince = -1;
            }
        });
    }

    /** Where on the screen a click went, counted from the corner of the window. The verb may only have named what is there. */
    synchronized void clicked(int x, int y) {
        if (verb == null) return;
        JsonArray at = new JsonArray();
        at.add(x);
        at.add(y);
        verb.add("at", at);
    }

    /** The verb is over, whether it worked or not. */
    synchronized void end(JsonObject result) {
        guard(() -> {
            if (verb == null) return;
            settle();
            if (!cut) windows(bot.player());
            JsonObject line = verb;
            verb = null;
            waitingSince = bot.bench.ticks();
            line.addProperty("end_tick", now());
            JsonObject here = line("");
            if (!here.get("position").equals(line.get("position")) || !here.get("dimension").equals(line.get("dimension"))) {
                line.add("end_position", here.get("position"));
                line.add("end_dimension", here.get("dimension"));
            }
            if (result.has("error")) line.add("error", result.get("error"));
            if (result.has("screen")) line.add("screen", result.get("screen"));
            flush();
            writer.line(line);
            quests(true);
        });
    }

    /** Looks for quests that are newly complete. */
    private void quests(boolean report) {
        Map<Integer, String> complete = new LinkedHashMap<>();
        for (Part part : Parts.ALL) complete.putAll(part.completeQuests(bot));
        questsDone.retainAll(complete.keySet());
        complete.forEach((id, name) -> {
            if (!questsDone.add(id) || !report) return;
            JsonObject o = line("quest");
            o.addProperty("quest", id);
            o.addProperty("name", name);
            writer.line(o);
            mark(o, "Quest " + id + ": " + name);
        });
    }

    /** A mark on the time line of the Replay Mod. */
    private void mark(JsonObject line, String name) {
        JsonArray at = line.getAsJsonArray("position");
        JsonObject position = new JsonObject();
        position.add("x", at.get(0));
        position.addProperty("y", at.get(1).getAsDouble() + 1.62);
        position.add("z", at.get(2));
        for (String angle : new String[] {"yaw", "pitch", "roll"}) position.addProperty(angle, 0);
        JsonObject value = new JsonObject();
        value.addProperty("name", name);
        value.add("position", position);
        JsonObject mark = new JsonObject();
        mark.add("realTimestamp", line.get("ms"));
        mark.add("value", value);
        markers.add(mark);
    }

    // --- Called by the game --------------------------------------------------------------------------------

    /** Every packet to the client. */
    synchronized void packet(Packet<?> packet) {
        guard(() -> {
            // The client forgets the old world here. The next segment starts with the next tick and shows the new one,
            // so of what comes in between only the texts are carried over.
            if (packet instanceof SPacketRespawn) {
                cut = true;
                staleEntities.clear();
                latest.clear();
            }
            if (cut) {
                if (packet instanceof SPacketChat || packet instanceof SPacketTitle) carried.add(packet);
            } else if (waiting() && thinOut(packet)) {
                thinned++;
            } else {
                write(packet);
            }
        });
    }

    /** The start of a tick. */
    synchronized void tick() {
        guard(() -> {
            if (cut || now() - segmentStart >= segmentTicks) {
                String reason = !cut ? "length" : bot.player().field_71093_bK == segmentDimension ? "respawn" : "dimension";
                close(reason);
                open(reason);
            }
            if (!cut && waiting() && bot.bench.ticks() - lastFlush >= thin) settle();
            if (bot.bench.ticks() % 20 == 0) quests(true);
            if (out.writerIndex() > BATCH) flush();
        });
    }

    private int segmentDimension;

    /** The player has moved. Others would see the body, its owner gets no packets about it. */
    synchronized void body() {
        guard(() -> {
            EntityPlayerMP p = bot.player();
            if (cut) return;
            if (p.func_110143_aJ() > 0) {
                dead = false;
            } else if (!dead) {
                dead = true;
                JsonObject o = line("death");
                // The game has already emptied its list of hits at this point, so the last hit itself has to say it.
                DamageSource last = p.func_189748_bU();
                o.addProperty("cause", (last == null ? p.func_110142_aN().func_151521_b() : last.func_151519_b(p)).func_150260_c());
                writer.line(o);
                mark(o, "Death: " + o.get("cause").getAsString());
            }
            if (body != p) {
                spawnBody(p);
                return;
            }
            byte newYaw = angle(p.field_70177_z);
            byte newPitch = angle(p.field_70125_A);
            if (p.field_70165_t != x || p.field_70163_u != y || p.field_70161_v != z || newYaw != yaw || newPitch != pitch) {
                write(new SPacketEntityTeleport(p));
                // A client ignores the direction in a teleport that is shorter than 1/32 block.
                write(new SPacketEntity$S16PacketEntityLook(p.func_145782_y(), newYaw, newPitch, p.field_70122_E));
                x = p.field_70165_t;
                y = p.field_70163_u;
                z = p.field_70161_v;
                yaw = newYaw;
                pitch = newPitch;
            }
            byte newHead = angle(p.func_70079_am());
            if (newHead != head) {
                head = newHead;
                write(new SPacketEntityHeadLook(p, head));
            }
            if (p.field_82175_bq && p.field_110158_av == 0) {
                write(new SPacketAnimation(p, p.field_184622_au == net.minecraft.util.EnumHand.OFF_HAND ? 3 : 0));
            }
            equipment(p);
            windows(p);
        });
    }

    /**
     * After a click in a window the game sends nothing, because the player's client has already moved the item by itself.
     * So the slots are compared with what the recording shows.
     */
    private void windows(EntityPlayerMP p) throws Exception {
        slots(p.field_71069_bz, shownInventory);
        if (p.field_71070_bA != p.field_71069_bz) {
            if (p.field_71070_bA != shownContainer) shownWindow.clear();
            shownContainer = p.field_71070_bA;
            slots(shownContainer, shownWindow);
        }
        ItemStack cursor = p.field_71071_by.func_70445_o();
        if (!ItemStack.func_77989_b(cursor, shownCursor)) {
            shownCursor = cursor.func_77946_l();
            write(new SPacketSetSlot(-1, -1, cursor));
        }
    }

    private void slots(Container c, List<ItemStack> shown) throws Exception {
        List<ItemStack> now = c.func_75138_a();
        for (int i = 0; i < now.size(); i++) {
            if (i < shown.size() && ItemStack.func_77989_b(now.get(i), shown.get(i))) continue;
            ItemStack copy = now.get(i).func_77946_l();
            if (i < shown.size()) shown.set(i, copy);
            else shown.add(copy);
            write(new SPacketSetSlot(c.field_75152_c, i, copy));
        }
    }

    private void spawnBody(EntityPlayerMP p) throws Exception {
        write(new SPacketSpawnPlayer(p));
        body = p;
        x = p.field_70165_t;
        y = p.field_70163_u;
        z = p.field_70161_v;
        yaw = angle(p.field_70177_z);
        pitch = angle(p.field_70125_A);
        head = angle(p.func_70079_am());
        write(new SPacketEntityHeadLook(p, head));
        java.util.Arrays.fill(equipment, ItemStack.field_190927_a);
        equipment(p);
    }

    private void equipment(EntityPlayerMP p) throws Exception {
        for (int i = 0; i < SLOTS.length; i++) {
            ItemStack s = p.func_184582_a(SLOTS[i]);
            if (ItemStack.func_77989_b(s, equipment[i])) continue;
            equipment[i] = s.func_77946_l();
            write(new SPacketEntityEquipment(p.func_145782_y(), SLOTS[i], s));
        }
    }

    private static byte angle(float degrees) {
        return (byte) (int) (degrees * 256 / 360);
    }

    // --- Waiting -----------------------------------------------------------------------------------------

    private boolean waiting() {
        return thin > 0 && waitingSince >= 0 && bot.bench.ticks() - waitingSince >= waitAfter;
    }

    /**
     * In a long wait, movements and tile entity updates are only kept in their latest state, which settle() writes, and
     * sounds and particles are left out. Everything else, above all every block change, is written as always.
     */
    private boolean thinOut(Packet<?> packet) throws Exception {
        if (packet instanceof SPacketEntity || packet instanceof SPacketEntityTeleport
                || packet instanceof SPacketEntityHeadLook || packet instanceof SPacketEntityVelocity) {
            PacketBuffer b = new PacketBuffer(Unpooled.buffer(32));
            packet.func_148840_b(b);
            staleEntities.add(b.func_150792_a());
            return true;
        }
        if (packet instanceof SPacketUpdateTileEntity) {
            SPacketUpdateTileEntity t = (SPacketUpdateTileEntity) packet;
            Object key = java.util.Arrays.asList(Bot.field(t, "field_179824_a"), Bot.field(t, "field_148859_d"));
            latest.remove(key);
            latest.put(key, t);
            return true;
        }
        if (packet instanceof SPacketTimeUpdate) {
            latest.put(SPacketTimeUpdate.class, packet);
            return true;
        }
        if (packet instanceof SPacketBlockChange || packet instanceof SPacketMultiBlockChange
                || packet instanceof SPacketChunkData || packet instanceof SPacketUnloadChunk) {
            // A waiting update belongs to the block that was there before.
            writeLatest();
            return false;
        }
        // Dynamic Surroundings: weather and background sounds, every tick.
        if (packet instanceof FMLProxyPacket) return ((FMLProxyPacket) packet).channel().equals("dsurround");
        return packet instanceof SPacketSoundEffect || packet instanceof SPacketCustomSound
                || packet instanceof SPacketParticles || packet instanceof SPacketEffect || packet instanceof SPacketAnimation;
    }

    private void writeLatest() throws Exception {
        for (Packet<?> p : latest.values()) write(p);
        latest.clear();
    }

    /** Write the state of everything that was held back. */
    private void settle() throws Exception {
        lastFlush = bot.bench.ticks();
        writeLatest();
        if (staleEntities.isEmpty()) return;
        IntHashMap<?> entries = (IntHashMap<?>) Bot.field(bot.world().func_73039_n(), "field_72794_c");
        for (int id : staleEntities) {
            EntityTrackerEntry e = (EntityTrackerEntry) entries.func_76041_a(id);
            if (e != null && e.field_73134_o.contains(bot.player())) place(e);
        }
        staleEntities.clear();
    }

    /** The position the tracker counts from: the next relative movement starts exactly there. */
    private void place(EntityTrackerEntry e) throws Exception {
        Entity entity = e.func_187260_b();
        raw(SPacketEntityTeleport.class, b -> {
            b.func_150787_b(entity.func_145782_y());
            b.writeDouble((Long) Bot.field(e, "field_73128_d") / 4096.0);
            b.writeDouble((Long) Bot.field(e, "field_73129_e") / 4096.0);
            b.writeDouble((Long) Bot.field(e, "field_73126_f") / 4096.0);
            b.writeByte((Integer) Bot.field(e, "field_73127_g"));
            b.writeByte((Integer) Bot.field(e, "field_73139_h"));
            b.writeBoolean(entity.field_70122_E);
        });
        write(new SPacketEntityHeadLook(entity, angle(entity.func_70079_am())));
    }

    // --- Segments ----------------------------------------------------------------------------------------

    private void open(String reason) throws Exception {
        cut = false;
        segment++;
        segmentStart = now();
        segmentDimension = bot.player().field_71093_bK;
        segmentName = String.format("segment-%06d", segment);
        JsonObject o = line("segment");
        o.addProperty("file", segmentName + ".mcpr");
        o.addProperty("reason", reason);
        JsonArray done = new JsonArray();
        for (int q : questsDone) done.add(q);
        o.add("quests_done", done);
        writer.open(folder.resolve(segmentName + ".mcpr.part"));
        writer.line(o);
        markers = new JsonArray();
        body = null;
        staleEntities.clear();
        latest.clear();
        login();
        world();
        spawnBody(bot.player());
        inventory();
        for (Packet<?> p : carried) write(p);
        carried.clear();
        listen(bot.world());
        flush();
    }

    private void close(String reason) throws Exception {
        settle();
        flush();
        JsonObject o = line("segment_end");
        o.addProperty("file", segmentName + ".mcpr");
        o.addProperty("reason", reason);
        long duration = o.get("ms").getAsLong();
        JsonObject meta = new JsonObject();
        meta.addProperty("singleplayer", false);
        meta.addProperty("serverName", "ModBench");
        meta.addProperty("duration", duration);
        meta.addProperty("date", System.currentTimeMillis());
        meta.addProperty("mcversion", "1.12.2");
        meta.addProperty("fileFormat", "MCPR");
        meta.addProperty("fileFormatVersion", 14);
        meta.addProperty("protocol", 340);
        meta.addProperty("generator", "ModBench recorder");
        meta.addProperty("selfId", -1);
        JsonArray players = new JsonArray();
        players.add(bot.player().func_110124_au().toString());
        meta.add("players", players);
        JsonArray mods = new JsonArray();
        for (ModContainer m : Loader.instance().getActiveModList()) {
            // The Replay Mod compares these only, and would call every other one missing.
            if (!modsWithIds.contains(m.getModId().toLowerCase())) continue;
            JsonObject mod = new JsonObject();
            mod.addProperty("modID", m.getModId());
            mod.addProperty("modName", m.getName());
            mod.addProperty("modVersion", m.getVersion());
            mods.add(mod);
        }
        JsonObject required = new JsonObject();
        required.add("requiredMods", mods);
        Map<String, String> extra = new LinkedHashMap<>();
        extra.put("metaData.json", meta.toString());
        extra.put("mods.json", required.toString());
        extra.put("markers.json", markers.toString());
        writer.close(folder.resolve(segmentName + ".mcpr"), extra);
        writer.line(o);
    }

    /** Login and the Forge handshake, with the registry ids. They stay the same while the server runs. */
    private void login() throws Exception {
        EntityPlayerMP p = bot.player();
        // Login success is packet 2 of the login state.
        record(2, b -> b.func_180714_a(p.func_110124_au().toString()).func_180714_a(bot.name));
        if (handshake == null) {
            List<Packet<?>> all = new ArrayList<>();
            all.addAll(proxy("REGISTER", String.join("\0", new TreeSet<>(NetworkRegistry.INSTANCE.channelNamesFor(Side.SERVER)))
                    .getBytes(StandardCharsets.UTF_8)));
            all.add(null);
            all.addAll(forge("FML|HS", 2, "fml.common.network.handshake.FMLHandshakeMessage$ModList",
                    Loader.instance().getActiveModList()));
            Map<ResourceLocation, ForgeRegistry.Snapshot> ids = RegistryManager.ACTIVE.takeSnapshot(false);
            int left = ids.size();
            for (Map.Entry<ResourceLocation, ForgeRegistry.Snapshot> e : ids.entrySet()) {
                all.addAll(forge("FML|HS", 3, "fml.common.network.handshake.FMLHandshakeMessage$RegistryData",
                        --left > 0, e.getKey(), e.getValue()));
                for (ResourceLocation id : e.getValue().ids.keySet()) modsWithIds.add(id.func_110624_b());
            }
            all.addAll(forge("FML|HS", -1, "fml.common.network.handshake.FMLHandshakeMessage$HandshakeAck", 2));
            all.addAll(forge("FML|HS", -1, "fml.common.network.handshake.FMLHandshakeMessage$HandshakeAck", 3));
            all.addAll(forge("FORGE", 2, "common.network.ForgeMessage$FluidIdMapMessage"));
            modsWithIds.remove("minecraft");
            handshake = all;
        }
        for (Packet<?> q : handshake) {
            if (q != null) {
                write(q);
            } else {
                for (Packet<?> hello : forge("FML|HS", 0, "fml.common.network.handshake.FMLHandshakeMessage$ServerHello",
                        p.field_71093_bK)) write(hello);
            }
        }
        // Just Enough Dimensions tells the client its dimensions before the world. Forge's message for them would end the
        // replay: a client does not know their types.
        for (Packet<?> q : bot.client.dimensionMessages) write(q);
        Set<Integer> named = new LinkedHashSet<>();
        for (Part part : Parts.ALL) named.addAll(part.dimensions());
        for (Integer id : DimensionManager.getStaticDimensionIDs()) {
            if (id >= -1 && id <= 1 || named.contains(id)) continue;
            for (Packet<?> q : forge("FORGE", 1, "common.network.ForgeMessage$DimensionRegisterMessage", id,
                    DimensionManager.getProviderType(id).name())) write(q);
        }
    }

    private static List<Packet<?>> proxy(String channel, byte[] data) throws IOException {
        return parts(new FMLProxyPacket(new PacketBuffer(Unpooled.wrappedBuffer(data)), channel));
    }

    static boolean namesDimensions(Packet<?> packet) {
        return packet instanceof FMLProxyPacket && ((FMLProxyPacket) packet).channel().equals("JEDChannel");
    }

    /**
     * A copy of a mod's message from the login, for the start of every segment. Not of Forge's own channels: login() and
     * world() write what they say as it is at that moment.
     */
    static List<Packet<?>> loginMessage(Packet<?> packet) {
        if (!(packet instanceof FMLProxyPacket)) return new ArrayList<>();
        FMLProxyPacket p = (FMLProxyPacket) packet;
        if (p.channel().startsWith("FML") || p.channel().equals("FORGE")) return new ArrayList<>();
        ByteBuf b = p.payload();
        byte[] data = new byte[b.readableBytes()];
        b.getBytes(b.readerIndex(), data);
        try {
            return proxy(p.channel(), data);
        } catch (IOException | RuntimeException e) {
            // The login goes on, only the recording lacks this message.
            e.printStackTrace();
            return new ArrayList<>();
        }
    }

    /** The packets that carry a mod's message. By reflection, because the signature names a class that only a client has. */
    @SuppressWarnings("unchecked")
    private static List<Packet<?>> parts(FMLProxyPacket packet) throws IOException {
        try {
            return (List<Packet<?>>) FMLProxyPacket.class.getMethod("toS3FPackets").invoke(packet);
        } catch (ReflectiveOperationException e) {
            throw new IOException(e);
        }
    }

    /** A message of Forge itself: the number of its type and its content. */
    private static List<Packet<?>> forge(String channel, int type, String name, Object... args) throws Exception {
        Object message = null;
        Class<?> c = Class.forName("net.minecraftforge." + name);
        for (Constructor<?> k : c.getDeclaredConstructors()) {
            if (k.getParameterCount() != args.length) continue;
            k.setAccessible(true);
            message = k.newInstance(args);
        }
        ByteBuf b = Unpooled.buffer();
        b.writeByte(type);
        Method write = c.getDeclaredMethod("toBytes", ByteBuf.class);
        write.setAccessible(true);
        write.invoke(message, b);
        byte[] data = new byte[b.readableBytes()];
        b.readBytes(data);
        return proxy(channel, data);
    }

    /** What a client is told when it joins now, and the chunks and entities it has. */
    private void world() throws Exception {
        EntityPlayerMP p = bot.player();
        WorldServer w = bot.world();
        net.minecraft.server.management.PlayerList list = bot.bench.server.func_184103_al();
        write(new SPacketJoinGame(p.func_145782_y(), p.field_71134_c.func_73081_b(), w.func_72912_H().func_76093_s(),
                p.field_71093_bK, w.func_175659_aa(), list.func_72352_l(), w.func_72912_H().func_76067_t(), false));
        PacketBuffer brand = new PacketBuffer(Unpooled.buffer());
        brand.func_180714_a(bot.bench.server.getServerModName());
        write(new SPacketCustomPayload("MC|Brand", brand));
        write(new SPacketServerDifficulty(w.func_175659_aa(), w.func_72912_H().func_176123_z()));
        write(new SPacketPlayerAbilities(p.field_71075_bZ));
        write(new SPacketPlayerListItem(SPacketPlayerListItem$Action.ADD_PLAYER, list.func_181057_v()));
        scoreboard((ServerScoreboard) w.func_96441_U());
        write(new SPacketWorldBorder(w.func_175723_af(), SPacketWorldBorder$Action.INITIALIZE));
        write(new SPacketTimeUpdate(w.func_82737_E(), w.func_72820_D(), w.func_82736_K().func_82766_b("doDaylightCycle")));
        write(new SPacketSpawnPosition(w.func_175694_M()));
        if (w.func_72896_J()) {
            write(new SPacketChangeGameState(1, 0));
            write(new SPacketChangeGameState(7, w.func_72867_j(1)));
            write(new SPacketChangeGameState(8, w.func_72819_i(1)));
        }
        raw(SPacketPlayerPosLook.class, b -> {
            b.writeDouble(p.field_70165_t);
            b.writeDouble(p.field_70163_u);
            b.writeDouble(p.field_70161_v);
            b.writeFloat(p.field_70177_z);
            b.writeFloat(p.field_70125_A);
            b.writeByte(0);
            b.func_150787_b(0);
        });
        for (Packet<?> q : bot.client.loginMessages) write(q);
        PlayerChunkMap map = w.func_184164_w();
        int range = list.func_72395_o() + 2;
        int cx = (int) Math.floor(p.field_70165_t) >> 4;
        int cz = (int) Math.floor(p.field_70161_v) >> 4;
        for (int i = cx - range; i <= cx + range; i++) {
            for (int k = cz - range; k <= cz + range; k++) {
                if (!map.func_72694_a(p, i, k)) continue;
                Chunk chunk = w.func_72863_F().field_73244_f.get(ChunkPos.func_77272_a(i, k));
                if (chunk != null) write(new SPacketChunkData(chunk, 65535));
            }
        }
        for (Object o : (Set<?>) Bot.field(w.func_73039_n(), "field_72793_b")) {
            EntityTrackerEntry e = (EntityTrackerEntry) o;
            if (e.field_73134_o.contains(p)) entity(e);
        }
        for (Object o : (Set<?>) Bot.field(w.func_73039_n(), "field_72793_b")) {
            Entity e = ((EntityTrackerEntry) o).func_187260_b();
            if (!e.func_184188_bt().isEmpty()) write(new SPacketSetPassengers(e));
        }
    }

    private void scoreboard(ServerScoreboard board) throws Exception {
        for (ScorePlayerTeam team : board.func_96525_g()) write(new SPacketTeams(team, 0));
        Set<ScoreObjective> shown = new LinkedHashSet<>();
        for (int slot = 0; slot < 19; slot++) {
            ScoreObjective o = board.func_96539_a(slot);
            if (o != null && shown.add(o)) for (Packet<?> q : board.func_96550_d(o)) write(q);
        }
    }

    private void entity(EntityTrackerEntry e) throws Exception {
        Entity entity = e.func_187260_b();
        Method spawn = EntityTrackerEntry.class.getDeclaredMethod("func_151260_c");
        spawn.setAccessible(true);
        write((Packet<?>) spawn.invoke(e));
        // Not with the packet class: that one marks the data as sent.
        raw(SPacketEntityMetadata.class, b -> {
            b.func_150787_b(entity.func_145782_y());
            entity.func_184212_Q().func_187216_a(b);
        });
        if (entity instanceof EntityLivingBase) {
            for (EntityEquipmentSlot slot : SLOTS) {
                ItemStack s = ((EntityLivingBase) entity).func_184582_a(slot);
                if (!s.func_190926_b()) write(new SPacketEntityEquipment(entity.func_145782_y(), slot, s));
            }
        }
        place(e);
    }

    private void inventory() throws Exception {
        EntityPlayerMP p = bot.player();
        write(new SPacketHeldItemChange(p.field_71071_by.field_70461_c));
        write(new SPacketUpdateHealth(p.func_110143_aJ(), p.func_71024_bL().func_75116_a(), p.func_71024_bL().func_75115_e()));
        write(new SPacketSetExperience(p.field_71106_cc, p.field_71067_cb, p.field_71068_ca));
        for (PotionEffect e : p.func_70651_bq()) write(new SPacketEntityEffect(p.func_145782_y(), e));
        shownInventory.clear();
        shownContainer = null;
        shownCursor = ItemStack.field_190927_a;
        write(new SPacketWindowItems(0, p.field_71069_bz.func_75138_a()));
        windows(p);
    }

    // --- Bytes -------------------------------------------------------------------------------------------

    private interface Fill {
        void write(PacketBuffer b) throws Exception;
    }

    /** Where a record starts that is not complete yet, or -1. */
    private int partial = -1;

    private void write(Packet<?> packet) throws Exception {
        if (packet instanceof FMLProxyPacket) {
            for (Packet<?> part : parts((FMLProxyPacket) packet)) write(part);
            return;
        }
        Integer id = EnumConnectionState.PLAY.func_179246_a(EnumPacketDirection.CLIENTBOUND, packet);
        if (id == null) throw new IllegalArgumentException("no packet for a client: " + packet.getClass());
        record(id, packet::func_148840_b);
    }

    @SuppressWarnings("unchecked")
    private void raw(Class<? extends Packet<?>> type, Fill fill) throws Exception {
        // The numbers of the packets. The field is private unless the pack has a mod that opens it.
        Map<EnumPacketDirection, BiMap<Integer, Class<?>>> numbers = (Map<EnumPacketDirection, BiMap<Integer, Class<?>>>)
                ModBench.findField(EnumConnectionState.class, "field_179247_h").get(EnumConnectionState.PLAY);
        record(numbers.get(EnumPacketDirection.CLIENTBOUND).inverse().get(type), fill);
    }

    /** Time in ms, length, packet number, packet. */
    private void record(int id, Fill fill) throws Exception {
        partial = out.writerIndex();
        out.writeInt((int) ((now() - segmentStart) * 50));
        out.writeInt(0);
        out.func_150787_b(id);
        fill.write(out);
        out.setInt(partial + 4, out.writerIndex() - partial - 8);
        packets++;
        bytes += out.writerIndex() - partial;
        partial = -1;
        if (out.writerIndex() > BATCH) flush();
    }

    private void flush() {
        if (!out.isReadable()) return;
        byte[] data = new byte[out.readableBytes()];
        out.readBytes(data);
        out.clear();
        writer.bytes(data);
    }

    // --- What the server leaves to the player's own client -------------------------------------------------

    private void listen(World world) {
        if (heard == world) return;
        if (heard != null) heard.func_72848_b(ears);
        heard = world;
        if (world != null) world.func_72954_a(ears);
    }

    /**
     * The game sends the effects of a player's actions to everyone else, because his own client shows them by itself.
     * Those packets are added here. For everybody else's actions the player gets them anyway.
     */
    private final class Ears implements IWorldEventListener {
        private boolean near(BlockPos p, double range) {
            return bot.player().func_70092_e(p.func_177958_n(), p.func_177956_o(), p.func_177952_p()) < range * range;
        }

        private void add(Packet<?> packet) {
            packet(packet);
        }

        @Override
        public void func_184375_a(EntityPlayer player, SoundEvent sound, SoundCategory category, double x, double y, double z,
                                  float volume, float pitch) {
            if (player != null && player == bot.player() && near(new BlockPos(x, y, z), volume > 1 ? 16 * volume : 16)) {
                add(new SPacketSoundEffect(sound, category, x, y, z, volume, pitch));
            }
        }

        @Override
        public void func_180439_a(EntityPlayer player, int type, BlockPos pos, int data) {
            if (player != null && player == bot.player() && near(pos, 64)) add(new SPacketEffect(type, pos, data, false));
        }

        @Override
        public void func_180441_b(int breaker, BlockPos pos, int progress) {
            if (breaker == bot.player().func_145782_y()) add(new SPacketBlockBreakAnim(breaker, pos, progress));
        }

        @Override
        public void func_184376_a(World w, BlockPos pos, net.minecraft.block.state.IBlockState a,
                                  net.minecraft.block.state.IBlockState b, int flags) { }

        @Override
        public void func_174959_b(BlockPos pos) { }

        @Override
        public void func_147585_a(int a, int b, int c, int d, int e, int f) { }

        @Override
        public void func_184377_a(SoundEvent sound, BlockPos pos) { }

        @Override
        public void func_180442_a(int id, boolean far, double a, double b, double c, double d, double e, double f, int... more) { }

        @Override
        public void func_190570_a(int id, boolean far, boolean few, double a, double b, double c, double d, double e, double f,
                                  int... more) { }

        @Override
        public void func_72703_a(Entity e) { }

        @Override
        public void func_72709_b(Entity e) { }

        @Override
        public void func_180440_a(int id, BlockPos pos, int data) { }
    }
}
