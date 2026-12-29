package modbench.play;

import it.unimi.dsi.fastutil.longs.Long2ByteOpenHashMap;
import it.unimi.dsi.fastutil.longs.Long2DoubleOpenHashMap;
import it.unimi.dsi.fastutil.longs.Long2ObjectOpenHashMap;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.Set;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.MathHelper;
import net.minecraft.util.math.Vec3d;
import net.minecraft.world.WorldServer;

/**
 * What the search for a way has found out about the ground around the player.
 *
 * Each question whether a body fits somewhere makes the game look at all blocks and creatures there, and a search asks for the same place from all
 * sides: on flat ground 14 times. Here each question goes to the game once. The answers are those of Move's own methods. They stay true for the next
 * search as well until the next tick, or until the player does more than look around: a program often tries many places from the same spot.
 */
final class Ground {
    /** Verbs that change nothing in the world. All others end what is known. */
    private static final Set<String> LOOKING = Collections.unmodifiableSet(new HashSet<>(Arrays.asList("move", "status", "inventory", "look", "scan", "map", "inspect")));
    private static final double UNKNOWN = -1e9;
    /** So many places are some 30 MB. */
    private static final int MOST = 400_000;
    private static final byte YES = 1;
    private static final byte NO = 2;

    final WorldServer w;
    final EntityPlayerMP p;
    private final long tick;
    private final Vec3d at;
    private final Long2DoubleOpenHashMap floors = new Long2DoubleOpenHashMap();
    /** For the cell of the feet: heights in it at which a body was tried, each followed by 1 for free or 0. */
    private final Long2ObjectOpenHashMap<double[]> rooms = new Long2ObjectOpenHashMap<>();
    private final Long2ByteOpenHashMap shafts = new Long2ByteOpenHashMap();
    private final Long2ByteOpenHashMap hurting = new Long2ByteOpenHashMap();
    private final Long2ByteOpenHashMap besideHarm = new Long2ByteOpenHashMap();
    private final Long2ByteOpenHashMap climbing = new Long2ByteOpenHashMap();

    private Ground(Bot bot) {
        w = bot.world();
        p = bot.player();
        tick = bot.bench.ticks();
        at = p.func_174791_d();
        floors.defaultReturnValue(UNKNOWN);
    }

    /** What is known here and now, or a new one. */
    static Ground of(Bot bot) {
        Ground g = bot.ground;
        if (g == null || g.w != bot.world() || g.p != bot.player() || g.tick != bot.bench.ticks() || !g.at.equals(g.p.func_174791_d()) || g.floors.size() > MOST) {
            bot.ground = g = new Ground(bot);
        }
        return g;
    }

    /** Before each verb. */
    static void before(Bot bot, String verb) {
        if (!LOOKING.contains(verb)) bot.ground = null;
    }

    double floor(BlockPos c) {
        long key = c.func_177986_g();
        double y = floors.get(key);
        if (y == UNKNOWN) floors.put(key, y = Move.floor(this, c));
        return y;
    }

    /** Whether a body has room in the middle of this column with its feet at this height. */
    boolean free(int x, double y, int z) {
        long key = new BlockPos(x, MathHelper.func_76128_c(y), z).func_177986_g();
        double[] known = rooms.get(key);
        int n = known == null ? 0 : known.length;
        for (int i = 0; i < n; i += 2) if (known[i] == y) return known[i + 1] != 0;
        boolean free = Move.free(w, p, x + 0.5, y, z + 0.5, 1.8);
        double[] more = known == null ? new double[2] : Arrays.copyOf(known, n + 2);
        more[n] = y;
        more[n + 1] = free ? 1 : 0;
        rooms.put(key, more);
        return free;
    }

    /** Whether something can fall through the middle of this cell. */
    boolean shaft(BlockPos c) {
        long key = c.func_177986_g();
        byte known = shafts.get(key);
        if (known == 0) shafts.put(key, known = Move.free(w, p, c.func_177958_n() + 0.5, c.func_177956_o() + 0.5, c.func_177952_p() + 0.5, 0.6) ? YES : NO);
        return known == YES;
    }

    boolean hurts(BlockPos c) {
        long key = c.func_177986_g();
        byte known = hurting.get(key);
        if (known == 0) hurting.put(key, known = Move.hurts(w, c) ? YES : NO);
        return known == YES;
    }

    /** Only for the floor of this cell, so the cell says all. */
    boolean besideHarm(BlockPos c, double floor) {
        long key = c.func_177986_g();
        byte known = besideHarm.get(key);
        if (known == 0) besideHarm.put(key, known = Move.besideHarm(this, c, floor) ? YES : NO);
        return known == YES;
    }

    boolean climbable(BlockPos c) {
        long key = c.func_177986_g();
        byte known = climbing.get(key);
        if (known == 0) climbing.put(key, known = Move.climbable(w, p, c) ? YES : NO);
        return known == YES;
    }
}
