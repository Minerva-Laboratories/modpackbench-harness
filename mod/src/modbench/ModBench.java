package modbench;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.PrintWriter;
import java.io.StringWriter;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.security.SecureRandom;
import java.util.Random;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.Executors;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.function.BooleanSupplier;
import java.util.function.Supplier;
import javax.script.ScriptEngine;
import modbench.play.Names;
import net.minecraft.nbt.NBTTagCompound;
import net.minecraft.server.MinecraftServer;
import net.minecraft.tileentity.TileEntity;
import net.minecraft.util.EnumFacing;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.ChunkPos;
import net.minecraft.world.World;
import net.minecraft.world.WorldServer;
import net.minecraftforge.common.ForgeChunkManager;
import net.minecraftforge.common.MinecraftForge;
import net.minecraftforge.fml.common.FMLCommonHandler;
import net.minecraftforge.fml.common.Mod;
import net.minecraftforge.fml.common.event.FMLPreInitializationEvent;
import net.minecraftforge.fml.common.event.FMLServerStartedEvent;
import net.minecraftforge.fml.common.eventhandler.EventPriority;
import net.minecraftforge.fml.common.eventhandler.SubscribeEvent;
import net.minecraftforge.fml.common.gameevent.TickEvent;

/**
 * Benchmark harness. The server thread is held at the start of a tick until a client asks for more ticks,
 * so game time only passes on request. All work on the world runs on the server thread while it is held.
 *
 * <p>Local endpoints: /agent (a fixed list of verbs, bound to one room by its token), /admin (referee
 * verbs), /advance (ticks) and /eval (developer scripts). Minecraft members have SRG names because the
 * game runs obfuscated.
 */
@Mod(modid = ModBench.ID, name = "ModBench", version = "0.2", acceptableRemoteVersions = "*")
public class ModBench {
    public static final String ID = "modbench";

    @Mod.Instance(ID)
    public static ModBench instance;

    /** What a job leaves behind: the ticks to run before replying, and the reply computed after them. */
    public static final class Outcome {
        final long ticks;
        final Supplier<String> reply;
        final BooleanSupplier step;

        public Outcome(long ticks, Supplier<String> reply) {
            this(ticks, reply, null);
        }

        /** With a step, which runs at the start of every tick and ends the job early by returning true. */
        public Outcome(long ticks, Supplier<String> reply, BooleanSupplier step) {
            this.ticks = ticks;
            this.reply = reply;
            this.step = step;
        }
    }

    interface Work {
        Outcome run() throws Exception;
    }

    private static final class Job {
        final Work work;
        final CompletableFuture<String> result = new CompletableFuture<>();

        Job(Work work) {
            this.work = work;
        }
    }

    private final LinkedBlockingQueue<Job> queue = new LinkedBlockingQueue<>();
    private final long idleLimitMs = Long.getLong("modbench.idleSeconds", 180L) * 1000L;
    /** The old track, five factory tasks in rooms of Compact Machines. Null when it was left out of the build. */
    private final OldTrack rooms = oldTrack();
    public MinecraftServer server;
    /** The campaign: loads and reloads the code in modbench.play. */
    final PlayHost play = new PlayHost(this);
    private ScriptEngine engine;
    private Field currentTime;
    private String adminToken;

    // Only touched on the server thread.
    private long remaining = 0;
    private Job waiting;
    private Supplier<String> waitingReply;
    private BooleanSupplier waitingStep;
    private long tickCount = 0;
    private boolean stopping = false;

    /** The scripts of the pack ask for texts while the recipes are made, long before a player joins. A client has all languages by then. */
    @Mod.EventHandler
    public void texts(FMLPreInitializationEvent event) {
        if (System.getProperty("modbench.lang") == null) return;
        try {
            Names.load();
        } catch (IOException | RuntimeException | LinkageError e) {
            e.printStackTrace();  // the texts come later, as before
        }
    }

