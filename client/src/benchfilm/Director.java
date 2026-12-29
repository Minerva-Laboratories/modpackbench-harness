package benchfilm;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.replaymod.core.ReplayMod;
import com.replaymod.core.mixin.MinecraftAccessor;
import com.replaymod.core.utils.ModCompat;
import com.replaymod.lib.de.johni0702.minecraft.gui.utils.EventRegistrations;
import com.replaymod.pathing.player.ReplayTimer;
import com.replaymod.render.RenderSettings;
import com.replaymod.render.capturer.StereoscopicOpenGlFrameCapturer;
import com.replaymod.render.hooks.EntityRendererHandler;
import com.replaymod.render.rendering.VideoRenderer;
import com.replaymod.replay.ReplayHandler;
import com.replaymod.replay.ReplayModReplay;
import com.replaymod.replay.camera.CameraEntity;
import com.replaymod.replaystudio.replay.ReplayFile;
import com.replaymod.simplepathing.SPTimeline;
import java.awt.image.BufferedImage;
import java.io.File;
import java.io.FileWriter;
import java.io.IOException;
import java.io.PrintWriter;
import java.lang.management.ManagementFactory;
import java.lang.management.MemoryPoolMXBean;
import java.lang.management.MemoryUsage;
import java.nio.FloatBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import javax.imageio.ImageIO;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiMainMenu;
import net.minecraft.client.renderer.GlStateManager;
import net.minecraft.entity.player.EntityPlayer;
import net.minecraft.util.ScreenShotHelper;
import net.minecraft.util.Timer;
import net.minecraft.util.math.MathHelper;
import net.minecraftforge.client.event.EntityViewRenderEvent;
import net.minecraftforge.common.MinecraftForge;
import net.minecraftforge.fml.common.Loader;
import net.minecraftforge.fml.common.eventhandler.EventPriority;
import net.minecraftforge.fml.common.eventhandler.SubscribeEvent;
import net.minecraftforge.fml.common.gameevent.TickEvent;
import org.lwjgl.BufferUtils;
import org.lwjgl.opengl.GL11;

/**
 * Works through one job: main menu, open the replay, the stills in the order of their times, the film, close the game.
 * A job names files inside the game folder: {"replay", "out", "stills": [{"ms", "camera", "name"}],
 * "film": {"times": [[film ms, replay ms], ...], "width", "height", "fps", "camera", "frames"}, "back": ms}. A camera is "follow", "eyes" or
 * [x, y, z, yaw, pitch] of the lens. The camera "both" makes pictures of twice the width: left "follow", right "eyes" with the vertical
 * field of view "fov", for a page that shows a part of it. "notes" is a JSON file for that page (Notes.java). A film with "arguments" is
 * written by FFmpeg with them, to the file "frames". "pace" is how many times faster than normal the film goes, so the camera keeps up.
 * "ticks" is how often things may move on their own between two pictures: in a fast film these ticks take most of the time.
 *
 * A job {"items", "names"} only makes pictures and names of items (Notes.items), from and to files in the folder film/.
 *
 * With "windows" (Windows.java) the player's windows, hotbar, health and food are in the picture.
 *
 * With "next", the name of a file, the game stays open after the job and takes the next one from that file, which must appear whole
 * (renamed into place). A job {"stop": true} closes the game, and so do IDLE_SECONDS, or "idle" seconds, without a job.
 *
 * "soft" is whether corners have soft shadows, for a recording that is opened by this job. Without them a forest is built twice as fast.
 *
 * With "stay" the recording stays open after the film. A next job with "goes_on" has a longer version of the same recording and a film that
 * begins where this one ended or later. It only takes the new packets from it (More.java), because opening a recording and closing it take
 * Forge thirteen seconds in a large pack.
 */
public class Director {
    private static final int START_MS = 50;
    private static final int STEP_MS = 1000;
    private static final int IDLE_SECONDS = 900;
    private static final int LIMIT_FPS = 30;  // of the window between two films; a film does not know it
    private static final int WAITING_FPS = 10;  // the same while a recording stands still
    private final Minecraft game = Minecraft.func_71410_x();
    private JsonObject job;
    private File out;
    private PrintWriter log;
    private Follow follow;
    private ReplayHandler replay;
    private Windows windows;
    private Notes notes;
    private Terrain terrain;
    private More more;
    private float fov;
    private float yaw;
    private float pitch;
    private String screen = "";
    private String state = "menu";
    private int waited;
    private long since;  // ms of the clock at which this state began
    private long looked;
    private int shot;
    private Object camera;
    private double frameSeconds = -1;
    private double pace = 1;
    private int most;
    private EventRegistrations limit;
    private boolean again;
    private String takeName;

