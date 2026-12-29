package modbench.play;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.lang.reflect.Field;
import java.lang.reflect.Modifier;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.WeakHashMap;
import java.util.regex.Pattern;
import modbench.Items;
import net.minecraft.entity.Entity;
import net.minecraft.entity.EntityList;
import net.minecraft.entity.EntityLivingBase;
import net.minecraft.entity.IProjectile;
import net.minecraft.entity.MultiPartEntityPart;
import net.minecraft.entity.boss.EntityWither;
import net.minecraft.entity.item.EntityItem;
import net.minecraft.entity.item.EntityXPOrb;
import net.minecraft.entity.monster.EntityBlaze;
import net.minecraft.entity.monster.EntityCreeper;
import net.minecraft.entity.monster.EntityGuardian;
import net.minecraft.entity.monster.EntitySpellcasterIllager;
import net.minecraft.entity.monster.EntityVex;
import net.minecraft.entity.monster.EntityWitch;
import net.minecraft.entity.monster.IMob;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.entity.projectile.EntityArrow;
import net.minecraft.entity.projectile.EntityFireball;
import net.minecraft.entity.projectile.EntityShulkerBullet;
import net.minecraft.entity.projectile.EntityThrowable;
import net.minecraft.item.ItemStack;
import net.minecraft.network.datasync.DataParameter;
import net.minecraft.network.datasync.EntityDataManager$DataEntry;
import net.minecraft.network.play.server.SPacketUpdateBossInfo;
import net.minecraft.util.EnumActionResult;
import net.minecraft.util.EnumHand;
import net.minecraft.util.math.AxisAlignedBB;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.RayTraceResult;
import net.minecraft.util.math.Vec3d;
import net.minecraftforge.common.ForgeHooks;

/**
 * Two verbs for programs that react within ticks: what moves around the player, in short, and the keys of a player held together. They say and do
 * what a client shows and can do. How to fight with them is left to the program.
 */
final class Controls {
    /** Ticks between two clicks of a right button that stays down. */
    private static final int CLICK_AGAIN = 4;
    /** States of a mob that its mod sends to the client to draw them. Others of its fields are not for the eyes. */
    private static final Pattern SHOWN = Pattern.compile("(?i).*(attack|charg|cast|spell|shoot|shot|fir(e|ing)|beam|breath|angry|aggress|rag(e|ing)|swing|slam|spin|leap|jump|daze|stun|shield|block|invul|immun|heal|summon|scream|roar|teleport).*");
    /** The arms of skeletons and zombies, and the mouth of a ghast: fields of the game itself have no names that tell. */
    private static final Map<String, String> OF_THE_GAME = new HashMap<>();
    private static final Map<Class<?>, Map<DataParameter<?>, String>> NAMES = new HashMap<>();
    private static final Map<Bot, Map<UUID, JsonObject>> BARS = new WeakHashMap<>();
    private static final Map<Bot, Long> CLICKED = new WeakHashMap<>();

    static {
        OF_THE_GAME.put("field_184728_b", "aims");
        OF_THE_GAME.put("field_184740_by", "raises its arms");
        OF_THE_GAME.put("field_184683_a", "is about to spit fire");
        OF_THE_GAME.put("field_184719_bw", "screams");
    }

    private Controls() { }

    static void register(Map<String, Verb> verbs) {
        if (!Rules.PACK.controls) return;
        verbs.put("scan", (bot, a) -> Plan.now(scan(bot, a)));
        verbs.put("step", Controls::step);
    }

    // --- What a player sees at a glance -----------------------------------------------------------------------

    private static JsonObject scan(Bot bot, Args a) {
        EntityPlayerMP me = bot.player();
        int radius = a.integer("radius", 32, 1, 64);
        JsonObject o = new JsonObject();
        o.addProperty("tick", bot.bench.ticks());
        o.add("me", me(bot));
        JsonArray entities = new JsonArray();
        JsonArray projectiles = new JsonArray();
        Sight sight = new Sight(bot);
        List<Entity> near = new ArrayList<>(bot.world().func_72839_b(me, new AxisAlignedBB(new BlockPos(me)).func_186662_g(radius)));
        near.sort(java.util.Comparator.comparingDouble(e -> Hands.away(me, e)));
        for (Entity e : near) {
            if (e instanceof EntityItem || e instanceof EntityXPOrb || e.func_82150_aj() || e.field_70128_L || !sight.sees(e)) continue;
            if (e instanceof EntityArrow && (Boolean) Bot.field(e, "field_70254_i")) continue;  // it sticks in a block
            if (flies(e)) projectiles.add(projectile(me, e));
            else entities.add(entity(me, e));
        }
        o.add("entities", entities);
        o.add("projectiles", projectiles);
        JsonArray bars = new JsonArray();
        BARS.getOrDefault(bot, new LinkedHashMap<>()).values().forEach(bars::add);
        o.add("boss_bars", bars);
        return o;
    }

