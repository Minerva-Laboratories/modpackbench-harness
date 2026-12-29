package modbench.play;

import com.feed_the_beast.ftblib.lib.data.ForgePlayer;
import com.feed_the_beast.ftblib.lib.data.ForgeTeam;
import com.feed_the_beast.ftblib.lib.data.Universe;
import com.feed_the_beast.ftblib.lib.math.ChunkDimPos;
import com.feed_the_beast.ftbutilities.data.ClaimedChunk;
import com.feed_the_beast.ftbutilities.data.ClaimedChunks;
import com.feed_the_beast.ftbutilities.data.FTBUtilitiesTeamData;
import com.feed_the_beast.ftbutilities.net.MessageClaimedChunksModify;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collection;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.OptionalInt;
import java.util.Set;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.util.math.ChunkPos;

/**
 * FTB Utilities: the screen with the claimed chunks. It shows 15 by 15 chunks around the player, and a click or a drag over them sends the
 * message that is used here, so the limits and rules are those of the mod.
 */
final class Claims implements Part {
    /** In the order of the numbers in the mod's message. */
    private static final List<String> ACTIONS = Arrays.asList("claim", "unclaim", "load", "unload");
    /** Chunks that the screen shows on each side of the player. */
    private static final int FAR = 7;

    @Override
    public void register(Map<String, Verb> verbs) {
        if (!Rules.PACK.chunks) return;
        verbs.put("chunks", (bot, a) -> Plan.now(show(bot)));
        verbs.put("chunks_set", Claims::set);
    }

    private static ForgeTeam team(Bot bot) {
        ForgePlayer p = Universe.get().getPlayer(bot.player());
        if (!ClaimedChunks.isActive() || !p.hasTeam()) throw new Refused("you have no team, and only a team can claim chunks");
        return p.team;
    }

    private static ClaimedChunk at(int x, int z, int dimension) {
        return ClaimedChunks.instance.getChunk(new ChunkDimPos(x, z, dimension));
    }

    private static JsonArray pair(int x, int z) {
        JsonArray a = new JsonArray();
        a.add(x);
        a.add(z);
        return a;
    }

    private static JsonObject show(Bot bot) {
        ForgeTeam team = team(bot);
        ClaimedChunks.instance.processQueue();  // after a new start of the server the mod takes in the claims it read with the first tick, and time stands still
        EntityPlayerMP p = bot.player();
        int cx = chunk(p.field_70165_t), cz = chunk(p.field_70161_v), dimension = p.field_71093_bK;
        JsonObject o = new JsonObject();
        o.add("chunk", pair(cx, cz));
        o.addProperty("dimension", dimension);
        JsonArray mine = new JsonArray();
        int loaded = 0;
        for (ClaimedChunk c : ClaimedChunks.instance.getTeamChunks(team, OptionalInt.empty())) {
            JsonObject one = new JsonObject();
            one.add("chunk", pair(c.getPos().posX, c.getPos().posZ));
            one.addProperty("dimension", c.getPos().dim);
            one.addProperty("loaded", c.isLoaded());
            if (c.isLoaded()) loaded++;
            mine.add(one);
        }
        FTBUtilitiesTeamData data = FTBUtilitiesTeamData.get(team);
        o.addProperty("claimed", mine.size());
        o.addProperty("max_claimed", data.getMaxClaimChunks());
        o.addProperty("loaded", loaded);
        o.addProperty("max_loaded", data.getMaxChunkloaderChunks());
        o.add("mine", mine);
        o.addProperty("x0", cx - FAR);
        o.addProperty("z0", cz - FAR);
        JsonArray rows = new JsonArray();
        for (int z = cz - FAR; z <= cz + FAR; z++) {
            StringBuilder row = new StringBuilder();
            for (int x = cx - FAR; x <= cx + FAR; x++) {
                ClaimedChunk c = at(x, z, dimension);
                row.append(c == null ? '.' : !c.getTeam().equals(team) ? 'x' : c.isLoaded() ? 'L' : 'C');
            }
            rows.add(row.toString());
        }
        o.add("rows", rows);
        return o;
    }

    private static int chunk(double at) {
        return (int) Math.floor(at / 16);
    }

    private static Plan set(Bot bot, Args a) {
        ForgeTeam team = team(bot);
        String action = a.text("action");
        if (!ACTIONS.contains(action)) throw new Refused("action must be claim, unclaim, load or unload");
        EntityPlayerMP p = bot.player();
        int cx = chunk(p.field_70165_t), cz = chunk(p.field_70161_v), dimension = p.field_71093_bK;
        Set<ChunkPos> chunks = new LinkedHashSet<>();
        try {
            for (JsonElement e : a.json.getAsJsonArray("chunks")) {
                JsonArray two = e.getAsJsonArray();
                if (two.size() != 2) throw new IllegalStateException();
                chunks.add(new ChunkPos(two.get(0).getAsInt(), two.get(1).getAsInt()));
            }
        } catch (RuntimeException e) {
            throw new Refused("chunks must be a list of [x, z], the numbers of chunks: a block's x and z divided by 16 and rounded down");
        }
        if (chunks.isEmpty()) throw new Refused("chunks is empty");
        for (ChunkPos c : chunks) {
            if (Math.abs((long) c.field_77276_a - cx) > FAR || Math.abs((long) c.field_77275_b - cz) > FAR) {
                throw new Refused("chunk " + c.field_77276_a + " " + c.field_77275_b + " is not on the screen: it shows up to " + FAR
                        + " chunks from yours, which is " + cx + " " + cz);
            }
        }
        for (Part part : Parts.ALL) part.checkFree(bot);
        Plan plan = new Plan();
        // The mod takes in a new claim with the next tick, and only then the chunk can be loaded.
        if (action.equals("load")) plan.run(() -> send(bot, "claim", chunks)).ticks(2);
        return plan.run(() -> send(bot, action, chunks)).ticks(2).end(o -> {
            JsonArray failed = new JsonArray();
            for (ChunkPos c : chunks) {
                ClaimedChunk now = at(c.field_77276_a, c.field_77275_b, dimension);
                boolean mine = now != null && now.getTeam().equals(team);
                boolean ok = action.equals("claim") ? mine : action.equals("unclaim") ? now == null
                        : action.equals("load") ? mine && now.isLoaded() : !mine || !now.isLoaded();
                if (!ok) failed.add(pair(c.field_77276_a, c.field_77275_b));
            }
            JsonObject now = show(bot);
            for (String key : Arrays.asList("claimed", "max_claimed", "loaded", "max_loaded", "x0", "z0", "rows")) o.add(key, now.get(key));
            if (failed.size() > 0) o.add("refused", failed);
        });
    }

    private static void send(Bot bot, String action, Collection<ChunkPos> chunks) {
        EntityPlayerMP p = bot.player();
        new MessageClaimedChunksModify(chunk(p.field_70165_t) - FAR, chunk(p.field_70161_v) - FAR, ACTIONS.indexOf(action), new ArrayList<>(chunks))
                .onMessage(p);
    }
}
