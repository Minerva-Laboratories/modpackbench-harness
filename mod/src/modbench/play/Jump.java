package modbench.play;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Random;
import net.minecraft.block.state.IBlockState;
import net.minecraft.entity.Entity;
import net.minecraft.entity.MoverType;
import net.minecraft.entity.SharedMonsterAttributes;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.init.MobEffects;
import net.minecraft.nbt.NBTTagCompound;
import net.minecraft.potion.PotionEffect;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.MathHelper;
import net.minecraft.world.World;
import net.minecraft.world.WorldServer;

/**
 * Jumping to a place. The jump is tried out first, with the game's own collisions and the movement rules of a player,
 * until a run-up, a take-off and a release of the forward key are found that end on the target. Then the player
 * presses exactly those keys. Nothing here moves the player in any other way.
 */
final class Jump {
    /** Trial ticks for one jump_to. The world stands still meanwhile. */
    private static final int MAX_TRIALS = 250000;
    private static final int WINDING_TRIALS = 600000;
    private static final int LONGEST_RUN = 20;
    private static final int LONGEST_FLIGHT = 90;
    /** Points beside the target to head for first, for jumps around a corner. */
    private static final double[][] BESIDE = {null, {1, 0}, {-1, 0}, {0, 1}, {0, -1}, {1.5, 0}, {-1.5, 0}, {0, 1.5}, {0, -1.5},
        {1, 0.4}, {1, -0.4}, {-1, 0.4}, {-1, -0.4}, {0.4, 1}, {-0.4, 1}, {0.4, -1}, {-0.4, -1}};
    /** A landing this close to the middle of the cell ends the search. */
    private static final double GOOD = 0.3;

    /** A body of the player's size that feels walls and floors but does nothing to the world. */
    private static final class Ghost extends Entity {
        Ghost(World w) {
            super(w);
            func_70105_a(0.6f, 1.8f);
            field_70138_W = 0.6f;
        }

        @Override
        protected void func_70088_a() { }

        @Override
        protected void func_70037_a(NBTTagCompound tag) { }

        @Override
        protected void func_70014_b(NBTTagCompound tag) { }

        @Override
        protected boolean func_70041_e_() {
            return false;
        }

        @Override
        protected void func_145775_I() { }

        @Override
        protected void func_184231_a(double y, boolean ground, IBlockState state, BlockPos pos) { }

        @Override
        protected void func_70081_e(int amount) { }
    }

    /** The keys of one tick. */
    private static final class Keys {
        final float yaw;
        final float forward;
        final boolean sprint;
        final boolean jump;

        Keys(float yaw, float forward, boolean sprint, boolean jump) {
            this.yaw = yaw;
            this.forward = forward;
            this.sprint = sprint;
            this.jump = jump;
        }
    }

    private static final class State {
        double x;
        double y;
        double z;
        double vx;
        double vy;
        double vz;
        boolean ground = true;
        boolean sprinted;
        /** A wall in the way ends a sprint. */
        boolean blocked;

        State(double x, double y, double z) {
            this.x = x;
            this.y = y;
            this.z = z;
            // Gravity presses a standing player down.
            this.vy = -0.0784;
        }

        State copy() {
            State s = new State(x, y, z);
            s.vx = vx;
            s.vy = vy;
            s.vz = vz;
            s.ground = ground;
            s.sprinted = sprinted;
            s.blocked = blocked;
            return s;
        }
    }

    private static final class Found {
        double startX;
        double startZ;
        List<Keys> keys;
        double miss = Double.MAX_VALUE;
    }

    private final WorldServer w;
    private final Ghost ghost;
    private final BlockPos target;
    private final double targetY;
    /** Water or a ladder: it is enough to get into the cell. */
    private final boolean soft;
    private final double tx;
    private final double tz;
    private final double walk;
    private final double boost;
    private final boolean maySprint;
    private int trials;
    /** The keys only work from exactly the chosen place. */
    private boolean exact;
    private double closest = Double.MAX_VALUE;

