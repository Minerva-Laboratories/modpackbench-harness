package modbench.play;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.mojang.authlib.GameProfile;
import io.netty.buffer.ByteBuf;
import java.lang.reflect.Field;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import modbench.Items;
import modbench.ModBench;
import net.minecraft.command.ICommandSender;
import net.minecraft.entity.Entity;
import net.minecraft.entity.player.EntityPlayer;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.init.MobEffects;
import net.minecraft.inventory.Container;
import net.minecraft.item.ItemStack;
import net.minecraft.network.Packet;
import net.minecraft.network.play.client.CPacketChatMessage;
import net.minecraft.network.play.client.CPacketClientStatus;
import net.minecraft.network.play.client.CPacketClientStatus$State;
import net.minecraft.network.play.client.CPacketCloseWindow;
import net.minecraft.network.play.client.CPacketConfirmTeleport;
import net.minecraft.network.play.client.CPacketEntityAction;
import net.minecraft.network.play.client.CPacketEntityAction$Action;
import net.minecraft.network.play.client.CPacketPlayerAbilities;
import net.minecraft.network.play.server.SPacketChat;
import net.minecraft.network.play.server.SPacketOpenWindow;
import net.minecraft.network.play.server.SPacketPlayerPosLook;
import net.minecraft.network.play.server.SPacketTitle;
import net.minecraft.network.play.server.SPacketUpdateBossInfo;
import net.minecraft.network.play.server.SPacketWindowProperty;
import net.minecraft.potion.PotionEffect;
import net.minecraft.scoreboard.Score;
import net.minecraft.scoreboard.ScoreObjective;
import net.minecraft.scoreboard.Scoreboard;
import net.minecraft.server.management.PlayerList;
import net.minecraft.util.DamageSource;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.Vec3d;
import net.minecraft.util.text.ITextComponent;
import net.minecraft.util.text.event.ClickEvent;
import net.minecraft.world.WorldServer;
import net.minecraftforge.fml.common.network.FMLEmbeddedChannel;
import net.minecraftforge.fml.common.network.FMLIndexedMessageToMessageCodec;
import net.minecraftforge.fml.common.network.NetworkRegistry;
import net.minecraftforge.fml.common.network.internal.FMLProxyPacket;
import net.minecraftforge.fml.common.network.simpleimpl.SimpleIndexedCodec;
import net.minecraftforge.fml.relauncher.Side;

/** One simulated player: a normal EntityPlayerMP, the keys that are held down, and what its client was told. */
public final class Bot {
    final ModBench bench;
    final String name;
    Client client;

    // Keys. playerTick() turns them into movement, as the client does.
    float forward;
    float strafe;
    boolean jump;
    boolean descend;
    boolean sprint;

    private final ArrayDeque<Integer> teleports = new ArrayDeque<>();
    private final ArrayDeque<JsonObject> messages = new ArrayDeque<>();
    final Map<Integer, Integer> windowFields = new TreeMap<>();
    String windowTitle;
    private Map<String, Integer> before = new TreeMap<>();
    private static final int MOST_HURT = 6;
    /** What the search for a way knows of this moment, or null. */
    Ground ground;
    /** How far the last tick took the player. */
    Vec3d moved = Vec3d.field_186680_a;
    private float healthBefore;
    private float healthLast;
    /** What took health during this action: who or what, and how much. */
    private final Map<String, JsonObject> hurt = new java.util.LinkedHashMap<>();
    /** Somebody has hit the player during this action. */
    private boolean hit;
    private boolean wasDead;
    /** The keys as they were in the last tick, to notice a new press. */
    private boolean jumped;
    private boolean sneaked;

    Bot(ModBench bench, String name) {
        this.bench = bench;
        this.name = name;
    }

    static void register(Map<String, Verb> verbs) {
        verbs.put("status", (bot, a) -> Plan.now(bot.status()));
        verbs.put("messages", (bot, a) -> Plan.now("messages", bot.takeMessages()));
        verbs.put("advance", Bot::advance);
        verbs.put("sneak", Bot::sneak);
        verbs.put("jump", Bot::jump);
        verbs.put("chat", Bot::chat);
        verbs.put("respawn", Bot::respawn);
    }

    // --- Joining -----------------------------------------------------------------------------------------

