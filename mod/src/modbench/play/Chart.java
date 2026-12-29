package modbench.play;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.TreeMap;
import modbench.ModBench;
import net.minecraft.block.state.IBlockState;
import net.minecraft.util.math.BlockPos;
import net.minecraft.world.WorldServer;
import net.minecraft.world.biome.Biome;

/** The map that a map mod draws on the client: the surface of the land around the player as far as the client has received it. */
final class Chart {
    private static final String LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
    private static final int MAX_SIDE = 65;

    private Chart() { }

    static void register(Map<String, Verb> verbs) {
        if (Rules.PACK.map) verbs.put("map", Chart::map);
    }

    private static Plan map(Bot bot, Args a) {
        WorldServer w = bot.world();
        int far = bot.bench.server.func_184103_al().func_72395_o() * 16;
        int radius = a.integer("radius", Math.min(64, far), 4, far);
        int step = a.integer("step", 8, 1, 32);
        int half = radius / step;
        if (2 * half + 1 > MAX_SIDE) throw new Refused("that is more than " + MAX_SIDE + " cells in a row; use a larger step");
        BlockPos me = new BlockPos(bot.player());
        // Under a roof that covers the whole dimension the map shows the level of the player.
        int from = w.field_73011_w.func_177495_o() ? me.func_177956_o() + 2 : w.func_72940_L() - 1;
        Map<String, Character> letters = new LinkedHashMap<>();
        Map<String, JsonObject> biomes = new TreeMap<>();
        JsonArray rows = new JsonArray();
        JsonArray heights = new JsonArray();
        for (int dz = -half; dz <= half; dz++) {
            StringBuilder row = new StringBuilder();
            JsonArray line = new JsonArray();
            for (int dx = -half; dx <= half; dx++) {
                BlockPos c = surface(w, me.func_177958_n() + dx * step, from, me.func_177952_p() + dz * step);
                if (c == null) {
                    row.append(' ');
                    line.add((Number) null);
                    continue;
                }
                IBlockState s = w.func_180495_p(c);
                String id = String.valueOf(s.func_177230_c().getRegistryName());
                Character letter = letters.get(id);
                if (letter == null) letters.put(id, letter = letters.size() < LETTERS.length() ? LETTERS.charAt(letters.size()) : '?');
                row.append(letter);
                line.add(c.func_177956_o());
                String biome = name(w.func_180494_b(c));
                JsonObject b = biomes.computeIfAbsent(biome, k -> new JsonObject());
                double away = Math.hypot(dx * step, dz * step);
                if (!b.has("away") || b.get("away").getAsDouble() > away) {
                    b.addProperty("away", Math.round(away));
                    JsonArray at = new JsonArray();
                    at.add(c.func_177958_n());
                    at.add(c.func_177952_p());
                    b.add("nearest", at);
                }
                b.addProperty("cells", b.has("cells") ? b.get("cells").getAsInt() + 1 : 1);
            }
            rows.add(row.toString());
            heights.add(line);
        }
        JsonObject o = new JsonObject();
        o.addProperty("x0", me.func_177958_n() - half * step);
        o.addProperty("z0", me.func_177952_p() - half * step);
        o.addProperty("step", step);
        JsonObject legend = new JsonObject();
        letters.forEach((id, letter) -> legend.addProperty(String.valueOf(letter), legend.has("?") && letter == '?' ? "several more" : id));
        o.add("legend", legend);
        o.add("rows", rows);
        if (a.flag("heights", false)) o.add("heights", heights);
        JsonObject all = new JsonObject();
        biomes.forEach(all::add);
        o.add("biomes", all);
        return Plan.now(o);
    }

    /** Its getter exists only in the client. */
    private static String name(Biome biome) {
        try {
            return String.valueOf(ModBench.findField(Biome.class, "field_76791_y").get(biome));
        } catch (ReflectiveOperationException e) {
            return String.valueOf(biome.getRegistryName());
        }
    }

    /** The highest block that a map shows in this column at or below a height, or null where the client knows nothing. */
    private static BlockPos surface(WorldServer w, int x, int from, int z) {
        if (!w.func_175667_e(new BlockPos(x, 0, z))) return null;
        boolean air = false;
        for (int y = Math.min(from, w.func_175726_f(new BlockPos(x, 0, z)).func_76625_h() + 16); y >= 0; y--) {
            BlockPos c = new BlockPos(x, y, z);
            IBlockState s = w.func_180495_p(c);
            // Grass and flowers would hide what they grow on.
            if (s.func_185890_d(w, c) == null && !s.func_185904_a().func_76224_d()) air = true;
            else if (air) return c;
        }
        return null;
    }
}
