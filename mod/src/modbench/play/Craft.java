package modbench.play;

import com.google.gson.JsonObject;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import modbench.Items;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.inventory.ClickType;
import net.minecraft.inventory.ContainerWorkbench;
import net.minecraft.inventory.InventoryCraftResult;
import net.minecraft.inventory.InventoryCrafting;
import net.minecraft.inventory.Slot;
import net.minecraft.inventory.SlotCrafting;
import net.minecraft.item.ItemStack;
import net.minecraft.item.crafting.CraftingManager;
import net.minecraft.item.crafting.IRecipe;
import net.minecraft.item.crafting.Ingredient;
import net.minecraft.util.NonNullList;
import net.minecraft.util.ResourceLocation;
import net.minecraft.util.math.BlockPos;
import net.minecraftforge.common.crafting.IShapedRecipe;

/**
 * Crafting in the grid of the open window: the 2x2 grid of the inventory or a crafting table. It does what the
 * "+" button of JEI does: fill the grid from the inventory. The result comes from the container, so recipe
 * stages, item stages and remainders are those of the game.
 */
final class Craft {
    /** One press on the button and one click on the result. */
    private static final int FILL_TICKS = 4;
    private static final int TAKE_TICKS = 4;

    private static final class Grid {
        final List<Slot> cells = new ArrayList<>();
        Slot output;
        int width;
        int height;
    }

    private Craft() { }

    static void register(Map<String, Verb> verbs) {
        verbs.put("craft", Craft::craft);
    }

    static boolean isGrid(Slot s) {
        return s.field_75224_c instanceof InventoryCrafting;
    }

    static boolean isOutput(Slot s) {
        return s.field_75224_c instanceof InventoryCraftResult || s instanceof SlotCrafting;
    }

    private static Grid grid(Bot bot) {
        Grid g = new Grid();
        for (Slot s : bot.player().field_71070_bA.field_75151_b) {
            if (isGrid(s)) g.cells.add(s);
            else if (isOutput(s)) g.output = s;
        }
        if (g.cells.isEmpty() || g.output == null) throw new Refused("the open window has no crafting grid; close it first");
        InventoryCrafting inv = (InventoryCrafting) g.cells.get(0).field_75224_c;
        g.width = inv.func_174922_i();
        g.height = inv.func_174923_h();
        g.cells.sort((l, r) -> l.getSlotIndex() - r.getSlotIndex());
        if (g.cells.size() != g.width * g.height) throw new Refused("this crafting grid works differently; use click_slot");
        return g;
    }

    /** The ingredients by grid cell. Null when the recipe does not fit. */
    private static Ingredient[] layout(IRecipe recipe, Grid g) {
        NonNullList<Ingredient> in = recipe.func_192400_c();
        int width = 0;
        int height = 0;
        IRecipe inner = recipe;
        for (Part part : Parts.ALL) {
            int[] size = part.size(recipe);
            if (size != null) {
                width = size[0];
                height = size[1];
            }
            if (part.unwrap(recipe) != null) inner = part.unwrap(recipe);
        }
        if (inner instanceof IShapedRecipe) {
            width = ((IShapedRecipe) inner).getRecipeWidth();
            height = ((IShapedRecipe) inner).getRecipeHeight();
        }
        Ingredient[] out = new Ingredient[g.width * g.height];
        Arrays.fill(out, Ingredient.field_193370_a);
        if (width > 0 && height > 0 && width * height == in.size()) {
            int fullHeight = height;
            // Scripted recipes can have empty rows and columns at the edges. The grid may be smaller than those.
            int left = width;
            int right = -1;
            int top = height;
            int bottom = -1;
            for (int i = 0; i < in.size(); i++) {
                if (in.get(i) == Ingredient.field_193370_a) continue;
                left = Math.min(left, i % width);
                right = Math.max(right, i % width);
                top = Math.min(top, i / width);
                bottom = Math.max(bottom, i / width);
            }
            if (right < left) return null;
            if (width > g.width) width = trim(left, right, g.width);
            else left = 0;
            if (height > g.height) height = trim(top, bottom, g.height);
            else top = 0;
            if (width < 0 || height < 0) return null;
            int full = in.size() / fullHeight;
            for (int y = 0; y < height; y++) for (int x = 0; x < width; x++) {
                out[y * g.width + x] = in.get((y + top) * full + x + left);
            }
            return out;
        }
        int n = 0;
        for (Ingredient i : in) {
            if (i == Ingredient.field_193370_a) continue;
            if (n == out.length) return null;
            out[n++] = i;
        }
        return n == 0 ? null : out;
    }