    void join() throws Exception {
        GameProfile profile = new GameProfile(EntityPlayer.func_175147_b(name), name);
        PlayerList list = bench.server.func_184103_al();
        // The server has a whitelist, and FTB Library ignores players who are not on it.
        if (!list.func_152607_e(profile)) list.func_152601_d(profile);
        String refused = list.func_148542_a(new InetSocketAddress(InetAddress.getLoopbackAddress(), 0), profile);
        if (refused != null) throw new IllegalStateException("the server refuses the login: " + refused);
        new Client(bench.server, list.func_148545_a(profile), this);
        for (Part part : Parts.ALL) part.join(this);
        for (String line : Rules.PACK.joinCommands) command(line);
    }

    /** Run a command as the player. */
    void command(String line) {
        bench.server.func_71187_D().func_71556_a(player(), line);
    }

    /** The login sends packets and fires events, so the bot needs its client before the login is over. */
    void connected(Client client) {
        this.client = client;
    }

    /** Respawning replaces the entity, so it is never kept. */
    public EntityPlayerMP player() {
        return client.handler.field_147369_b;
    }

    public WorldServer world() {
        return player().func_71121_q();
    }

    // --- What the client is told -------------------------------------------------------------------------

    void receive(Packet<?> packet) {
        if (packet instanceof FMLProxyPacket) {
            FMLProxyPacket p = (FMLProxyPacket) packet;
            for (Part part : Parts.ALL) {
                try {
                    part.fromServer(this, p.channel(), p.payload().duplicate());
                } catch (RuntimeException | LinkageError e) {
                    e.printStackTrace();  // Forge would end the connection
                }
            }
        } else if (packet instanceof SPacketPlayerPosLook) {
            teleports.add((Integer) field(packet, "field_186966_g"));
        } else if (packet instanceof SPacketChat) {
            note(String.valueOf(field(packet, "field_179842_b")).toLowerCase(java.util.Locale.ROOT),
                    ((ITextComponent) field(packet, "field_148919_a")).func_150260_c(),
                    links((ITextComponent) field(packet, "field_148919_a")));
        } else if (packet instanceof SPacketTitle) {
            Object text = field(packet, "field_179810_b");
            if (text != null) {
                note(String.valueOf(field(packet, "field_179812_a")).toLowerCase(java.util.Locale.ROOT),
                        ((ITextComponent) text).func_150260_c());
            }
        } else if (packet instanceof SPacketOpenWindow) {
            windowFields.clear();
            windowTitle = ((ITextComponent) field(packet, "field_148908_c")).func_150260_c();
        } else if (packet instanceof SPacketUpdateBossInfo) {
            Controls.bossBar(this, (SPacketUpdateBossInfo) packet);
        } else if (packet instanceof SPacketWindowProperty) {
            windowFields.put((Integer) field(packet, "field_149184_b"), (Integer) field(packet, "field_149185_c"));
        }
    }

    void note(String kind, String text) {
        note(kind, text, null);
    }

    private void note(String kind, String text, JsonArray links) {
        if (text.trim().isEmpty()) return;
        JsonObject o = new JsonObject();
        o.addProperty("tick", bench.ticks());
        o.addProperty("kind", kind);
        o.addProperty("text", text.replaceAll("\u00a7.", ""));
        if (links != null && links.size() > 0) o.add("links", links);
        messages.add(o);
        if (messages.size() > 200) messages.poll();
    }

    /** The parts of a chat line that can be clicked, with the command or address behind them. */
    private static JsonArray links(ITextComponent line) {
        JsonArray out = new JsonArray();
        for (ITextComponent part : line) {
            ClickEvent c = part.func_150256_b().func_150235_h();
            if (c == null) continue;
            JsonObject o = new JsonObject();
            o.addProperty("text", part.func_150261_e().replaceAll("\u00a7.", ""));
            o.addProperty(String.valueOf(c.func_150669_a()).toLowerCase(java.util.Locale.ROOT), c.func_150668_b());
            out.add(o);
        }
        return out;
    }

    private JsonArray takeMessages() {
        JsonArray out = new JsonArray();
        while (!messages.isEmpty()) out.add(messages.poll());
        return out;
    }

