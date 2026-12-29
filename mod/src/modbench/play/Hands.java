package modbench.play;

import com.google.gson.JsonObject;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import modbench.Items;
import net.minecraft.block.state.IBlockState;
import net.minecraft.entity.Entity;
import net.minecraft.entity.EntityLivingBase;
import net.minecraft.entity.item.EntityItem;
import net.minecraft.entity.item.EntityXPOrb;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.init.Blocks;
import net.minecraft.item.ItemPickaxe;
import net.minecraft.item.ItemStack;
import net.minecraft.network.play.client.CPacketAnimation;
import net.minecraft.network.play.client.CPacketHeldItemChange;
import net.minecraft.network.play.client.CPacketPlayerDigging;
import net.minecraft.network.play.client.CPacketPlayerDigging$Action;
import net.minecraft.util.EnumActionResult;
import net.minecraft.util.EnumFacing;
import net.minecraft.util.EnumHand;
import net.minecraft.util.math.AxisAlignedBB;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.RayTraceResult;
import net.minecraft.util.math.Vec3d;
import net.minecraft.world.WorldServer;
import net.minecraftforge.common.ForgeHooks;

// Nested game classes are named with a dollar sign: the exported classes lack the attribute that links them.

/** Everything a player does with the mouse buttons in the world, and the selected hotbar slot. */
final class Hands {
    /** The right mouse button repeats every 4 ticks. */
    private static final int CLICK_TICKS = 4;
    /** Hitting a wall with a bare hand gives something at most once in 8 ticks (config/scavenge/compactloot.json). */
    private static final int HIT_TICKS = 8;
    private static final int LONGEST_MINING = 12000;
    static final double ENTITY_REACH = 3;
    private static final double[] SPOTS = {0.5, 0.1, 0.9};

    /** A point on a block that the player sees. */
    static final class Aim {
        final BlockPos pos;
        final EnumFacing face;
        final Vec3d point;

        Aim(BlockPos pos, EnumFacing face, Vec3d point) {
            this.pos = pos;
            this.face = face;
            this.point = point;
        }
    }

    private Hands() { }

    static void register(Map<String, Verb> verbs) {
        verbs.put("left_click", Hands::leftClick);
        verbs.put("mine", Hands::mine);
        verbs.put("right_click", Hands::rightClick);
        verbs.put("use", Hands::use);
        verbs.put("attack", Hands::attack);
        verbs.put("interact", Hands::interact);
        verbs.put("hold", Hands::hold);
        verbs.put("swap_hands", Hands::swapHands);
    }

    // --- Aiming ------------------------------------------------------------------------------------------

    /** The reach of a client: the server allows a little more. */
    static double reach(EntityPlayerMP p) {
        double d = p.field_71134_c.getBlockReachDistance();
        return p.func_184812_l_() ? d : d - 0.5;
    }

