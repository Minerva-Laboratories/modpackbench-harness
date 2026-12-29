package modbench.play;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.raoulvdberge.refinedstorage.api.autocrafting.ICraftingPattern;
import com.raoulvdberge.refinedstorage.api.autocrafting.preview.ICraftingPreviewElement;
import com.raoulvdberge.refinedstorage.api.autocrafting.task.ICraftingTask;
import com.raoulvdberge.refinedstorage.api.autocrafting.task.ICraftingTaskError;
import com.raoulvdberge.refinedstorage.api.network.INetwork;
import com.raoulvdberge.refinedstorage.api.network.grid.GridType;
import com.raoulvdberge.refinedstorage.api.network.grid.IGrid;
import com.raoulvdberge.refinedstorage.api.network.grid.IGridNetworkAware;
import com.raoulvdberge.refinedstorage.api.network.grid.handler.IItemGridHandler;
import com.raoulvdberge.refinedstorage.apiimpl.network.node.NetworkNode;
import com.raoulvdberge.refinedstorage.apiimpl.API;
import com.raoulvdberge.refinedstorage.apiimpl.network.node.NetworkNodeGrid;
import com.raoulvdberge.refinedstorage.container.ContainerGrid;
import com.raoulvdberge.refinedstorage.container.slot.filter.SlotFilter;
import com.raoulvdberge.refinedstorage.container.slot.filter.SlotFilterFluid;
import com.raoulvdberge.refinedstorage.container.slot.legacy.SlotLegacyFilter;
import com.raoulvdberge.refinedstorage.network.MessageGridProcessingTransfer;
import com.raoulvdberge.refinedstorage.network.MessageSlotFilterSet;
import com.raoulvdberge.refinedstorage.network.MessageSlotFilterSetFluid;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.Collection;
import java.util.List;
import java.util.Map;
import modbench.Items;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.inventory.Slot;
import net.minecraft.item.ItemStack;
import net.minecraft.item.crafting.IRecipe;
import net.minecraft.item.crafting.Ingredient;
import net.minecraftforge.fluids.Fluid;
import net.minecraftforge.fluids.FluidRegistry;
import net.minecraftforge.fluids.FluidStack;

/** The open grid of Refined Storage. Its items are no slots: the client shows a list and sends what was clicked. */
final class Storage implements Part {
    private static final int MOST_LISTED = 300;

    @Override
    public void register(Map<String, Verb> verbs) {
        verbs.put("grid", Storage::list);
        verbs.put("grid_take", Storage::take);
        verbs.put("grid_craft", Storage::craft);
        verbs.put("grid_recipe", Storage::recipe);
        verbs.put("set_filter", Storage::filter);
    }

    // --- The list ----------------------------------------------------------------------------------------

    private static IGrid open(Bot bot) {
        if (!(bot.player().field_71070_bA instanceof ContainerGrid)) throw new Refused("no grid is open; right click one");
        IGrid grid = ((ContainerGrid) bot.player().field_71070_bA).getGrid();
        boolean lit = grid instanceof NetworkNode ? ((NetworkNode) grid).canUpdate() : grid.isActive();
        if (!lit) throw new Refused("the grid is dark: it has no connection to a controller with energy");
        return grid;
    }

    private static IGrid items(Bot bot) {
        IGrid grid = open(bot);
        if (grid.getStorageCache() == null || grid.getItemHandler() == null) throw new Refused("this grid shows no items");
        return grid;
    }

    private static INetwork network(IGrid grid) {
        return grid instanceof IGridNetworkAware ? ((IGridNetworkAware) grid).getNetwork() : null;
    }

    @SuppressWarnings("unchecked")
    private static List<ItemStack> stored(IGrid grid) {
        List<ItemStack> out = new ArrayList<>();
        for (Object s : (Collection<Object>) grid.getStorageCache().getList().getStacks()) {
            if (s instanceof ItemStack) out.add((ItemStack) s);
        }
        return out;
    }

    private static boolean same(ItemStack l, ItemStack r) {
        return API.instance().getComparer().isEqualNoQuantity(l, r);
    }