    private static JsonObject me(Bot bot) {
        EntityPlayerMP p = bot.player();
        JsonObject o = new JsonObject();
        o.add("at", Bot.vec(p.func_174791_d()));
        o.addProperty("eyes", Bot.round(p.func_70047_e()));
        o.add("speed", Bot.vec(bot.moved));
        body(bot, o);
        o.addProperty("food", p.func_71024_bL().func_75116_a());
        o.addProperty("sneaking", p.func_70093_af());
        for (EnumHand hand : EnumHand.values()) {
            ItemStack s = p.func_184586_b(hand);
            float wait = s.func_190926_b() ? 0 : p.func_184811_cZ().func_185143_a(s.func_77973_b(), 0);
            if (wait > 0) o.addProperty(hand == EnumHand.MAIN_HAND ? "main_hand_blocked" : "other_hand_blocked", Bot.round(wait));
        }
        return o;
    }

    /** What both verbs say about the player. */
    private static void body(Bot bot, JsonObject o) {
        EntityPlayerMP p = bot.player();
        o.addProperty("yaw", Bot.round(p.field_70177_z));
        o.addProperty("pitch", Bot.round(p.field_70125_A));
        o.addProperty("health", Bot.round(p.func_110143_aJ()));
        if (p.func_110139_bj() > 0) o.addProperty("absorption", Bot.round(p.func_110139_bj()));
        o.addProperty("on_ground", p.field_70122_E);
        o.addProperty("weapon", Bot.round(p.func_184825_o(0)));
        if (p.func_184587_cr()) o.add("uses", inUse(p));
    }

    private static JsonObject inUse(EntityLivingBase e) {
        JsonObject o = new JsonObject();
        o.addProperty("item", Items.id(e.func_184607_cu()));
        o.addProperty("ticks", e.func_184612_cw());
        return o;
    }

    private static boolean flies(Entity e) {
        return e instanceof IProjectile || e instanceof EntityFireball || e instanceof EntityShulkerBullet;
    }

    /** What the last tick moved an entity. The game's "last tick" position is no help here: between two ticks it is the same as the position. */
    static Vec3d speed(Entity e) {
        return new Vec3d(e.field_70165_t - e.field_70169_q, e.field_70163_u - e.field_70167_r, e.field_70161_v - e.field_70166_s);
    }

    private static JsonObject base(EntityPlayerMP me, Entity e) {
        JsonObject o = new JsonObject();
        o.addProperty("entity", e.func_145782_y());
        o.addProperty("name", e.func_70005_c_());
        o.addProperty("type", String.valueOf(EntityList.func_191301_a(e)));
        o.add("at", Bot.vec(e.func_174791_d()));
        JsonArray size = new JsonArray();
        size.add(Bot.round(e.field_70130_N));
        size.add(Bot.round(e.field_70131_O));
        o.add("size", size);
        o.add("speed", Bot.vec(speed(e)));
        o.addProperty("distance", Bot.round(Hands.away(me, e)));
        return o;
    }

    private static JsonObject projectile(EntityPlayerMP me, Entity e) {
        JsonObject o = base(me, e);
        Entity from = e instanceof EntityArrow ? ((EntityArrow) e).field_70250_c : e instanceof EntityThrowable ? ((EntityThrowable) e).func_85052_h()
                : e instanceof EntityFireball ? ((EntityFireball) e).field_70235_a : null;
        if (from == me) o.addProperty("yours", true);
        return o;
    }

