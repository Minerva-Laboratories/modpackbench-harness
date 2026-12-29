package modbench;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.io.File;
import java.io.IOException;
import java.net.URL;
import java.net.URLClassLoader;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import net.minecraftforge.common.MinecraftForge;
import net.minecraftforge.event.world.BlockEvent;
import net.minecraftforge.fml.common.eventhandler.EventPriority;
import net.minecraftforge.fml.common.eventhandler.SubscribeEvent;

/**
 * Loads modbench.play from a folder, or from the mod's own jar, and swaps it while the server runs.
 * The agent tokens live here, so they stay valid across a reload.
 */
final class PlayHost {
    /** Takes modbench.play from its own folder first, and everything else from the game. */
    private static final class ChildFirst extends URLClassLoader {
        ChildFirst(URL[] urls, ClassLoader parent) {
            super(urls, parent);
        }

        @Override
        protected Class<?> loadClass(String name, boolean resolve) throws ClassNotFoundException {
            if (!name.startsWith("modbench.play.")) return super.loadClass(name, resolve);
            synchronized (getClassLoadingLock(name)) {
                Class<?> c = findLoadedClass(name);
                if (c == null) c = findClass(name);
                if (resolve) resolveClass(c);
                return c;
            }
        }
    }

    private final ModBench bench;
    private final Map<String, String> nameByToken = new ConcurrentHashMap<>();
    private final Map<String, String> tokenByName = new LinkedHashMap<>();
    private String folder = System.getProperty("modbench.play", "");
    private volatile PlayCode code;

    PlayHost(ModBench bench) {
        this.bench = bench;
        MinecraftForge.EVENT_BUS.register(new Listener(this));
    }

    /** Forge cannot call into the reloadable code, so the events it needs are handed on from here. */
    public static final class Listener {
        private final PlayHost host;

        Listener(PlayHost host) {
            this.host = host;
        }

        @SubscribeEvent(priority = EventPriority.LOWEST)
        public void onBreak(BlockEvent.BreakEvent event) {
            if (host.code != null) host.code.onBreak(event);
        }

        @SubscribeEvent(priority = EventPriority.LOWEST)
        public void onPlace(BlockEvent.PlaceEvent event) {
            if (host.code != null) host.code.onPlace(event);
        }
    }

    boolean handles(JsonObject a) {
        String verb = a.get("verb").getAsString();
        return verb.startsWith("campaign_") || verb.equals("export_recipes");
    }

    ModBench.Outcome admin(JsonObject a) throws Exception {
        JsonObject out = new JsonObject();
        switch (a.get("verb").getAsString()) {
            case "campaign_reload":
                if (a.has("classes")) folder = a.get("classes").getAsString();
                unload();
                code = null;
                JsonArray again = new JsonArray();
                for (String online : tokenByName.keySet()) {
                    code().start(online);
                    again.add(online);
                }
                code();
                out.add("players", again);
                break;
            case "campaign_start":
                String name = a.has("name") ? a.get("name").getAsString() : "Player";
                if (!name.matches("[A-Za-z0-9_]{3,16}")) throw new IllegalArgumentException("not a player name");
                String token = tokenByName.get(name);
                if (token == null) {
                    out = code().start(name);
                    token = ModBench.newToken();
                    tokenByName.put(name, token);
                    nameByToken.put(token, name);
                } else {
                    out.addProperty("already_online", true);
                }
                out.addProperty("token", token);
                break;
            default:
                return code().admin(a);
        }
        JsonObject reply = out;
        return new ModBench.Outcome(0, reply::toString);
    }

    ModBench.Agent agent(String token) {
        String name = nameByToken.get(token);
        return name == null ? null : a -> code().act(name, a);
    }

    void tick() {
        if (code != null) code.tick();
    }

    void unload() {
        if (code != null) code.unload();
    }

    private PlayCode code() throws Exception {
        if (code == null) {
            URL from = folder.isEmpty() ? PlayHost.class.getProtectionDomain().getCodeSource().getLocation()
                    : new File(folder).toURI().toURL();
            code = (PlayCode) new ChildFirst(new URL[] {jarOnly(from)}, PlayHost.class.getClassLoader())
                    .loadClass("modbench.play.Campaign").getConstructor(ModBench.class).newInstance(bench);
        }
        return code;
    }

    /** The code source of a class in a jar can be "jar:file:x.jar!/a/B.class": the loader needs "file:x.jar". */
    private static URL jarOnly(URL url) throws IOException {
        String s = url.toString();
        return s.startsWith("jar:") ? new URL(s.substring(4, s.indexOf("!/"))) : url;
    }
}
