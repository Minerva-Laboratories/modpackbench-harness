package modbench.play;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.lang.management.ManagementFactory;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.Map;
import net.minecraft.server.MinecraftServer;
import net.minecraft.world.WorldServer;

/**
 * How hard the server works: what a server owner sees with /forge tps and the debug screen, and the memory and load of the computer. Only
 * totals, so that it tells nothing about places that the player has not seen.
 *
 * The times are those that Forge keeps for each dimension. Its time for the whole tick is of no use here, because the game stands still
 * inside a tick while the model thinks. No listener of our own either: this code has a class loader of its own, which Forge's listeners
 * cannot use.
 */
final class Performance {
    /** Ticks that Forge remembers. */
    private static final int RECENT = 100;
    private static final double MS = 1e6;

    private Performance() { }

    static void register(Map<String, Verb> verbs) {
        verbs.put("performance", (bot, a) -> Plan.now(show(bot.bench.server)));
    }

    private static double round(double n) {
        return Math.round(n * 10) / 10.0;
    }

    private static JsonObject show(MinecraftServer server) {
        int now = server.func_71259_af();
        int n = Math.min(now, RECENT);
        double[] ticks = new double[RECENT];
        JsonArray worlds = new JsonArray();
        for (WorldServer w : server.field_71305_c) {
            if (w == null) continue;
            JsonObject one = new JsonObject();
            int dimension = w.field_73011_w.getDimension();
            one.addProperty("dimension", dimension);
            one.addProperty("name", w.field_73011_w.func_186058_p().func_186065_b());
            one.addProperty("chunks", w.func_72863_F().func_73152_e());
            one.addProperty("entities", w.field_72996_f.size());
            one.addProperty("machines", w.field_175730_i.size());
            long[] own = server.worldTickTimes.get(dimension);
            if (own != null && own.length == RECENT && n > 0) {
                double sum = 0;
                for (int i = 0; i < n; i++) {
                    double ms = own[Math.floorMod(now - i, RECENT)] / MS;
                    ticks[i] += ms;
                    sum += ms;
                }
                one.addProperty("ms_per_tick", round(sum / n));
            }
            worlds.add(one);
        }
        JsonObject o = new JsonObject();
        if (n > 0) {
            double sum = 0, worst = 0;
            for (int i = 0; i < n; i++) {
                sum += ticks[i];
                worst = Math.max(worst, ticks[i]);
            }
            o.addProperty("ms_per_tick", round(sum / n));
            o.addProperty("slowest_ms", round(worst));
            o.addProperty("tps", round(Math.min(20, 1000 * n / Math.max(sum, 1))));
        }
        o.addProperty("ticks_measured", n);
        o.add("dimensions", worlds);
        Runtime java = Runtime.getRuntime();
        JsonObject game = new JsonObject();
        game.addProperty("used_mb", (java.totalMemory() - java.freeMemory()) >> 20);
        game.addProperty("max_mb", java.maxMemory() >> 20);
        o.add("game_memory", game);
        o.add("computer", computer());
        return o;
    }

    private static JsonObject computer() {
        JsonObject o = new JsonObject();
        try {
            for (String line : Files.readAllLines(Paths.get("/proc/meminfo"))) {
                String[] words = line.split("\\s+");
                if (words[0].equals("MemAvailable:")) o.addProperty("free_memory_mb", Long.parseLong(words[1]) >> 10);
                if (words[0].equals("MemTotal:")) o.addProperty("memory_mb", Long.parseLong(words[1]) >> 10);
            }
        } catch (IOException e) {
            o.addProperty("memory", "not known");
        }
        o.addProperty("processors", Runtime.getRuntime().availableProcessors());
        o.addProperty("busy_processors", round(ManagementFactory.getOperatingSystemMXBean().getSystemLoadAverage()));
        return o;
    }
}