    /** Find a point of the block that is in sight and not further than the distance, or refuse. */
    static Aim aim(Bot bot, BlockPos pos, EnumFacing face, Vec3d hit, double distance) {
        EntityPlayerMP p = bot.player();
        WorldServer w = bot.world();
        if (!w.func_175667_e(pos)) throw new Refused("that block is too far away");
        IBlockState state = w.func_180495_p(pos);
        if (w.func_175623_d(pos)) throw new Refused("there is only air at " + text(pos));
        Vec3d eyes = p.func_174824_e(1);
        if (hit != null) {
            Aim a = look(w, eyes, pos, new Vec3d(pos).func_178787_e(hit), distance, face);
            if (a == null) throw new Refused("that point of the block is not in sight or out of reach");
            return a;
        }
        AxisAlignedBB b = state.func_185900_c(w, pos).func_186670_a(pos);
        // Cables and the like do not reach the sides of their box. Many of them are made of smaller boxes, one for each part.
        List<AxisAlignedBB> parts = new ArrayList<>();
        parts.add(b);
        state.func_185908_a(w, pos, new AxisAlignedBB(pos), parts, p, false);
        Aim best = null;
        double bestDistance = Double.MAX_VALUE;
        for (AxisAlignedBB part : parts) for (EnumFacing f : EnumFacing.values()) {
            if (face != null && f != face) continue;
            for (double s : SPOTS) for (double t : SPOTS) {
                Aim a = look(w, eyes, pos, spot(part, f, s, t), distance, face);
                if (a == null) continue;
                // The middle of a face is preferred to its edges. Of the parts on several sides, the one in the middle of this side is meant.
                double d = face == null ? a.point.func_72438_d(eyes) + (s == 0.5 ? 0 : 1) + (t == 0.5 ? 0 : 1) : 100 * aside(a.point, pos, face) + a.point.func_72438_d(eyes);
                if (d < bestDistance) {
                    best = a;
                    bestDistance = d;
                }
            }
        }
        if (best != null) return best;
        // Points inside.
        for (double x : SPOTS) for (double y : SPOTS) for (double z : SPOTS) {
            Aim a = look(w, eyes, pos, new Vec3d(pos).func_72441_c(x, y, z), distance, face);
            if (a != null) return a;
        }
        double away = middle(b).func_72438_d(eyes);
        if (away > distance) {
            throw new Refused(text(pos) + " is out of reach: " + Bot.round(away) + " blocks from your eyes, you reach "
                    + distance + "; move closer");
        }
        throw new Refused((face == null ? "" : "the " + face.func_176610_l() + " face of ") + text(pos)
                + " is not in sight from where you stand; " + hidden(w, eyes, pos, b, face));
    }

    /** How far a point is from the line through the middle of this side of a block. */
    private static double aside(Vec3d point, BlockPos pos, EnumFacing face) {
        double x = face.func_82601_c() != 0 ? 0 : point.field_72450_a - pos.func_177958_n() - 0.5;
        double y = face.func_96559_d() != 0 ? 0 : point.field_72448_b - pos.func_177956_o() - 0.5;
        double z = face.func_82599_e() != 0 ? 0 : point.field_72449_c - pos.func_177952_p() - 0.5;
        return Math.sqrt(x * x + y * y + z * z);
    }

    /** Whether somebody with the eyes at this point sees a part of the block within the distance. */
    static boolean sees(WorldServer w, Vec3d eyes, BlockPos pos, double distance) {
        AxisAlignedBB b = w.func_180495_p(pos).func_185900_c(w, pos).func_186670_a(pos);
        for (EnumFacing f : EnumFacing.values()) for (double s : SPOTS) for (double t : SPOTS) {
            if (look(w, eyes, pos, spot(b, f, s, t), distance, null) != null) return true;
        }
        return false;
    }

    /** What a player sees instead of the block or face. */
    private static String hidden(WorldServer w, Vec3d eyes, BlockPos pos, AxisAlignedBB b, EnumFacing face) {
        Vec3d target = face == null ? middle(b) : spot(b, face, 0.5, 0.5);
        if (face != null) {
            Vec3d d = eyes.func_178788_d(target);
            net.minecraft.util.math.Vec3i n = face.func_176730_m();
            if (d.field_72450_a * n.func_177958_n() + d.field_72448_b * n.func_177956_o() + d.field_72449_c * n.func_177952_p() <= 0) {
                boolean under = face.func_176740_k().func_176722_c() && b.field_72337_e < eyes.field_72448_b - 1.4 && d.func_72433_c() < 2.5;
                return "that side points away from you" + (under ? "; sneak(True) and walk() over the edge of the block you stand on, then you see it" : "");
            }
        }
        RayTraceResult r = w.func_147447_a(eyes, target.func_178787_e(target.func_178788_d(eyes).func_72432_b()), false, false, true);
        BlockPos in = r == null ? null : r.func_178782_a();
        if (face != null && pos.equals(in)) return "a click there lands on its " + r.field_178784_b.func_176610_l() + " side; try it without face";
        if (face != null && (in == null || !"BLOCK".equals(String.valueOf(r.field_72313_a)))) return "a click there goes past it; try it without face";
        return in == null || in.equals(pos) || !"BLOCK".equals(String.valueOf(r.field_72313_a)) ? "something is in front of it"
                : w.func_180495_p(in).func_177230_c().getRegistryName() + " at " + text(in) + " is in front of it";
    }

