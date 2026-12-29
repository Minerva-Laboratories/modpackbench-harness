package modbench.play.adapters;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.raoulvdberge.refinedstorage.api.autocrafting.task.ICraftingTask;
import com.raoulvdberge.refinedstorage.api.network.INetwork;
import com.raoulvdberge.refinedstorage.api.network.grid.GridType;
import com.raoulvdberge.refinedstorage.api.storage.AccessType;
import com.raoulvdberge.refinedstorage.apiimpl.network.node.NetworkNodeGrid;
import com.raoulvdberge.refinedstorage.tile.TileBase;
import com.raoulvdberge.refinedstorage.tile.TileController;
import com.raoulvdberge.refinedstorage.tile.TileCrafter;
import com.raoulvdberge.refinedstorage.tile.TileDetector;
import com.raoulvdberge.refinedstorage.tile.TileNode;
import com.raoulvdberge.refinedstorage.tile.craftingmonitor.TileCraftingMonitor;
import com.raoulvdberge.refinedstorage.tile.data.TileDataParameter;
import com.raoulvdberge.refinedstorage.tile.grid.TileGrid;
import java.lang.reflect.Field;
import java.lang.reflect.Modifier;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import modbench.play.Refused;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.tileentity.TileEntity;

/**
 * Refined Storage: the buttons beside the windows. Each one is a "tile data parameter" of the mod; the client sends the
 * new value in MessageTileDataParameterUpdate, whose handler gives it to the parameter's consumer, as here.
 */
public final class StorageAdapter implements Adapter {
    /** How the grid's list is sorted and drawn in a client. */
    private static final List<String> VIEW = Arrays.asList("view_type", "sorting_direction", "sorting_type",
            "search_box_mode", "size", "tab_selected", "tab_page");

    @Override
    public boolean handles(EntityPlayerMP player, Target t) {
        return t.tile instanceof TileBase;
    }

    private static Map<String, TileDataParameter<Object, TileEntity>> parameters(TileEntity tile) {
        Map<String, TileDataParameter<Object, TileEntity>> out = new LinkedHashMap<>();
        for (Class<?> c = tile.getClass(); c != null; c = c.getSuperclass()) {
            for (Field f : c.getDeclaredFields()) {
                if (!Modifier.isStatic(f.getModifiers()) || f.getType() != TileDataParameter.class) continue;
                String name = f.getName().toLowerCase();
                if (VIEW.contains(name) || name.equals("nodes")) continue;
                try {
                    f.setAccessible(true);
                    @SuppressWarnings("unchecked")
                    TileDataParameter<Object, TileEntity> p = (TileDataParameter<Object, TileEntity>) f.get(null);
                    out.putIfAbsent(name, p);
                } catch (IllegalAccessException e) {
                    throw new IllegalStateException(e);
                }
            }
        }
        return out;
    }

    /** The words of a button, in the order of its numbers. Null for a plain number. */
    private static String[] words(TileEntity tile, String name) {
        switch (name) {
            case "redstone_mode": return new String[] {"ignore", "high", "low"};
            case "type": case "processing_type": return new String[] {"items", "fluids"};
            case "compare": return new String[] {"none", "nbt", "damage", "nbt and damage"};
            case "io_mode": return new String[] {"insert", "extract"};
            case "mode":
                return tile instanceof TileCrafter ? new String[] {"ignore redstone", "signal unlocks", "signal locks", "pulse inserts next"}
                        : tile instanceof TileDetector ? new String[] {"under", "equal", "above"}
                        : new String[] {"whitelist", "blacklist"};
            default: return null;
        }
    }

    private static String text(TileEntity tile, String name, Object value) {
        if (value instanceof AccessType) return value.toString().toLowerCase();
        String[] words = words(tile, name);
        if (words == null || !(value instanceof Integer)) return String.valueOf(value);
        int i = (Integer) value;
        return i >= 0 && i < words.length ? words[i] : String.valueOf(i);
    }

    private static INetwork network(TileEntity tile) {
        if (tile instanceof TileController) return (INetwork) tile;
        return tile instanceof TileNode ? ((TileNode<?>) tile).getNode().getNetwork() : null;
    }