    Director(JsonObject job) throws IOException {
        begin(job);
        MinecraftForge.EVENT_BUS.register(this);
    }

    private void begin(JsonObject job) throws IOException {
        this.job = job;
        game.field_71474_y.field_74350_i = LIMIT_FPS;
        if (job.has("soft")) {
            game.field_71474_y.field_74348_k = job.get("soft").getAsBoolean() ? 2 : 0;
        }
        shot = 0;
        frameSeconds = -1;
        out = new File(game.field_71412_D, job.get("out").getAsString());
        out.mkdirs();
        log = new PrintWriter(new FileWriter(new File(out, "log.txt"), true), true);
        say("job " + job);
    }

    private void say(String text) {
        log.println(System.currentTimeMillis() + " " + text);
    }

    void tick() throws Exception {
        String now = game.field_71462_r == null ? "none" : game.field_71462_r.getClass().getName();
        if (!now.equals(screen)) {
            screen = now;
            say("screen " + now);
        }
        waited++;
        if (state.equals("menu")) {
            if (!(game.field_71462_r instanceof GuiMainMenu)) {
                waited = 0;
            } else if (waited == 20) {
                takeName = "menu";
            } else if (waited > (again ? 1 : 40)) {
                if (job.has("items")) {
                    File film = new File(game.field_71412_D, "film");
                    Notes.items(new File(film, job.get("items").getAsString()), new File(film, job.get("names").getAsString()), new File(film, "icons"), this::say);
                    done();
                    return;
                }
                open();
            }
        } else if (state.equals("open")) {
            if (game.field_71441_e != null && replay.getCameraEntity() != null && body() != null && waited > (again ? 6 : 40)) {
                search(true);
                describe();
                go("still");
            } else if (waited == (again ? 2 : 10)) {
                replay.getReplaySender().sendPacketsTill(START_MS);
            } else if (waited > 1200) {
                throw new IllegalStateException("no world after a minute, screen " + screen);
            }
        } else if (state.equals("still")) {
            still();
        } else if (state.equals("idle") && replay == null && waited % 5 == 0) {
            idle();
        } else if (state.equals("back") && !job.has("back") && waited == 60) {
            takeName = "after-jump";
        }
    }

    /** While a recording is open and stands still the game has no ticks, so the pictures look for the next job. */
    private void next() {
        if (!state.equals("idle") || replay == null) {
            return;
        }
        try {
            idle();
            if (state.equals("still")) {
                still();
            }
        } catch (Exception | LinkageError e) {
            say("failed: " + e);
            e.printStackTrace(log);
            quit();
        }
    }

    private void menu() {
        if (game.field_71441_e == null && game.field_71462_r == null) {
            game.func_147108_a(new GuiMainMenu());
        }
    }

    private void idle() throws Exception {
        menu();
        File file = new File(game.field_71412_D, job.get("next").getAsString());
        if (file.isFile()) {
            JsonObject next = new JsonParser().parse(new String(Files.readAllBytes(file.toPath()), StandardCharsets.UTF_8)).getAsJsonObject();
            Files.delete(file.toPath());
            if (next.has("stop")) {
                leave();
                quit();
                return;
            }
            log.close();
            begin(next);
            again = true;
            if (goesOn()) {
                go("still");
            } else {
                leave();
                menu();
                go("menu");
            }
        } else if (System.currentTimeMillis() - since > 1000L * (job.has("idle") ? job.get("idle").getAsInt() : IDLE_SECONDS)) {
            leave();
            quit();
        }
    }

    /** The open recording gets the new packets of the job's file. False if the job needs a recording of its own. */
    private boolean goesOn() {
        if (replay == null || !job.has("goes_on")) {
            return false;
        }
        try {
            File file = new File(game.field_71412_D, job.get("replay").getAsString());
            more.take(file);
            windows = windows(file);
            say("goes on at " + replay.getReplaySender().currentTimeStamp() + " ms");
            return true;
        } catch (Exception | LinkageError e) {
            say("does not go on: " + e);
            return false;
        }
    }

    private Windows windows(File file) throws IOException {
        return job.has("windows") ? new Windows(file, job.getAsJsonArray("windows"), job.has("inputs") ? job.getAsJsonArray("inputs") : new JsonArray(), this::say) : null;
    }

    private void go(String next) {
        state = next;
        waited = 0;
        since = looked = System.currentTimeMillis();
        say("state " + next);
    }

