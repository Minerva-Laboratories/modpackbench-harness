package modbench.play.adapters;

import betterquesting.api.api.ApiReference;
import betterquesting.api.api.QuestingAPI;
import betterquesting.api.questing.IQuest;
import betterquesting.api.questing.tasks.IFluidTask;
import betterquesting.api.questing.tasks.IItemTask;
import betterquesting.api.questing.tasks.ITask;
import betterquesting.api2.cache.CapabilityProviderQuestCache;
import betterquesting.api2.cache.QuestCache;
import betterquesting.api2.storage.DBEntry;
import betterquesting.blocks.TileSubmitStation;
import betterquesting.network.handlers.NetStationEdit;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.util.Arrays;
import java.util.UUID;
import modbench.play.Refused;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.inventory.Container;
import net.minecraft.nbt.NBTTagCompound;
import net.minecraft.util.Tuple;

/** Better Questing's submission station: which quest it hands things in for. */
final class StationAdapter implements Adapter {
    private static final int RESET = 0;
    private static final int SET = 1;

    @Override
    public boolean handles(EntityPlayerMP player, Target target) {
        return target.tile instanceof TileSubmitStation;
    }

    @Override
    public JsonObject describe(EntityPlayerMP player, Target target) {
        TileSubmitStation t = (TileSubmitStation) target.tile;
        JsonObject o = new JsonObject();
        if (t.isSetup() && t.getRawTask() != null) {
            NBTTagCompound progress = t.getRawTask().writeProgressToNBT(new NBTTagCompound(), Arrays.asList(QuestingAPI.getQuestingUUID(player)));
            o.addProperty("progress", progress.toString());
        }
        JsonObject settings = new JsonObject();
        settings.add("quest", Gui.setting(t.isSetup() ? t.questID : "none", "none", "the id of an unlocked quest that wants items or a fluid"));
        o.add("settings", settings);
        return o;
    }

    @Override
    public void set(EntityPlayerMP player, Target target, String setting, JsonElement value) {
        if (!setting.equals("quest")) throw Gui.unknown(setting, describe(player, target));
        NBTTagCompound edit = new NBTTagCompound();
        edit.func_74772_a("tilePos", target.pos.func_177986_g());
        if (value.isJsonPrimitive() && value.getAsString().equals("none")) {
            edit.func_74768_a("action", RESET);
        } else {
            int id = Gui.integer(value, 0, Integer.MAX_VALUE);
            edit.func_74768_a("action", SET);
            edit.func_74768_a("questID", id);
            edit.func_74768_a("taskID", task(player, id));
        }
        Gui.with(player, target, Container.class, "tile", c -> send(player, edit));
    }

    /** The window offers the quests that are open for the player, and their tasks that take items or fluids. */
    private static int task(EntityPlayerMP p, int id) {
        QuestCache cache = p.getCapability(CapabilityProviderQuestCache.CAP_QUEST_CACHE, null);
        boolean open = false;
        for (int q : cache.getActiveQuests()) open |= q == id;
        IQuest quest = QuestingAPI.getAPI(ApiReference.QUEST_DB).getValue(id);
        UUID user = QuestingAPI.getQuestingUUID(p);
        if (!open || quest == null) throw new Refused("the station does not offer quest " + id + "; only unlocked and unfinished ones");
        for (DBEntry<ITask> e : quest.getTasks().getEntries()) {
            boolean takes = e.getValue() instanceof IItemTask || e.getValue() instanceof IFluidTask;
            if (takes && !e.getValue().isComplete(user)) return e.getID();
        }
        throw new Refused("quest " + id + " has no task that takes items or fluids");
    }

    private static void send(EntityPlayerMP p, NBTTagCompound edit) {
        try {
            Method m = NetStationEdit.class.getDeclaredMethod("onServer", Tuple.class);
            m.setAccessible(true);
            m.invoke(null, new Tuple<>(edit, p));
        } catch (InvocationTargetException e) {
            throw new IllegalStateException(e.getCause());
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }
}