    @Override
    public JsonObject describe(EntityPlayerMP player, Target t) {
        JsonObject o = new JsonObject();
        JsonObject settings = new JsonObject();
        parameters(t.tile).forEach((name, p) -> {
            Object now = p.getValueProducer().apply(t.tile);
            if (p.getValueConsumer() == null) {
                o.addProperty(name, String.valueOf(now));
                return;
            }
            String[] words = words(t.tile, name);
            settings.addProperty(name, text(t.tile, name, now) + "; " + (now instanceof AccessType
                    ? "insert_extract, insert or extract" : now instanceof Boolean ? "true or false"
                    : words != null ? String.join(", ", words) : now instanceof String ? "text" : "a number"));
        });
        if (t.tile instanceof TileNode) o.addProperty("active", ((TileNode<?>) t.tile).getNode().canUpdate());
        if (t.tile instanceof TileGrid && grid(t).getGridType() == GridType.PATTERN) {
            settings.addProperty("create_pattern", "true presses the button; "
                    + (grid(t).canCreatePattern() ? "ready" : "it needs an empty pattern and a recipe with a result"));
            settings.addProperty("clear", "true empties the recipe");
        }
        if (t.tile instanceof TileCraftingMonitor) {
            settings.addProperty("cancel_all", "true cancels every task");
            if (network(t.tile) != null) o.add("tasks", tasks(network(t.tile)));
        }
        o.add("settings", settings);
        return o;
    }

    private static JsonArray tasks(INetwork n) {
        JsonArray list = new JsonArray();
        for (ICraftingTask task : n.getCraftingManager().getTasks()) {
            JsonObject x = new JsonObject();
            x.addProperty("item", task.getRequested().getItem() != null ? task.getRequested().getItem().func_82833_r()
                    : task.getRequested().getFluid().getLocalizedName());
            x.addProperty("count", task.getQuantity());
            x.addProperty("percent", task.getCompletionPercentage());
            list.add(x);
        }
        return list;
    }

    private static NetworkNodeGrid grid(Target t) {
        return (NetworkNodeGrid) ((TileGrid) t.tile).getNode();
    }

    @Override
    public void set(EntityPlayerMP player, Target t, String setting, JsonElement value) {
        if (setting.equals("create_pattern") && t.tile instanceof TileGrid && grid(t).getGridType() == GridType.PATTERN) {
            if (!grid(t).canCreatePattern()) throw new Refused("it needs an empty pattern in its slot and a recipe with a result");
            grid(t).onCreatePattern();
            return;
        }
        if (setting.equals("clear") && t.tile instanceof TileGrid && grid(t).getGridType() == GridType.PATTERN) {
            grid(t).clearMatrix();
            return;
        }
        if (setting.equals("cancel_all") && t.tile instanceof TileCraftingMonitor && network(t.tile) != null) {
            network(t.tile).getItemGridHandler().onCraftingCancelRequested(player, null);
            return;
        }
        TileDataParameter<Object, TileEntity> p = parameters(t.tile).get(setting);
        if (p == null || p.getValueConsumer() == null) throw new Refused("no such setting here: " + setting);
        p.getValueConsumer().accept(t.tile, parse(t.tile, setting, p.getValueProducer().apply(t.tile), value));
    }

    private static Object parse(TileEntity tile, String name, Object now, JsonElement value) {
        String v = value.getAsString();
        if (now instanceof AccessType) {
            for (AccessType a : AccessType.values()) if (a.toString().equalsIgnoreCase(v)) return a;
            throw new Refused(name + " must be insert_extract, insert or extract");
        }
        if (now instanceof Boolean) {
            if (!v.equals("true") && !v.equals("false")) throw new Refused(name + " must be true or false");
            return v.equals("true");
        }
        if (now instanceof String) return v.length() > 32 ? v.substring(0, 32) : v;
        String[] words = words(tile, name);
        if (words != null) {
            int i = Arrays.asList(words).indexOf(v);
            if (i < 0) throw new Refused(name + " must be one of " + String.join(", ", words));
            return i;
        }
        try {
            return Integer.parseInt(v);
        } catch (NumberFormatException e) {
            throw new Refused(name + " must be a whole number");
        }
    }
}