    private static List<ItemStack> craftable(IGrid grid) {
        List<ItemStack> out = new ArrayList<>();
        INetwork n = network(grid);
        if (n == null) return out;
        for (ICraftingPattern p : n.getCraftingManager().getPatterns()) {
            for (ItemStack s : p.getOutputs()) if (out.stream().noneMatch(o -> same(o, s))) out.add(s);
        }
        return out;
    }

    private static Plan list(Bot bot, Args a) {
        IGrid grid = open(bot);
        String search = a.text("search", "").toLowerCase();
        JsonArray list = new JsonArray();
        JsonObject o = new JsonObject();
        int more = 0;
        if (grid.getGridType() == GridType.FLUID) {
            for (Object s : grid.getStorageCache().getList().getStacks()) {
                FluidStack f = (FluidStack) s;
                JsonObject x = new JsonObject();
                x.addProperty("fluid", f.getFluid().getName());
                x.addProperty("mB", f.amount);
                list.add(x);
            }
        } else {
            List<ItemStack> all = stored(grid);
            List<ItemStack> craftable = craftable(grid);
            for (ItemStack s : craftable) if (all.stream().noneMatch(i -> same(i, s))) all.add(s);
            for (ItemStack s : all) {
                JsonObject x = Windows.item(s);
                boolean made = craftable.stream().anyMatch(i -> same(i, s));
                if (made) {
                    x.addProperty("craftable", true);
                    if (stored(grid).stream().noneMatch(i -> same(i, s))) x.addProperty("count", 0);
                }
                if (!search.isEmpty() && !x.toString().toLowerCase().contains(search)) continue;
                if (list.size() < MOST_LISTED) list.add(x);
                else more++;
            }
        }
        o.addProperty("grid", grid.getGridType().func_176610_l());
        o.add("items", list);
        if (more > 0) o.addProperty("more", more);
        return Plan.now(o);
    }

    private static ItemStack find(List<ItemStack> in, Args a) {
        String item = a.text("item");
        int meta = a.has("meta") ? a.integer("meta") : -1;
        String nbt = a.text("nbt", null);
        for (ItemStack s : in) {
            if (!Items.id(s).equals(item) || meta >= 0 && s.func_77960_j() != meta) continue;
            if (nbt == null || nbt.equals(String.valueOf(s.func_77978_p()))) return s;
        }
        throw new Refused("the grid does not list " + item + (meta < 0 ? "" : ":" + meta));
    }

    // --- Taking ------------------------------------------------------------------------------------------

    private static int carried(EntityPlayerMP p, ItemStack like) {
        int n = 0;
        for (int i = 0; i < 36; i++) {
            ItemStack s = p.field_71071_by.func_70301_a(i);
            if (!s.func_190926_b() && same(s, like)) n += s.func_190916_E();
        }
        return n;
    }

    /** Shift-clicks for whole stacks, then right clicks with one item each. */
    private static Plan take(Bot bot, Args a) {
        IGrid grid = items(bot);
        ItemStack what = find(stored(grid), a).func_77946_l();
        int count = a.integer("count", Math.min(what.func_77976_d(), what.func_190916_E()), 1, 2304);
        if (!Windows.cursor(bot).func_190926_b()) throw new Refused("there is an item on the cursor; put it down first");
        int hash = API.instance().getItemStackHashCode(what);
        int before = carried(bot.player(), what);
        Plan p = new Plan();
        int stack = what.func_77976_d();
        for (int i = 0; i < count / stack; i++) {
            p.run(() -> items(bot).getItemHandler().onExtract(bot.player(), hash, IItemGridHandler.EXTRACT_SHIFT)).ticks(1);
        }
        for (int i = 0; i < count % stack; i++) {
            p.run(() -> items(bot).getItemHandler().onExtract(bot.player(), hash, IItemGridHandler.EXTRACT_SINGLE)).ticks(1);
        }
        if (count % stack > 0) {
            p.run(() -> {
                for (Slot s : bot.player().field_71070_bA.field_75151_b) {
                    if (s.field_75224_c != bot.player().field_71071_by || s.getSlotIndex() >= 36) continue;
                    if (Windows.cursor(bot).func_190926_b()) return;
                    if (!s.func_75216_d()) Windows.putBack(bot, s.field_75222_d);
                }
            }).ticks(1);
        }
        return p.end(o -> {
            int got = carried(bot.player(), what) - before;
            o.addProperty("taken", got);
            if (got == 0) throw new Refused("nothing came out: your inventory is full, or the network is empty or without energy");
        });
    }

