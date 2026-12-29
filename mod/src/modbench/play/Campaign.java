package modbench.play;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.util.Arrays;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Properties;
import java.util.Set;
import modbench.Items;
import modbench.ModBench;
import modbench.play.adapters.Adapters;
import modbench.play.windows.WindowParts;
import modbench.PlayCode;
import net.minecraft.entity.player.EntityPlayer;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.world.EnumDifficulty;
import net.minecraftforge.event.world.BlockEvent;
import net.minecraft.world.storage.ThreadedFileIOBase;
import net.minecraft.item.ItemStack;
import net.minecraft.nbt.JsonToNBT;

/** The campaign: players by name, the table of agent verbs, and the referee verbs. */
public final class Campaign implements PlayCode {
    /** No action takes longer. */
    private static final int MAX_TICKS = 72000;
    /** Verbs that end by themselves when the player dies, or go on. All others stop: the client shows the death screen. */
    private static final Set<String> SEE_DEATH = new HashSet<>(Arrays.asList("advance", "respawn", "fight", "move",
            "left_click", "right_click"));

    final ModBench bench;
    private final Escape escape = new Escape(this);
    private final Map<String, Bot> bots = new LinkedHashMap<>();
    private final Map<String, Verb> verbs = new LinkedHashMap<>();

    public Campaign(ModBench bench) {
        this.bench = bench;
        Bot.register(verbs);
        Move.register(verbs);
        Jump.register(verbs);
        Hands.register(verbs);
        Fight.register(verbs);
        Controls.register(verbs);
        Windows.register(verbs);
        Craft.register(verbs);
        Look.register(verbs);
        Chart.register(verbs);
        Performance.register(verbs);
        Tips.register(verbs);
        for (Part part : Parts.ALL) part.register(verbs);
    }

    @Override
    public void onBreak(BlockEvent.BreakEvent event) {
        escape.onBreak(event);
    }

    @Override
    public void onPlace(BlockEvent.PlaceEvent event) {
        escape.onPlace(event);
    }

    boolean plays(EntityPlayer p) {
        for (Bot bot : bots.values()) if (bot.player() == p) return true;
        return false;
    }

    @Override
    public JsonObject start(String name) throws Exception {
        Names.load();
        normalDifficulty();
        for (Part part : Parts.ALL) part.start();
        Bot bot = new Bot(bench, name);
        bots.put(name, bot);
        bot.join();
        Recorder.again(bot);
        return bot.status();
    }

    @Override
    public void tick() {
        for (Bot bot : bots.values()) {
            for (Part part : Parts.ALL) part.gameTime(bot);
            if (bot.client.recorder != null) bot.client.recorder.tick();
        }
        if (!bots.isEmpty()) for (Part part : Parts.ALL) part.tick(bench);
    }

    /**
     * The pack's default: difficulty NORMAL and natural spawning. The server reads these properties again whenever a
     * dimension loads, so they change in memory. The file keeps the settings of the factory rooms.
     */
    private void normalDifficulty() throws ReflectiveOperationException {
        Object file = ModBench.findField(bench.server.getClass(), "field_71340_o").get(bench.server);
        Properties p = (Properties) ModBench.findField(file.getClass(), "field_73672_b").get(file);
        p.setProperty("difficulty", String.valueOf(EnumDifficulty.NORMAL.func_151525_a()));
        for (String s : new String[] {"spawn-monsters", "spawn-animals", "spawn-npcs"}) p.setProperty(s, "true");
        bench.server.func_147139_a(EnumDifficulty.NORMAL);
    }

    @Override
    public void unload() {
        for (Bot bot : bots.values()) {
            try {
                if (bot.client.recorder != null) bot.client.recorder.stop("logout");
                bot.client.leave();
            } catch (Exception e) {
                e.printStackTrace();
            }
        }
        bots.clear();
    }

    // --- Agent -------------------------------------------------------------------------------------------

    @Override
    public ModBench.Outcome act(String name, JsonObject json) {
        Bot bot = bots.get(name);
        long start = bench.ticks();
        Plan plan;
        try {
            if (bot == null) throw new Refused("the player is not online");
            if (bot.client.recorder != null) bot.client.recorder.begin(json);
            Args a = new Args(json);
            String verbName = a.text("verb");
            Verb verb = verbs.get(verbName);
            if (verb == null) throw new Refused("unknown verb " + verbName + "; there are " + verbs.keySet());
            bot.begin(verbName);
            Ground.before(bot, verbName);
            plan = verb.run(bot, a);
        } catch (RuntimeException e) {
            JsonObject o = failed(e);
            if (bot != null && bot.client.recorder != null) bot.client.recorder.end(o);
            return new ModBench.Outcome(0, o::toString);
        }
        if (plan.isInstant()) {
            JsonObject o = finish(bot, plan, start, null);
            return new ModBench.Outcome(0, o::toString);
        }
        RuntimeException[] error = {null};
        return new ModBench.Outcome(MAX_TICKS, () -> {
            bot.ground = null;
            return finish(bot, plan, start, error[0]).toString();
        }, () -> {
            try {
                if (bot.player().func_110143_aJ() <= 0 && !SEE_DEATH.contains(name(json))) {
                    bot.closeWindow();
                    throw new Refused("you died");
                }
                return plan.advance();
            } catch (RuntimeException e) {
                error[0] = e;
                return true;
            }
        });
    }

    private static String name(JsonObject json) {
        return json.get("verb").getAsString();
    }