    private Jump(Bot bot, BlockPos target, double targetY) {
        EntityPlayerMP p = bot.player();
        this.w = bot.world();
        this.ghost = new Ghost(w);
        this.target = target;
        this.targetY = targetY;
        this.soft = Move.climbable(w, p, target);
        this.tx = target.func_177958_n() + 0.5;
        this.tz = target.func_177952_p() + 0.5;
        this.maySprint = bot.canSprint();
        double speed = p.func_110148_a(SharedMonsterAttributes.field_111263_d).func_111126_e();
        this.walk = p.func_70051_ag() ? speed / 1.3 : speed;
        PotionEffect e = p.func_70660_b(MobEffects.field_76430_j);
        this.boost = e == null ? 0 : (e.func_76458_c() + 1) * 0.1;
    }

    static void register(Map<String, Verb> verbs) {
        verbs.put("jump_to", Jump::jumpTo);
    }

    // --- The movement of a player in one tick -------------------------------------------------------------

    private void tick(State s, Keys k) {
        trials++;
        boolean sprint = k.sprint && !s.blocked;
        if (Math.abs(s.vx) < 0.003) s.vx = 0;
        if (Math.abs(s.vy) < 0.003) s.vy = 0;
        if (Math.abs(s.vz) < 0.003) s.vz = 0;
        float sin = MathHelper.func_76126_a(k.yaw * 0.017453292f);
        float cos = MathHelper.func_76134_b(k.yaw * 0.017453292f);
        if (k.jump && s.ground) {
            s.vy = 0.42f + boost;
            if (sprint) {
                s.vx -= sin * 0.2f;
                s.vz += cos * 0.2f;
            }
        }
        double friction = 0.91;
        double push = s.sprinted ? 0.026 : 0.02;
        if (s.ground) {
            BlockPos below = new BlockPos(s.x, s.y - 1, s.z);
            IBlockState b = w.func_180495_p(below);
            friction = b.func_177230_c().getSlipperiness(b, w, below, null) * 0.91;
            push = walk * (sprint ? 1.3 : 1) * 0.16277136 / (friction * friction * friction);
        }
        s.vx -= k.forward * 0.98 * push * sin;
        s.vz += k.forward * 0.98 * push * cos;
        ghost.func_70107_b(s.x, s.y, s.z);
        ghost.field_70159_w = s.vx;
        ghost.field_70181_x = s.vy;
        ghost.field_70179_y = s.vz;
        ghost.field_70122_E = s.ground;
        ghost.func_70091_d(MoverType.SELF, s.vx, s.vy, s.vz);
        s.x = ghost.field_70165_t;
        s.y = ghost.field_70163_u;
        s.z = ghost.field_70161_v;
        s.ground = ghost.field_70122_E;
        s.vx = ghost.field_70159_w * friction;
        s.vz = ghost.field_70179_y * friction;
        s.vy = (ghost.field_70181_x - 0.08) * 0.98;
        s.sprinted = sprint;
        s.blocked = ghost.field_70123_F;
    }

    private static float yaw(State s, double x, double z) {
        return (float) Math.toDegrees(MathHelper.func_181159_b(z - s.z, x - s.x)) - 90;
    }

    /** Past the point beside the target the player turns to the target itself. */
    private float aim(State s, double[] beside) {
        if (beside == null) return yaw(s, tx, tz);
        double x = tx + beside[0];
        double z = tz + beside[1];
        boolean past = away(s) < Math.hypot(beside[0], beside[1]) + 0.05 || Math.hypot(x - s.x, z - s.z) < 0.3;
        return past ? yaw(s, tx, tz) : yaw(s, x, z);
    }

    private double away(State s) {
        return Math.sqrt((tx - s.x) * (tx - s.x) + (tz - s.z) * (tz - s.z));
    }

