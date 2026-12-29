package modbench.play;

import betterquesting.api.api.ApiReference;
import betterquesting.api.api.QuestingAPI;
import betterquesting.api.enums.EnumQuestState;
import betterquesting.api.enums.EnumQuestVisibility;
import betterquesting.api.properties.NativeProps;
import betterquesting.api.questing.IQuest;
import betterquesting.api.questing.IQuestLine;
import betterquesting.api.questing.IQuestLineEntry;
import betterquesting.api.questing.rewards.IReward;
import betterquesting.api.questing.tasks.ITask;
import betterquesting.api.utils.BigItemStack;
import betterquesting.api2.cache.CapabilityProviderQuestCache;
import betterquesting.api2.cache.QuestCache;
import betterquesting.api2.cache.QuestCache.QResetTime;
import betterquesting.api2.storage.DBEntry;
import betterquesting.api2.utils.BQThreadedIO;
import betterquesting.network.handlers.NetQuestAction;
import bq_standard.AdminExecute;
import bq_standard.network.handlers.NetRewardChoice;
import bq_standard.network.handlers.NetTaskCheckbox;
import bq_standard.rewards.RewardChoice;
import bq_standard.rewards.RewardItem;
import bq_standard.tasks.TaskCheckbox;
import bq_standard.tasks.TaskFluid;
import bq_standard.tasks.TaskLocation;
import bq_standard.tasks.TaskRetrieval;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;
import modbench.Items;
import modbench.ModBench;
import net.minecraft.command.ICommandSender;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.item.ItemStack;
import net.minecraft.nbt.NBTTagCompound;
import net.minecraft.util.Tuple;
import net.minecraftforge.fluids.FluidStack;

/** The quest book: reading it, and its buttons. The buttons call the handlers of the book's own packets. */
final class Quests implements Part {
    /** The quest mod looks for completed quests every 60 ticks, in a list that it renews every 200 ticks. */
    private static final int SETTLE_TICKS = 265;

    @Override
    public void register(Map<String, Verb> verbs) {
        verbs.put("quests", Quests::list);
        verbs.put("quest", (bot, a) -> Plan.now(detail(bot, a.integer("id"), quest(a.integer("id")))));
        verbs.put("quest_claim", Quests::claim);
        verbs.put("quest_check", Quests::check);
    }

    private static UUID user(Bot bot) {
        return QuestingAPI.getQuestingUUID(bot.player());
    }

    private static IQuest quest(int id) {
        IQuest q = QuestingAPI.getAPI(ApiReference.QUEST_DB).getValue(id);
        if (q == null) throw new Refused("no quest " + id);
        return q;
    }

    private static String clean(String text) {
        return text == null ? "" : Names.quest(text).replaceAll("\u00a7.", "").trim();
    }

    private static String name(IQuest q) {
        return clean(q.getProperty(NativeProps.NAME));
    }

    private static String state(IQuest q, UUID user) {
        return q.getState(user).name().toLowerCase(Locale.ROOT);
    }

    // --- Repeatable quests -------------------------------------------------------------------------------

    /** In the completion record of a repeatable quest: the world time of the claim, and the last time stamp seen. */
    private static final String CLAIM_TICK = "modbench_tick";
    private static final String STAMP = "modbench_stamp";

    private static int repeatTicks(IQuest q) {
        return q.getProperty(NativeProps.REPEAT_TIME);
    }

    /** The list of all quests as the quest mod gave it last, and those of them that can be repeated. */
    private static List<DBEntry<IQuest>> book;
    private static List<DBEntry<IQuest>> repeatable;