    private static Vec3d spot(AxisAlignedBB b, EnumFacing f, double s, double t) {
        double x = b.field_72340_a + (b.field_72336_d - b.field_72340_a) * s;
        double y = b.field_72338_b + (b.field_72337_e - b.field_72338_b) * t;
        double z = b.field_72339_c + (b.field_72334_f - b.field_72339_c) * (f.func_82601_c() != 0 ? s : t);
        switch (f) {
            case DOWN: return new Vec3d(x, b.field_72338_b, z);
            case UP: return new Vec3d(x, b.field_72337_e, z);
            case NORTH: return new Vec3d(x, y, b.field_72339_c);
            case SOUTH: return new Vec3d(x, y, b.field_72334_f);
            case WEST: return new Vec3d(b.field_72340_a, y, z);
            default: return new Vec3d(b.field_72336_d, y, z);
        }
    }

    private static Aim look(WorldServer w, Vec3d eyes, BlockPos pos, Vec3d target, double distance, EnumFacing face) {
        Vec3d d = target.func_178788_d(eyes);
        double length = d.func_72433_c();
        if (length < 1e-4) return null;
        // Past the point, as the look of a player goes on. The game notices a part of a block that sticks out of its cell only in the cell itself.
        Vec3d end = target.func_178787_e(d.func_186678_a(1.5 / length));
        RayTraceResult r = w.func_147447_a(eyes, end, false, false, true);
        if (r == null || !"BLOCK".equals(String.valueOf(r.field_72313_a)) || !pos.equals(r.func_178782_a())) return null;
        if (face != null && r.field_178784_b != face) return null;
        if (r.field_72307_f.func_72438_d(eyes) > distance) return null;
        return new Aim(pos, r.field_178784_b, r.field_72307_f);
    }

    static Vec3d middle(AxisAlignedBB b) {
        return new Vec3d((b.field_72340_a + b.field_72336_d) / 2, (b.field_72338_b + b.field_72337_e) / 2,
                (b.field_72339_c + b.field_72334_f) / 2);
    }

    static String text(BlockPos p) {
        return p.func_177958_n() + " " + p.func_177956_o() + " " + p.func_177952_p();
    }

    /** A mod can lock items, so that nothing happens with them in hand. */
    static void unlocked(Bot bot) {
        for (Part part : Parts.ALL) part.checkHeld(bot, bot.player().func_184614_ca());
    }

    // --- Left button -------------------------------------------------------------------------------------

    private static void dig(Bot bot, CPacketPlayerDigging$Action action, BlockPos pos, EnumFacing face) {
        bot.client.send(new CPacketPlayerDigging(), b -> {
            b.func_179249_a(action);
            b.func_179255_a(pos);
            b.writeByte(face.func_176745_a());
        });
    }

    static void swing(Bot bot, EnumHand hand) {
        bot.client.handler.func_175087_a(new CPacketAnimation(hand));
    }

    private static Plan leftClick(Bot bot, Args a) {
        unlocked(bot);
        BlockPos pos = a.pos();
        EnumFacing face = a.face();
        int times = a.integer("times", 1, 1, 1000);
        int ticks = a.integer("ticks", HIT_TICKS, 2, 200);
        bot.closeWindow();
        aim(bot, pos, face, a.hit(), reach(bot.player()));
        int[] done = {0};
        Plan p = new Plan();
        int[] wait = {0};
        p.step(() -> {
            if (wait[0] > 0) {
                // The button is released in the next tick, before the block can break.
                if (wait[0]-- == ticks && !bot.world().func_175623_d(pos)) dig(bot, CPacketPlayerDigging$Action.ABORT_DESTROY_BLOCK, pos, EnumFacing.UP);
                if (wait[0] > 0) return false;
            }
            if (done[0] == times || bot.player().func_110143_aJ() <= 0) return true;
            if (bot.world().func_175623_d(pos)) return true;
            Aim now = aim(bot, pos, face, a.hit(), reach(bot.player()));
            Move.face(bot.player(), now.point);
            dig(bot, CPacketPlayerDigging$Action.START_DESTROY_BLOCK, pos, now.face);
            swing(bot, EnumHand.MAIN_HAND);
            done[0]++;
            wait[0] = ticks;
            return false;
        });
        return p.end(o -> {
            o.addProperty("clicks", done[0]);
            o.addProperty("health", Bot.round(bot.player().func_110143_aJ()));
        });
    }