    private boolean inCell(double x, double z) {
        return Math.floor(x) == target.func_177958_n() && Math.floor(z) == target.func_177952_p();
    }

    // --- The search --------------------------------------------------------------------------------------

    /** Try all jumps from one place. */
    private void from(double x, double y, double z, Found best) {
        State start = new State(x, y, z);
        for (double[] beside : BESIDE) {
            for (int run = 0; run < 2; run++) {
                boolean sprint = run == 0;
                if (sprint && !maySprint) continue;
                float yaw = aim(start, beside);
                State s = start.copy();
                List<Keys> keys = new ArrayList<>();
                boolean ran = false;
                // The run may go down a stair or two on the way.
                for (int k = 0; k <= LONGEST_RUN && s.y > start.y - 1.1; k++) {
                    if (s.ground) flight(start, s, keys, yaw, beside, sprint, true, best);
                    // Without a jump: just run off the edge.
                    if (!s.ground && !ran) flight(start, s, keys, yaw, beside, sprint, false, best);
                    ran = !s.ground;
                    if (best.miss < GOOD || trials > MAX_TRIALS) return;
                    Keys go = new Keys(yaw, 1, sprint, false);
                    tick(s, go);
                    keys.add(go);
                    if (s.vx == 0 && s.vz == 0) break;
                }
                if (best.miss < GOOD || trials > MAX_TRIALS) return;
            }
        }
    }

    /** From the take-off on: forward until some tick, then let go or brake. */
    private void flight(State start, State takeOff, List<Keys> before, float yaw, double[] beside, boolean sprint,
                        boolean jump, Found best) {
        State s = takeOff.copy();
        List<Keys> keys = new ArrayList<>(before);
        for (int t = 0; t < LONGEST_FLIGHT; t++) {
            Keys k = new Keys(t == 0 || away(s) < 0.3 ? yaw : aim(s, beside), 1, sprint, jump && t == 0);
            yaw = k.yaw;
            tick(s, k);
            keys.add(k);
            if (s.y < targetY - (soft ? 2 : 0.6)) return;
            double left = away(s);
            closest = Math.min(closest, left + Math.max(0, targetY - s.y));
            // Near the target the speed alone may be enough.
            for (int back = 0; back < 2 && left < 2.6; back++) land(start, s, keys, yaw, -back, best);
            if (s.ground || trials > MAX_TRIALS) return;
        }
    }

    private void land(State start, State from, List<Keys> before, float yaw, int forward, Found best) {
        State s = from.copy();
        List<Keys> keys = new ArrayList<>(before);
        boolean landed = false;
        for (int t = 0; t < LONGEST_FLIGHT; t++) {
            if (soft && inCell(s.x, s.z) && s.y < targetY + 1 && s.y > targetY - 0.5) {
                keep(start, keys, 0.2, best);
                return;
            }
            if (s.ground) {
                if (Math.abs(s.y - targetY) > 0.1) return;
                landed = true;
                if (Math.abs(s.vx) + Math.abs(s.vz) < 0.01) {
                    if (inCell(s.x, s.z)) keep(start, keys, away(s), best);
                    return;
                }
            } else if (landed || s.y < targetY - 0.1 && !soft) {
                return;
            }
            boolean brake = forward < 0 && !s.ground && Math.abs(s.vx) + Math.abs(s.vz) > 0.05;
            Keys k = new Keys(yaw, brake ? -1 : 0, false, false);
            tick(s, k);
            keys.add(k);
        }
    }

    private static void keep(State start, List<Keys> keys, double miss, Found best) {
        if (miss >= best.miss) return;
        best.miss = miss;
        best.startX = start.x;
        best.startZ = start.z;
        best.keys = keys;
    }