    @Mod.EventHandler
    public void started(FMLServerStartedEvent event) throws Exception {
        server = FMLCommonHandler.instance().getMinecraftServerInstance();
        currentTime = findField(server.getClass(), "field_175591_ab");
        engine = createEngine();
        engine.put("server", server);
        engine.put("bench", this);
        ForgeChunkManager.setForcedChunkLoadingCallback(this, (tickets, world) -> { });

        adminToken = newToken();
        HttpServer http = HttpServer.create(new InetSocketAddress(InetAddress.getByName("127.0.0.1"),
                Integer.getInteger("modbench.port", 25600)), 0);
        http.createContext("/eval", ex -> handle(ex, false, (agent, body) -> {
            String out = String.valueOf(engine.eval(body));
            return new Outcome(0, () -> out);
        }));
        http.createContext("/advance", ex -> handle(ex, false, (agent, body) -> {
            long ticks = Long.parseLong(body.trim());
            if (ticks <= 0) throw new IllegalArgumentException("ticks must be positive");
            long start = System.nanoTime();
            return new Outcome(ticks, () -> "{\"wall_ms\":" + (System.nanoTime() - start) / 1000000L
                    + ",\"tick\":" + tickCount + "}");
        }));
        http.createContext("/admin", ex -> handle(ex, false, (agent, body) -> {
            JsonObject a = parse(body);
            if (a.get("verb").getAsString().equals("stop")) {
                shutdown();
                return new Outcome(0, () -> "{}");
            }
            if (play.handles(a)) return play.admin(a);
            if (rooms == null) throw new IllegalArgumentException("unknown admin verb");
            return rooms.run(this, a);
        }));
        http.createContext("/agent", ex -> handle(ex, true, (agent, body) -> agent.act(parse(body))));
        http.setExecutor(Executors.newCachedThreadPool(r -> {
            Thread t = new Thread(r, "modbench-http");
            t.setDaemon(true);
            return t;
        }));
        MinecraftForge.EVENT_BUS.register(this);
        http.start();
        // Written last: its presence tells the client that the server is ready.
        Files.write(Paths.get(System.getProperty("modbench.tokenFile", "modbench.token")),
                adminToken.getBytes(StandardCharsets.UTF_8));
        System.out.println("[modbench] ready");
    }

    @SubscribeEvent(priority = EventPriority.HIGHEST)
    public void onTick(TickEvent.ServerTickEvent event) throws Exception {
        if (event.phase != TickEvent.Phase.START || stopping) return;
        do {
            if (remaining == 0) hold();
            if (stopping) return;
        } while (stepDone());
        remaining--;
        tickCount++;
        if (rooms != null) rooms.tick();
        play.tick();
        // Pretend to be behind schedule so the vanilla loop runs the next tick without sleeping.
        currentTime.setLong(server, System.currentTimeMillis() - 1900L);
    }

    private boolean stepDone() {
        if (waitingStep == null) return false;
        try {
            if (!waitingStep.getAsBoolean()) return false;
        } catch (Throwable t) {
            waitingReply = () -> "ERROR " + trace(t);
        }
        waitingStep = null;
        remaining = 0;
        return true;
    }

    private void hold() throws Exception {
        waitingStep = null;
        if (waiting != null) {
            String reply;
            try {
                reply = waitingReply.get();
            } catch (Throwable t) {
                reply = "ERROR " + trace(t);
            }
            waiting.result.complete(reply);
            waiting = null;
        }
        long lastRequest = System.currentTimeMillis();
        while (remaining == 0 && !stopping) {
            Job job = queue.poll(1, TimeUnit.SECONDS);
            if (job != null) {
                run(job);
                lastRequest = System.currentTimeMillis();
            } else if (System.currentTimeMillis() - lastRequest > idleLimitMs) {
                System.out.println("[modbench] idle limit reached, stopping the server");
                shutdown();
            }
        }
    }

    private void run(Job job) {
        try {
            Outcome out = job.work.run();
            if (out.ticks <= 0) {
                job.result.complete(out.reply.get());
            } else {
                waiting = job;
                waitingReply = out.reply;
                waitingStep = out.step;
                remaining = out.ticks;
            }
        } catch (Throwable t) {
            job.result.complete("ERROR " + trace(t));
        }
    }

    /** Implemented by Referee, which is in the build only for a pack with Compact Machines (harness/merge_sources.py). */
    interface OldTrack {
        Outcome run(ModBench bench, JsonObject a) throws Exception;

        void tick();

        /** Null for a token that belongs to no room. Called by the HTTP threads. */
        Agent agent(String token);
    }