    static Plan mine(Bot bot, Args a) {
        unlocked(bot);
        BlockPos pos = a.pos();
        bot.closeWindow();
        Aim aim = aim(bot, pos, a.face(), null, reach(bot.player()));
        IBlockState state = bot.world().func_180495_p(pos);
        // The first click of a bedrock pickaxe is what makes bedrock breakable, so that one is tried before judging.
        boolean tryFirst = state.func_177230_c() == Blocks.field_150357_h
                && bot.player().func_184614_ca().func_77973_b() instanceof ItemPickaxe;
        if (!tryFirst) breakable(bot, state, pos);
        float[] damage = {0};
        int[] held = {0};
        boolean[] started = {false};
        boolean[] broken = {false};
        IBlockState[] last = {state};
        Refused[] cannot = {null};
        Plan p = new Plan();
        p.step(() -> {
            EntityPlayerMP me = bot.player();
            if (cannot[0] != null) return true;
            // A block can change while the button is held: ore lights up, farmland gets wet, a machine switches on. A
            // client goes on digging until there is nothing left.
            IBlockState current = bot.world().func_180495_p(pos);
            if (started[0] && bot.world().func_175623_d(pos)) return broken[0] = true;
            if (started[0] && bot.inDanger()) {
                dig(bot, CPacketPlayerDigging$Action.ABORT_DESTROY_BLOCK, pos, EnumFacing.UP);
                cannot[0] = new Refused("you let go of the block because you lost half of your health, see hurt_by");
                return true;
            }
            if (!started[0]) {
                started[0] = true;
                Move.face(me, aim.point);
                dig(bot, CPacketPlayerDigging$Action.START_DESTROY_BLOCK, pos, aim.face);
                swing(bot, EnumHand.MAIN_HAND);
                if (state.func_185903_a(me, bot.world(), pos) >= 1 && !bot.world().func_180495_p(pos).equals(state)) {
                    return broken[0] = true;  // gone at the first click
                }
                try {
                    breakable(bot, state, pos);
                } catch (Refused e) {
                    // The click counts as a hit and can drop something, so it takes the time of one.
                    dig(bot, CPacketPlayerDigging$Action.ABORT_DESTROY_BLOCK, pos, EnumFacing.UP);
                    cannot[0] = e;
                }
                return false;
            }
            last[0] = current;
            damage[0] += current.func_185903_a(me, bot.world(), pos);
            swing(bot, EnumHand.MAIN_HAND);
            if (damage[0] < 1) return held[0]++ > LONGEST_MINING;
            dig(bot, CPacketPlayerDigging$Action.STOP_DESTROY_BLOCK, pos, aim.face);
            broken[0] = !bot.world().func_180495_p(pos).equals(current);
            return true;
        });
        // The client waits 5 ticks before it starts on the next block.
        p.ticks(5);
        int[] pause = {HIT_TICKS - 5};
        p.step(() -> cannot[0] == null || pause[0]-- <= 1);
        return p.end(o -> {
            if (cannot[0] != null) throw cannot[0];
            if (!broken[0] && bot.world().func_180495_p(pos).func_177230_c() == last[0].func_177230_c()) {
                throw new Refused("the block did not break");
            }
            o.addProperty("mined", String.valueOf(state.func_177230_c().getRegistryName()));
        });
    }

    private static void breakable(Bot bot, IBlockState state, BlockPos pos) {
        if (!bot.world().func_180495_p(pos).equals(state)) return;
        if (state.func_185887_b(bot.world(), pos) < 0) throw new Refused("this block cannot be broken");
        float speed = state.func_185903_a(bot.player(), bot.world(), pos);
        if (speed <= 0 || 1 / speed > LONGEST_MINING) throw new Refused("this block does not break with what you hold");
    }

    // --- Right button ------------------------------------------------------------------------------------