    /** The size without the empty edges, or -1 when it is still too big. */
    private static int trim(int first, int last, int most) {
        return last - first + 1 <= most ? last - first + 1 : -1;
    }

    private static boolean makes(IRecipe recipe, String item, int meta) {
        ItemStack out = recipe.func_77571_b();
        return !out.func_190926_b() && Items.id(out).equals(item) && (meta < 0 || out.func_77960_j() == meta);
    }

    /** For each cell the inventory slot to take from, or null with the lacking ingredients added to missing. */
    private static int[] assign(EntityPlayerMP p, Ingredient[] cells, int crafts, List<String> missing) {
        int[] left = new int[36];
        for (int i = 0; i < 36; i++) left[i] = p.field_71071_by.func_70301_a(i).func_190916_E();
        int[] from = new int[cells.length];
        Arrays.fill(from, -1);
        // The pickiest ingredients choose first.
        Integer[] order = new Integer[cells.length];
        for (int i = 0; i < order.length; i++) order[i] = i;
        Arrays.sort(order, (l, r) -> options(p, cells[l]) - options(p, cells[r]));
        for (int c : order) {
            if (cells[c] == Ingredient.field_193370_a) continue;
            for (int i = 0; i < 36; i++) {
                if (left[i] >= crafts && cells[c].apply(p.field_71071_by.func_70301_a(i))
                        && (from[c] < 0 || left[i] > left[from[c]])) from[c] = i;
            }
            if (from[c] < 0) missing.add(name(cells[c]));
            else left[from[c]] -= crafts;
        }
        return missing.isEmpty() ? from : null;
    }

    private static int options(EntityPlayerMP p, Ingredient in) {
        int n = 0;
        for (int i = 0; i < 36; i++) if (in.apply(p.field_71071_by.func_70301_a(i))) n++;
        return n;
    }

    private static String tally(List<String> names) {
        Map<String, Integer> n = new TreeMap<>();
        for (String s : names) n.merge(s, 1, Integer::sum);
        List<String> out = new ArrayList<>();
        n.forEach((s, c) -> out.add(c + "x " + s));
        return String.join(", ", out);
    }

    private static String name(Ingredient in) {
        ItemStack[] all = in.func_193365_a();
        if (all.length == 0) return "an unknown item";
        return Names.of(all[0]) + " (" + Items.id(all[0]) + ":" + all[0].func_77960_j()
                + (all.length > 1 ? ", or " + (all.length - 1) + " others" : "") + ")";
    }

    /** The ingredients in a 3x3 grid, for windows whose grid is filled by the server. */
    static Ingredient[] layout3(IRecipe recipe) {
        Grid g = new Grid();
        g.width = 3;
        g.height = 3;
        return layout(recipe, g);
    }

    /** A recipe that turns the item into itself, such as taking the colour off. */
    private static boolean same(IRecipe r) {
        NonNullList<Ingredient> in = r.func_192400_c();
        return in.size() == 1 && in.get(0).apply(r.func_77571_b());
    }

    /** A recipe that needs the item it makes; naming what it lacks helps least. */
    private static boolean circular(IRecipe r) {
        for (Ingredient in : r.func_192400_c()) if (in.apply(r.func_77571_b())) return true;
        return false;
    }