    /**
     * The quests that can be repeated. This is asked before every tick, and without reading a setting of all 1733 quests of Divine Journey 2 each time
     * the whole game runs a tenth faster. The quest mod gives the same list until a quest is added or taken away, so only a new list is looked through.
     */
    private static List<DBEntry<IQuest>> repeatable() {
        List<DBEntry<IQuest>> all = QuestingAPI.getAPI(ApiReference.QUEST_DB).getEntries();
        if (all != book) {
            List<DBEntry<IQuest>> some = new ArrayList<>();
            for (DBEntry<IQuest> e : all) if (repeatTicks(e.getValue()) >= 0) some.add(e);
            repeatable = some;
            book = all;
        }
        return repeatable;
    }

    /**
     * The quest book measures the wait before a repeat with the clock of the machine. Game time stands still between
     * actions, so before each tick the time stamp of the claim is moved to where it would be if every tick had taken
     * 50 ms, together with the reset that the book has planned.
     */
    @Override
    public void gameTime(Bot bot) {
        EntityPlayerMP p = bot.player();
        QuestCache cache = p.getCapability(CapabilityProviderQuestCache.CAP_QUEST_CACHE, null);
        UUID user = user(bot);
        long tick = bot.bench.server.func_71218_a(0).func_82737_E();
        for (DBEntry<IQuest> e : repeatable()) {
            IQuest q = e.getValue();
            if (!q.hasClaimed(user)) continue;
            NBTTagCompound info = q.getCompletionInfo(user);
            if (info == null) continue;
            long old = info.func_74763_f("timestamp");
            if (!info.func_74764_b(STAMP) || info.func_74763_f(STAMP) != old) info.func_74772_a(CLAIM_TICK, tick);
            long stamp = System.currentTimeMillis() - (tick - info.func_74763_f(CLAIM_TICK)) * 50;
            info.func_74772_a("timestamp", stamp);
            info.func_74772_a(STAMP, stamp);
            if (cache == null) continue;
            for (QResetTime r : cache.getScheduledResets()) {
                if (r.questID == e.getID()) setTime(r, stamp + repeatTicks(q) * 50L);
            }
        }
    }