    // --- Autocrafting ------------------------------------------------------------------------------------

    /** The craft window: how many, the preview, and the start button when nothing is missing. */
    private static Plan craft(Bot bot, Args a) {
        IGrid grid = items(bot);
        INetwork network = network(grid);
        if (network == null) throw new Refused("this grid cannot craft");
        ItemStack what = find(craftable(grid), a);
        int count = a.integer("count", 1, 1, 100000);
        ICraftingTask task = network.getCraftingManager().create(what, count);
        if (task == null) throw new Refused("there is no pattern for that");
        ICraftingTaskError error = task.calculate();
        if (error != null) throw new Refused("the network cannot calculate this: " + error.getType().toString().toLowerCase());
        JsonArray preview = new JsonArray();
        for (Object e : task.getPreviewStacks()) {
            ICraftingPreviewElement<?> x = (ICraftingPreviewElement<?>) e;
            JsonObject j = new JsonObject();
            Object of = x.getElement();
            j.addProperty("item", of instanceof ItemStack ? Items.id((ItemStack) of) + ":" + ((ItemStack) of).func_77960_j()
                    : of instanceof FluidStack ? ((FluidStack) of).getFluid().getName() : String.valueOf(of));
            j.addProperty("available", x.getAvailable());
            j.addProperty(x.hasMissing() ? "missing" : "to_craft", x.getToCraft());
            preview.add(j);
        }
        boolean start = !task.hasMissing();
        return new Plan().ticks(4).run(() -> {
            if (start) items(bot).getItemHandler().onCraftingRequested(bot.player(), API.instance().getItemStackHashCode(what), count);
        }).ticks(2).end(o -> {
            o.addProperty("started", start);
            o.add("preview", preview);
        });
    }

    // --- Recipes in the grid -----------------------------------------------------------------------------

    /** The button with a plus beside a recipe in JEI: MessageGridTransfer, or MessageGridProcessingTransfer. */
    private static Plan recipe(Bot bot, Args a) {
        IGrid grid = open(bot);
        boolean pattern = grid.getGridType() == GridType.PATTERN;
        if (grid.getGridType() != GridType.CRAFTING && !pattern) throw new Refused("this grid has no place for a recipe");
        boolean processing = pattern && ((NetworkNodeGrid) grid).isProcessingPattern();
        if (a.has("inputs") || a.has("outputs")) {
            if (!processing) throw new Refused("inputs and outputs are for a pattern grid with processing_pattern true");
            List<ItemStack> in = new ArrayList<>();
            List<ItemStack> out = new ArrayList<>();
            List<FluidStack> fluidIn = new ArrayList<>();
            List<FluidStack> fluidOut = new ArrayList<>();
            stacks(a, "inputs", in, fluidIn);
            stacks(a, "outputs", out, fluidOut);
            MessageGridProcessingTransfer m = new MessageGridProcessingTransfer(in, out, fluidIn, fluidOut);
            return new Plan().run(() -> m.handle(m, bot.player())).ticks(4);
        }
        if (processing) throw new Refused("processing_pattern is on; give inputs and outputs, or turn it off");
        EntityPlayerMP p = bot.player();
        ItemStack[][] cells = null;
        String used = null;
        int fewest = Integer.MAX_VALUE;
        for (IRecipe r : Craft.candidates(a)) {
            Ingredient[] layout = Craft.layout3(r);
            if (layout == null) continue;
            ItemStack[][] c = new ItemStack[9][];
            int missing = 0;
            for (int i = 0; i < 9; i++) {
                c[i] = layout[i] == Ingredient.field_193370_a ? new ItemStack[0] : layout[i].func_193365_a();
                if (c[i].length > 0 && !pattern && !has(p, grid, layout[i])) missing++;
            }
            if (missing >= fewest) continue;
            fewest = missing;
            cells = c;
            used = String.valueOf(r.getRegistryName());
        }
        if (cells == null) throw new Refused("no such recipe for a 3x3 grid");
        ItemStack[][] recipe = cells;
        String name = used;
        return new Plan().run(() -> open(bot).onRecipeTransfer(bot.player(), recipe)).ticks(4).end(o -> {
            o.addProperty("recipe", name);
            ItemStack result = open(bot).getCraftingResult().func_70301_a(0);
            o.add("result", result.func_190926_b() ? null : Windows.item(result));
        });
    }