    static List<IRecipe> candidates(Args a) {
        List<IRecipe> out = new ArrayList<>();
        if (a.has("recipe")) {
            IRecipe r = CraftingManager.func_193373_a(new ResourceLocation(a.text("recipe")));
            if (r == null) throw new Refused("no such recipe");
            out.add(r);
            return out;
        }
        String item = a.text("item");
        int meta = a.has("meta") ? a.integer("meta") : -1;
        String tag = a.text("nbt", "");
        for (IRecipe r : CraftingManager.field_193380_a) {
            if (makes(r, item, meta) && String.valueOf(r.func_77571_b().func_77978_p()).contains(tag)) out.add(r);
        }
        if (out.isEmpty()) throw new Refused("there is no crafting recipe for " + item + (meta < 0 ? "" : ":" + meta)
                + (tag.isEmpty() ? "" : " with " + tag + " in its tag"));
        if (!out.stream().allMatch(Craft::same)) out.removeIf(Craft::same);
        return out;
    }

    /** For our tests: put the first choice of its own ingredients into the grid for every recipe, and say which ones the game does not know then. */
    static JsonObject check(Bot bot) {
        JsonObject failed = new JsonObject();
        int tried = 0;
        ContainerWorkbench table = new ContainerWorkbench(bot.player().field_71071_by, bot.world(), BlockPos.field_177992_a);
        for (IRecipe r : CraftingManager.field_193380_a) {
            List<Ingredient> in = r.func_192400_c();
            int wide = r instanceof IShapedRecipe ? ((IShapedRecipe) r).getRecipeWidth() : 3;
            if (in.isEmpty() || in.size() > 9 || r.func_77571_b().func_190926_b()) continue;
            InventoryCrafting grid = new InventoryCrafting(table, 3, 3);
            boolean whole = true;
            for (int i = 0; i < in.size(); i++) {
                ItemStack[] options = in.get(i).func_193365_a();
                if (in.get(i) == Ingredient.field_193370_a) continue;
                if (options.length == 0) whole = false;
                else grid.func_70299_a(i % wide + 3 * (i / wide), options[0].func_77946_l());
            }
            if (!whole) continue;
            tried++;
            try {
                if (!r.func_77569_a(grid, bot.world())) failed.addProperty(String.valueOf(r.getRegistryName()), r.getClass().getName());
            } catch (RuntimeException e) {
                failed.addProperty(String.valueOf(r.getRegistryName()), String.valueOf(e));
            }
        }
        JsonObject o = new JsonObject();
        o.addProperty("tried", tried);
        o.add("failed", failed);
        return o;
    }

    /** The recipes that lack the least first. */
    private static String lacks(TreeMap<Integer, List<String>> why) {
        List<String> all = new ArrayList<>();
        why.values().forEach(all::addAll);
        int shown = Math.min(3, all.size());
        return "you lack " + String.join("; or ", all.subList(0, shown)) + (all.size() > shown ? "; and " + (all.size() - shown) + " more recipes" : "");
    }

