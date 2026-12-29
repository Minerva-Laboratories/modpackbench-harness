package modbench.play;

import com.google.gson.JsonArray;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.PriorityQueue;
import java.util.function.Predicate;
import net.minecraft.block.material.Material;
import net.minecraft.block.state.IBlockState;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.util.math.AxisAlignedBB;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.MathHelper;
import net.minecraft.util.math.Vec3d;
import net.minecraft.world.WorldServer;

/** Walking, swimming, flying and turning. The path is planned on real collision boxes and then taken with the movement keys. */
final class Move {
    private static final int MAX_NODES = 20000;
    /** A player makes this much of a detour, in blocks, for each step that does not lead along lava or fire. */
    private static final double HARM = 3;
    private static final int[][] SIDES = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};
    private static final double STEP = 0.6;
    private static final double JUMP = 1.2;
    /** How far a swimmer comes out of the water by holding the jump key: half a block above the cell over it. */
    private static final double BOB = 0.4;
    /** How far hands reach. */
    private static final double REACH = 4.5;
    /** A fall of 3 blocks does not hurt. */
    private static final int MAX_DROP = 3;
    private static final int DEEPEST = 128;
    private static final double WORLD_EDGE = 6e7;
    /** Farmland, paths and soul sand are a little lower than a block. Who stands on them is in the cell above. */
    static final double SUNK = 0.13;

    /** A place to stand: a cell and the height of the feet. */
    static final class Node {
        final BlockPos cell;
        final double y;
        final Node from;
        final double cost;
        final double rank;

        Node(BlockPos cell, double y, Node from, double cost, double rank) {
            this.cell = cell;
            this.y = y;
            this.from = from;
            this.cost = cost;
            this.rank = rank;
        }

        double x() {
            return cell.func_177958_n() + 0.5;
        }

        double z() {
            return cell.func_177952_p() + 0.5;
        }
    }

    private Move() { }

    static void register(Map<String, Verb> verbs) {
        verbs.put("move", Move::move);
        verbs.put("turn", Move::turn);
        verbs.put("walk", Move::walk);
        verbs.put("fly", Move::toggleFlight);
    }

    /** Turn the head so that the player looks at the point. */
    static void face(EntityPlayerMP p, Vec3d target) {
        Vec3d d = target.func_178788_d(p.func_174824_e(1));
        double flat = Math.sqrt(d.field_72450_a * d.field_72450_a + d.field_72449_c * d.field_72449_c);
        float yaw = flat < 1e-6 ? p.field_70177_z
                : (float) Math.toDegrees(MathHelper.func_181159_b(d.field_72449_c, d.field_72450_a)) - 90;
        look(p, yaw, (float) -Math.toDegrees(MathHelper.func_181159_b(d.field_72448_b, flat)));
    }

    static void look(EntityPlayerMP p, float yaw, float pitch) {
        p.field_70177_z = MathHelper.func_76142_g(yaw);
        p.field_70125_A = MathHelper.func_76131_a(pitch, -90, 90);
        p.field_70759_as = p.field_70177_z;
    }

    private static Plan turn(Bot bot, Args a) {
        if (a.has("yaw")) {
            float yaw = a.angle("yaw");
            float pitch = a.angle("pitch");
            return new Plan().run(() -> look(bot.player(), yaw, pitch)).ticks(1);
        }
        Vec3d at = new Vec3d(a.number("x"), a.number("y"), a.number("z"));
        if (at.func_72433_c() > WORLD_EDGE) throw new Refused("there is nothing that far away");
        // Whole numbers name a block; its middle is meant.
        boolean block = at.field_72450_a == Math.rint(at.field_72450_a) && at.field_72448_b == Math.rint(at.field_72448_b)
                && at.field_72449_c == Math.rint(at.field_72449_c);
        Vec3d target = block ? at.func_72441_c(0.5, 0.5, 0.5) : at;
        return new Plan().run(() -> face(bot.player(), target)).ticks(1);
    }

    private static Plan move(Bot bot, Args a) {
        BlockPos goal = a.pos();
        EntityPlayerMP p = bot.player();
        double near = a.has("near") ? a.number("near") : 0;
        if (near < 0 || near > 64) throw new Refused("near must be between 0 and 64");
        if (p.func_184218_aH()) throw new Refused("you are riding something; sneak to get off");
        bot.closeWindow();
        Vec3d middle = new Vec3d(goal).func_72441_c(0.5, 0.5, 0.5);
        double eyes = p.func_70047_e();
        Plan plan = new Plan();
        if (p.field_71075_bZ.field_75101_c && p.field_71075_bZ.field_75100_b) return fly(bot, plan, goal, near);
        // "near" counts from the eyes to the middle of the block, so near=4 is a place from where hands reach it.
        Predicate<Node> done = near == 0 ? n -> n.cell.equals(goal)
                : n -> middle.func_72438_d(new Vec3d(n.x(), n.y + eyes, n.z())) <= near;
        int maxDrop = a.integer("max_drop", MAX_DROP, 0, 64);
        follow(bot, plan, near == 0 || near > REACH ? path(bot, goal, done, maxDrop) : pathToSight(bot, goal, done, maxDrop), a.flag("sprint", false));
        int world = p.field_71093_bK;
        plan.end(o -> {
            o.add("position", Bot.vec(bot.player().func_174791_d()));
            if (bot.player().field_71093_bK != world) o.addProperty("now_in", bot.world().field_73011_w.func_186058_p().func_186065_b());
        });
        return plan;
    }

    /** Who goes near a block wants to use it: a place from where it is in sight, or else any place that is near. */
    private static List<Node> pathToSight(Bot bot, BlockPos goal, Predicate<Node> done, int maxDrop) {
        WorldServer w = bot.world();
        double eyes = bot.player().func_70047_e();
        if (w.func_175667_e(goal) && !w.func_175623_d(goal)) {
            try {
                return path(bot, goal, done.and(n -> Hands.sees(w, new Vec3d(n.x(), n.y + eyes, n.z()), goal, REACH)), maxDrop);
            } catch (Refused e) {
                // It is buried or behind something.
            }
        }
        return path(bot, goal, done, maxDrop);
    }

    /** Press the keys that take the player from place to place. */
    private static void follow(Bot bot, Plan plan, List<Node> path, boolean sprint) {
        int[] at = {0};
        int[] stuck = {0};
        double[] best = {Double.MAX_VALUE};
        int world = bot.player().field_71093_bK;
        plan.step(() -> {
            EntityPlayerMP me = bot.player();
            if (me.func_110143_aJ() <= 0) throw new Refused("you died on the way" + bot.causes());
            if (bot.inDanger()) {
                stop(bot);
                throw new Refused("you stopped on the way because you lost half of your health" + bot.causes());
            }
            if (at[0] >= path.size() || me.field_71093_bK != world) return stop(bot);  // some portals act at the first touch
            Node n = path.get(at[0]);
            double dx = n.x() - me.field_70165_t;
            double dz = n.z() - me.field_70161_v;
            double dy = n.y - me.field_70163_u;
            double flat = Math.sqrt(dx * dx + dz * dz);
            boolean last = at[0] == path.size() - 1;
            boolean climb = me.func_70617_f_() || me.func_70090_H();
            if (flat < (last ? 0.2 : 0.35) && Math.abs(dy) < (climb ? 0.4 : 0.1) && (climb || me.field_70122_E)) {
                at[0]++;
                stuck[0] = 0;
                best[0] = Double.MAX_VALUE;
                return at[0] >= path.size() && stop(bot);
            }
            double left = flat + Math.abs(dy);
            if (left < best[0] - 0.01) {
                best[0] = left;
                stuck[0] = 0;
            } else if (++stuck[0] > (climb ? 200 : 40)) {
                // A fall into water carries the player down before it can swim, so that takes longer.
                throw new Refused("something is in the way at " + n.cell.func_177958_n() + " " + n.cell.func_177956_o()
                        + " " + n.cell.func_177952_p() + "; you stopped before it");
            }
            // Slow down at the end, so that the player does not slide past the middle of the cell.
            bot.forward = flat < 0.05 ? 0 : (float) Math.min(1, last ? Math.max(0.15, flat * 2) : 1);
            bot.sprint = sprint && straight(path, at[0]);
            if (flat >= 0.05) {
                look(me, (float) Math.toDegrees(MathHelper.func_181159_b(dz, dx)) - 90, 0);
            }
            // A swimmer in front of an edge has to come up all the way to it.
            bot.jump = dy > STEP && (me.field_70122_E || climb) || climb && (dy > 0.1 || dy > 0 && me.field_70123_F && me.func_70090_H());
            if (me.func_70617_f_() && dy > 0.1) push(bot, me);
            return false;
        });
    }

    /** Sprinting carries the player on, so it is only used where the way goes on in the same direction. */
    private static boolean straight(List<Node> path, int i) {
        if (i + 2 >= path.size()) return false;
        Node a = path.get(i);
        Node b = path.get(i + 1);
        Node c = path.get(i + 2);
        return b.x() - a.x() == c.x() - b.x() && b.z() - a.z() == c.z() - b.z() && Math.abs(c.y - a.y) < STEP
                && Math.abs(b.y - a.y) < STEP;
    }

    /** Add the steps that put the player on an exact point. It sneaks for the last bit, so it cannot fall off an edge. */
    static void standAt(Bot bot, Plan plan, double x, double z) {
        EntityPlayerMP p = bot.player();
        if (Math.hypot(x - p.field_70165_t, z - p.field_70161_v) > 0.7) {
            Node nearest = null;
            for (Node n : around(bot, 5)) {
                if (nearest == null || Math.hypot(x - n.x(), z - n.z()) < Math.hypot(x - nearest.x(), z - nearest.z())) nearest = n;
            }
            follow(bot, plan, back(nearest), false);
        }
        plan.run(() -> bot.setSneaking(true));
        int[] left = {80};
        plan.step(() -> {
            EntityPlayerMP me = bot.player();
            double dx = x - me.field_70165_t;
            double dz = z - me.field_70161_v;
            double d = Math.hypot(dx, dz);
            if (d < 0.01 || left[0]-- <= 0) return stop(bot);
            look(me, (float) Math.toDegrees(MathHelper.func_181159_b(dz, dx)) - 90, 0);
            bot.forward = (float) Math.min(1, d * 8);
            return false;
        });
        plan.until(() -> Math.abs(bot.player().field_70159_w) + Math.abs(bot.player().field_70179_y) < 0.003, 20);
        plan.run(() -> bot.setSneaking(false)).ticks(1);
    }

    /** Hold the movement keys for some ticks, whatever happens. */
    private static Plan walk(Bot bot, Args a) {
        int ticks = a.integer("ticks", 1, 1200);
        float yaw = a.has("yaw") ? a.angle("yaw") : bot.player().field_70177_z;
        int forward = a.integer("forward", 1, -1, 1);
        int strafe = a.integer("strafe", 0, -1, 1);
        boolean sprint = a.flag("sprint", false);
        boolean jump = a.flag("jump", false);
        bot.closeWindow();
        int[] left = {ticks};
        return new Plan().step(() -> {
            EntityPlayerMP p = bot.player();
            if (left[0]-- <= 0 || p.func_110143_aJ() <= 0) return stop(bot);
            look(p, yaw, p.field_70125_A);
            bot.forward = forward;
            bot.strafe = strafe;
            bot.sprint = sprint;
            bot.jump = jump;
            return false;
        }).end(o -> {
            o.add("position", Bot.vec(bot.player().func_174791_d()));
            o.addProperty("on_ground", bot.player().field_70122_E);
        });
    }

    /** A ladder only carries a player up who walks against the wall behind it. */
    private static void push(Bot bot, EntityPlayerMP me) {
        for (int[] d : new int[][] {{0, 1, 0}, {-1, 0, 90}, {0, -1, 180}, {1, 0, -90}}) {
            double x = me.field_70165_t + d[0] * 0.35;
            double z = me.field_70161_v + d[1] * 0.35;
            if (free(bot.world(), me, x, me.field_70163_u + 0.01, z, 1.8)) continue;
            look(me, d[2], 0);
            bot.forward = 1;
            return;
        }
    }

    private static boolean stop(Bot bot) {
        bot.letGo();
        return true;
    }

    // --- Flight ------------------------------------------------------------------------------------------

    /** Pressing the jump key twice starts and ends flight, for a player who can fly. */
    private static Plan toggleFlight(Bot bot, Args a) {
        boolean on = a.flag("on", true);
        if (!bot.player().field_71075_bZ.field_75101_c) throw new Refused("you cannot fly");
        bot.closeWindow();
        Plan p = new Plan();
        if (on && bot.player().field_70122_E) p.run(() -> bot.jump = true).ticks(4);
        p.run(() -> {
            bot.jump = false;
            bot.sendFlying(on);
        }).ticks(3);
        return p.end(o -> {
            o.addProperty("flying", bot.player().field_71075_bZ.field_75100_b);
            o.add("position", Bot.vec(bot.player().func_174791_d()));
        });
    }

    private static Plan fly(Bot bot, Plan plan, BlockPos goal, double near) {
        List<Vec3d> path = airPath(bot, goal, near);
        int[] at = {0};
        double[] best = {Double.MAX_VALUE};
        int[] stuck = {0};
        plan.step(() -> {
            EntityPlayerMP me = bot.player();
            if (!me.field_71075_bZ.field_75100_b) throw new Refused("you stopped flying on the way");
            Vec3d here = me.func_174791_d();
            // Head for the furthest point of the path that lies in a free straight line.
            int next = at[0];
            while (next + 1 < path.size() && next < at[0] + 16 && clear(bot, here, path.get(next + 1))) next++;
            if (next > at[0]) {
                at[0] = next;
                best[0] = Double.MAX_VALUE;
            }
            boolean last = at[0] == path.size() - 1;
            Vec3d d = path.get(at[0]).func_178788_d(here);
            double left = d.func_72433_c();
            if (left < 0.25 && last) return stop(bot);
            if (left < best[0] - 0.01) {
                best[0] = left;
                stuck[0] = 0;
            } else if (++stuck[0] > 60) {
                throw new Refused("something is in the way; you hang at " + Bot.vec(here));
            }
            // The body keeps nine tenths of its speed every tick, so the keys correct the speed and not the place.
            double wantX = d.field_72450_a * 0.12 - me.field_70159_w;
            double wantZ = d.field_72449_c * 0.12 - me.field_70179_y;
            double push = Math.hypot(wantX, wantZ);
            if (push > 1e-3) look(me, (float) Math.toDegrees(MathHelper.func_181159_b(wantZ, wantX)) - 90, 0);
            bot.forward = (float) Math.min(1, push / me.field_71075_bZ.func_75093_a());
            double rise = d.field_72448_b - me.field_70181_x * 1.5;
            bot.jump = rise > 0.15;
            bot.descend = rise < -0.15;
            return false;
        });
        plan.end(o -> o.add("position", Bot.vec(bot.player().func_174791_d())));
        return plan;
    }

    private static Vec3d hover(BlockPos c) {
        return new Vec3d(c.func_177958_n() + 0.5, c.func_177956_o() + 0.1, c.func_177952_p() + 0.5);
    }

    private static boolean clear(Bot bot, Vec3d from, Vec3d to) {
        Vec3d d = to.func_178788_d(from);
        int steps = (int) Math.ceil(d.func_72433_c() / 0.3);
        for (int i = 1; i <= steps; i++) {
            Vec3d at = from.func_178787_e(d.func_186678_a((double) i / steps));
            if (!free(bot.world(), bot.player(), at.field_72450_a, at.field_72448_b, at.field_72449_c, 1.8)) return false;
        }
        return true;
    }

    private static List<Vec3d> airPath(Bot bot, BlockPos goal, double near) {
        EntityPlayerMP p = bot.player();
        WorldServer w = bot.world();
        BlockPos start = new BlockPos(p.field_70165_t, p.field_70163_u, p.field_70161_v);
        Vec3d middle = new Vec3d(goal).func_72441_c(0.5, 0.5, 0.5);
        PriorityQueue<Node> open = new PriorityQueue<>((l, r) -> Double.compare(l.rank, r.rank));
        Map<BlockPos, Double> seen = new HashMap<>();
        open.add(new Node(start, 0, null, 0, distance(start, goal)));
        seen.put(start, 0.0);
        while (!open.isEmpty() && seen.size() < MAX_NODES) {
            Node n = open.poll();
            Vec3d at = hover(n.cell);
            if (near == 0 ? n.cell.equals(goal) : middle.func_72438_d(at.func_72441_c(0, p.func_70047_e(), 0)) <= near) {
                List<Vec3d> out = new ArrayList<>();
                for (Node i = n; i != null; i = i.from) out.add(hover(i.cell));
                Collections.reverse(out);
                return out;
            }
            for (net.minecraft.util.EnumFacing f : net.minecraft.util.EnumFacing.values()) {
                BlockPos c = n.cell.func_177972_a(f);
                double cost = n.cost + 1;
                Double old = seen.get(c);
                if (old != null && old <= cost || !w.func_175667_e(c)) continue;
                Vec3d h = hover(c);
                if (!free(w, p, h.field_72450_a, h.field_72448_b, h.field_72449_c, 1.8) || hurts(w, c)) continue;
                seen.put(c, cost);
                // The estimate counts a little more than the way so far: a good path is enough, and it is found sooner.
                open.add(new Node(c, 0, n, cost, cost + 1.5 * distance(c, goal)));
            }
        }
        throw new Refused("no way to fly there");
    }

    // --- Path finding ------------------------------------------------------------------------------------

    private static List<Node> path(Bot bot, BlockPos goal, Predicate<Node> done, int maxDrop) {
        EntityPlayerMP p = bot.player();
        WorldServer w = bot.world();
        Ground ground = Ground.of(bot);
        BlockPos start = new BlockPos(p.field_70165_t, p.field_70163_u + SUNK, p.field_70161_v);
        PriorityQueue<Node> open = new PriorityQueue<>((l, r) -> Double.compare(l.rank, r.rank));
        Map<BlockPos, Double> seen = new HashMap<>();
        Node first = new Node(start, p.field_70163_u, null, 0, distance(start, goal));
        open.add(first);
        seen.put(start, 0.0);
        Node closest = first;
        while (!open.isEmpty() && seen.size() < MAX_NODES) {
            Node n = open.poll();
            if (done.test(n)) {
                return back(n);
            }
            if (distance(n.cell, goal) < distance(closest.cell, goal)) closest = n;
            for (Node next : neighbours(ground, n, goal, maxDrop)) {
                Double old = seen.get(next.cell);
                if (old != null && old <= next.cost) continue;
                seen.put(next.cell, next.cost);
                open.add(next);
            }
        }
        JsonArray c = new JsonArray();
        c.add(closest.cell.func_177958_n());
        c.add(closest.cell.func_177956_o());
        c.add(closest.cell.func_177952_p());
        throw new Refused("no way to walk there; the closest place you can stand is " + c + ". " + why(w, closest.cell, goal, maxDrop));
    }

    /** What a player would see: what stands where the player wants to be, a missing floor, or a block in the way of the last step. */
    private static String why(WorldServer w, BlockPos from, BlockPos to, int maxDrop) {
        if (!w.func_175667_e(to)) return "That land is not loaded; go in stages";
        for (int y = 0; y < 2; y++) {
            if (fills(w, to.func_177981_b(y))) return named(w, to.func_177981_b(y)) + (y == 0 ? " is at that place; move next to it, or use near" : " is where your head would be");
        }
        int down = 1;
        while (down < 40 && !fills(w, to.func_177979_c(down)) && !w.func_180495_p(to.func_177979_c(down)).func_185904_a().func_76224_d()) down++;
        if (down > 1) return "There is no floor under it" + (down == 40 ? "" : ": the next one is " + (down - 1) + (down == 2 ? " block" : " blocks") + " lower, for your feet at y " + (to.func_177956_o() - down + 1));
        int x = to.func_177958_n() - from.func_177958_n();
        int z = to.func_177952_p() - from.func_177952_p();
        int up = to.func_177956_o() - from.func_177956_o();
        if (Math.abs(x) + Math.abs(z) == 1) {
            for (int y = 2; y <= 1 - up; y++) if (fills(w, to.func_177981_b(y))) return "To step down there, " + named(w, to.func_177981_b(y)) + " has to go: your head passes at that height";
            for (int y = 2; y <= 1 + up; y++) if (fills(w, from.func_177981_b(y))) return "To jump up there, " + named(w, from.func_177981_b(y)) + " over that closest place has to go";
            if (up > 1) return "It is " + up + " blocks higher than that closest place; you can jump up one";
            if (-up > maxDrop) return "It is " + -up + " blocks lower than that closest place, see max_drop";
        }
        if (Math.abs(x) == 1 && Math.abs(z) == 1) {
            for (BlockPos side : new BlockPos[] {from.func_177982_a(x, 0, 0), from.func_177982_a(0, 0, z)}) {
                if (hurts(w, side)) return "At the corner on the way there you would touch " + named(w, side);
            }
        }
        return "Something is in the way between the two, or the way is longer than the search goes";
    }

    private static boolean fills(WorldServer w, BlockPos c) {
        AxisAlignedBB b = w.func_180495_p(c).func_185890_d(w, c);
        return b != null && b.field_72337_e - b.field_72338_b > 0.2;
    }

    private static String named(WorldServer w, BlockPos c) {
        return w.func_180495_p(c).func_177230_c().getRegistryName() + " at " + Hands.text(c);
    }

    private static List<Node> back(Node n) {
        List<Node> out = new ArrayList<>();
        for (Node i = n; i != null; i = i.from) out.add(i);
        Collections.reverse(out);
        // The first cell is only a goal when the player shall stand in the middle of it.
        if (out.size() > 1) out.remove(0);
        return out;
    }

    /** The places the player can walk to within some steps, on about the same height. */
    static List<Node> around(Bot bot, double steps) {
        EntityPlayerMP p = bot.player();
        Ground ground = Ground.of(bot);
        BlockPos start = new BlockPos(p.field_70165_t, p.field_70163_u + SUNK, p.field_70161_v);
        PriorityQueue<Node> open = new PriorityQueue<>((l, r) -> Double.compare(l.cost, r.cost));
        Map<BlockPos, Double> seen = new HashMap<>();
        List<Node> out = new ArrayList<>();
        open.add(new Node(start, p.field_70163_u, null, 0, 0));
        seen.put(start, 0.0);
        while (!open.isEmpty()) {
            Node n = open.poll();
            if (n.cost > steps) break;
            out.add(n);
            for (Node next : neighbours(ground, n, start, 1)) {
                Double old = seen.get(next.cell);
                if (old != null && old <= next.cost) continue;
                seen.put(next.cell, next.cost);
                open.add(next);
            }
        }
        return out;
    }

    private static double distance(BlockPos a, BlockPos b) {
        return Math.sqrt(a.func_177951_i(b));
    }

    private static List<Node> neighbours(Ground g, Node n, BlockPos goal, int maxDrop) {
        WorldServer w = g.w;
        EntityPlayerMP p = g.p;
        List<Node> out = new ArrayList<>();
        int nx = n.cell.func_177958_n();
        int nz = n.cell.func_177952_p();
        // Over the water there is nothing to jump from.
        double jump = liquid(w, n.cell.func_177977_b()) && !g.climbable(n.cell) && Double.isNaN(g.floor(n.cell)) ? BOB : JUMP;
        for (int dx = -1; dx <= 1; dx++) for (int dz = -1; dz <= 1; dz++) {
            if (dx == 0 && dz == 0) continue;
            BlockPos cell = n.cell.func_177982_a(dx, 0, dz);
            if (!w.func_175667_e(cell)) continue;
            boolean diagonal = dx != 0 && dz != 0;
            // Around a corner both sides must be free.
            if (diagonal && !(g.free(nx + dx, n.y + 0.01, nz) && g.free(nx, n.y + 0.01, nz + dz))) {
                continue;
            }
            for (int up = 1; up >= -DEEPEST; up--) {
                BlockPos c = cell.func_177981_b(up);
                if (c.func_177956_o() < 0) break;
                double y = g.floor(c);
                if (Double.isNaN(y)) {
                    // Falling further needs the way down to be free.
                    if (up < 0 && !g.shaft(c)) break;
                    continue;
                }
                double rise = y - n.y;
                // To jump up a step the head needs room above the place where the player stands now.
                if (rise > jump || rise > STEP && (diagonal || !free(w, p, n.x(), n.y + 0.01, n.z(), 1.8 + rise))) continue;
                // Water takes the force out of any fall.
                if (rise < -maxDrop - 0.1 && !liquid(w, c)) break;
                // Room to pass at the height of the way: the higher of both floors.
                double pass = Math.max(y, n.y);
                if (!g.free(c.func_177958_n(), pass + 0.01, c.func_177952_p())) continue;
                if (diagonal && Math.abs(rise) > STEP) continue;
                // Lava and fire do not stop the body, but it would pass through them at the corner. Who stands in them takes any way out.
                double low = Math.min(y, n.y);
                if (diagonal && !g.hurts(n.cell) && (hurts(g, n.cell.func_177982_a(dx, 0, 0), low, pass)
                        || hurts(g, n.cell.func_177982_a(0, 0, dz), low, pass))) continue;
                add(out, n, c, y, (diagonal ? 1.41 : 1) + Math.abs(rise) + (g.besideHarm(c, y) ? HARM : 0), goal);
                break;
            }
        }
        for (int dy : new int[] {1, -1}) {
            BlockPos c = n.cell.func_177981_b(dy);
            if (g.climbable(dy > 0 ? n.cell : c) && g.free(nx, c.func_177956_o() + 0.01, nz)) {
                add(out, n, c, c.func_177956_o(), 1.5, goal);
            }
        }
        return out;
    }

    private static void add(List<Node> out, Node from, BlockPos cell, double y, double cost, BlockPos goal) {
        double total = from.cost + cost;
        out.add(new Node(cell, y, from, total, total + distance(cell, goal)));
    }

    static boolean hurts(WorldServer w, BlockPos c) {
        Material m = w.func_180495_p(c).func_185904_a();
        return m == Material.field_151587_i || m == Material.field_151581_o;
    }

    /** Whether a body with its feet between these heights touches something in this column that hurts. */
    private static boolean hurts(Ground g, BlockPos column, double low, double high) {
        int top = MathHelper.func_76128_c(high + 1.79);
        for (int y = MathHelper.func_76128_c(low + 0.01); y <= top; y++) {
            if (g.hurts(new BlockPos(column.func_177958_n(), y, column.func_177952_p()))) return true;
        }
        return false;
    }

    /** One slip to the side from here ends in something that hurts, or right above it. */
    static boolean besideHarm(Ground g, BlockPos c, double y) {
        for (int[] side : SIDES) if (hurts(g, c.func_177982_a(side[0], 0, side[1]), y - 1, y)) return true;
        return false;
    }

    /** A ladder, or a liquid to swim in. */
    static boolean climbable(WorldServer w, EntityPlayerMP p, BlockPos c) {
        IBlockState s = w.func_180495_p(c);
        return s.func_177230_c().isLadder(s, w, c, p) || liquid(w, c);
    }

    private static boolean liquid(WorldServer w, BlockPos c) {
        return w.func_180495_p(c).func_185904_a().func_76224_d();
    }

    private static AxisAlignedBB box(double x, double y, double z, double height) {
        return new AxisAlignedBB(x - 0.299, y, z - 0.299, x + 0.299, y + height, z + 0.299);
    }

    static boolean free(WorldServer w, EntityPlayerMP p, double x, double y, double z, double height) {
        return w.func_184144_a(p, box(x, y, z, height - 0.01)).isEmpty();
    }

    /** The height at which the player stands in the middle of this cell, or NaN when it cannot. */
    static double floor(Ground g, BlockPos c) {
        WorldServer w = g.w;
        EntityPlayerMP p = g.p;
        double x = c.func_177958_n() + 0.5;
        double z = c.func_177952_p() + 0.5;
        if (g.hurts(c) || g.hurts(c.func_177984_a())) return Double.NaN;
        if (g.climbable(c)) return g.free(c.func_177958_n(), c.func_177956_o() + 0.01, c.func_177952_p()) ? c.func_177956_o() : Double.NaN;
        double y = Double.NaN;
        AxisAlignedBB column = box(x, c.func_177956_o() - 0.51, z, 1.5);
        for (AxisAlignedBB b : w.func_184144_a(p, column)) {
            if (b.field_72337_e < c.func_177956_o() + 1 - SUNK && !(b.field_72337_e < y)) y = b.field_72337_e;
        }
        if (Double.isNaN(y) || y < c.func_177956_o() - SUNK) return Double.NaN;
        return g.free(c.func_177958_n(), y + 0.01, c.func_177952_p()) ? y : Double.NaN;
    }
}