    private void open() throws Exception {
        File file = new File(game.field_71412_D, job.get("replay").getAsString());
        ReplayFile opened = ReplayMod.instance.files.open(file.toPath());
        ModCompat.ModInfoDifference mods = new ModCompat.ModInfoDifference(opened.getModInfo());
        // The Replay Mod only knows mods with blocks or items, so its list of missing ones is checked again.
        mods.getMissing().stream().filter(each -> !Loader.isModLoaded(each.getId()))
            .forEach(each -> say("missing " + each.getId() + " " + each.getVersion()));
        mods.getDiffering().forEach((each, here) -> say("differs " + each.getId() + " " + each.getVersion() + " here " + here));
        search(false);
        replay = ReplayModReplay.instance.startReplay(opened, false, false);
        say("opened, " + replay.getReplayDuration() + " ms");
        more = new More(replay);
        follow = new Follow();
        yaw = pitch = Float.NaN;
        windows = windows(file);
        go("open");
    }

    /** The recorded player. */
    private EntityPlayer body() {
        for (EntityPlayer each : game.field_71441_e.field_73010_i) {
            if (!(each instanceof CameraEntity)) {
                return each;
            }
        }
        return null;
    }

    private void describe() {
        EntityPlayer body = body();
        say("at " + replay.getReplaySender().currentTimeStamp() + " ms: dimension " + game.field_71441_e.field_73011_w.getDimension()
            + ", entities " + game.field_71441_e.field_72996_f.size() + ", tiles " + game.field_71441_e.field_147482_g.size()
            + ", drawn " + game.field_71438_f.func_72735_c() + ", player " + (body == null ? "none"
                : body.func_70005_c_() + " " + body.field_70165_t + " " + body.field_70163_u + " " + body.field_70161_v
                    + " yaw " + body.field_70177_z + " pitch " + body.field_70125_A + " holds " + body.func_184614_ca()));
    }

    private void still() throws Exception {
        JsonArray stills = job.getAsJsonArray("stills");
        if (stills == null || shot >= stills.size()) {
            if (job.has("back")) {
                go("back");
                ReplayMod.instance.runLaterWithoutLock(this::back);
            } else if (job.has("film")) {
                go("film");
                ReplayMod.instance.runLaterWithoutLock(this::film);
            } else {
                close(false);
            }
            return;
        }
        JsonObject want = stills.get(shot).getAsJsonObject();
        int now = replay.getReplaySender().currentTimeStamp();
        int goal = want.get("ms").getAsInt();
        hide();
        if (now < goal && waited < 6000) {
            // the last second in steps of a tick, so that things move as they did
            replay.getReplaySender().sendPacketsTill(goal - now > STEP_MS ? now + STEP_MS : Math.min(goal, now + 50));
            if (now + 50 >= goal) {
                waited = 6000;
            }
            return;
        }
        if (waited < 6000) {
            waited = 6000;
        }
        camera = camera(want);
        if (waited > 6010 && game.field_71438_f.func_184384_n() || waited > 6200) {
            if (takeName == null) {
                takeName = want.get("name").getAsString();
            }
        }
    }

    /** For tests, as a person at the time line does it: play, jump to an earlier time, play on for three seconds. */
    private void back() {
        replay.getReplaySender().setAsyncMode(true);
        replay.doJump(job.remove("back").getAsInt(), false);
        say("jumped back");
        describe();
        replay.getReplaySender().setReplaySpeed(1);
        camera = "follow";
        waited = 0;
    }

    private void hide() {
        game.field_71474_y.field_74319_N = true;
        replay.getOverlay().setVisible(false);
    }

    private static Object camera(JsonObject from) {
        if (from.has("camera") && from.get("camera").isJsonArray()) {
            JsonArray five = from.getAsJsonArray("camera");
            double[] place = new double[5];
            for (int i = 0; i < 5; i++) {
                place[i] = five.get(i).getAsDouble();
            }
            return place;
        }
        return from.has("camera") ? from.get("camera").getAsString() : "follow";
    }