    private static JsonObject entity(EntityPlayerMP me, Entity e) {
        JsonObject o = base(me, e);
        o.addProperty("yaw", Bot.round(net.minecraft.util.math.MathHelper.func_76142_g(e.func_70079_am())));
        if (e instanceof IMob) o.addProperty("hostile", true);
        if (e instanceof MultiPartEntityPart && ((MultiPartEntityPart) e).field_70259_a instanceof Entity) {
            o.addProperty("part_of", ((Entity) ((MultiPartEntityPart) e).field_70259_a).func_145782_y());
        }
        List<String> signs = new ArrayList<>();
        if (e instanceof EntityLivingBase) {
            EntityLivingBase l = (EntityLivingBase) e;
            o.addProperty("health", Bot.round(l.func_110143_aJ()));
            o.addProperty("max_health", Bot.round(l.func_110138_aP()));
            if (!l.func_184614_ca().func_190926_b()) o.addProperty("holds", Items.id(l.func_184614_ca()));
            if (l.func_184587_cr()) o.add("uses", inUse(l));
            if (l.field_70737_aN > 0) o.addProperty("red", l.field_70737_aN);
            if (l.field_82175_bq) signs.add("swings");
            if (l.field_70725_aQ > 0) signs.add("dies");
        }
        if (e instanceof EntityCreeper && ((EntityCreeper) e).func_70832_p() > 0) signs.add("swells");
        if (e instanceof EntityBlaze && ((EntityBlaze) e).func_70845_n()) signs.add("burns, about to shoot");
        if (e instanceof EntityWitch && ((EntityWitch) e).func_184730_o()) signs.add("drinks");
        if (e instanceof EntityGuardian && ((EntityGuardian) e).func_175474_cn()) signs.add("loads its beam");
        if (e instanceof EntityVex && ((EntityVex) e).func_190647_dj()) signs.add("charges");
        if (e instanceof EntitySpellcasterIllager && ((EntitySpellcasterIllager) e).func_193082_dl()) signs.add("casts");
        if (e instanceof EntityWither && ((EntityWither) e).func_82212_n() > 0) signs.add("grows, cannot be hurt");
        if (e instanceof EntityWither && ((EntityWither) e).func_82205_o()) signs.add("armoured against arrows");
        states(e, signs);
        if (!signs.isEmpty()) {
            JsonArray all = new JsonArray();
            signs.forEach(all::add);
            o.add("signs", all);
        }
        return o;
    }

    /** The yes-or-no states that the server sends to the client about this mob, by the names that its mod gave them. */
    private static void states(Entity e, List<String> signs) {
        List<EntityDataManager$DataEntry<?>> all = e.func_184212_Q().func_187231_c();
        if (all == null) return;
        Map<DataParameter<?>, String> names = NAMES.computeIfAbsent(e.getClass(), Controls::names);
        for (EntityDataManager$DataEntry<?> entry : all) {
            String name = names.get(entry.func_187205_a());
            if (name != null && Boolean.TRUE.equals(entry.func_187206_b())) signs.add(name);
        }
    }

    private static Map<DataParameter<?>, String> names(Class<?> type) {
        Map<DataParameter<?>, String> out = new HashMap<>();
        for (Class<?> c = type; c != null && c != Entity.class; c = c.getSuperclass()) {
            boolean game = c.getName().startsWith("net.minecraft.");
            for (Field f : c.getDeclaredFields()) {
                if (!Modifier.isStatic(f.getModifiers()) || f.getType() != DataParameter.class) continue;
                String name = game ? OF_THE_GAME.get(f.getName()) : SHOWN.matcher(f.getName()).matches() ? f.getName().toLowerCase(java.util.Locale.ROOT) : null;
                if (name == null) continue;
                try {
                    f.setAccessible(true);
                    out.put((DataParameter<?>) f.get(null), name);
                } catch (ReflectiveOperationException | LinkageError x) {
                    x.printStackTrace();
                }
            }
        }
        return out;
    }

    /** The bars at the top of the screen, as the server tells the client. */
    static void bossBar(Bot bot, SPacketUpdateBossInfo packet) {
        Map<UUID, JsonObject> bars = BARS.computeIfAbsent(bot, b -> new LinkedHashMap<>());
        UUID id = (UUID) Bot.field(packet, "field_186911_a");
        String what = String.valueOf(Bot.field(packet, "field_186912_b"));
        if (what.equals("REMOVE")) {
            bars.remove(id);
            return;
        }
        if (what.equals("ADD")) bars.put(id, new JsonObject());
        JsonObject bar = bars.get(id);
        if (bar == null) return;
        if (what.equals("ADD") || what.equals("UPDATE_NAME")) {
            bar.addProperty("name", ((net.minecraft.util.text.ITextComponent) Bot.field(packet, "field_186913_c")).func_150260_c().replaceAll("\u00a7.", ""));
        }
        if (what.equals("ADD") || what.equals("UPDATE_PCT")) {
            bar.addProperty("full", Bot.round((Float) Bot.field(packet, "field_186914_d")));
        }
    }