    private static OldTrack oldTrack() {
        try {
            return (OldTrack) Class.forName("modbench.Referee").getDeclaredConstructor().newInstance();
        } catch (ClassNotFoundException e) {
            return null;
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }

    // --- HTTP ------------------------------------------------------------------------------------------

    /** Whatever an agent token stands for: a room or a campaign player. */
    interface Agent {
        Outcome act(JsonObject a) throws Exception;
    }

    private interface Handler {
        Outcome run(Agent agent, String body) throws Exception;
    }

    private void handle(HttpExchange ex, boolean forAgent, Handler handler) {
        try {
            String token = String.valueOf(ex.getRequestHeaders().getFirst("X-Token"));
            String body = readBody(ex);
            Agent agent = !forAgent ? null : rooms != null && rooms.agent(token) != null ? rooms.agent(token) : play.agent(token);
            String reply;
            int code = 200;
            if (forAgent ? agent == null : !adminToken.equals(token)) {
                code = 403;
                reply = "bad token";
            } else {
                Job job = new Job(() -> handler.run(agent, body));
                queue.add(job);
                reply = job.result.get();
            }
            byte[] out = reply.getBytes(StandardCharsets.UTF_8);
            ex.getResponseHeaders().set("Content-Type", "text/plain; charset=utf-8");
            ex.sendResponseHeaders(code, out.length == 0 ? -1 : out.length);
            try (OutputStream os = ex.getResponseBody()) {
                os.write(out);
            }
        } catch (Exception e) {
            e.printStackTrace();
        } finally {
            ex.close();
        }
    }

    private static String readBody(HttpExchange ex) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        try (InputStream in = ex.getRequestBody()) {
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        }
        return new String(out.toByteArray(), StandardCharsets.UTF_8);
    }

    private static JsonObject parse(String body) {
        return new JsonParser().parse(body).getAsJsonObject();
    }

    public static String newToken() {
        byte[] raw = new byte[24];
        new SecureRandom().nextBytes(raw);
        StringBuilder sb = new StringBuilder();
        for (byte b : raw) sb.append(String.format("%02x", b));
        return sb.toString();
    }

    public static String trace(Throwable t) {
        StringWriter w = new StringWriter();
        t.printStackTrace(new PrintWriter(w));
        return w.toString();
    }

    // --- World helpers, also used from scripts ----------------------------------------------------------

    /** The normal vanilla shutdown path saves the worlds. */
    public void shutdown() {
        stopping = true;
        play.unload();
        server.func_71263_m();
    }

    public long ticks() {
        return tickCount;
    }

    /** Keep a chunk loaded and ticking although no player is online. */
    public void forceChunk(World world, int cx, int cz) {
        ForgeChunkManager.Ticket ticket =
                ForgeChunkManager.requestTicket(this, world, ForgeChunkManager.Type.NORMAL);
        if (ticket == null) throw new IllegalStateException("no chunk loading ticket");
        ForgeChunkManager.forceChunk(ticket, new ChunkPos(cx, cz));
    }

    /** The world's random state is not saved with the world, so repeatable runs must set it. */
    public void reseed(World world, long seed) throws Exception {
        ((Random) findField(world.getClass(), "field_73012_v").get(world)).setSeed(seed);
        findField(world.getClass(), "field_73005_l").setInt(world, (int) seed);
    }

    // Tile entity access goes through the base classes: inspecting a modded class directly from a script can
    // fail on a dedicated server, because some of them mention client-only classes in their signatures.

    public String tileNbt(TileEntity tile) {
        return tile.func_189515_b(new NBTTagCompound()).toString();
    }

    /** Items held by a tile entity as "id=count id=count", or "none" without an inventory. */
    public String tileItems(TileEntity tile) {
        return Items.summary(tile);
    }

    /** Place a block from its item with a fake player, which runs the item's placement code. */
    public String place(WorldServer world, int x, int y, int z, String id, int meta) {
        return String.valueOf(Items.place(world, new BlockPos(x, y, z), Items.create(id, meta, 1),
                EnumFacing.UP, EnumFacing.NORTH));
    }

    /** Call a method through a mod's public interface, for the same reason as tileNbt. */
    public Object call(String type, String method, Object target, Object... args) throws Exception {
        for (Method m : Class.forName(type).getMethods()) {
            if (m.getName().equals(method) && m.getParameterCount() == args.length) return m.invoke(target, args);
        }
        throw new NoSuchMethodException(type + "." + method);
    }

    public static Field findField(Class<?> c, String name) throws NoSuchFieldException {
        for (; c != null; c = c.getSuperclass()) {
            try {
                Field f = c.getDeclaredField(name);
                f.setAccessible(true);
                return f;
            } catch (NoSuchFieldException e) {
                // keep looking in the superclass
            }
        }
        throw new NoSuchFieldException(name);
    }

    /** Nashorn lives in the extension class loader, which the Forge class loader does not see. */
    private static ScriptEngine createEngine() throws Exception {
        Class<?> f = Class.forName("jdk.nashorn.api.scripting.NashornScriptEngineFactory", true,
                ClassLoader.getSystemClassLoader());
        return (ScriptEngine) f.getMethod("getScriptEngine", ClassLoader.class)
                .invoke(f.newInstance(), ModBench.class.getClassLoader());
    }
}