    private static Plan rightClick(Bot bot, Args a) {
        unlocked(bot);
        BlockPos pos = a.pos();
        EnumFacing face = a.face();
        Vec3d hit = a.hit();
        int times = a.integer("times", 1, 1, 1000);
        int ticks = a.integer("ticks", CLICK_TICKS, CLICK_TICKS, 200);
        bot.closeWindow();
        aim(bot, pos, face, hit, reach(bot.player()));
        boolean wasSneaking = bot.player().func_70093_af();
        boolean sneak = a.flag("sneak", wasSneaking);
        boolean[] used = {false};
        WorldServer place = bot.world();
        int[] done = {0};
        Plan p = new Plan();
        if (sneak != wasSneaking) p.run(() -> bot.setSneaking(sneak)).ticks(1);
        int[] wait = {0};
        p.step(() -> {
            if (wait[0] > 0 && --wait[0] > 0) return false;
            if (done[0] == times || bot.player().func_110143_aJ() <= 0 || opened(bot)) return true;
            if (bot.world().func_175623_d(pos)) return true;
            Aim now;
            try {
                now = aim(bot, pos, face, hit, reach(bot.player()));
            } catch (Refused e) {
                // Sneaking lowers the eyes, so the block can go out of sight. The key must not stay down after that.
                if (sneak != wasSneaking) bot.setSneaking(wasSneaking);
                throw e;
            }
            Move.face(bot.player(), now.point);
            if (clickBlock(bot, now)) used[0] = true;
            release(bot);
            done[0]++;
            wait[0] = ticks;
            return false;
        });
        if (sneak != wasSneaking) p.run(() -> bot.setSneaking(wasSneaking)).ticks(1);
        return p.end(o -> {
            o.addProperty("clicks", done[0]);
            o.addProperty("used", used[0]);
            if (bot.world() == place) block(bot, o, pos);
            if (opened(bot)) o.addProperty("window", Windows.title(bot));
        });
    }

    private static void block(Bot bot, JsonObject o, BlockPos pos) {
        o.addProperty("block_now", bot.world().func_180495_p(pos).func_177230_c().getRegistryName().toString());
    }

    static boolean opened(Bot bot) {
        return bot.player().field_71070_bA != bot.player().field_71069_bz;
    }

    /** The order of a client: for each hand first the item or hand on the block, then the item in the air. */
    static boolean clickBlock(Bot bot, Aim aim) {
        EntityPlayerMP p = bot.player();
        WorldServer w = bot.world();
        Vec3d in = aim.point.func_178788_d(new Vec3d(aim.pos));
        IBlockState before = w.func_180495_p(aim.pos);
        p.func_143004_u();
        for (EnumHand hand : EnumHand.values()) {
            // With an empty main hand the server answers PASS even when the block reacted. A client knows better and
            // does not click again with the other hand, which would flip a lever back.
            if (hand == EnumHand.OFF_HAND && p.func_184614_ca().func_190926_b()) {
                boolean reacted = opened(bot) || !w.func_180495_p(aim.pos).equals(before);
                if (reacted || p.func_184592_cb().func_190926_b()) return reacted;
            }
            EnumActionResult r = EnumActionResult.PASS;
            if (!bot.bench.server.func_175579_a(w, aim.pos, p) && w.func_175723_af().func_177746_a(aim.pos)) {
                ItemStack held = p.func_184586_b(hand);
                boolean had = !held.func_190926_b();
                r = p.field_71134_c.func_187251_a(p, w, held, hand, aim.pos, aim.face,
                        (float) in.field_72450_a, (float) in.field_72448_b, (float) in.field_72449_c);
                // A block that takes the last item makes the server answer PASS. The client saw the block react and
                // stops there; without this, a bucket filled at a crucible was poured out in the same click.
                if (had && held.func_190926_b()) r = EnumActionResult.SUCCESS;
            }
            if (r == EnumActionResult.SUCCESS) {
                swing(bot, hand);
                return true;
            }
            if (useItem(bot, hand)) return true;
        }
        return false;
    }

    static boolean useItem(Bot bot, EnumHand hand) {
        EntityPlayerMP p = bot.player();
        ItemStack s = p.func_184586_b(hand);
        return !s.func_190926_b()
                && p.field_71134_c.func_187250_a(p, bot.world(), s, hand) == EnumActionResult.SUCCESS;
    }