    /** The place of the player first, then the places around it that can be walked to. */
    private Found search(Bot bot) {
        EntityPlayerMP p = bot.player();
        Found best = new Found();
        from(p.field_70165_t, p.field_70163_u, p.field_70161_v, best);
        if (best.miss < GOOD) return best;
        // Up to 0.8 the player still stands on the block, with the feet over the edge.
        double[] offsets = {0, 0.3, -0.3, 0.7, -0.7};
        List<double[]> spots = new ArrayList<>();
        for (Move.Node n : Move.around(bot, 5)) {
            for (double dx : offsets) for (double dz : offsets) {
                double x = n.x() + dx;
                double z = n.z() + dz;
                boolean stands = Move.free(w, p, x, n.y + 0.01, z, 1.8) && !Move.free(w, p, x, n.y - 0.05, z, 0.1);
                if (!stands) continue;
                double walked = Math.hypot(x - p.field_70165_t, z - p.field_70161_v);
                double rank = Math.hypot(tx - x, tz - z) + 0.5 * walked + (Math.abs(dx) + Math.abs(dz)) * 0.3;
                spots.add(new double[] {x, n.y, z, rank});
            }
        }
        spots.sort((l, r) -> Double.compare(l[3], r[3]));
        Found narrow = best;
        for (double[] s : spots) {
            Found one = new Found();
            from(s[0], s[1], s[2], one);
            if (one.miss < GOOD && forgiving(s)) return one;
            if (one.miss < narrow.miss) narrow = one;
            if (trials > MAX_TRIALS) break;
        }
        return narrow.keys != null || spots.isEmpty() ? narrow : winding(spots);
    }

    /** Jumps that no simple rule finds: run one way, turn in the air, then head for the target. */
    private Found winding(List<double[]> spots) {
        Random random = new Random(target.hashCode());
        int end = trials + WINDING_TRIALS;
        Found best = new Found();
        while (trials < end) {
            // Mostly the places near the target, sometimes all others.
            double[] at = spots.get((int) (spots.size() * Math.pow(random.nextDouble(), 2)));
            State start = new State(at[0], at[1], at[2]);
            float straight = yaw(start, tx, tz);
            float first = straight + (random.nextFloat() - 0.5f) * 200;
            float second = straight + (random.nextFloat() - 0.5f) * 200;
            int run = random.nextInt(12);
            int turn = random.nextInt(10);
            boolean jump = random.nextInt(4) > 0;
            State s = start.copy();
            List<Keys> keys = new ArrayList<>();
            for (int t = 0; t < run + LONGEST_FLIGHT; t++) {
                float yaw = t <= run ? first : t <= run + turn ? second : yaw(s, tx, tz);
                Keys k = new Keys(yaw, 1, maySprint, jump && t == run);
                tick(s, k);
                keys.add(k);
                if (s.y < targetY - (soft ? 2 : 0.6) || s.ground && t > run + 1) break;
                if (t > run && away(s) < 1.2) {
                    for (int back = 0; back < 2; back++) land(start, s, keys, yaw, -back, best);
                    if (best.miss < GOOD) break;
                }
            }
            if (best.miss < GOOD) break;
        }
        exact = best.keys != null;
        return best;
    }

    /** The player reaches a place only roughly, so the jump must also work from right beside it. */
    private boolean forgiving(double[] s) {
        for (double[] d : new double[][] {{0.02, 0}, {-0.02, 0}, {0, 0.02}, {0, -0.02}}) {
            Found f = new Found();
            from(s[0] + d[0], s[1], s[2] + d[1], f);
            if (f.keys == null) return false;
        }
        return true;
    }

    // --- The verb ----------------------------------------------------------------------------------------