    private static void setTime(QResetTime reset, long time) {
        try {
            ModBench.findField(QResetTime.class, "time").setLong(reset, time);
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }

    /** What the player sees: a repeatable quest whose wait is over can be done again. */
    private static String shownState(Bot bot, IQuest q) {
        return again(bot, q) ? "repeatable" : state(q, user(bot));
    }

    private static boolean again(Bot bot, IQuest q) {
        return repeatTicks(q) >= 0 && q.isComplete(user(bot)) && q.canSubmit(bot.player());
    }

    private static long waitTicks(Bot bot, IQuest q) {
        NBTTagCompound info = q.getCompletionInfo(user(bot));
        if (info == null) return repeatTicks(q);  // never completed
        long passed = bot.bench.server.func_71218_a(0).func_82737_E() - info.func_74763_f(CLAIM_TICK);
        return info.func_74764_b(CLAIM_TICK) ? Math.max(0, repeatTicks(q) - passed) : repeatTicks(q);
    }

    /** The player has clicked "claim" on the quest at least once and so has seen what it says then, such as a link. */
    private static boolean claimSeen(Bot bot, int id) {
        IQuest q = quest(id);
        return q.isComplete(user(bot)) && (q.hasClaimed(user(bot)) || q.canSubmit(bot.player()));
    }

    /** The link in the message of a quest runs such a command. It runs with the rights that the quest book gives its own commands. */
    @Override
    public ICommandSender linked(Bot bot, String command) {
        for (JsonElement e : Rules.PACK.linkedCommands) {
            JsonObject o = e.getAsJsonObject();
            if (o.get("command").getAsString().equals(command) && claimSeen(bot, o.get("quest").getAsInt())) return new AdminExecute(bot.player());
        }
        return null;
    }

    @Override
    public Map<Integer, String> completeQuests(Bot bot) {
        Map<Integer, String> all = new LinkedHashMap<>();
        UUID user = user(bot);
        for (DBEntry<IQuest> e : QuestingAPI.getAPI(ApiReference.QUEST_DB).getEntries()) {
            if (e.getValue().isComplete(user)) all.put(e.getID(), name(e.getValue()));
        }
        return all;
    }

    /** The quest book has one writing thread of its own: when it runs this, the writes before it are done. */
    @Override
    public void save() throws Exception {
        BQThreadedIO.INSTANCE.enqueue(() -> null).get();
    }

    /** All states. */
    @Override
    public void report(Bot bot, JsonObject status) {
        status.add("quests", states(bot));
    }

    /** campaign_complete marks quests as done and claimed, to test a later one without playing up to it. */
    @Override
    public JsonObject admin(String verb, Bot bot, JsonObject args) {
        if (!verb.equals("campaign_complete")) return null;
        for (JsonElement e : args.getAsJsonArray("quests")) markDone(bot, e.getAsInt());
        return bot.status();
    }

    private static JsonObject states(Bot bot) {
        JsonObject o = new JsonObject();
        for (DBEntry<IQuest> e : QuestingAPI.getAPI(ApiReference.QUEST_DB).getEntries()) {
            o.addProperty(String.valueOf(e.getID()), state(e.getValue(), user(bot)));
        }
        return o;
    }

    private static void markDone(Bot bot, int id) {
        UUID user = user(bot);
        quest(id).setComplete(user, System.currentTimeMillis());
        quest(id).setClaimed(user, System.currentTimeMillis());
        QuestCache cache = bot.player().getCapability(CapabilityProviderQuestCache.CAP_QUEST_CACHE, null);
        if (cache != null) cache.markQuestDirty(id);
    }

    private static boolean visible(IQuest q, UUID user) {
        EnumQuestVisibility v = q.getProperty(NativeProps.VISIBILITY);
        EnumQuestState s = q.getState(user);
        if (s != EnumQuestState.LOCKED) return v != EnumQuestVisibility.HIDDEN;
        return v == EnumQuestVisibility.ALWAYS || v == EnumQuestVisibility.NORMAL;
    }

    private static Plan list(Bot bot, Args a) {
        String wanted = a.text("state", "open");
        UUID user = user(bot);
        Map<Integer, String> chapters = new LinkedHashMap<>();
        for (DBEntry<IQuestLine> line : QuestingAPI.getAPI(ApiReference.LINE_DB).getSortedEntries()) {
            String title = clean(line.getValue().getProperty(NativeProps.NAME));
            for (DBEntry<IQuestLineEntry> e : line.getValue().getEntries()) chapters.putIfAbsent(e.getID(), title);
        }
        JsonArray out = new JsonArray();
        Map<String, Integer> totals = new LinkedHashMap<>();
        for (Map.Entry<Integer, String> c : chapters.entrySet()) {
            IQuest q = QuestingAPI.getAPI(ApiReference.QUEST_DB).getValue(c.getKey());
            if (q == null || !visible(q, user)) continue;
            String state = shownState(bot, q);
            totals.merge(state, 1, Integer::sum);
            boolean show = wanted.equals("all") || wanted.equals(state)
                    || wanted.equals("open") && (state.equals("unlocked") || state.equals("unclaimed")
                    || state.equals("repeatable"));
            if (!show) continue;
            JsonObject o = new JsonObject();
            o.addProperty("id", c.getKey());
            o.addProperty("name", name(q));
            o.addProperty("state", state);
            o.addProperty("chapter", c.getValue());
            out.add(o);
        }
        JsonObject o = new JsonObject();
        o.add("quests", out);
        JsonObject t = new JsonObject();
        totals.forEach(t::addProperty);
        o.add("totals", t);
        return Plan.now(o);
    }

    private static JsonObject item(BigItemStack b) {
        ItemStack s = b.getBaseStack();
        JsonObject o = new JsonObject();
        o.addProperty("item", Items.id(s));
        if (s.func_77952_i() == 32767) o.addProperty("meta", "any");
        else o.addProperty("meta", s.func_77952_i());
        o.addProperty("count", b.stackSize);
        o.addProperty("name", Names.of(s));
        if (b.hasOreDict()) o.addProperty("or_any", b.getOreDict());
        if (b.HasTagCompound()) o.addProperty("nbt", b.GetTagCompound().toString());
        return o;
    }

    private static JsonArray items(List<BigItemStack> all) {
        JsonArray out = new JsonArray();
        for (BigItemStack b : all) out.add(item(b));
        return out;
    }

    private static JsonArray numbers(int[] all) {
        JsonArray out = new JsonArray();
        for (int i : all) out.add(i);
        return out;
    }

    private static JsonObject detail(Bot bot, int id, IQuest q) {
        UUID user = user(bot);
        if (!visible(q, user)) throw new Refused("the book does not show quest " + id + " yet");
        JsonObject o = new JsonObject();
        o.addProperty("id", id);
        o.addProperty("name", name(q));
        o.addProperty("state", shownState(bot, q));
        if (repeatTicks(q) >= 0) {
            o.addProperty("repeats_after_ticks", repeatTicks(q));
            if (q.hasClaimed(user)) o.addProperty("ticks_left", waitTicks(bot, q));
        }
        o.addProperty("text", clean(q.getProperty(NativeProps.DESC)));
        o.add("needs", numbers(q.getRequirements()));
        JsonArray tasks = new JsonArray();
        for (DBEntry<ITask> e : q.getTasks().getEntries()) {
            ITask t = e.getValue();
            JsonObject x = new JsonObject();
            x.addProperty("task", e.getID());
            x.addProperty("type", t.getFactoryID().func_110623_a());
            x.addProperty("done", t.isComplete(user));
            if (t instanceof TaskRetrieval) {
                TaskRetrieval r = (TaskRetrieval) t;
                x.add("items", items(r.requiredItems));
                x.add("progress", numbers(r.getUsersProgress(user)));
                x.addProperty("consumes", r.consume);
            } else if (t instanceof TaskFluid) {
                TaskFluid f = (TaskFluid) t;
                JsonArray fluids = new JsonArray();
                for (FluidStack s : f.requiredFluids) fluids.add(s.amount + " mB " + s.getLocalizedName());
                x.add("fluids", fluids);
                x.add("progress", numbers(f.getUsersProgress(user)));
                x.addProperty("consumes", f.consume);
            } else if (t instanceof TaskLocation) {
                TaskLocation l = (TaskLocation) t;
                x.addProperty("place", clean(l.name));
                if (!l.hideInfo) {
                    x.addProperty("dimension", l.dim);
                    if (l.range >= 0) x.addProperty("where", l.x + " " + l.y + " " + l.z + ", within " + l.range);
                }
            } else if (!(t instanceof TaskCheckbox)) {
                x.addProperty("data", t.writeToNBT(new NBTTagCompound()).toString());
            }
            tasks.add(x);
        }
        o.add("tasks", tasks);
        JsonArray rewards = new JsonArray();
        for (DBEntry<IReward> e : q.getRewards().getEntries()) {
            JsonObject x = new JsonObject();
            x.addProperty("type", e.getValue().getFactoryID().func_110623_a());
            if (e.getValue() instanceof RewardItem) x.add("items", items(((RewardItem) e.getValue()).items));
            if (e.getValue() instanceof RewardChoice) {
                RewardChoice r = (RewardChoice) e.getValue();
                JsonArray choices = items(r.choices);
                for (int i = 0; i < choices.size(); i++) choices.get(i).getAsJsonObject().addProperty("choice", i);
                x.add("choose_one", choices);
                if (r.getSelecton(user) >= 0) x.addProperty("chosen", r.getSelecton(user));
            }
            rewards.add(x);
        }
        o.add("rewards", rewards);
        return o;
    }

    private static String options(RewardChoice r) {
        List<String> all = new ArrayList<>();
        for (JsonElement e : items(r.choices)) {
            JsonObject o = e.getAsJsonObject();
            all.add(all.size() + " for " + (o.has("count") ? o.get("count").getAsString() + "x " : "") + (o.has("name") ? o.get("name") : o.get("item")).getAsString());
        }
        return String.join(", ", all);
    }

    private static void press(Class<?> handler, NBTTagCompound data, EntityPlayerMP p) {
        try {
            Method m = handler.getDeclaredMethod("onServer", Tuple.class);
            m.setAccessible(true);
            m.invoke(null, new Tuple<>(data, p));
        } catch (InvocationTargetException e) {
            throw new IllegalStateException(e.getCause());
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }

    private static Plan claim(Bot bot, Args a) {
        int id = a.integer("id");
        IQuest q = quest(id);
        UUID user = user(bot);
        if (q.hasClaimed(user)) throw new Refused("already claimed");
        if (!q.isComplete(user)) throw new Refused("the quest is not complete");
        if (again(bot, q)) throw new Refused("the reward was claimed before; do the quest again first, see quest_check");
        int choice = a.integer("choice", -1, 0, 1000);
        for (DBEntry<IReward> e : q.getRewards().getEntries()) {
            if (!(e.getValue() instanceof RewardChoice)) continue;
            RewardChoice r = (RewardChoice) e.getValue();
            if (choice < 0 && r.getSelecton(user) < 0) throw new Refused("this reward is a choice, give choice: " + options(r));
            if (choice >= r.choices.size()) throw new Refused("choice goes from 0 to " + (r.choices.size() - 1));
            if (choice < 0) continue;
            NBTTagCompound data = new NBTTagCompound();
            data.func_74768_a("questID", id);
            data.func_74768_a("rewardID", e.getID());
            data.func_74768_a("selection", choice);
            press(NetRewardChoice.class, data, bot.player());
        }
        if (!q.canClaim(bot.player())) throw new Refused("the reward cannot be claimed now");
        return new Plan().run(() -> NetQuestAction.claimQuest(new int[] {id}, bot.player()))
                .until(() -> quest(id).hasClaimed(user), SETTLE_TICKS).ticks(1)
                .end(o -> o.addProperty("state", shownState(bot, quest(id))));
    }

    private static boolean tasksDone(IQuest q, UUID user) {
        for (DBEntry<ITask> e : q.getTasks().getEntries()) if (!e.getValue().isComplete(user)) return false;
        return true;
    }

    private static Plan check(Bot bot, Args a) {
        int id = a.integer("id");
        IQuest q = quest(id);
        UUID user = user(bot);
        if (!q.isUnlocked(user)) throw new Refused("the quest is locked");
        if (q.isComplete(user) && !again(bot, q)) {
            throw new Refused(!q.hasClaimed(user) || repeatTicks(q) < 0 ? "the quest is already complete"
                    : "you can do this quest again in " + waitTicks(bot, q) + " ticks");
        }
        return new Plan().run(() -> {
            for (DBEntry<ITask> e : q.getTasks().getEntries()) {
                if (!(e.getValue() instanceof TaskCheckbox)) continue;
                NBTTagCompound data = new NBTTagCompound();
                data.func_74768_a("questID", id);
                data.func_74768_a("taskID", e.getID());
                press(NetTaskCheckbox.class, data, bot.player());
            }
            NetQuestAction.detectQuest(new int[] {id}, bot.player());
        }).ticks(1).until(() -> quest(id).isComplete(user) && !again(bot, quest(id)) || !tasksDone(quest(id), user),
                SETTLE_TICKS).end(o -> {
            detail(bot, id, quest(id)).entrySet().forEach(e -> {
                if (e.getKey().equals("state") || e.getKey().equals("tasks")) o.add(e.getKey(), e.getValue());
            });
        });
    }
}