    static void release(Bot bot) {
        if (bot.player().func_184587_cr()) dig(bot, CPacketPlayerDigging$Action.RELEASE_USE_ITEM, BlockPos.field_177992_a, EnumFacing.DOWN);
    }

    private static Plan use(Bot bot, Args a) {
        unlocked(bot);
        bot.closeWindow();
        int most = a.integer("ticks", 0, 0, 1200);
        boolean wasSneaking = bot.player().func_70093_af();
        boolean sneak = a.flag("sneak", wasSneaking);
        boolean[] used = {false};
        Plan p = new Plan();
        if (sneak != wasSneaking) p.run(() -> bot.setSneaking(sneak)).ticks(1);
        p.run(() -> {
            bot.player().func_143004_u();
            for (EnumHand hand : EnumHand.values()) {
                if (used[0] = useItem(bot, hand)) return;
            }
        });
        // Without "ticks" the button stays down until the item is used up, such as food.
        int[] held = {0};
        p.step(() -> {
            EntityPlayerMP me = bot.player();
            boolean wait = me.func_184587_cr()
                    && held[0] < (most > 0 ? most : Math.min(200, me.func_184607_cu().func_77988_m() + 1));
            held[0]++;
            return !wait;
        });
        p.run(() -> release(bot)).ticks(CLICK_TICKS);
        if (sneak != wasSneaking) p.run(() -> bot.setSneaking(wasSneaking)).ticks(1);
        return p.end(o -> {
            o.addProperty("used", used[0]);
            if (opened(bot)) o.addProperty("window", Windows.title(bot));
        });
    }

    // --- Entities ----------------------------------------------------------------------------------------

    static Entity entity(Bot bot, Args a) {
        Entity e = bot.world().func_73045_a(a.integer("entity"));
        // The numbers can be guessed, so an entity that look would not list is not there.
        if (e == null || e == bot.player() || e.field_70128_L || !bot.player().func_70685_l(e) && !Look.lists(bot, e)) {
            throw new Refused("no such entity here");
        }
        return e;
    }

    /** From the eyes to the nearest point of the entity's box. */
    static double away(EntityPlayerMP p, Entity e) {
        AxisAlignedBB b = e.func_174813_aQ();
        Vec3d eyes = p.func_174824_e(1);
        Vec3d closest = new Vec3d(clamp(eyes.field_72450_a, b.field_72340_a, b.field_72336_d),
                clamp(eyes.field_72448_b, b.field_72338_b, b.field_72337_e),
                clamp(eyes.field_72449_c, b.field_72339_c, b.field_72334_f));
        return closest.func_72438_d(eyes);
    }

    /** The entity must be close and in sight, as for the crosshair of a client. */
    private static Entity target(Bot bot, Args a) {
        EntityPlayerMP p = bot.player();
        Entity e = entity(bot, a);
        double d = away(p, e);
        if (d > ENTITY_REACH) {
            throw new Refused("the entity is out of reach: " + Bot.round(d) + " blocks away, you reach " + ENTITY_REACH);
        }
        if (aim(p, e) == null) throw new Refused("the entity is not in sight");
        return e;
    }

    /** The point of an entity to click: its middle, or else any part of it that is in sight and in reach. */
    private static Vec3d aim(EntityPlayerMP p, Entity e) {
        AxisAlignedBB b = e.func_174813_aQ();
        if (p.func_70685_l(e)) return middle(b);
        Vec3d eyes = p.func_174824_e(1);
        for (double x : SPOTS) for (double y : SPOTS) for (double z : SPOTS) {
            Vec3d at = new Vec3d(b.field_72340_a + x * (b.field_72336_d - b.field_72340_a),
                    b.field_72338_b + y * (b.field_72337_e - b.field_72338_b),
                    b.field_72339_c + z * (b.field_72334_f - b.field_72339_c));
            if (at.func_72438_d(eyes) <= ENTITY_REACH && p.field_70170_p.func_147447_a(eyes, at, false, true, false) == null) return at;
        }
        return null;
    }

    private static double clamp(double v, double min, double max) {
        return Math.max(min, Math.min(max, v));
    }