    /** Walk to the place of the best jump and work out the keys from there. */
    private Plan prepare(Bot bot, double floor, List<Keys> keys, int attempt) {
        Found rough = search(bot);
        if (rough.keys == null) {
            throw new Refused("no jump from around here ends there; the best one misses by " + Bot.round(closest) + " blocks");
        }
        Plan plan = new Plan();
        Move.standAt(bot, plan, rough.startX, rough.startZ);
        Plan[] again = {null};
        plan.run(() -> {
            EntityPlayerMP me = bot.player();
            Found sure = new Found();
            Jump here = new Jump(bot, target, floor);
            here.from(me.field_70165_t, me.field_70163_u, me.field_70161_v, sure);
            if (sure.keys != null) keys.addAll(sure.keys);
            else if (this.exact) keys.addAll(rough.keys);
            else if (attempt < 3) again[0] = new Jump(bot, target, floor).prepare(bot, floor, keys, attempt + 1);
            else throw new Refused("you went to the edge, but no jump from there ends on the target");
        });
        return plan.step(() -> again[0] == null || again[0].advance());
    }

    private static Plan jumpTo(Bot bot, Args a) {
        BlockPos goal = a.pos();
        EntityPlayerMP p = bot.player();
        if (p.func_184218_aH()) throw new Refused("you are riding something; sneak to get off");
        if (p.field_71075_bZ.field_75100_b) throw new Refused("you are flying; use move, or stop flying first");
        if (!p.field_70122_E) throw new Refused("you can only jump off the ground");
        bot.closeWindow();
        Ground ground = Ground.of(bot);
        double floor = ground.floor(goal);
        if (Double.isNaN(floor)) {
            double lower = ground.floor(goal.func_177977_b());
            throw new Refused("you cannot stand at " + Hands.text(goal)
                    + (Double.isNaN(lower) ? "" : "; the floor there is one lower, at height " + Bot.round(lower)));
        }
        Vec far = new Vec(goal, p);
        if (far.flat > 16 || far.up > 4) throw new Refused("that is too far to jump");
        boolean wasSneaking = p.func_70093_af();
        Jump first = new Jump(bot, goal, floor);
        List<Keys> keys = new ArrayList<>();
        Plan plan = first.prepare(bot, floor, keys, 1);
        int[] at = {0};
        State[] expected = {null};
        plan.step(() -> {
            EntityPlayerMP me = bot.player();
            // Whatever pushes the player off the planned way is written to the server log.
            if (expected[0] == null) expected[0] = new State(me.field_70165_t, me.field_70163_u, me.field_70161_v);
            State e = expected[0];
            if (me.func_70092_e(e.x, e.y, e.z) > 1e-4) {
                System.out.println("[modbench] jump tick " + at[0] + " of " + keys.size() + ": expected " + e.x + " " + e.y
                        + " " + e.z + ", is at " + me.func_174791_d());
            }
            if (at[0] < keys.size()) first.tick(e, keys.get(at[0]));
            if (at[0] >= keys.size() || me.func_110143_aJ() <= 0) {
                bot.letGo();
                return true;
            }
            Keys k = keys.get(at[0]++);
            Move.look(me, k.yaw, 0);
            bot.forward = k.forward;
            bot.sprint = k.sprint;
            bot.jump = k.jump;
            return false;
        });
        plan.until(() -> bot.player().field_70122_E || first.soft, 100);
        if (wasSneaking) plan.run(() -> bot.setSneaking(true)).ticks(1);
        return plan.end(o -> {
            EntityPlayerMP me = bot.player();
            o.add("position", Bot.vec(me.func_174791_d()));
            if (!first.inCell(me.field_70165_t, me.field_70161_v) || Math.abs(me.field_70163_u - floor) > 1.1) {
                throw new Refused("you missed " + Hands.text(goal) + " and are at " + Bot.vec(me.func_174791_d()));
            }
        });
    }

    private static final class Vec {
        final double flat;
        final double up;

        Vec(BlockPos goal, EntityPlayerMP p) {
            flat = Math.hypot(goal.func_177958_n() + 0.5 - p.field_70165_t, goal.func_177952_p() + 0.5 - p.field_70161_v);
            up = goal.func_177956_o() - p.field_70163_u;
        }
    }
}