    private static boolean has(EntityPlayerMP p, IGrid grid, Ingredient in) {
        for (int i = 0; i < 36; i++) if (in.apply(p.field_71071_by.func_70301_a(i))) return true;
        for (ItemStack s : stored(grid)) if (in.apply(s)) return true;
        return false;
    }

    private static void stacks(Args a, String key, List<ItemStack> items, List<FluidStack> fluids) {
        if (!a.has(key)) return;
        if (!a.json.get(key).isJsonArray()) throw new Refused(key + " must be a list");
        for (JsonElement e : a.json.getAsJsonArray(key)) {
            if (!e.isJsonObject()) throw new Refused(key + " must be a list of {item, meta, count} or {fluid, mB}");
            Args x = new Args(e.getAsJsonObject());
            if (x.has("fluid")) fluids.add(fluid(x));
            else items.add(item(x));
        }
        if (items.size() > 9 || fluids.size() > 9) throw new Refused("a pattern has at most 9 " + key);
    }

    private static ItemStack item(Args x) {
        try {
            ItemStack s = Items.create(x.text("item"), x.integer("meta", 0, 0, 32767), 1);
            if (s.func_190926_b()) throw new Refused("there is no item " + x.text("item"));
            s.func_190920_e(x.integer("count", 1, 1, s.func_77976_d()));
            return s;
        } catch (IllegalArgumentException | NullPointerException e) {
            throw new Refused("there is no item " + x.text("item"));
        }
    }

    private static FluidStack fluid(Args x) {
        Fluid f = FluidRegistry.getFluid(x.text("fluid"));
        if (f == null) throw new Refused("there is no fluid " + x.text("fluid"));
        return new FluidStack(f, x.integer("mB", 1000, 1, 64000));
    }

    // --- Filters -----------------------------------------------------------------------------------------

    /** Dragging an item from JEI to a filter slot, or emptying the slot. */
    private static Plan filter(Bot bot, Args a) {
        int slot = a.integer("slot");
        List<Slot> slots = bot.player().field_71070_bA.field_75151_b;
        if (slot < 0 || slot >= slots.size()) throw new Refused("no slot " + slot);
        Slot s = slots.get(slot);
        Object message;
        if (s instanceof SlotFilterFluid) {
            message = new MessageSlotFilterSetFluid(slot, a.has("fluid") ? fluid(a) : null);
        } else if (s instanceof SlotFilter || s instanceof SlotLegacyFilter) {
            message = new MessageSlotFilterSet(slot, a.has("item") ? item(a) : ItemStack.field_190927_a);
        } else {
            throw new Refused("slot " + slot + " is not a filter slot of this window");
        }
        if (!shown(s)) throw new Refused("slot " + slot + " is not shown now");
        return new Plan().run(() -> handle(message, bot.player())).ticks(2).end(o -> {
            ItemStack in = slots.get(slot).func_75211_c();
            o.add("slot_now", in.func_190926_b() ? null : Windows.item(in));
        });
    }

    /** Some slots only show in one mode of the window. The method is missing in the server's own Slot class. */
    private static boolean shown(Slot s) {
        try {
            return (Boolean) s.getClass().getMethod("func_111238_b").invoke(s);
        } catch (NoSuchMethodException e) {
            return true;
        } catch (IllegalAccessException | InvocationTargetException e) {
            throw new IllegalStateException(e);
        }
    }

    private static void handle(Object message, EntityPlayerMP p) {
        for (Method m : message.getClass().getDeclaredMethods()) {
            if (!m.getName().equals("handle") || m.isBridge() || m.getParameterCount() != 2) continue;
            m.setAccessible(true);
            try {
                m.invoke(message, message, p);
                return;
            } catch (IllegalAccessException | InvocationTargetException e) {
                throw new IllegalStateException(e);
            }
        }
        throw new IllegalStateException("no handler");
    }

    @Override
    public String accepts(Slot s) {
        return s instanceof SlotFilter || s instanceof SlotLegacyFilter ? "filter" : s instanceof SlotFilterFluid ? "fluid filter" : null;
    }
}