    /** Also called for every frame of a film, because the Replay Mod sends the same event. */
    @SubscribeEvent(priority = EventPriority.LOWEST)
    public void aim(TickEvent.RenderTickEvent event) {
        if (event.phase != TickEvent.Phase.START || camera == null || replay == null || game.field_71441_e == null) {
            return;
        }
        limit();
        EntityPlayer body = body();
        CameraEntity lens = replay.getCameraEntity();
        if (body == null || lens == null) {
            return;
        }
        boolean right = right();
        if (terrain != null && !right) {
            terrain.picture();
        }
        if (notes != null && !right) {
            notes.frame(body);
        }
        boolean eyes = camera.equals("eyes") || camera.equals("both") && right;
        game.field_71474_y.field_74319_N = !eyes;  // the hand is only drawn with it, and nothing else, because the Replay Mod hides the rest
        if (eyes) {
            if (game.func_175606_aa() != body) {
                replay.spectateEntity(body);
            }
            return;
        }
        if (!replay.isCameraView()) {
            replay.spectateCamera();
        }
        double[] to = camera instanceof double[] ? (double[]) camera
            : follow.next(game.field_71441_e, body, event.renderTickTime, frameSeconds * pace);
        lens.setCameraPosition(to[0], to[1] - lens.func_70047_e(), to[2]);
        lens.setCameraRotation((float) to[3], (float) to[4], 0);
    }

    /** The second picture of a frame that has two. The Replay Mod thinks that these are for two eyes. */
    private boolean right() {
        EntityRendererHandler handler = ((EntityRendererHandler.IEntityRenderer) game.field_71460_t).replayModRender_getHandler();
        return handler != null && handler.data == StereoscopicOpenGlFrameCapturer.Data.RIGHT_EYE;
    }

    private boolean two() {
        return camera != null && camera.equals("both") && ((EntityRendererHandler.IEntityRenderer) game.field_71460_t).replayModRender_getHandler() != null;
    }

    /** The wide view of his eyes. Here the Replay Mod has already moved the picture for one of two eyes, which is taken back. */
    @SubscribeEvent(priority = EventPriority.LOWEST)
    public void wide(EntityViewRenderEvent.FOVModifier event) {
        if (two() && GL11.glGetInteger(GL11.GL_MATRIX_MODE) == GL11.GL_PROJECTION) {
            GlStateManager.func_179096_D();
            if (right()) {
                event.setFOV(fov);
            }
        }
    }