    // --- The keys and buttons of a player, together ---------------------------------------------------------------

    private static final class Keys {
        int ticks;
        float forward;
        float strafe;
        boolean jump;
        boolean sprint;
        boolean use;
        /** The left button was pressed and the click was not made yet. */
        boolean click;
        Entity watch;
        Vec3d point;
    }

    private static float key(Args a, String name) {
        double d = a.has(name) ? a.number(name) : 0;
        if (Math.abs(d) > 1) throw new Refused(name + " must be from -1 to 1");
        return (float) d;
    }

    private static Plan step(Bot bot, Args a) {
        Hands.unlocked(bot);
        Keys k = new Keys();
        k.ticks = a.integer("ticks", 1, 1, 200);
        k.forward = key(a, "forward");
        k.strafe = key(a, "strafe");
        k.jump = a.flag("jump", false);
        k.sprint = a.flag("sprint", false);
        k.use = a.flag("use", false);
        k.click = a.flag("attack", false);
        if (a.has("entity")) k.watch = Hands.entity(bot, a);
        if (a.has("x")) k.point = new Vec3d(a.number("x"), a.number("y"), a.number("z"));
        boolean turns = a.has("yaw") || a.has("pitch");
        float yaw = a.has("yaw") ? a.angle("yaw") : bot.player().field_70177_z;
        float pitch = a.has("pitch") ? a.angle("pitch") : bot.player().field_70125_A;
        boolean stopOnHit = a.flag("stop_on_hit", false);
        Boolean sneak = a.has("sneak") ? (Boolean) a.flag("sneak", false) : null;
        bot.closeWindow();
        int world = bot.player().field_71093_bK;
        int[] tick = {0};
        String[] stopped = {null};
        JsonArray struck = new JsonArray();
        Map<EntityLivingBase, Float> before = new LinkedHashMap<>();
        for (EntityLivingBase e : bot.world().func_72872_a(EntityLivingBase.class, bot.player().func_174813_aQ().func_186662_g(48))) {
            if (e != bot.player()) before.put(e, e.func_110143_aJ());
        }
        return new Plan().step(() -> {
            EntityPlayerMP me = bot.player();
            if (me.func_110143_aJ() <= 0) stopped[0] = "you died";
            else if (me.field_71093_bK != world) stopped[0] = "you are in another world";
            else if (Hands.opened(bot)) stopped[0] = "a window opened";
            else if (stopOnHit && bot.wasHurt() && tick[0] < k.ticks) stopped[0] = "something hurts you, see hurt_by";
            if (stopped[0] != null || tick[0] >= k.ticks) return true;
            if (tick[0]++ == 0) {
                if (sneak != null) bot.setSneaking(sneak);
                if (turns) Move.look(me, yaw, pitch);
            }
            if (k.watch != null && !k.watch.field_70128_L && k.watch.field_70170_p == me.field_70170_p) Move.face(me, Hands.middle(k.watch.func_174813_aQ()));
            else if (k.point != null) Move.face(me, k.point);
            buttons(bot, k, struck);
            bot.forward = k.forward;
            bot.strafe = k.strafe;
            bot.jump = k.jump;
            bot.sprint = k.sprint;
            return false;
        }).end(o -> {
            if (stopped[0] != null) o.addProperty("stopped", stopped[0]);
            o.add("at", Bot.vec(bot.player().func_174791_d()));
            o.add("speed", Bot.vec(bot.moved));
            body(bot, o);
            if (struck.size() > 0) o.add("struck", struck);
            if (k.click) o.addProperty("attack", "no click: you were using an item");
            dealt(bot, o, before);
            if (Hands.opened(bot)) o.addProperty("window", Windows.title(bot));
        });
    }

    /** The order of a client: while an item is in use the left button does nothing, and else the left click comes before the right one. */
    private static void buttons(Bot bot, Keys k, JsonArray struck) {
        EntityPlayerMP me = bot.player();
        if (me.func_184587_cr()) {
            if (!k.use) Hands.release(bot);
            return;
        }
        if (k.click) {
            k.click = false;
            struck.add(leftClick(bot));
        }
        long now = bot.bench.ticks();
        if (k.use && !(CLICKED.getOrDefault(bot, 0L) + CLICK_AGAIN > now && CLICKED.get(bot) <= now)) {
            CLICKED.put(bot, now);
            rightClick(bot);
        }
    }