    static Object field(Object o, String name) {
        try {
            Field f = ModBench.findField(o.getClass(), name);
            return f.get(o);
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }

    // --- One player tick, called where the server handles a real player's packets --------------------------

    void playerTick() {
        while (!teleports.isEmpty()) {
            int id = teleports.poll();
            client.send(new CPacketConfirmTeleport(), b -> b.func_150787_b(id));
        }
        decay("field_147374_l");
        decay("field_147375_m");
        EntityPlayerMP p = player();
        noteHurt(p);
        if (p.func_110143_aJ() <= 0) {
            if (!wasDead) note("system", "You died. Use respawn.");
            wasDead = true;
            forward = strafe = 0;
            jump = sprint = false;
        } else {
            wasDead = false;
        }
        for (Part part : Parts.ALL) part.clientTick(this);
        // Slower with sneaking and with an item in use, as in the client's input handling.
        boolean wantSprint = sprint && forward >= 0.8f && canSprint() && !p.func_70093_af() && !p.func_184587_cr() && !p.field_70123_F;
        if (wantSprint != p.func_70051_ag()) {
            key(wantSprint ? CPacketEntityAction$Action.START_SPRINTING : CPacketEntityAction$Action.STOP_SPRINTING);
        }
        float slow = p.func_70093_af() ? 0.3f : 1;
        if (p.func_184587_cr() && !p.func_184218_aH()) slow *= 0.2f;
        p.field_191988_bg = forward * slow;
        p.field_70702_br = strafe * slow;
        p.func_70637_d(jump);
        if (p.field_71075_bZ.field_75100_b) {
            p.field_70181_x += ((jump ? 1 : 0) - (descend ? 1 : 0)) * p.field_71075_bZ.func_75093_a() * 3;
        }
        // The server's own player steps up whole blocks, to be lenient with laggy clients. A client's steps up 0.6.
        if (p.field_70138_W == 1) p.field_70138_W = 0.6f;
        int dimension = p.field_71093_bK;
        double x = p.field_70165_t;
        double y = p.field_70163_u;
        double z = p.field_70161_v;
        boolean sneaks = p.func_70093_af();
        for (Part part : Parts.ALL) part.keys(this, sneaks && !sneaked, jump && !jumped);
        sneaked = sneaks;
        jumped = jump;
        double fall = p.field_70181_x;
        p.func_71127_g();
        moved = new Vec3d(p.field_70165_t - x, p.field_70163_u - y, p.field_70161_v - z);
        if (p.field_71093_bK != dimension) p.field_71134_c.func_180238_e();
        if (player() != p || p.field_71093_bK != dimension || !teleports.isEmpty()) return;
        p.func_71000_j(p.field_70165_t - x, p.field_70163_u - y, p.field_70161_v - z);
        bench.server.func_184103_al().func_72358_d(p);
        p.func_71122_b(p.field_70163_u - y, p.field_70122_E);
        if (p.field_70122_E) for (Part part : Parts.ALL) part.onGround(this, fall);
        // A client ends its flight when it touches the ground.
        if (p.field_70122_E && p.field_71075_bZ.field_75100_b && !p.func_175149_v()) sendFlying(false);
    }

    /** A player sees and hears what hurts him, and the death message would name it. */
    private void noteHurt(EntityPlayerMP p) {
        float lost = healthLast - p.func_110143_aJ();
        healthLast = p.func_110143_aJ();
        DamageSource from = p.func_189748_bU();
        if (lost <= 0 || from == null) return;
        Entity who = from.func_76346_g();
        String key = who == null ? from.func_76355_l() : String.valueOf(who.func_145782_y());
        JsonObject o = hurt.get(key);
        if (o == null) {
            if (hurt.size() >= MOST_HURT) return;
            o = new JsonObject();
            o.addProperty("by", who == null ? from.func_76355_l() : who.func_70005_c_());
            if (who != null) o.addProperty("entity", who.func_145782_y());
            hurt.put(key, o);
        }
        if (who != null) {
            o.add("at", vec(who.func_174791_d()));
            hit = true;
        }
        o.addProperty("damage", round((o.has("damage") ? o.get("damage").getAsFloat() : 0) + lost));
    }

    /** What took health during this action, for the end of a sentence: " (lava, onFire)". */
    String causes() {
        List<String> by = new ArrayList<>();
        for (JsonObject o : hurt.values()) by.add(o.get("by").getAsString());
        return by.isEmpty() ? "" : " (" + String.join(", ", by) + ")";
    }

    boolean wasHurt() {
        return !hurt.isEmpty();
    }

    /** Half of the health that the action began with is gone. In an open world a player would let go of everything then and look what it is. */
    boolean inDanger() {
        return Rules.PACK.listUpTo > 0 && healthBefore > 0 && healthLast <= healthBefore / 2;
    }

    /** Wait. In an open world it ends when somebody hits the player, as nobody would go on waiting then. */
    private static Plan advance(Bot bot, Args a) {
        int[] left = {a.integer("ticks", 1, 1, 24000)};
        return new Plan().step(() -> bot.hit && Rules.PACK.listUpTo > 0 || bot.inDanger() || left[0]-- <= 0)
                .end(o -> { if (left[0] >= 0) o.addProperty("stopped", bot.hit ? "something hits you, see hurt_by" : "you lose health, see hurt_by"); });
    }

    /** What the game asks of a player who wants to sprint: more than 3 drumsticks, and eyes that see. */
    boolean canSprint() {
        EntityPlayerMP p = player();
        return (p.func_71024_bL().func_75116_a() > 6 || p.field_71075_bZ.field_75101_c) && !p.func_70644_a(MobEffects.field_76440_q);
    }

    /** The server ignores this for a player who may not fly. */
    void sendFlying(boolean on) {
        EntityPlayerMP p = player();
        client.send(new CPacketPlayerAbilities(), b -> {
            b.writeByte((on ? 2 : 0) | (p.field_71075_bZ.field_75101_c ? 4 : 0));
            b.writeFloat(p.field_71075_bZ.func_75093_a());
            b.writeFloat(p.field_71075_bZ.func_75094_b());
        });
    }

    /** The counters against chat and drop spam go down once per tick. */
    private void decay(String counter) {
        try {
            Field f = ModBench.findField(net.minecraft.network.NetHandlerPlayServer.class, counter);
            f.setInt(client.handler, Math.max(0, f.getInt(client.handler) - 1));
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }

    // --- Around every action -----------------------------------------------------------------------------

    /** Called before each verb. A dead player can only look at the death screen. */
    void begin(String verb) {
        before = totals();
        healthBefore = healthLast = player().func_110143_aJ();
        hurt.clear();
        hit = false;
        boolean allowed = verb.equals("status") || verb.equals("messages") || verb.equals("respawn")
                || verb.equals("advance") || verb.startsWith("quest") && !verb.contains("_");
        if (player().func_110143_aJ() <= 0 && !allowed) throw new Refused("you are dead; use respawn");
    }

    /** Release all keys. Sneaking stays as the agent set it. */
    void letGo() {
        // Also the mouse. A dig that the server still remembers can crash it when the player changes the dimension.
        player().field_71134_c.func_180238_e();
        forward = strafe = 0;
        jump = descend = sprint = false;
        for (Part part : Parts.ALL) part.letGo(this);
    }

    /** Add what the action cost and what it did to the inventory. */
    void report(JsonObject o, long ticks) {
        if (ticks <= 0) return;
        o.addProperty("ticks", ticks);
        Map<String, Integer> now = totals();
        JsonObject gained = new JsonObject();
        JsonObject lost = new JsonObject();
        for (Map.Entry<String, Integer> e : now.entrySet()) {
            int d = e.getValue() - before.getOrDefault(e.getKey(), 0);
            if (d > 0) gained.addProperty(e.getKey(), d);
        }
        for (Map.Entry<String, Integer> e : before.entrySet()) {
            int d = e.getValue() - now.getOrDefault(e.getKey(), 0);
            if (d > 0) lost.addProperty(e.getKey(), d);
        }
        if (gained.size() > 0) o.add("gained", gained);
        if (lost.size() > 0) o.add("lost", lost);
        // A player sees the hearts go down, whatever he does.
        if (player().func_110143_aJ() < healthBefore && !o.has("health")) o.addProperty("health", round(player().func_110143_aJ()));
        if (!hurt.isEmpty()) {
            JsonArray all = new JsonArray();
            hurt.values().forEach(all::add);
            o.add("hurt_by", all);
        }
        if (player().func_110143_aJ() <= 0) o.addProperty("dead", true);
        if (!messages.isEmpty()) o.addProperty("new_messages", messages.size());
    }

    private Map<String, Integer> totals() {
        Map<String, Integer> out = new TreeMap<>();
        EntityPlayerMP p = player();
        for (int i = 0; i < p.field_71071_by.func_70302_i_(); i++) count(out, p.field_71071_by.func_70301_a(i));
        count(out, p.field_71071_by.func_70445_o());
        return out;
    }

    private static void count(Map<String, Integer> totals, ItemStack s) {
        if (!s.func_190926_b()) totals.merge(Items.id(s) + ":" + s.func_77960_j(), s.func_190916_E(), Integer::sum);
    }

    // --- Simple verbs ------------------------------------------------------------------------------------

    JsonObject status() {
        EntityPlayerMP p = player();
        JsonObject o = new JsonObject();
        o.addProperty("name", name);
        o.addProperty("dimension", p.field_71093_bK);
        o.addProperty("dimension_name", p.field_70170_p.field_73011_w.func_186058_p().func_186065_b());
        o.add("position", vec(new Vec3d(p.field_70165_t, p.field_70163_u, p.field_70161_v)));
        JsonArray block = new JsonArray();
        block.add((int) Math.floor(p.field_70165_t));
        block.add((int) Math.floor(p.field_70163_u + Move.SUNK));
        block.add((int) Math.floor(p.field_70161_v));
        o.add("block", block);
        for (Part part : Parts.ALL) part.status(p, o);
        o.addProperty("yaw", round(p.field_70177_z));
        o.addProperty("pitch", round(p.field_70125_A));
        o.addProperty("health", round(p.func_110143_aJ()));
        o.addProperty("max_health", round(p.func_110138_aP()));
        o.addProperty("food", p.func_71024_bL().func_75116_a());
        o.addProperty("saturation", round(p.func_71024_bL().func_75115_e()));
        o.addProperty("air", p.func_70086_ai());
        JsonArray effects = new JsonArray();
        for (PotionEffect e : p.func_70651_bq()) {
            JsonObject x = new JsonObject();
            x.addProperty("effect", String.valueOf(e.func_188419_a().getRegistryName()));
            x.addProperty("level", e.func_76458_c() + 1);
            x.addProperty("ticks", e.func_76459_b());
            effects.add(x);
        }
        o.add("effects", effects);
        o.addProperty("xp_level", p.field_71068_ca);
        o.addProperty("held_slot", p.field_71071_by.field_70461_c);
        ItemStack held = p.func_184614_ca();
        if (!held.func_190926_b()) o.add("held", Windows.item(held));
        o.addProperty("sneaking", p.func_70093_af());
        o.addProperty("on_ground", p.field_70122_E);
        // The screen shows nothing but that block then.
        if (p.func_70094_T()) o.addProperty("head_inside", String.valueOf(p.field_70170_p.func_180495_p(
                new BlockPos(p.func_174824_e(1))).func_177230_c().getRegistryName()));
        if (p.field_71075_bZ.field_75101_c) o.addProperty("flying", p.field_71075_bZ.field_75100_b);
        o.addProperty("game_mode", p.field_71134_c.func_73081_b().func_77149_b());
        o.addProperty("tick", bench.ticks());
        o.addProperty("time_of_day", p.field_70170_p.func_72820_D() % 24000);
        sidebar(p, o);
        Container c = p.field_71070_bA;
        o.addProperty("window", c == p.field_71069_bz ? null : Windows.title(this));
        if (p.func_110143_aJ() <= 0) o.addProperty("dead", true);
        o.addProperty("unread_messages", messages.size());
        return o;
    }

    /** The score that the game draws at the right edge of the screen. */
    private static void sidebar(EntityPlayerMP p, JsonObject o) {
        Scoreboard board = p.func_96123_co();
        ScoreObjective shown = board.func_96539_a(1);
        if (shown == null) return;
        JsonObject lines = new JsonObject();
        for (Score line : board.func_96534_i(shown)) lines.addProperty(line.func_96653_e(), line.func_96652_c());
        JsonObject bar = new JsonObject();
        bar.addProperty("title", shown.func_96678_d());
        bar.add("lines", lines);
        o.add("sidebar", bar);
    }

    static double round(double d) {
        return Math.rint(d * 1000) / 1000;
    }

    static JsonArray vec(Vec3d v) {
        JsonArray a = new JsonArray();
        a.add(round(v.field_72450_a));
        a.add(round(v.field_72448_b));
        a.add(round(v.field_72449_c));
        return a;
    }

    void key(CPacketEntityAction$Action action) {
        client.send(new CPacketEntityAction(), b -> {
            b.func_150787_b(player().func_145782_y());
            b.func_179249_a(action);
            b.func_150787_b(0);
        });
    }

    void setSneaking(boolean on) {
        if (player().func_70093_af() == on) return;
        key(on ? CPacketEntityAction$Action.START_SNEAKING : CPacketEntityAction$Action.STOP_SNEAKING);
    }

    /** Press Escape: an open window closes and an item on the cursor falls to the ground. */
    void closeWindow() {
        EntityPlayerMP p = player();
        for (Part part : Parts.ALL) part.closing(this);
        if (p.field_71070_bA == p.field_71069_bz && p.field_71071_by.func_70445_o().func_190926_b()) return;
        client.send(new CPacketCloseWindow(), b -> b.writeByte(p.field_71070_bA.field_75152_c));
        windowTitle = null;
        windowFields.clear();
    }

    private static Plan sneak(Bot bot, Args a) {
        boolean on = a.flag("on", true);
        return new Plan().run(() -> bot.setSneaking(on)).ticks(1);
    }

    private static Plan jump(Bot bot, Args a) {
        int times = a.integer("times", 1, 1, 100);
        bot.closeWindow();
        Plan p = new Plan();
        for (int i = 0; i < times; i++) {
            p.until(() -> bot.player().field_70122_E, 40);
            p.run(() -> bot.jump = true).ticks(1).run(() -> bot.jump = false).ticks(1);
            p.until(() -> bot.player().field_70122_E, 40);
        }
        return p;
    }

    /**
     * Only the commands of the pack itself. The server tools that come along (FTB Utilities and others) also offer /rtp, /home
     * and new teams to everybody, which in Compact Claustrophobia lead out of the meteor on the first day.
     */
    private static Plan chat(Bot bot, Args a) {
        String text = a.has("command") ? a.text("command") : a.text("text");
        if (text.length() > 256) throw new Refused("a chat line has at most 256 characters");
        if (text.trim().isEmpty()) throw new Refused("the chat line is empty");
        for (char c : text.toCharArray()) {
            if (c == '\u00a7' || c < ' ' || c == 127) throw new Refused("a chat line cannot have that character");
        }
        for (Part part : Parts.ALL) part.checkFree(bot);
        // The link in the message of a quest runs such a command. The game refuses it to a normal player, but the pack
        // means the player to have it, so it runs with the rights that the quest book gives its own commands.
        // The server trims the line in the same way before it looks for a slash.
        String line = org.apache.commons.lang3.StringUtils.normalizeSpace(text);
        ICommandSender link = linked(bot, line);
        boolean refused = line.startsWith("/") && !Rules.PACK.commands.matcher(line).matches();
        return new Plan().run(() -> {
            if (refused && link == null) bot.note("system", "You do not have permission to use this command. Yours are "
                    + Rules.PACK.commandsText);
            else if (link != null) bot.bench.server.func_71187_D().func_71556_a(link, line);
            else bot.client.handler.func_147354_a(new CPacketChatMessage(text));
        }).ticks(20)
                .end(o -> o.add("messages", bot.takeMessages()));
    }

    private static ICommandSender linked(Bot bot, String line) {
        for (Part part : Parts.ALL) {
            ICommandSender sender = part.linked(bot, line);
            if (sender != null) return sender;
        }
        return null;
    }

    private static Plan respawn(Bot bot, Args a) {
        EntityPlayerMP p = bot.player();
        if (p.func_110143_aJ() > 0 && !p.field_71136_j) throw new Refused("you are not dead");
        // The respawn button is active one second after death.
        return new Plan().ticks(20).run(() -> bot.client.handler.func_147342_a(
                new CPacketClientStatus(CPacketClientStatus$State.PERFORM_RESPAWN))).ticks(20)
                .end(o -> bot.status().entrySet().forEach(e -> o.add(e.getKey(), e.getValue())));
    }

    /** Which message of a mod this is, or null for the mods that do not use Forge's usual way. */
    static Class<?> message(String channel, ByteBuf data) {
        FMLEmbeddedChannel c = NetworkRegistry.INSTANCE.getChannel(channel, Side.CLIENT);
        SimpleIndexedCodec codec = c == null || data.readableBytes() == 0 ? null : c.pipeline().get(SimpleIndexedCodec.class);
        if (codec == null) return null;
        try {
            Map<?, ?> all = (Map<?, ?>) ModBench.findField(FMLIndexedMessageToMessageCodec.class, "discriminators").get(codec);
            return (Class<?>) all.get(data.getByte(data.readerIndex()));
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }
}