    private static Plan craft(Bot bot, Args a) {
        List<IRecipe> recipes = candidates(a);
        int count = a.integer("count", 1, 1, 2304);
        Grid g = grid(bot);
        if (!Windows.cursor(bot).func_190926_b()) throw new Refused("there is an item on the cursor; put it down first");
        for (Slot s : g.cells) {
            if (s.func_75216_d()) throw new Refused("the crafting grid is not empty; take the items out first");
        }
        EntityPlayerMP p = bot.player();
        TreeMap<Integer, List<String>> why = new TreeMap<>();
        boolean tooBig = false;
        List<IRecipe> possible = new ArrayList<>();
        for (IRecipe r : recipes) {
            Ingredient[] cells = layout(r, g);
            if (cells == null) {
                tooBig = true;
                continue;
            }
            List<String> missing = new ArrayList<>();
            if (assign(p, cells, 1, missing) != null) possible.add(r);
            else why.computeIfAbsent(missing.size() + (circular(r) ? 100 : 0), k -> new ArrayList<>()).add(tally(missing) + " for " + r.getRegistryName());
        }
        if (possible.isEmpty()) {
            throw new Refused(!why.isEmpty() ? lacks(why) : tooBig ? "no recipe fits this " + g.width + "x" + g.height + " grid"
                    : "no recipe can be made");
        }
        int[] made = {0};
        int[] which = {0};
        String[] used = {null};
        String[] other = {null};
        Plan plan = new Plan();
        int[] wait = {0};
        boolean[] filled = {false};
        // Fill, take, and again until there is enough.
        plan.step(() -> {
            if (wait[0] > 0 && --wait[0] > 0) return false;
            if (filled[0]) {
                filled[0] = false;
                ItemStack out = g.output.func_75211_c().func_77946_l();
                int before = have(bot, out);
                Windows.click(bot, g.output.field_75222_d, 0, ClickType.QUICK_MOVE);
                int got = have(bot, out) - before;
                clear(bot, g);
                if (got <= 0) throw new Refused("there is no room for the result");
                made[0] += got;
                wait[0] = TAKE_TICKS;
                return false;
            }
            if (made[0] >= count) return true;
            for (; which[0] < possible.size(); which[0]++) {
                IRecipe r = possible.get(which[0]);
                int each = Math.max(1, r.func_77571_b().func_190916_E());
                Ingredient[] cells = layout(r, g);
                int crafts = Math.min(64, (count - made[0] + each - 1) / each);
                int[] from = null;
                while (crafts > 0 && (from = assign(bot.player(), cells, crafts, new ArrayList<>())) == null) crafts--;
                if (from == null) continue;
                fill(bot, g, from, crafts);
                ItemStack out = g.output.func_75211_c();
                if (!out.func_190926_b() && (a.has("recipe") || Items.id(out).equals(a.text("item")))) {
                    used[0] = String.valueOf(r.getRegistryName());
                    filled[0] = true;
                    wait[0] = FILL_TICKS;
                    return false;
                }
                // Right items, no result: a stage is missing, or the recipe wants something special.
                if (!out.func_190926_b()) other[0] = Names.of(out);
                clear(bot, g);
            }
            if (made[0] == 0 && other[0] != null) throw new Refused("with these items the grid gives " + other[0] + " instead");
            if (made[0] == 0) throw new Refused("the grid gives no result with these items; the recipe may need a bigger grid or a game stage");
            return true;
        });
        return plan.end(o -> {
            clear(bot, g);
            o.addProperty("made", made[0]);
            if (used[0] != null) o.addProperty("recipe", used[0]);
            if (made[0] < count) o.addProperty("note", "not enough items for more");
        });
    }

    /** Counts the whole window: a crafting station moves results into the chest or furnace beside it, too. */
    private static int have(Bot bot, ItemStack like) {
        int n = 0;
        for (Slot slot : bot.player().field_71070_bA.field_75151_b) {
            if (isGrid(slot) || isOutput(slot)) continue;
            ItemStack s = slot.func_75211_c();
            if (ItemStack.func_179545_c(s, like)) n += s.func_190916_E();
        }
        return n;
    }

    private static void fill(Bot bot, Grid g, int[] from, int crafts) {
        for (int c = 0; c < from.length; c++) {
            if (from[c] < 0) continue;
            int source = Windows.shown(bot.player(), from[c]).field_75222_d;
            Windows.click(bot, source, 0, ClickType.PICKUP);
            for (int i = 0; i < crafts; i++) Windows.click(bot, g.cells.get(c).field_75222_d, 1, ClickType.PICKUP);
            Windows.putBack(bot, source);
        }
    }

    private static void clear(Bot bot, Grid g) {
        if (!bot.player().field_71070_bA.field_75151_b.contains(g.output)) return;
        for (Slot s : g.cells) if (s.func_75216_d()) Windows.click(bot, s.field_75222_d, 0, ClickType.QUICK_MOVE);
    }
}