    /** What the crosshair is on: an entity in reach, else a block in reach, else nothing. */
    private static RayTraceResult crosshair(EntityPlayerMP p) {
        Vec3d eyes = p.func_174824_e(1);
        Vec3d look = p.func_70676_i(1);
        double reach = Hands.reach(p);
        Vec3d end = eyes.func_178787_e(look.func_186678_a(reach));
        RayTraceResult block = p.field_70170_p.func_147447_a(eyes, end, false, false, false);
        double nearest = block == null ? reach : block.field_72307_f.func_72438_d(eyes);
        Entity found = null;
        for (Entity e : p.field_70170_p.func_72839_b(p, p.func_174813_aQ().func_72321_a(look.field_72450_a * reach, look.field_72448_b * reach, look.field_72449_c * reach).func_186662_g(1))) {
            if (!e.func_70067_L() || e.func_184208_bv() == p.func_184208_bv()) continue;
            AxisAlignedBB box = e.func_174813_aQ().func_186662_g(e.func_70111_Y());
            RayTraceResult hit = box.func_72327_a(eyes, end);
            double d = box.func_72318_a(eyes) ? 0 : hit == null ? Double.MAX_VALUE : hit.field_72307_f.func_72438_d(eyes);
            if (d < nearest) {
                nearest = d;
                found = e;
            }
        }
        if (found == null) return block;
        return nearest > Hands.ENTITY_REACH ? null : new RayTraceResult(found, eyes.func_178787_e(look.func_186678_a(nearest)));
    }

    private static String leftClick(Bot bot) {
        EntityPlayerMP p = bot.player();
        RayTraceResult at = crosshair(p);
        p.func_143004_u();
        String what = "nothing";
        if (at != null && at.field_72308_g != null) {
            what = at.field_72308_g.func_70005_c_() + " (" + at.field_72308_g.func_145782_y() + ")";
            p.func_71059_n(at.field_72308_g);
        } else if (at != null) {
            what = "a block, use mine to break it";
        }
        Hands.swing(bot, EnumHand.MAIN_HAND);
        return what;
    }

    private static void rightClick(Bot bot) {
        EntityPlayerMP p = bot.player();
        RayTraceResult at = crosshair(p);
        if (at != null && at.field_72308_g != null) {
            Entity e = at.field_72308_g;
            p.func_143004_u();
            for (EnumHand hand : EnumHand.values()) {
                Vec3d on = at.field_72307_f.func_178788_d(e.func_174791_d());
                EnumActionResult r = ForgeHooks.onInteractEntityAt(p, e, on, hand);
                if (r == null) r = e.func_184199_a(p, on, hand);
                if (r != EnumActionResult.SUCCESS) r = p.func_190775_a(e, hand);
                if (r == EnumActionResult.SUCCESS || Hands.useItem(bot, hand)) return;
            }
        } else if (at != null) {
            Hands.clickBlock(bot, new Hands.Aim(at.func_178782_a(), at.field_178784_b, at.field_72307_f));
        } else {
            p.func_143004_u();
            for (EnumHand hand : EnumHand.values()) if (Hands.useItem(bot, hand)) return;
        }
    }

    /** Who lost health meanwhile, from any cause, as far as the player sees them. */
    private static void dealt(Bot bot, JsonObject o, Map<EntityLivingBase, Float> before) {
        JsonArray all = new JsonArray();
        Sight sight = new Sight(bot);
        for (Map.Entry<EntityLivingBase, Float> b : before.entrySet()) {
            EntityLivingBase e = b.getKey();
            if (e.field_70170_p != bot.world() || e.func_110143_aJ() >= b.getValue() || e.func_82150_aj() || !sight.sees(e)) continue;
            JsonObject one = new JsonObject();
            one.addProperty("entity", e.func_145782_y());
            one.addProperty("name", e.func_70005_c_());
            one.addProperty("damage", Bot.round(b.getValue() - Math.max(0, e.func_110143_aJ())));
            one.addProperty("health", Bot.round(e.func_110143_aJ()));
            if (e.func_110143_aJ() <= 0) one.addProperty("dead", true);
            all.add(one);
        }
        if (all.size() > 0) o.add("lost_health", all);
    }
}