    private JsonObject finish(Bot bot, Plan plan, long start, RuntimeException error) {
        JsonObject o;
        try {
            bot.letGo();
            o = plan.finish();
        } catch (RuntimeException e) {
            o = plan.result;
            if (error == null) error = e;
        }
        if (error != null) failed(error).entrySet().forEach(e -> plan.result.add(e.getKey(), e.getValue()));
        bot.report(o, bench.ticks() - start);
        if (bot.client.recorder != null) bot.client.recorder.end(o);
        return o;
    }

    private static JsonObject failed(RuntimeException e) {
        JsonObject o = new JsonObject();
        if (!(e instanceof Refused)) e.printStackTrace();
        o.addProperty("error", e instanceof Refused ? e.getMessage() : "that did not work: " + e);
        return o;
    }

    // --- Referee -----------------------------------------------------------------------------------------

    @Override
    public ModBench.Outcome admin(JsonObject a) throws Exception {
        String verb = a.get("verb").getAsString();
        JsonObject out;
        if (verb.equals("export_recipes")) {
            // Written by another part; see docs/mod.md.
            out = (JsonObject) getClass().getClassLoader().loadClass("modbench.play.RecipeIndex")
                    .getMethod("export", net.minecraft.world.World.class, String.class)
                    .invoke(null, bench.server.func_71218_a(0), a.get("folder").getAsString());
        } else if (verb.equals("campaign_blocks")) {
            // For harness/make_viewer.py. Creates entities: only in a throwaway world.
            out = BlockExport.export(bench.server.func_71218_a(0), a.get("file").getAsString());
        } else if (verb.equals("campaign_multiblocks")) {
            // For harness/import_jei.py.
            Structures structures = new Structures();
            for (Part part : Parts.ALL) part.structures(structures);
            out = structures.all;
        } else if (verb.equals("campaign_parts")) {
            Adapters.load();
            WindowParts.load();
            out = Parts.report();
        } else if (verb.equals("campaign_save")) {
            save();
            out = new JsonObject();
        } else {
            Bot bot = bots.get(a.has("name") ? a.get("name").getAsString() : "Player");
            if (bot == null) throw new IllegalArgumentException("this player is not online");
            bot.ground = null;  // it may change the world without a tick
            out = admin(verb, bot, a);
        }
        return new ModBench.Outcome(0, out::toString);
    }

    /** Write everything to disk and wait for the writing threads, so that the world folder can be copied. */
    private void save() throws Exception {
        bench.server.func_184103_al().func_72389_g();
        bench.server.func_71267_a(true);
        ThreadedFileIOBase.func_178779_a().func_75734_a();
        for (Part part : Parts.ALL) part.save();
    }

    /** Test helpers. The agent's token does not open them. */
    private JsonObject admin(String verb, Bot bot, JsonObject a) throws Exception {
        EntityPlayerMP p = bot.player();
        switch (verb) {
            case "campaign_status":
                JsonObject o = bot.status();
                o.addProperty("uuid", p.func_110124_au().toString());
                for (Part part : Parts.ALL) part.report(bot, o);
                // Null until the player broke a grown tree's log under the open sky of dimension 0.
                o.add("escape", Escape.of(p));
                return o;
            case "campaign_recipes":
                return Craft.check(bot);
            case "campaign_record":
                return Recorder.control(bot, a);
            case "campaign_give":
                for (JsonElement e : a.getAsJsonArray("items")) {
                    JsonObject i = e.getAsJsonObject();
                    ItemStack s = Items.create(i.get("item").getAsString(), i.has("meta") ? i.get("meta").getAsInt() : 0,
                            i.has("count") ? i.get("count").getAsInt() : 1);
                    if (i.has("nbt")) s.func_77982_d(JsonToNBT.func_180713_a(i.get("nbt").getAsString()));
                    if (!p.field_71071_by.func_70441_a(s)) throw new IllegalStateException("the inventory is full");
                }
                return bot.status();
            case "campaign_tp":
                JsonArray to = a.getAsJsonArray("pos");
                p.func_184210_p();
                p.field_70143_R = 0;
                if (a.has("dimension") && a.get("dimension").getAsInt() != p.field_71093_bK) p.changeDimension(a.get("dimension").getAsInt(), (world, entity, yaw) -> { });
                p.field_71135_a.func_147364_a(to.get(0).getAsDouble(), to.get(1).getAsDouble(),
                        to.get(2).getAsDouble(), p.field_70177_z, p.field_70125_A);
                return bot.status();
            case "campaign_hurt":
                // The game protects a player for 60 ticks after login and respawn; a hurt in that time does nothing.
                p.func_70097_a(net.minecraft.util.DamageSource.field_76377_j, a.get("amount").getAsFloat());
                return bot.status();
            case "campaign_tips":
                return Tips.admin(bot, a);
            case "campaign_command":
                // A server console command, to prepare a scene: {"command": "execute Player ~ ~ ~ setblock ~ ~2 ~ stone"}.
                o = new JsonObject();
                if (a.has("as_player")) {  // for commands that want a player; an operator only for this moment
                    bench.server.func_184103_al().func_152605_a(p.func_146103_bH());
                    try {
                        o.addProperty("result", bench.server.func_71187_D().func_71556_a(p, a.get("command").getAsString()));
                    } finally {
                        bench.server.func_184103_al().func_152610_b(p.func_146103_bH());
                    }
                    return o;
                }
                o.addProperty("result", bench.server.func_71187_D().func_71556_a(bench.server, a.get("command").getAsString()));
                return o;
            default:
                for (Part part : Parts.ALL) if ((o = part.admin(verb, bot, a)) != null) return o;
                throw new IllegalArgumentException("unknown admin verb " + verb);
        }
    }
}
