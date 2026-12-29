package modbench.play;

import java.util.Map;
import net.minecraft.entity.Entity;
import net.minecraft.entity.EntityLivingBase;
import net.minecraft.entity.item.EntityItem;
import net.minecraft.entity.item.EntityXPOrb;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.item.EnumAction;
import net.minecraft.item.ItemStack;
import net.minecraft.util.EnumHand;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.MathHelper;
import net.minecraft.util.math.Vec3d;

/** Fighting something that moves: the keys a player holds while following a target, the shield and the bow. */
final class Fight {
    /** An arrow of a fully drawn bow: its speed, and what gravity and air do to it each tick. */
    private static final double ARROW_SPEED = 3;
    private static final double ARROW_GRAVITY = 0.05;
    private static final double ARROW_DRAG = 0.99;

    private Fight() { }

    static void register(Map<String, Verb> verbs) {
        verbs.put("fight", Fight::fight);
        verbs.put("shoot", Fight::shoot);
    }

    private static Entity living(Bot bot, Args a) {
        Entity e = Hands.entity(bot, a);
        if (e instanceof EntityItem || e instanceof EntityXPOrb) throw new Refused("you cannot attack that");
        return e;
    }

    private static boolean shield(ItemStack s) {
        return s.func_77975_n() == EnumAction.BLOCK;
    }

    // --- Close by ----------------------------------------------------------------------------------------

    /**
     * Follow the target and strike whenever the weapon has recovered. With a shield in the other hand it is up between
     * the strikes. Everything goes through the keys, the physics and the reach of a player.
     */
    private static Plan fight(Bot bot, Args a) {
        Hands.unlocked(bot);
        Entity target = living(bot, a);
        int most = a.integer("ticks", 200, 1, 2400);
        double stop = a.has("stop_health") ? Math.max(0, a.number("stop_health")) : 6;
        boolean follow = a.flag("follow", true);
        bot.closeWindow();
        int[] tick = {0};
        int[] hits = {0};
        String[] why = {"time is over"};
        Plan p = new Plan();
        p.step(() -> {
            EntityPlayerMP me = bot.player();
            bot.letGo();
            if (Hands.dead(target)) why[0] = "the target is dead";
            else if (target.field_70128_L || target.field_70170_p != bot.world()) why[0] = "the target is gone";
            else if (me.func_110143_aJ() <= stop) why[0] = "your health is low";
            else if (tick[0]++ < most) {
                strike(bot, target, hits, follow);
                return false;
            }
            Hands.release(bot);
            return true;
        });
        return p.ticks(1).end(o -> {
            EntityPlayerMP me = bot.player();
            o.addProperty("ended", why[0]);
            o.addProperty("hits", hits[0]);
            o.addProperty("target_dead", Hands.dead(target));
            if (target instanceof EntityLivingBase) {
                o.addProperty("target_health", Bot.round(((EntityLivingBase) target).func_110143_aJ()));
            }
            o.addProperty("distance", Bot.round(Hands.away(me, target)));
            o.addProperty("health", Bot.round(me.func_110143_aJ()));
            o.add("position", Bot.vec(me.func_174791_d()));
        });
    }

    private static void strike(Bot bot, Entity target, int[] hits, boolean follow) {
        EntityPlayerMP me = bot.player();
        Move.face(me, Hands.middle(target.func_174813_aQ()));
        double away = Hands.away(me, target);
        boolean near = away <= Hands.ENTITY_REACH && me.func_70685_l(target);
        boolean ready = me.func_184825_o(0.5f) >= 1 && target.field_70172_ad <= 10;
        boolean guard = shield(me.func_184592_cb());
        if (near && ready) {
            // A client cannot strike with the shield up: it comes down first, and the strike follows in the next tick.
            if (me.func_184587_cr()) {
                Hands.release(bot);
                return;
            }
            me.func_143004_u();
            me.func_71059_n(target);
            Hands.swing(bot, EnumHand.MAIN_HAND);
            hits[0]++;
        } else if (guard && !me.func_184587_cr() && !ready && away < 8) {
            Hands.useItem(bot, EnumHand.OFF_HAND);
        }
        if (follow && away > 2 && safeAhead(bot)) {
            bot.forward = 1;
            bot.sprint = away > 5;
            bot.jump = me.field_70123_F && me.field_70122_E || me.func_70090_H();
        }
    }

