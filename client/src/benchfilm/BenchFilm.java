package benchfilm;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import net.minecraftforge.common.MinecraftForge;
import net.minecraftforge.fml.common.FMLCommonHandler;
import net.minecraftforge.fml.common.Loader;
import net.minecraftforge.fml.common.Mod;
import net.minecraftforge.fml.common.event.FMLConstructionEvent;
import net.minecraftforge.fml.common.eventhandler.EventPriority;
import net.minecraftforge.fml.common.eventhandler.SubscribeEvent;
import net.minecraftforge.fml.common.gameevent.TickEvent;

/**
 * Opens recordings without anybody at the keyboard. Without a file "film.json" in the game folder it does nothing.
 *
 * The file is renamed as soon as it is read, so the next start by hand is a normal one. Whatever happens, the game
 * closes after "limit_seconds": a thread of its own ends the process.
 */
@Mod(modid = "benchfilm", name = "Bench Film", version = "0.1", clientSideOnly = true, acceptableRemoteVersions = "*")
public class BenchFilm {
    private static JsonObject job;
    private Object director;
    private boolean broken;

    @Mod.EventHandler
    public void construct(FMLConstructionEvent event) {
        File folder = Loader.instance().getConfigDir().getAbsoluteFile().getParentFile();
        File file = new File(folder, "film.json");
        if (!file.isFile()) {
            return;
        }
        int limit = 900;
        try {
            String text = new String(Files.readAllBytes(file.toPath()), StandardCharsets.UTF_8);
            Files.move(file.toPath(), new File(folder, "film-last.json").toPath(), StandardCopyOption.REPLACE_EXISTING);
            job = new JsonParser().parse(text).getAsJsonObject();
            limit = job.get("limit_seconds").getAsInt();
        } catch (Exception e) {
            say("bad film.json: " + e);
            broken = true;
        }
        int seconds = limit;
        File crashes = new File(folder, "crash-reports");
        File stop = new File(folder, "film.stop");  // for a game that does not take jobs any more
        stop.delete();
        int before = count(crashes);
        Thread clock = new Thread(() -> {
            String why = "time limit of " + seconds + " s";
            try {
                for (int waited = 0; waited < seconds; waited += 5) {
                    Thread.sleep(5000);
                    // Some mods show a crash as a screen and keep the game open. Nobody is here to click on it.
                    if (count(crashes) > before) {
                        why = "crash, see crash-reports";
                        break;
                    }
                    if (stop.exists()) {
                        why = "asked to stop";
                        break;
                    }
                }
            } catch (InterruptedException e) {
                // ends the game early, which is harmless
            }
            say(why + ", the game closes");
            FMLCommonHandler.instance().exitJava(3, true);
        }, "benchfilm clock");
        clock.setDaemon(true);
        clock.start();
        MinecraftForge.EVENT_BUS.register(this);
        say("job read, limit " + seconds + " s");
    }

    @SubscribeEvent(priority = EventPriority.LOWEST)
    public void tick(TickEvent.ClientTickEvent event) {
        if (event.phase == TickEvent.Phase.END) {
            run(false);
        }
    }

    @SubscribeEvent(priority = EventPriority.LOWEST)
    public void frame(TickEvent.RenderTickEvent event) {
        if (event.phase == TickEvent.Phase.END) {
            run(true);
        }
    }

    private void run(boolean frame) {
        if (broken) {
            return;
        }
        try {
            if (director == null) {
                director = new Director(job);
            }
            if (frame) {
                ((Director) director).frame();
            } else {
                ((Director) director).tick();
            }
        } catch (Throwable e) {
            broken = true;
            say("failed: " + e);
            e.printStackTrace();
            FMLCommonHandler.instance().exitJava(4, false);
        }
    }

    private static int count(File folder) {
        String[] files = folder.list();
        return files == null ? 0 : files.length;
    }

    static void say(String text) {
        System.out.println("[benchfilm] " + text);
    }
}