    /** The packets of the recording all arrive. Only the game's own ticks between them are left out. */
    private void limit() {
        if (frameSeconds < 0 || limit != null) {
            return;
        }
        say("first picture");
        try {
            terrain = Terrain.install(game.field_71438_f);
        } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
            say("terrain on one thread: " + e);
        }
        // The film's own clock has been registered by now, so this one runs after it.
        limit = new EventRegistrations();
        limit.on(ReplayTimer.UpdatedCallback.EVENT, () -> {
            Timer timer = ((MinecraftAccessor) game).getTimer();
            if (most > 0 && timer.field_74280_b > most) {
                timer.field_74280_b = most;
            }
        });
        limit.register();
    }

    /** His head turns at once from one thing to the next. A viewer sees it turn. */
    @SubscribeEvent(priority = EventPriority.LOWEST)
    public void turn(EntityViewRenderEvent.CameraSetup event) {
        if (!two()) {
            return;
        }
        FloatBuffer now = BufferUtils.createFloatBuffer(16);
        GL11.glGetFloat(GL11.GL_MODELVIEW_MATRIX, now);
        now.put(12, now.get(12) + (right() ? 0.1F : -0.1F));
        GL11.glLoadMatrix(now);
        if (right()) {
            double part = Double.isNaN(yaw) ? 1 : 1 - Math.exp(-9 * frameSeconds);
            yaw = Double.isNaN(yaw) ? event.getYaw() : yaw + (float) (part * MathHelper.func_76142_g(event.getYaw() - yaw));
            pitch = Double.isNaN(pitch) ? event.getPitch() : pitch + (float) (part * (event.getPitch() - pitch));
            event.setYaw(yaw);
            event.setPitch(pitch);
        }
    }

    /** The picture of the world is finished, in a film too. */
    @SubscribeEvent(priority = EventPriority.HIGHEST)
    public void over(TickEvent.RenderTickEvent event) {
        if (event.phase == TickEvent.Phase.END && camera != null && windows != null && game.field_71441_e != null && game.field_71439_g != null) {
            windows.draw(replay.getReplaySender().currentTimeStamp(), event.renderTickTime, body(), notes);
        }
    }

    void frame() throws Exception {
        if (state.equals("idle") && replay != null && System.currentTimeMillis() - looked > 200) {
            looked = System.currentTimeMillis();
            ReplayMod.instance.runLaterWithoutLock(this::next);
        }
        if (takeName == null) {
            return;
        }
        BufferedImage picture = ScreenShotHelper.func_186719_a(game.field_71443_c, game.field_71440_d, game.func_147110_a());
        ImageIO.write(picture, "png", new File(out, takeName + ".png"));
        say("still " + takeName);
        takeName = null;
        if (state.equals("menu")) {
            return;
        }
        describe();
        if (state.equals("back")) {
            replay.getReplaySender().setSyncModeAndWait();
            go("still");
            return;
        }
        shot++;
        waited = 0;
    }

    private void film() {
        boolean good = false;
        try {
            JsonObject film = job.getAsJsonObject("film");
            SPTimeline line = new SPTimeline();
            for (int i = 0; i < film.getAsJsonArray("times").size(); i++) {
                JsonArray pair = film.getAsJsonArray("times").get(i).getAsJsonArray();
                // The recording is at START_MS already. Before that it would have to begin again, which takes ten seconds.
                line.addTimeKeyframe(pair.get(0).getAsLong(), Math.max(START_MS, pair.get(1).getAsInt()));
            }
            int fps = film.get("fps").getAsInt();
            frameSeconds = 1.0 / fps;
            pace = film.has("pace") ? film.get("pace").getAsDouble() : 1;
            most = film.has("ticks") ? film.get("ticks").getAsInt() : 0;
            camera = camera(film);
            hide();
            terrain = null;
            boolean both = "both".equals(camera);
            int width = film.get("width").getAsInt() * (both ? 2 : 1);
            if (both) {
                fov = film.get("fov").getAsFloat();
            }
            if (film.has("notes")) {
                notes = new Notes(new File(game.field_71412_D, "film"), fps, this::say);
            }
            String arguments = film.has("arguments") ? film.get("arguments").getAsString() : "";
            RenderSettings settings = new RenderSettings(both ? RenderSettings.RenderMethod.STEREOSCOPIC : RenderSettings.RenderMethod.DEFAULT,
                arguments.isEmpty() ? RenderSettings.EncodingPreset.PNG : RenderSettings.EncodingPreset.MP4_CUSTOM,
                width, film.get("height").getAsInt(), fps, 10 << 20, new File(game.field_71412_D, film.get("frames").getAsString()), false, false,
                false, false, false, null, 360, 180, false, false, false, RenderSettings.AntiAliasing.NONE, "", arguments, !arguments.isEmpty());
            VideoRenderer renderer = new VideoRenderer(settings, replay, line.getTimeline());
            long began = System.currentTimeMillis();
            if (job.has("goes_on")) {
                more.standAt(film.getAsJsonArray("times").get(0).getAsJsonArray().get(1).getAsInt() - 1000);
            }
            good = renderer.renderVideo();
            say("film " + (good ? "done" : "FAILED") + ", " + renderer.getFramesDone() + " of " + renderer.getTotalFrames()
                + " frames in " + (System.currentTimeMillis() - began) / 1000 + " s" + (terrain == null ? "" : ", " + terrain.told()));
            describe();
            if (notes != null) {
                notes.write(film.get("notes").getAsString());
            }
        } catch (Throwable e) {
            say("film failed: " + e);
            e.printStackTrace(log);
            good = false;
        }
        close(good && job.has("stay") && job.has("next"));
    }

    private void close(boolean stay) {
        go(stay ? "staying" : "closing");
        camera = null;
        if (limit != null) {
            limit.unregister();
            limit = null;
        }
        if (notes != null) {
            notes.close();
            notes = null;
        }
        if (windows != null) {
            windows.close();
            windows = null;
        }
        if (terrain != null) {
            terrain.end();
            terrain = null;
        }
        if (stay) {
            game.func_147108_a(null);
            game.field_71474_y.field_74350_i = WAITING_FPS;
        } else {
            leave();
        }
        memory();
        done();
    }

    private void leave() {
        if (replay == null) {
            return;
        }
        try {
            search(false);
            replay.endReplay();
            more.close();
        } catch (Exception e) {
            say("closing the replay: " + e);
        }
        search(true);
        replay = null;
    }

    private void search(boolean wanted) {
        try {
            if (wanted) {
                NoSearch.off();
            } else {
                NoSearch.on();
            }
        } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
            say("search lists: " + e);
        }
    }

    /** How full the game's memory was after it was last cleaned. It is time for a new start when nearly nothing is free then. */
    private void memory() {
        for (MemoryPoolMXBean pool : ManagementFactory.getMemoryPoolMXBeans()) {
            MemoryUsage after = pool.getCollectionUsage();
            if (after != null && after.getMax() > 0 && pool.getName().matches(".*(Old|Tenured).*")) {
                say("memory " + 100 * after.getUsed() / after.getMax() + " of 100");
            }
        }
    }

    private void done() {
        if (job.has("next")) {
            say("job done");
            go("idle");
        } else {
            quit();
        }
    }

    private void quit() {
        go("closed");
        say("the game closes");
        game.func_71400_g();
    }
}