    /** Nobody runs off a cliff behind a mob. */
    private static boolean safeAhead(Bot bot) {
        EntityPlayerMP me = bot.player();
        if (me.func_70090_H() || !me.field_70122_E) return true;
        float yaw = me.field_70177_z * 0.017453292f;
        double x = me.field_70165_t - MathHelper.func_76126_a(yaw) * 0.9;
        double z = me.field_70161_v + MathHelper.func_76134_b(yaw) * 0.9;
        int y = (int) Math.floor(me.field_70163_u + Move.SUNK);
        for (int down = -1; down <= 3; down++) {
            BlockPos c = new BlockPos(x, y - down, z);
            if (!bot.world().func_184144_a(me, new net.minecraft.util.math.AxisAlignedBB(c)).isEmpty()) return true;
        }
        return false;
    }

    // --- Bow ---------------------------------------------------------------------------------------------

    /** Draw the bow, keep it on the target, and let go. Arrows come from the inventory, as always. */
    private static Plan shoot(Bot bot, Args a) {
        Hands.unlocked(bot);
        Entity target = living(bot, a);
        int draw = a.integer("ticks", 20, 3, 200);
        if (bot.player().func_184614_ca().func_77975_n() != EnumAction.BOW) throw new Refused("hold a bow in the main hand");
        bot.closeWindow();
        boolean[] drawn = {false};
        int[] tick = {0};
        Plan p = new Plan();
        p.run(() -> {
            aim(bot, target, draw);
            bot.player().func_143004_u();
            drawn[0] = Hands.useItem(bot, EnumHand.MAIN_HAND) && bot.player().func_184587_cr();
            if (!drawn[0]) throw new Refused("the bow does not draw; you need arrows");
        });
        p.step(() -> {
            aim(bot, target, draw);
            return tick[0]++ >= draw || Hands.dead(target) || !bot.player().func_184587_cr();
        });
        p.run(() -> Hands.release(bot)).ticks(Math.max(4, (int) (Hands.away(bot.player(), target) / 2)));
        return p.end(o -> {
            o.addProperty("target_dead", Hands.dead(target));
            if (target instanceof EntityLivingBase) {
                o.addProperty("target_health", Bot.round(((EntityLivingBase) target).func_110143_aJ()));
            }
        });
    }

    /** Aim as high above the target as the arrow falls on the way, and ahead of it when it walks. */
    private static void aim(Bot bot, Entity target, int draw) {
        EntityPlayerMP me = bot.player();
        double pull = Math.min(1, draw / 20.0);
        double speed = ARROW_SPEED * Math.min(1, (pull * pull + pull * 2) / 3);
        Vec3d eyes = me.func_174824_e(1);
        Vec3d at = Hands.middle(target.func_174813_aQ());
        double flat = Math.hypot(at.field_72450_a - eyes.field_72450_a, at.field_72449_c - eyes.field_72449_c);
        double flown = 0;
        double fallen = 0;
        double v = speed;
        double fall = 0;
        int t = 0;
        while (flown < flat && t < 100) {
            flown += v;
            fallen += fall;
            v *= ARROW_DRAG;
            fall = fall * ARROW_DRAG + ARROW_GRAVITY;
            t++;
        }
        // Runs of the first pack were played without the lead, so it stays like that there.
        Vec3d moves = Rules.PACK.controls ? Controls.speed(target) : Vec3d.field_186680_a;
        Move.face(me, at.func_72441_c(moves.field_72450_a * t, fallen, moves.field_72449_c * t));
    }
}