    static boolean dead(Entity e) {
        return e instanceof EntityLivingBase ? ((EntityLivingBase) e).func_110143_aJ() <= 0 : e.field_70128_L;
    }

    private static Plan attack(Bot bot, Args a) {
        unlocked(bot);
        bot.closeWindow();
        int times = a.integer("times", 1, 1, 100);
        Entity first = target(bot, a);
        if (first instanceof EntityItem || first instanceof EntityXPOrb) throw new Refused("you cannot attack that");
        Plan p = new Plan();
        int[] done = {0};
        for (int i = 0; i < times; i++) {
            // Strike when the weapon has recovered and the target is no longer red from the last hit.
            p.until(() -> dead(first) || bot.player().func_184825_o(0.5f) >= 1 && first.field_70172_ad <= 10, 100);
            p.run(() -> {
                if (dead(first)) return;
                Entity e = target(bot, a);
                Move.face(bot.player(), aim(bot.player(), e));
                bot.player().func_143004_u();
                bot.player().func_71059_n(e);
                swing(bot, EnumHand.MAIN_HAND);
                done[0]++;
            }).ticks(1);
        }
        return p.end(o -> {
            o.addProperty("hits", done[0]);
            o.addProperty("target_dead", dead(first));
        });
    }

    private static Plan interact(Bot bot, Args a) {
        unlocked(bot);
        bot.closeWindow();
        target(bot, a);
        boolean[] used = {false};
        return new Plan().run(() -> {
            Entity e = target(bot, a);
            EntityPlayerMP p = bot.player();
            Vec3d middle = aim(p, e);
            Move.face(p, middle);
            p.func_143004_u();
            Vec3d at = middle.func_178788_d(e.func_174791_d());
            for (EnumHand hand : EnumHand.values()) {
                EnumActionResult r = ForgeHooks.onInteractEntityAt(p, e, at, hand);
                if (r == null) r = e.func_184199_a(p, at, hand);
                if (r != EnumActionResult.SUCCESS) r = p.func_190775_a(e, hand);
                if (r == EnumActionResult.SUCCESS || useItem(bot, hand)) {
                    used[0] = true;
                    return;
                }
            }
        }).ticks(CLICK_TICKS).end(o -> {
            o.addProperty("used", used[0]);
            if (opened(bot)) o.addProperty("window", Windows.title(bot));
        });
    }

    /** The key that exchanges the held item with the one in the other hand. */
    private static Plan swapHands(Bot bot, Args a) {
        bot.closeWindow();
        return new Plan().run(() -> dig(bot, CPacketPlayerDigging$Action.SWAP_HELD_ITEMS, BlockPos.field_177992_a, EnumFacing.DOWN))
                .ticks(1).end(o -> {
                    ItemStack main = bot.player().func_184614_ca();
                    ItemStack off = bot.player().func_184592_cb();
                    o.add("held", main.func_190926_b() ? null : Windows.item(main));
                    o.add("offhand", off.func_190926_b() ? null : Windows.item(off));
                });
    }

    // --- Hotbar ------------------------------------------------------------------------------------------

    private static Plan hold(Bot bot, Args a) {
        // In a window the number keys move items and do not change the hand, which could cut a bag from its open window.
        bot.closeWindow();
        EntityPlayerMP p = bot.player();
        int slot;
        if (a.has("item")) {
            slot = Windows.find(p, a.text("item"), a.has("meta") ? a.integer("meta") : -1);
            if (slot < 0) throw new Refused("you do not have " + a.text("item"));
        } else {
            slot = a.integer("slot", 0, 35);
        }
        Plan plan = new Plan();
        int current = p.field_71071_by.field_70461_c;
        // The hotbar has 9 slots. Anything else is swapped into the selected one with a number key.
        if (slot > 8) plan.run(() -> Windows.swap(bot, slot, current)).ticks(1);
        int select = slot > 8 ? current : slot;
        plan.run(() -> bot.client.send(new CPacketHeldItemChange(), b -> b.writeShort(select))).ticks(1);
        return plan.end(o -> {
            o.addProperty("held_slot", select);
            ItemStack s = bot.player().func_184614_ca();
            o.add("held", s.func_190926_b() ? null : Windows.item(s));
        });
    }
}
