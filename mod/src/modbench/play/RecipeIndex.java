package modbench.play;

import blusunrize.immersiveengineering.api.ComparableItemStack;
import blusunrize.immersiveengineering.api.MultiblockHandler;
import blusunrize.immersiveengineering.api.crafting.AlloyRecipe;
import blusunrize.immersiveengineering.api.crafting.ArcFurnaceRecipe;
import blusunrize.immersiveengineering.api.crafting.BlastFurnaceRecipe;
import blusunrize.immersiveengineering.api.crafting.BlueprintCraftingRecipe;
import blusunrize.immersiveengineering.api.crafting.BottlingMachineRecipe;
import blusunrize.immersiveengineering.api.crafting.CokeOvenRecipe;
import blusunrize.immersiveengineering.api.crafting.CrusherRecipe;
import blusunrize.immersiveengineering.api.crafting.FermenterRecipe;
import blusunrize.immersiveengineering.api.crafting.IngredientStack;
import blusunrize.immersiveengineering.api.crafting.MetalPressRecipe;
import blusunrize.immersiveengineering.api.crafting.MixerRecipe;
import blusunrize.immersiveengineering.api.crafting.MultiblockRecipe;
import blusunrize.immersiveengineering.api.crafting.RefineryRecipe;
import blusunrize.immersiveengineering.api.crafting.SqueezerRecipe;
import blusunrize.immersiveengineering.api.energy.DieselHandler;
import blusunrize.immersiveengineering.api.energy.ThermoelectricHandler;
import blusunrize.immersiveengineering.api.tool.BelljarHandler;
import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.google.gson.JsonPrimitive;
import com.google.gson.stream.JsonReader;
import crafttweaker.api.item.IIngredient;
import crafttweaker.api.minecraft.CraftTweakerMC;
import crafttweaker.api.oredict.IOreDictEntry;
import flaxbeard.immersivepetroleum.api.crafting.DistillationRecipe;
import flaxbeard.immersivepetroleum.api.crafting.PumpjackHandler;
import java.io.BufferedReader;
import java.io.File;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.PrintWriter;
import java.io.StringReader;
import java.lang.reflect.Array;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.TreeSet;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;
import net.minecraft.block.state.IBlockState;
import net.minecraft.creativetab.CreativeTabs;
import net.minecraft.entity.Entity;
import net.minecraft.entity.EntityList;
import net.minecraft.entity.EntityLiving;
import net.minecraft.init.Items;
import net.minecraft.item.Item;
import net.minecraft.item.ItemFood;
import net.minecraft.item.ItemStack;
import net.minecraft.item.crafting.FurnaceRecipes;
import net.minecraft.item.crafting.IRecipe;
import net.minecraft.item.crafting.Ingredient;
import net.minecraft.tileentity.TileEntityFurnace;
import net.minecraft.util.NonNullList;
import net.minecraft.util.ResourceLocation;
import net.minecraft.util.math.BlockPos;
import net.minecraft.world.World;
import net.minecraftforge.common.crafting.IShapedRecipe;
import net.minecraftforge.fluids.Fluid;
import net.minecraftforge.fluids.FluidRegistry;
import net.minecraftforge.fluids.FluidStack;
import net.minecraftforge.fluids.FluidUtil;
import net.minecraftforge.fml.common.registry.ForgeRegistries;
import net.minecraftforge.oredict.OreDictionary;

/**
 * Exports what a human sees in JEI, the in-game manuals and item tooltips.
 * Files: recipes.jsonl, hidden.jsonl (recipes that the pack hides from JEI), items.jsonl, fluids.jsonl,
 * ores.json, multiblocks.json and counts.json. The format is described in docs/recipe_index.md.
 */
public final class RecipeIndex {
    private static final int ANY = OreDictionary.WILDCARD_VALUE;
    private static final Gson GSON = new GsonBuilder().disableHtmlEscaping().create();

    private final World world;
    private final List<String> recipes = new ArrayList<>();
    private final List<String> hidden = new ArrayList<>();
    private final TreeMap<String, Integer> counts = new TreeMap<>();
    private final JsonObject errors = new JsonObject();
    private final JsonObject multiblocks = new JsonObject();
    /** The NBT variants that the creative catalogue has for each id:meta. */
    private final Map<String, Set<String>> variants = new HashMap<>();
    private final Map<Object, String> oreByList = new IdentityHashMap<>();
    private final Map<String, String> oreByMembers = new HashMap<>();

    private RecipeIndex(World world) {
        this.world = world;
    }

    private interface Section { void run() throws Exception; }

    public static JsonObject export(World world, String folder) throws Exception {
        RecipeIndex x = new RecipeIndex(world);
        File dir = new File(folder);
        dir.mkdirs();
        x.section("lang", x::readLang);
        List<ItemStack> catalogue = x.catalogue();
        x.readOres(dir);
        x.section("items", () -> x.items(catalogue, dir));
        x.section("fluids", () -> x.fluids(dir));
        x.section("crafting", x::crafting);
        x.section("furnace", x::furnace);
        x.section("buckets", x::buckets);
        x.section("thermal", x::thermal);
        x.section("thermal_fuels", x::thermalFuels);
        x.section("immersive", x::immersive);
        x.section("immersive_other", x::immersiveOther);
        x.section("petroleum", x::petroleum);
        x.section("nuclearcraft", x::nuclearcraft);
        x.section("exnihilo", x::exNihilo);
        x.section("inworld", x::inWorld);
        x.section("compactmachines", x::compactMachines);
        x.section("modularmachinery", x::modularMachinery);
        x.section("integrateddynamics", x::integratedDynamics);
        x.section("enderio", x::enderIO);
        x.section("bonsai", x::bonsai);
        x.section("galacticraft", x::galacticraft);
        x.section("chisel", x::chisel);
        x.section("scavenge", x::scavenge);
        x.section("mobs", x::mobs);
        x.section("stages", x::stages);
        x.section("multiblocks", x::multiblocks);
        Collections.sort(x.recipes);
        Collections.sort(x.hidden);
        lines(dir, "recipes.jsonl", x.recipes);
        lines(dir, "hidden.jsonl", x.hidden);
        lines(dir, "multiblocks.json", Collections.singletonList(GSON.toJson(x.multiblocks)));
        JsonObject out = new JsonObject();
        out.add("kinds", GSON.toJsonTree(x.counts));
        out.add("errors", x.errors);
        lines(dir, "counts.json", Collections.singletonList(GSON.toJson(out)));
        return out;
    }

    private void section(String name, Section s) {
        try {
            s.run();
        } catch (Exception | LinkageError e) {
            StackTraceElement at = e.getStackTrace().length > 0 ? e.getStackTrace()[0] : null;
            String where = "";
            for (StackTraceElement t : e.getStackTrace()) {
                if (t.getClassName().contains("RecipeIndex")) { where = " line " + t.getLineNumber(); break; }
            }
            errors.addProperty(name, e + " at " + at + where);
        }
    }

    private static void lines(File dir, String name, Collection<String> lines) throws Exception {
        try (PrintWriter w = new PrintWriter(new File(dir, name), "UTF-8")) {
            for (String s : lines) w.println(s);
        }
    }

    // Reflection: most of these registries have no common interface.

    private static Object field(Object owner, String name) throws Exception {
        Class<?> c = owner instanceof Class ? (Class<?>) owner : owner.getClass();
        for (; c != null; c = c.getSuperclass()) {
            for (Field f : c.getDeclaredFields()) {
                if (f.getName().equals(name)) {
                    f.setAccessible(true);
                    return f.get(owner instanceof Class ? null : owner);
                }
            }
        }
        throw new NoSuchFieldException(owner + "." + name);
    }

    private static Object call(Object owner, String name, Object... args) throws Exception {
        for (Class<?> c = owner instanceof Class ? (Class<?>) owner : owner.getClass(); c != null; c = c.getSuperclass()) {
            for (Method m : c.getDeclaredMethods()) {
                if (!m.getName().equals(name) || m.getParameterCount() != args.length || m.isBridge()) continue;
                boolean fits = true;
                for (int i = 0; i < args.length; i++) {
                    Class<?> p = m.getParameterTypes()[i];
                    fits &= p.isPrimitive() || args[i] == null || p.isInstance(args[i]);
                }
                if (!fits) continue;
                m.setAccessible(true);
                return m.invoke(owner instanceof Class ? null : owner, args);
            }
        }
        return null;
    }

    private static List<Object> list(Object o) {
        List<Object> out = new ArrayList<>();
        if (o instanceof Iterable) for (Object x : (Iterable<?>) o) out.add(x);
        else if (o != null && o.getClass().isArray()) for (int i = 0; i < Array.getLength(o); i++) out.add(Array.get(o, i));
        return out;
    }

    // Names of items, ingredients and fluids.

    private static boolean none(ItemStack s) {
        return s == null || s.func_190926_b();
    }

    private static String plain(ItemStack s) {
        int meta = s.func_77960_j();
        return s.func_77973_b().getRegistryName() + ":" + (meta == ANY ? "*" : String.valueOf(meta));
    }

    /** mod:name:meta, with NBT only if the catalogue has several variants or the item is not in it like this. */
    private String id(ItemStack s) {
        String p = plain(s);
        Set<String> known = variants.get(p);
        String tag = s.func_77942_o() ? s.func_77978_p().toString() : "";
        if (tag.isEmpty() || tag.equals("{}") || known != null && known.size() == 1 && known.contains(tag)) return p;
        return p + tag;
    }

    private String stack(ItemStack s) {
        return Math.max(1, s.func_190916_E()) + "x " + id(s);
    }

    private static String stack(FluidStack f) {
        return f.amount + " " + f.getFluid().getName() + (f.tag == null || f.tag.func_82582_d() ? "" : f.tag);
    }

    private JsonElement any(List<ItemStack> options, int n) {
        TreeSet<String> ids = new TreeSet<>();
        for (ItemStack s : options) if (!none(s)) ids.add(id(s));
        if (ids.isEmpty()) return null;
        String ore = ids.size() > 1 ? oreByMembers.get(String.join(" ", ids)) : null;
        if (ore != null) return new JsonPrimitive(n + "x ore:" + ore);
        if (ids.size() == 1) return new JsonPrimitive(n + "x " + ids.first());
        JsonArray a = new JsonArray();
        for (String s : ids) a.add(n + "x " + s);
        return a;
    }

    private static JsonElement ore(String name, int n) {
        return new JsonPrimitive(n + "x ore:" + name);
    }

    /** One ingredient of any mod, as "Nx id", "Nx ore:name" or a list of alternatives. Null if it is empty. */
    private JsonElement ingredient(Object o) throws Exception {
        if (o == null) return null;
        if (o instanceof ItemStack) return none((ItemStack) o) ? null : new JsonPrimitive(stack((ItemStack) o));
        if (o instanceof String) return ore((String) o, 1);
        if (o instanceof IngredientStack) {
            IngredientStack i = (IngredientStack) o;
            if (i.oreName != null) return ore(i.oreName, i.inputSize);
            if (i.stackList != null) return any(i.stackList, i.inputSize);
            if (none(i.stack)) return null;
            ItemStack s = i.stack.func_77946_l();
            s.func_190920_e(Math.max(1, i.inputSize));
            return ingredient(s);
        }
        if (o instanceof IOreDictEntry) return ore(((IOreDictEntry) o).getName(), 1);
        if (o instanceof IIngredient) {
            IIngredient i = (IIngredient) o;
            Object inner = i.getInternal();
            if (inner instanceof IOreDictEntry) return ore(((IOreDictEntry) inner).getName(), i.getAmount());
            List<ItemStack> all = new ArrayList<>();
            for (Object s : list(CraftTweakerMC.getExamples(i))) all.add((ItemStack) s);
            return any(all, Math.max(1, i.getAmount()));
        }
        if (o instanceof Ingredient) {
            String name = null;
            if (call(o, "getOreName") instanceof String) name = (String) call(o, "getOreName");
            for (Class<?> c = o.getClass(); name == null && c != null; c = c.getSuperclass()) {
                for (Field f : c.getDeclaredFields()) {
                    if (!NonNullList.class.isAssignableFrom(f.getType())) continue;
                    f.setAccessible(true);
                    name = oreByList.get(f.get(o));
                }
            }
            if (name != null) return ore(name, 1);
            List<ItemStack> all = new ArrayList<>();
            for (ItemStack s : ((Ingredient) o).func_193365_a()) all.add(s);
            return any(all, 1);
        }
        if (o instanceof List) {
            String name = oreByList.get(o);
            if (name != null) return ore(name, 1);
            List<ItemStack> all = new ArrayList<>();
            int n = 1;
            for (Object s : (List<?>) o) {
                all.add((ItemStack) s);
                n = Math.max(n, ((ItemStack) s).func_190916_E());
            }
            return any(all, n);
        }
        throw new IllegalArgumentException("ingredient " + o.getClass());
    }

    // One recipe line.

    private final class Line {
        final JsonObject o = new JsonObject();
        final JsonArray chances = new JsonArray();
        boolean certain = true;

        Line(String kind) { o.addProperty("kind", kind); }

        private void push(String key, JsonElement e) {
            if (e == null) return;
            if (!o.has(key)) o.add(key, new JsonArray());
            o.getAsJsonArray(key).add(e);
        }

        Line in(Object... parts) throws Exception {
            for (Object p : parts) push("in", ingredient(p));
            return this;
        }

        Line json(String key, JsonElement e) { push(key, e); return this; }

        Line out(ItemStack s) throws Exception { return out(s, 100); }

        /** An output with its chance in percent. */
        Line out(ItemStack s, double chance) throws Exception {
            JsonElement e = ingredient(s);
            return e == null ? this : outJson(e, chance);
        }

        Line outJson(JsonElement e, double chance) {
            push("out", e);
            chances.add(Math.round(chance * 1000) / 1000.0);
            certain &= chance == 100;
            return this;
        }

        Line fluidIn(FluidStack... fs) {
            for (FluidStack f : fs) if (f != null) push("fluids_in", new JsonPrimitive(stack(f)));
            return this;
        }

        Line fluidOut(FluidStack... fs) {
            for (FluidStack f : fs) if (f != null) push("fluids_out", new JsonPrimitive(stack(f)));
            return this;
        }

        Line put(String key, Object value) {
            if (value != null) o.add(key, GSON.toJsonTree(value));
            return this;
        }

        void add() { add(recipes); }

        void add(List<String> target) {
            if (!certain) o.add("chance", chances);
            target.add(GSON.toJson(o));
            counts.merge((target == hidden ? "hidden " : "") + o.get("kind").getAsString(), 1, Integer::sum);
        }
    }

    // Names and descriptions. The server only loads part of the language files, so all of them are read from the mods.

    private final Map<String, String> lang = new HashMap<>();

    private void readLang() throws Exception {
        for (String folder : new String[] {"mods", "mods/1.12.2"}) {
            File[] jars = new File(folder).listFiles((d, n) -> n.endsWith(".jar"));
            if (jars == null) continue;
            for (File jar : jars) {
                try (ZipFile zip = new ZipFile(jar)) {
                    for (ZipEntry e : Collections.list(zip.entries())) {
                        if (!e.getName().toLowerCase().matches("assets/[^/]+/lang/en_us\\.lang")) continue;
                        BufferedReader in = new BufferedReader(new InputStreamReader(zip.getInputStream(e), StandardCharsets.UTF_8));
                        for (String line = in.readLine(); line != null; line = in.readLine()) {
                            int at = line.indexOf('=');
                            if (at > 0 && !line.startsWith("#")) lang.putIfAbsent(line.substring(0, at).trim(), line.substring(at + 1).trim());
                        }
                    }
                }
            }
        }
    }

    private String name(ItemStack s) {
        String name = s.func_82833_r();
        if (name.matches("\\S+\\.\\S+")) {
            if (lang.containsKey(name)) return lang.get(name);
            // The names of the pack's own items are in its client files, which the server pack does not have.
            if (name.contains(".contenttweaker.")) return s.func_77973_b().getRegistryName().func_110623_a();
        }
        return name;
    }

    private String tip(ItemStack s) {
        for (String suffix : new String[] {".desc", ".description", ".tooltip"}) {
            String text = lang.get(s.func_77977_a() + suffix);
            if (text != null) return text.replaceAll("\u00a7.", "");
        }
        return null;
    }

    // Items, ores and fluids.

    private List<ItemStack> catalogue() {
        List<ItemStack> all = new ArrayList<>();
        for (Item item : ForgeRegistries.ITEMS) {
            NonNullList<ItemStack> listed = NonNullList.func_191196_a();
            try {
                item.func_150895_a(CreativeTabs.field_78027_g, listed);
            } catch (RuntimeException | LinkageError e) {
                errors.addProperty("catalogue " + item.getRegistryName(), e.toString());
            }
            // Some mods do not answer for the search tab, only for their own tab.
            for (CreativeTabs tab : CreativeTabs.field_78032_a) {
                if (!listed.isEmpty() || tab == null) break;
                try {
                    item.func_150895_a(tab, listed);
                } catch (RuntimeException | LinkageError e) {
                    errors.addProperty("catalogue " + item.getRegistryName(), e.toString());
                }
            }
            if (listed.size() < 2) probe(item, listed);
            for (ItemStack s : listed) {
                if (s.func_190926_b()) continue;
                all.add(s);
                variants.computeIfAbsent(plain(s), k -> new HashSet<>())
                        .add(s.func_77942_o() ? s.func_77978_p().toString() : "");
            }
        }
        return all;
    }

    /**
     * Mods such as Immersive Engineering list their sub-items only on the client. Every metadata value with a
     * translated name of its own is a sub-item.
     */
    private void probe(Item item, List<ItemStack> listed) {
        if (listed.isEmpty()) listed.add(new ItemStack(item));
        if (!item.func_77614_k()) return;
        Set<String> names = new HashSet<>();
        for (int meta = 0; meta < 256; meta++) {
            ItemStack s = new ItemStack(item, 1, meta);
            try {
                if (names.add(s.func_77977_a()) && meta > 0 && !name(s).matches("\\S+\\.\\S+")) listed.add(s);
            } catch (RuntimeException e) {
                return; // past the last sub-item
            }
        }
    }

    private void readOres(File dir) throws Exception {
        TreeMap<String, List<String>> ores = new TreeMap<>();
        for (String name : new TreeSet<>(java.util.Arrays.asList(OreDictionary.getOreNames()))) {
            NonNullList<ItemStack> members = OreDictionary.getOres(name, false);
            if (members.isEmpty()) continue;
            oreByList.put(members, name);
            TreeSet<String> raw = new TreeSet<>();
            TreeSet<String> expanded = new TreeSet<>();
            for (ItemStack s : members) {
                raw.add(id(s));
                if (s.func_77960_j() != ANY) {
                    expanded.add(id(s));
                    continue;
                }
                NonNullList<ItemStack> subs = NonNullList.func_191196_a();
                s.func_77973_b().func_150895_a(CreativeTabs.field_78027_g, subs);
                for (ItemStack t : subs) expanded.add(id(t));
            }
            ores.put(name, new ArrayList<>(raw));
            oreByMembers.putIfAbsent(String.join(" ", raw), name);
            oreByMembers.putIfAbsent(String.join(" ", expanded), name);
        }
        List<String> out = new ArrayList<>();
        for (Map.Entry<String, List<String>> e : ores.entrySet()) {
            out.add((out.isEmpty() ? "{" : ",") + GSON.toJson(e.getKey()) + ":" + GSON.toJson(e.getValue()));
        }
        out.add("}");
        lines(dir, "ores.json", out);
        counts.put("ores", ores.size());
    }

    private void items(List<ItemStack> catalogue, File dir) throws Exception {
        TreeSet<String> out = new TreeSet<>();
        for (ItemStack s : catalogue) {
            JsonObject o = new JsonObject();
            o.addProperty("id", id(s));
            try {
                o.addProperty("name", name(s));
                if (tip(s) != null) o.addProperty("tip", tip(s));
                if (s.func_77976_d() != 64) o.addProperty("stack", s.func_77976_d());
                if (s.func_77958_k() > 0) o.addProperty("durability", s.func_77958_k());
                if (s.func_77973_b() instanceof ItemFood) {
                    ItemFood food = (ItemFood) s.func_77973_b();
                    o.addProperty("food", food.func_150905_g(s));
                    o.addProperty("saturation", Math.round(food.func_150906_h(s) * 100) / 100.0);
                }
                int burn = TileEntityFurnace.func_145952_a(s);
                if (burn > 0) o.addProperty("burn_ticks", burn);
                if (s.func_77973_b().hasContainerItem(s)) o.addProperty("leaves", id(s.func_77973_b().getContainerItem(s)));
                FluidStack f = FluidUtil.getFluidContained(s);
                if (f != null) o.addProperty("holds", stack(f));
                double rads = nc.radiation.RadiationHelper.getRadiationFromStack(s, 1);
                if (rads > 0) o.addProperty("rads", rads);
                String stage = net.darkhax.itemstages.ItemStages.getStage(s);
                if (stage != null) o.addProperty("stage", stage);
            } catch (RuntimeException | LinkageError e) {
                errors.addProperty("item " + plain(s), e.toString());
            }
            out.add(GSON.toJson(o));
        }
        lines(dir, "items.jsonl", out);
        counts.put("items", out.size());
    }

    private void fluids(File dir) throws Exception {
        TreeSet<String> out = new TreeSet<>();
        for (Fluid f : FluidRegistry.getRegisteredFluids().values()) {
            JsonObject o = new JsonObject();
            o.addProperty("id", f.getName());
            o.addProperty("name", f.getLocalizedName(new FluidStack(f, 1000)));
            o.addProperty("kelvin", f.getTemperature());
            if (f.isGaseous()) o.addProperty("gas", true);
            if (f.getBlock() != null) o.addProperty("block", String.valueOf(f.getBlock().getRegistryName()));
            double rads = nc.radiation.RadiationHelper.getRadiationFromFluid(new FluidStack(f, 1000), 1);
            if (rads > 0) o.addProperty("rads_per_bucket", rads);
            out.add(GSON.toJson(o));
        }
        lines(dir, "fluids.jsonl", out);
        counts.put("fluids", out.size());
    }

    // Crafting table and furnace.

    /** Inputs as a list of distinct ingredients, plus a grid of 1-based indexes into it (0 is empty). */
    private void grid(Line line, List<?> parts, int width) throws Exception {
        List<JsonElement> distinct = new ArrayList<>();
        List<Integer> times = new ArrayList<>();
        JsonArray grid = new JsonArray();
        JsonArray row = new JsonArray();
        for (int i = 0; i < parts.size(); i++) {
            JsonElement e = ingredient(parts.get(i));
            int at = e == null ? -1 : distinct.indexOf(e);
            if (e != null && at < 0) {
                at = distinct.size();
                distinct.add(e);
                times.add(0);
            }
            if (e != null) times.set(at, times.get(at) + 1);
            row.add(at + 1);
            if (width > 0 && (i + 1) % width == 0) {
                grid.add(row);
                row = new JsonArray();
            }
        }
        for (int i = 0; i < distinct.size(); i++) line.json("in", times(distinct.get(i), times.get(i)));
        if (width > 0) line.o.add("grid", grid);
    }

    private static JsonElement times(JsonElement e, int n) {
        if (n == 1) return e;
        if (e.isJsonArray()) {
            JsonArray a = new JsonArray();
            for (JsonElement x : e.getAsJsonArray()) a.add(times(x, n));
            return a;
        }
        String[] parts = e.getAsString().split("x ", 2);
        return new JsonPrimitive(Integer.parseInt(parts[0]) * n + "x " + parts[1]);
    }

    /** The ingredients of a crafting recipe. Some Galacticraft classes keep them only in fields. */
    private static List<?> parts(IRecipe r) throws Exception {
        if (!r.func_192400_c().isEmpty()) return r.func_192400_c();
        for (String name : new String[] {"recipeItems", "input"}) {
            try {
                return list(field(r, name));
            } catch (NoSuchFieldException e) {
                // not this kind of recipe
            }
        }
        return Collections.emptyList();
    }

    private static int width(IRecipe r) throws Exception {
        if (r instanceof IShapedRecipe) return ((IShapedRecipe) r).getRecipeWidth();
        try {
            return (Integer) field(r, "recipeWidth");
        } catch (NoSuchFieldException e) {
            return 0;
        }
    }

    private void crafting() throws Exception {
        for (IRecipe r : ForgeRegistries.RECIPES) {
            try {
                craft(r);
            } catch (RuntimeException e) {
                errors.addProperty("recipe " + r.getRegistryName(), e.toString());
            }
        }
    }

    private void craft(IRecipe r) throws Exception {
        String stage = null;
        IRecipe inner = r;
        if (r instanceof com.blamejared.recipestages.recipes.RecipeStage) {
            stage = ((com.blamejared.recipestages.recipes.RecipeStage) r).getTier();
            inner = ((com.blamejared.recipestages.recipes.RecipeStage) r).getRecipe();
        }
        List<?> parts = parts(inner);
        for (Object part : parts) {
            if (part instanceof Ingredient && part != Ingredient.field_193370_a && ingredient(part) == null) {
                errors.addProperty("cannot be crafted, an input matches no item: " + r.getRegistryName(), stack(inner.func_77571_b()));
                return;
            }
        }
        boolean special = parts.isEmpty() || none(inner.func_77571_b());
        boolean shaped = width(inner) > 0;
        Line line = new Line(special ? "crafting_special" : shaped ? "crafting" : "crafting_shapeless");
        grid(line, parts, width(inner));
        line.out(inner.func_77571_b());
        if (special || inner.func_192399_d()) line.put("note", "special: " + inner.getClass().getSimpleName() + " " + r.getRegistryName());
        line.put("stage", stage).add();
    }

    private void furnace() throws Exception {
        FurnaceRecipes f = FurnaceRecipes.func_77602_a();
        for (Map.Entry<ItemStack, ItemStack> e : f.func_77599_b().entrySet()) {
            Line line = new Line("furnace").in(e.getKey()).out(e.getValue()).put("ticks", 200);
            // Several mods register the same result with their own value; which one counts changes with every start.
            java.util.TreeSet<Float> xp = new java.util.TreeSet<>();
            for (Map.Entry<?, ?> x : ((Map<?, ?>) field(f, "field_77605_c")).entrySet()) {
                ItemStack out = (ItemStack) x.getKey();
                boolean same = out.func_77973_b() == e.getValue().func_77973_b()
                    && (out.func_77960_j() == 32767 || out.func_77960_j() == e.getValue().func_77960_j());
                if (same && (Float) x.getValue() > 0) xp.add((Float) x.getValue());
            }
            if (xp.size() == 1) line.put("xp", xp.first());
            if (xp.size() > 1) line.put("xp", xp);
            line.add();
        }
    }

    /** An empty bucket on a source block, or a bucket filled from a tank. */
    private void buckets() throws Exception {
        for (Fluid f : FluidRegistry.getRegisteredFluids().values()) {
            ItemStack full = FluidUtil.getFilledBucket(new FluidStack(f, 1000));
            if (none(full)) continue;
            new Line("bucket").in(new ItemStack(Items.field_151133_ar)).json("fluids_in", new JsonPrimitive("1000 " + f.getName())).out(full).add();
        }
    }

    // Thermal Expansion.

    private static final String TE = "cofh.thermalexpansion.util.managers.";

    /** The ore name that a Thermal machine accepts instead of the exact item, as its own lookup sees it. */
    private JsonElement thermalInput(Class<?> manager, ItemStack s) throws Exception {
        if (none(s)) return null;
        Object key = call(manager, "convertInput", s);
        if (key != null && (Integer) field(key, "oreID") >= 0) {
            return ore(OreDictionary.getOreName((Integer) field(key, "oreID")), s.func_190916_E());
        }
        return ingredient(s);
    }

    private void thermalList(String kind, String manager, String listMethod, Object... args) throws Exception {
        Class<?> m = Class.forName(TE + manager);
        for (Object r : list(call(m, listMethod, args))) {
            Line line = new Line(kind);
            for (String g : new String[] {"getInput", "getPrimaryInput", "getSecondaryInput"}) {
                Object v = call(r, g);
                if (v instanceof ItemStack) line.json("in", thermalInput(m, (ItemStack) v));
                if (v instanceof FluidStack) line.fluidIn((FluidStack) v);
            }
            for (String g : new String[] {"getInputFluid", "getInputHot", "getInputCold"}) line.fluidIn((FluidStack) call(r, g));
            if (kind.startsWith("te_extruder")) line.put("note", "a fluid with amount 0 must be in the tank but is not used up");
            Object fluid = call(r, "getFluid");
            boolean fill = kind.equals("te_transposer_fill");
            if (fluid != null) { if (fill) line.fluidIn((FluidStack) fluid); else line.fluidOut((FluidStack) fluid); }
            Object chance = call(r, "getChance");
            for (String g : new String[] {"getOutput", "getPrimaryOutput"}) {
                Object v = call(r, g);
                if (v instanceof FluidStack) line.fluidOut((FluidStack) v);
                if (v instanceof ItemStack) line.out((ItemStack) v, chance instanceof Integer && (Integer) chance > 0 ? (Integer) chance : 100);
                if (v instanceof List) {
                    for (int i = 0; i < ((List<?>) v).size(); i++) {
                        line.out((ItemStack) ((List<?>) v).get(i), (Integer) ((List<?>) chance).get(i));
                    }
                }
            }
            ItemStack second = (ItemStack) call(r, "getSecondaryOutput");
            if (!none(second)) line.out(second, (Integer) call(r, "getSecondaryOutputChance"));
            line.fluidOut((FluidStack) call(r, "getOutputFluid"));
            ItemStack item = (ItemStack) call(r, "getOutputItem");
            if (!none(item)) line.out(item, (Integer) chance);
            Object water = call(r, "getWater");
            if (water != null) line.fluidIn(new FluidStack(FluidRegistry.WATER, (Integer) water));
            Object xp = call(r, "getExperience");
            if (xp != null) line.put("note", "also uses " + xp + " mB of liquid experience");
            Object type = call(r, "getType");
            if (type != null && !type.toString().equals("STANDARD")) line.put("type", type.toString().toLowerCase());
            line.put("energy", call(r, "getEnergy")).add();
        }
    }

    private void thermal() throws Exception {
        thermalList("te_furnace", "machine.FurnaceManager", "getRecipeList", false);
        thermalList("te_furnace_pyrolysis", "machine.FurnaceManager", "getRecipeList", true);
        thermalList("te_pulverizer", "machine.PulverizerManager", "getRecipeList");
        thermalList("te_sawmill", "machine.SawmillManager", "getRecipeList");
        thermalList("te_smelter", "machine.SmelterManager", "getRecipeList");
        thermalList("te_insolator", "machine.InsolatorManager", "getRecipeList");
        Class<?> mode = Class.forName(TE + "machine.CompactorManager$Mode");
        for (Object m : mode.getEnumConstants()) {
            thermalList("te_compactor_" + m.toString().toLowerCase(), "machine.CompactorManager", "getRecipeList", m);
        }
        thermalList("te_crucible", "machine.CrucibleManager", "getRecipeList");
        thermalList("te_refinery", "machine.RefineryManager", "getRecipeList");
        thermalList("te_refinery_potion", "machine.RefineryManager", "getRecipeListPotion");
        thermalList("te_transposer_fill", "machine.TransposerManager", "getFillRecipeList");
        thermalList("te_transposer_extract", "machine.TransposerManager", "getExtractRecipeList");
        thermalList("te_charger", "machine.ChargerManager", "getRecipeList");
        thermalList("te_centrifuge", "machine.CentrifugeManager", "getRecipeList");
        thermalList("te_centrifuge_mobs", "machine.CentrifugeManager", "getRecipeListMobs");
        thermalList("te_brewer", "machine.BrewerManager", "getRecipeList");
        thermalList("te_enchanter", "machine.EnchanterManager", "getRecipeList");
        thermalList("te_precipitator", "machine.PrecipitatorManager", "getRecipeList");
        thermalList("te_extruder_igneous", "machine.ExtruderManager", "getRecipeList", false);
        thermalList("te_extruder_sedimentary", "machine.ExtruderManager", "getRecipeList", true);
        thermalList("te_factorizer_combine", "device.FactorizerManager", "getRecipeList", false);
        thermalList("te_factorizer_split", "device.FactorizerManager", "getRecipeList", true);
    }

    private void thermalFuels() throws Exception {
        String[][] items = {{"steam", "SteamManager", "getFuels", "getFuelEnergy"},
                {"enervation", "EnervationManager", "getFuels", "getFuelEnergy"},
                {"numismatic", "NumismaticManager", "getFuels", "getFuelEnergy"},
                {"numismatic_gem", "NumismaticManager", "getGemFuels", "getGemFuelEnergy"},
                {"gourmand", "GourmandManager", "getFuels", "getFuelEnergy"}};
        for (String[] f : items) {
            Class<?> m = Class.forName(TE + "dynamo." + f[1]);
            for (Object key : list(call(m, f[2]))) {
                ItemStack s = (ItemStack) call(key, "toItemStack");
                int ore = (Integer) field(key, "oreID");
                JsonElement e = ore >= 0 ? ore(OreDictionary.getOreName(ore), 1) : ingredient(s);
                new Line("te_dynamo_" + f[0]).json("in", e).put("energy_out", call(m, f[3], s)).add();
            }
        }
        for (String[] f : new String[][] {{"compression", "CompressionManager"}, {"magmatic", "MagmaticManager"}}) {
            Class<?> m = Class.forName(TE + "dynamo." + f[1]);
            for (Object name : list(call(m, "getFuels"))) {
                FluidStack s = FluidRegistry.getFluidStack((String) name, 1000);
                if (s != null) new Line("te_dynamo_" + f[0]).fluidIn(s).put("energy_out", call(m, "getFuelEnergy", s)).add();
            }
        }
        Class<?> reactant = Class.forName(TE + "dynamo.ReactantManager");
        for (Object r : list(call(reactant, "getReactionList"))) {
            new Line("te_dynamo_reactant").in(call(r, "getReactant"))
                    .fluidIn(new FluidStack((Fluid) call(r, "getFluid"), 1000)).put("energy_out", call(r, "getEnergy"))
                    .put("note", "one item reacts with 1000 mB").add();
        }
        Class<?> coolant = Class.forName(TE + "device.CoolantManager");
        for (Object name : list(call(coolant, "getCoolantFluids"))) {
            FluidStack s = FluidRegistry.getFluidStack((String) name, 1000);
            if (s != null) new Line("te_coolant").fluidIn(s).put("energy_out", call(coolant, "getCoolantRF", s))
                    .put("factor", call(coolant, "getCoolantFactor", s)).add();
        }
        Class<?> tapper = Class.forName(TE + "device.TapperManager");
        for (Map.Entry<?, ?> e : ((Map<?, ?>) field(tapper, "itemMap")).entrySet()) {
            ItemStack s = new ItemStack((Item) field(e.getKey(), "item"), 1, (Integer) field(e.getKey(), "metadata"));
            new Line("te_tapper").in(s).fluidOut((FluidStack) e.getValue())
                    .put("note", "Arboreal Extractor on a tree with this log").add();
        }
        Class<?> fisher = Class.forName(TE + "device.FisherManager");
        List<Object> fish = list(field(fisher, "fishList"));
        List<Object> weights = list(field(fisher, "weightList"));
        for (int i = 0; i < fish.size(); i++) {
            new Line("te_fisher").out((ItemStack) fish.get(i)).put("weight", weights.get(i)).add();
        }
    }

    // Immersive Engineering and Immersive Petroleum.

    private Line multi(String kind, MultiblockRecipe r) throws Exception {
        Line line = new Line(kind);
        for (IngredientStack i : list(r.getItemInputs()).toArray(new IngredientStack[0])) line.in(i);
        for (Object f : list(r.getFluidInputs())) line.fluidIn((FluidStack) f);
        for (Object s : list(r.getItemOutputs())) line.out((ItemStack) s);
        for (Object f : list(r.getFluidOutputs())) line.fluidOut((FluidStack) f);
        if (r.getTotalProcessTime() == 0) return line;
        return line.put("energy", r.getTotalProcessEnergy()).put("ticks", r.getTotalProcessTime());
    }

    private void immersive() throws Exception {
        for (AlloyRecipe r : AlloyRecipe.recipeList) {
            new Line("ie_alloy_kiln").in(r.input0, r.input1).out(r.output).put("ticks", r.time).add();
        }
        for (ArcFurnaceRecipe r : ArcFurnaceRecipe.recipeList) {
            Line line = new Line("ie_arc_furnace").in(r.input).in((Object[]) r.additives).out(r.output).out(r.slag)
                    .put("energy", r.getTotalProcessEnergy()).put("ticks", r.getTotalProcessTime());
            line.put("type", r.specialRecipeType).add();
        }
        for (BlastFurnaceRecipe r : BlastFurnaceRecipe.recipeList) {
            new Line("ie_blast_furnace").in(r.input).out(r.output).out(r.slag).put("ticks", r.time).add();
        }
        for (BlastFurnaceRecipe.BlastFurnaceFuel r : BlastFurnaceRecipe.blastFuels) {
            new Line("ie_blast_fuel").in(r.input).put("ticks", r.burnTime).add();
        }
        for (CokeOvenRecipe r : CokeOvenRecipe.recipeList) {
            new Line("ie_coke_oven").in(r.input).out(r.output).put("ticks", r.time)
                    .fluidOut(FluidRegistry.getFluidStack("creosote", r.creosoteOutput)).add();
        }
        for (BlueprintCraftingRecipe r : BlueprintCraftingRecipe.recipeList.values()) {
            new Line("ie_blueprint").in((Object[]) r.inputs).out(r.output).put("type", r.blueprintCategory)
                    .put("note", "Engineer's Workbench with blueprint \"" + r.blueprintCategory + "\"").add();
        }
        for (BottlingMachineRecipe r : BottlingMachineRecipe.recipeList) multi("ie_bottling", r).add();
        for (CrusherRecipe r : CrusherRecipe.recipeList) {
            Line line = new Line("ie_crusher").in(r.input).out(r.output);
            for (int i = 0; r.secondaryOutput != null && i < r.secondaryOutput.length; i++) {
                line.out(r.secondaryOutput[i], r.secondaryChance[i] * 100);
            }
            line.put("energy", r.getTotalProcessEnergy()).put("ticks", r.getTotalProcessTime()).add();
        }
        for (FermenterRecipe r : FermenterRecipe.recipeList) multi("ie_fermenter", r).add();
        for (SqueezerRecipe r : SqueezerRecipe.recipeList) multi("ie_squeezer", r).add();
        for (Map.Entry<ComparableItemStack, MetalPressRecipe> e : MetalPressRecipe.recipeList.entries()) {
            Line line = multi("ie_metal_press", e.getValue()).put("mold", id(e.getKey().stack));
            if (e.getValue().input == null || ingredient(e.getValue().input) == null) {
                line.put("note", "runs the 2x2 or 3x3 crafting recipe of a single item, or unpacks a block, as the mold says");
            }
            line.add();
        }
        for (MixerRecipe r : MixerRecipe.recipeList) multi("ie_mixer", r).add();
        for (RefineryRecipe r : RefineryRecipe.recipeList) multi("ie_refinery", r).add();
    }

    private void immersiveOther() throws Exception {
        for (Map.Entry<String, Integer> e : DieselHandler.getFuelValues().entrySet()) {
            FluidStack f = FluidRegistry.getFluidStack(e.getKey(), 1000);
            if (f != null) new Line("ie_diesel_generator").fluidIn(f).put("ticks", e.getValue()).add();
        }
        for (Map.Entry<IngredientStack, Integer> e : ThermoelectricHandler.temperatureMap.entrySet()) {
            new Line("ie_thermoelectric").in(e.getKey()).put("kelvin", e.getValue()).add();
        }
        Map<?, ?> soils = (Map<?, ?>) field(BelljarHandler.class, "seedSoilMap");
        Map<?, ?> outputs = (Map<?, ?>) field(BelljarHandler.class, "seedOutputMap");
        for (Map.Entry<?, ?> e : outputs.entrySet()) {
            Line line = new Line("ie_garden_cloche").in(field(e.getKey(), "stack"));
            for (Object s : list(e.getValue())) line.out((ItemStack) s);
            Object soil = soils.get(e.getKey());
            if (soil != null) line.json("soil", ingredient(soil));
            line.put("note", "the seed is not consumed; needs water and power").add();
        }
    }

    private void petroleum() throws Exception {
        for (DistillationRecipe r : DistillationRecipe.recipeList) {
            Line line = new Line("ip_distillation").fluidIn(r.input).fluidOut(r.fluidOutput);
            for (int i = 0; i < r.itemOutput.length; i++) line.out(r.itemOutput[i], r.chances[i] * 100);
            line.put("energy", r.getTotalProcessEnergy()).put("ticks", r.getTotalProcessTime()).add();
        }
        for (Map.Entry<PumpjackHandler.ReservoirType, Integer> e : PumpjackHandler.reservoirList.entrySet()) {
            PumpjackHandler.ReservoirType r = e.getKey();
            new Line("ip_reservoir").fluidOut(FluidRegistry.getFluidStack(r.fluid, 1000)).put("weight", e.getValue())
                    .put("mb_min", r.minSize).put("mb_max", r.maxSize).put("mb_per_tick_when_empty", r.replenishRate)
                    .put("dimensions", r.dimensionWhitelist).put("not_dimensions", r.dimensionBlacklist).add();
        }
    }

    // NuclearCraft.

    private void nuclearcraft() throws Exception {
        List<String> processors = java.util.Arrays.asList("manufactory", "isotope_separator", "decay_hastener",
                "fuel_reprocessor", "alloy_furnace", "infuser", "melter", "supercooler", "electrolyser", "irradiator",
                "ingot_former", "pressurizer", "chemical_reactor", "salt_mixer", "crystallizer", "dissolver",
                "extractor", "centrifuge", "rock_crusher");
        int[] times = (int[]) field(Class.forName("nc.config.NCConfig"), "processor_time");
        int[] powers = (int[]) field(Class.forName("nc.config.NCConfig"), "processor_power");
        for (Field f : nc.recipe.NCRecipes.class.getFields()) {
            Object handler = f.get(null);
            if (!(handler instanceof nc.recipe.ProcessorRecipeHandler)) continue;
            int index = processors.indexOf(f.getName());
            for (nc.recipe.ProcessorRecipe r : ((nc.recipe.ProcessorRecipeHandler) handler).getRecipeList()) {
                Line line = new Line("nc_" + f.getName());
                for (Object i : r.itemIngredients()) line.json("in", ncItem(i));
                for (Object i : r.fluidIngredients()) ncFluid(line, "fluids_in", i);
                for (Object i : r.itemProducts()) {
                    JsonElement e = ncItem(i);
                    boolean chance = i instanceof nc.recipe.ingredient.ChanceItemIngredient;
                    if (e != null) line.outJson(e, chance ? ((nc.recipe.ingredient.ChanceItemIngredient) i).chancePercent : 100);
                }
                for (Object i : r.fluidProducts()) ncFluid(line, "fluids_out", i);
                if (index >= 0) {
                    double ticks = r.getBaseProcessTime(times[index]);
                    double power = r.getBaseProcessPower(powers[index]);
                    line.put("ticks", ticks).put("rf_per_tick", power).put("energy", Math.round(ticks * power));
                    if (r.getBaseProcessRadiation() > 0) line.put("rads", r.getBaseProcessRadiation());
                } else {
                    String type = f.getName();
                    if (type.equals("fission")) {
                        line.put("ticks", r.getFissionFuelTime()).put("base_rf_per_tick", r.getFissionFuelPower())
                                .put("base_heat", r.getFissionFuelHeat()).put("rads", r.getFissionFuelRadiation());
                    } else if (type.equals("fusion")) {
                        line.put("ticks", r.getFusionComboTime()).put("base_rf_per_tick", r.getFusionComboPower())
                                .put("heat_variable", r.getFusionComboHeatVariable());
                    } else if (type.equals("decay_generator")) {
                        line.put("ticks", r.getDecayLifetime()).put("rf_per_tick", r.getDecayPower());
                    } else if (type.equals("active_cooler")) {
                        line.put("fission_cooling", r.getActiveFissionCoolingRate())
                                .put("fusion_cooling", r.getActiveFusionCoolingRate());
                    } else {
                        line.put("values", String.valueOf(r.extras()));
                    }
                }
                line.add();
            }
        }
    }

    private JsonElement ncItem(Object i) throws Exception {
        if (i instanceof nc.recipe.ingredient.ChanceItemIngredient) i = ((nc.recipe.ingredient.ChanceItemIngredient) i).ingredient;
        if (i instanceof nc.recipe.ingredient.OreIngredient) {
            return ore(((nc.recipe.ingredient.OreIngredient) i).oreName, ((nc.recipe.ingredient.OreIngredient) i).stackSize);
        }
        return ingredient(((nc.recipe.ingredient.IItemIngredient) i).getInputStackList());
    }

    private void ncFluid(Line line, String key, Object i) {
        TreeSet<String> names = new TreeSet<>();
        for (FluidStack f : ((nc.recipe.ingredient.IFluidIngredient) i).getInputStackList()) if (f != null) names.add(stack(f));
        if (names.size() == 1) line.json(key, new JsonPrimitive(names.first()));
        else if (!names.isEmpty()) line.json(key, GSON.toJsonTree(names));
    }

    // Ex Nihilo Creatio.

    private void exNihilo() throws Exception {
        Class<?> m = Class.forName("exnihilocreatio.registries.manager.ExNihiloRegistryManager");
        String[] meshes = {"none", "string", "flint", "iron", "diamond"};
        for (Map.Entry<?, ?> e : registry(m, "SIEVE_REGISTRY").entrySet()) {
            // One line per mesh. The same drop can be listed more than once: each entry is its own roll.
            TreeMap<Integer, Line> byMesh = new TreeMap<>();
            for (Object drop : list(e.getValue())) {
                int mesh = (Integer) call(drop, "getMeshLevel");
                Line line = byMesh.get(mesh);
                if (line == null) {
                    line = new Line("sieve").in(e.getKey()).put("mesh", mesh < meshes.length ? meshes[mesh] : String.valueOf(mesh));
                    byMesh.put(mesh, line);
                }
                line.out((ItemStack) call(call(drop, "getDrop"), "getItemStack"), (Float) call(drop, "getChance") * 100);
            }
            for (Line line : byMesh.values()) line.add();
        }
        for (Map.Entry<?, ?> e : registry(m, "HAMMER_REGISTRY").entrySet()) {
            if (list(e.getValue()).isEmpty()) continue;
            Line line = new Line("hammer").in(e.getKey());
            int level = 0;
            for (Object r : list(e.getValue())) {
                line.out((ItemStack) call(r, "getStack"), (Float) call(r, "getChance") * 100);
                level = Math.max(level, (Integer) call(r, "getMiningLevel"));
            }
            if (level > 0) line.put("note", "hammer of mining level " + level + " or better for all drops");
            line.add();
        }
        for (Map.Entry<?, ?> e : registry(m, "CROOK_REGISTRY").entrySet()) {
            Line line = new Line("crook").in(e.getKey());
            for (Object r : list(e.getValue())) line.out((ItemStack) call(r, "getStack"), (Float) call(r, "getChance") * 100);
            line.add();
        }
        for (Map.Entry<?, ?> e : registry(m, "HEAT_REGISTRY").entrySet()) {
            new Line("crucible_heat").json("in", block(e.getKey())).put("heat", e.getValue()).add();
        }
        for (String type : new String[] {"stone", "wood"}) {
            for (Map.Entry<?, ?> e : registry(m, "CRUCIBLE_" + type.toUpperCase() + "_REGISTRY").entrySet()) {
                FluidStack f = FluidRegistry.getFluidStack((String) call(e.getValue(), "getFluid"), (Integer) call(e.getValue(), "getAmount"));
                if (f != null) new Line("crucible_" + type).in(e.getKey()).fluidOut(f).add();
            }
        }
        Set<Object> composted = new HashSet<>();
        for (String name : new String[] {"registry", "oreRegistry"}) {
            for (Map.Entry<?, ?> e : ((Map<?, ?>) field(field(m, "COMPOST_REGISTRY"), name)).entrySet()) {
                if (!composted.add(e.getKey())) continue;
                Line line = new Line("barrel_compost").in(e.getKey());
                line.outJson(block(call(e.getValue(), "getCompostBlock")), 100);
                line.put("fill", call(e.getValue(), "getValue")).put("note", "items needed = 1 / fill").add();
            }
        }
        for (Object r : list(field(field(m, "FLUID_ON_TOP_REGISTRY"), "registry"))) {
            new Line("barrel_fluid_on_top").json("fluids_in", new JsonPrimitive("1000 " + call(r, "getFluidInBarrel")))
                    .outJson(block(call(r, "getResult")), 100)
                    .put("note", "with a " + call(r, "getFluidOnTop") + " block above the barrel").add();
        }
        for (Object r : flat(field(field(m, "FLUID_TRANSFORM_REGISTRY"), "registry"))) {
            Line line = new Line("barrel_fluid_transform").json("fluids_in", new JsonPrimitive("1000 " + call(r, "getInputFluid")))
                    .json("fluids_out", new JsonPrimitive("1000 " + call(r, "getOutputFluid"))).put("ticks", call(r, "getDuration"));
            for (Object b : list(call(r, "getTransformingBlocks"))) line.json("blocks_below", block(b));
            line.add();
        }
        for (Object r : flat(field(field(m, "FLUID_BLOCK_TRANSFORMER_REGISTRY"), "registry"))) {
            Line line = new Line("barrel_fluid_item").json("fluids_in", new JsonPrimitive("1000 " + call(r, "getFluidName")))
                    .in(call(r, "getInput")).outJson(block(call(r, "getOutput")), 100);
            Object spawn = call(r, "getToSpawn");
            if (spawn != null && call(spawn, "getName") != null) line.put("note", "spawns " + call(r, "getSpawnCount") + " " + call(spawn, "getName"));
            line.add();
        }
        for (Object r : flat(field(field(m, "FLUID_ITEM_FLUID_REGISTRY"), "registry"))) {
            new Line("barrel_fluid_item_fluid").json("fluids_in", new JsonPrimitive("1000 " + call(r, "getInputFluid")))
                    .in(call(call(r, "getReactant"), "getItemStack"))
                    .json("fluids_out", new JsonPrimitive("1000 " + call(r, "getOutput"))).add();
        }
        for (Object r : flat(field(field(m, "MILK_ENTITY_REGISTRY"), "registry"))) {
            new Line("barrel_milk").json("fluids_out", new JsonPrimitive(call(r, "getAmount") + " " + call(r, "getResult")))
                    .put("ticks", call(r, "getCoolDown")).put("note", call(r, "getEntityOnTop") + " standing on a barrel").add();
        }
    }

    private static Map<?, ?> registry(Class<?> manager, String name) throws Exception {
        return (Map<?, ?>) field(field(manager, name), "registry");
    }

    private static List<Object> flat(Object registry) {
        if (!(registry instanceof Map)) return list(registry);
        List<Object> out = new ArrayList<>();
        for (Object v : ((Map<?, ?>) registry).values()) {
            if (v instanceof Iterable) out.addAll(list(v)); else out.add(v);
        }
        return out;
    }

    /** An Ex Nihilo block or item reference. Blocks without an item keep the block name. */
    private JsonElement block(Object info) throws Exception {
        ItemStack s = (ItemStack) call(info, "getItemStack");
        if (!none(s) && !s.func_190926_b()) return ingredient(s);
        IBlockState state = (IBlockState) call(info, "getBlockState");
        return state == null ? null : new JsonPrimitive("1x block:" + state.func_177230_c().getRegistryName());
    }

    // In World Crafting, Compact Machines, Modular Machinery.

    private void inWorld() throws Exception {
        String p = "xt9.inworldcrafting.common.recipe.";
        for (Object r : list(field(Class.forName(p + "FluidToItemRecipe"), "recipes"))) {
            boolean consume = (Boolean) field(r, "consume");
            new Line("inworld_fluid_to_item").in(list(call(r, "getInputs")).toArray())
                    .json("fluids_in", new JsonPrimitive("1000 " + call(r, "getInputFluid"))).out((ItemStack) call(r, "getOutputStack"))
                    .put("note", "drop the items into a source block; the fluid is " + (consume ? "" : "not ") + "consumed").add();
        }
        for (Object r : list(field(Class.forName(p + "FluidToFluidRecipe"), "recipes"))) {
            boolean consume = (Boolean) field(r, "consume");
            new Line("inworld_fluid_to_fluid").in(list(call(r, "getInputs")).toArray())
                    .json("fluids_in", new JsonPrimitive("1000 " + call(r, "getInputFluid")))
                    .json("fluids_out", new JsonPrimitive("1000 " + call(r, "getOutputFluid")))
                    .put("note", "drop the items into a source block; the items are " + (consume ? "" : "not ") + "consumed").add();
        }
        for (Object r : list(field(Class.forName(p + "ExplodeItemRecipe"), "recipes"))) {
            JsonElement in = times(ingredient(call(r, "getInputs")), 1);
            new Line("inworld_explode_item").json("in", in).out((ItemStack) call(r, "getOutputStack"), (Integer) call(r, "getSurviveChance"))
                    .put("amount", call(r, "getInputAmount")).put("note", "items on the ground, hit by an explosion").add();
        }
        for (Object r : list(field(Class.forName(p + "ExplodeBlockRecipe"), "recipes"))) {
            new Line("inworld_explode_block").in(call(r, "getInputStack"))
                    .out((ItemStack) call(r, "getOutputStack"), (Integer) call(r, "getItemSpawnChance"))
                    .put("note", "placed block, hit by an explosion").add();
        }
        for (Object r : list(field(Class.forName(p + "BurnItemRecipe"), "recipes"))) {
            new Line("inworld_burn").in(call(r, "getInputs")).out((ItemStack) call(r, "getOutputStack"))
                    .put("amount", call(r, "getInputAmount")).put("ticks", call(r, "getTicks"))
                    .put("note", "items on the ground in a fire block").add();
        }
    }

    /** Layers from bottom to top; each layer has rows by z, each row one letter per x. "." is empty. */
    private static JsonObject layout(Map<BlockPos, JsonElement> cells) {
        int[] lo = {99, 99, 99};
        int[] hi = {-99, -99, -99};
        for (BlockPos p : cells.keySet()) {
            int[] at = {p.func_177958_n(), p.func_177956_o(), p.func_177952_p()};
            for (int i = 0; i < 3; i++) {
                lo[i] = Math.min(lo[i], at[i]);
                hi[i] = Math.max(hi[i], at[i]);
            }
        }
        Map<JsonElement, Character> letters = new HashMap<>();
        TreeMap<String, JsonElement> key = new TreeMap<>();
        JsonArray layers = new JsonArray();
        for (int y = lo[1]; y <= hi[1]; y++) {
            JsonArray rows = new JsonArray();
            for (int z = lo[2]; z <= hi[2]; z++) {
                StringBuilder row = new StringBuilder();
                for (int x = lo[0]; x <= hi[0]; x++) {
                    JsonElement cell = cells.get(new BlockPos(x, y, z));
                    if (cell == null) {
                        row.append('.');
                        continue;
                    }
                    Character c = letters.get(cell);
                    if (c == null) {
                        int n = letters.size();
                        c = (char) (n < 26 ? 'A' + n : 'a' + n - 26);
                        letters.put(cell, c);
                        key.put(c.toString(), cell);
                    }
                    row.append(c.charValue());
                }
                rows.add(row.toString());
            }
            layers.add(rows);
        }
        JsonObject o = new JsonObject();
        o.add("layers", layers);
        o.add("key", GSON.toJsonTree(key));
        return o;
    }

    private void compactMachines() throws Exception {
        Class<?> all = Class.forName("org.dave.compactmachines3.miniaturization.MultiblockRecipes");
        for (Object r : list(call(all, "getRecipes"))) {
            Map<BlockPos, JsonElement> cells = new HashMap<>();
            List<Object> required = list(call(r, "getRequiredItemStacks"));
            Map<?, ?> states = (Map<?, ?>) field(r, "reference");
            Map<?, ?> ignore = (Map<?, ?>) field(r, "referenceIgnoresMeta");
            // The mod lists the used cells in the same order as it walks its map.
            Object[][][] map = (Object[][][]) field(r, "map");
            List<Object> positions = list(field(r, "mapAsBlockPos"));
            int next = 0;
            for (Object[][] plane : map) for (Object[] row : plane) for (Object ref : row) {
                if (ref == null || ref.equals("_")) continue;
                IBlockState state = (IBlockState) states.get(ref);
                String name = state.func_177230_c().getRegistryName() + ":"
                        + (Boolean.TRUE.equals(ignore.get(ref)) ? "*" : String.valueOf(state.func_177230_c().func_176201_c(state)));
                cells.put((BlockPos) positions.get(next++), new JsonPrimitive(name));
            }
            if (next != positions.size()) errors.addProperty("layout " + call(r, "getName"), next + " of " + positions.size());
            Line line = new Line("miniaturization");
            for (Object s : required) line.in(s);
            line.out((ItemStack) call(r, "getTargetStack")).put("catalyst", id((ItemStack) call(r, "getCatalystStack")))
                    .put("ticks", call(r, "getTicks")).put("name", call(r, "getName")).put("size", call(r, "getDimensionsString"));
            line.o.add("layout", layout(cells));
            line.add();
        }
    }

    private static JsonElement parse(File f) throws Exception {
        JsonReader r = new JsonReader(new StringReader(new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8)));
        r.setLenient(true);
        return new JsonParser().parse(r);
    }

    private static List<File> files(File dir) {
        List<File> out = new ArrayList<>();
        File[] found = dir.listFiles();
        if (found != null) for (File f : found) {
            if (f.isDirectory()) out.addAll(files(f));
            else if (f.getName().endsWith(".json")) out.add(f);
        }
        Collections.sort(out);
        return out;
    }

    /** "mod:name@meta" or "ore:name" of the Modular Machinery files. */
    private static String at(String s) {
        return s.startsWith("ore:") ? s : s.contains("@") ? s.replace('@', ':') : s + ":*";
    }

    private static int number(JsonObject o, String key, int otherwise) {
        return o.has(key) ? o.get(key).getAsInt() : otherwise;
    }

    /** From the config files, but only what the running registry loaded. */
    private void modularMachinery() throws Exception {
        Object registry = call(Class.forName("hellfirepvp.modularmachinery.common.machine.MachineRegistry"), "getRegistry");
        Set<String> loaded = new HashSet<>();
        for (Object m : list(registry)) loaded.add(((ResourceLocation) call(m, "getRegistryName")).func_110623_a());
        Object recipeRegistry = field(Class.forName("hellfirepvp.modularmachinery.common.crafting.RecipeRegistry"), "RECIPE_REGISTRY");
        // Two files share one name; the time tells which of them was loaded.
        Set<String> known = new TreeSet<>();
        for (Map.Entry<?, ?> e : ((Map<?, ?>) recipeRegistry).entrySet()) {
            known.add(((ResourceLocation) e.getKey()).func_110623_a().replaceFirst("_sub_0$", "") + " " + call(e.getValue(), "getRecipeTotalTickTime"));
        }
        counts.put("registry modular machines", loaded.size());
        counts.put("registry modular recipes", ((Map<?, ?>) recipeRegistry).size());
        Map<String, JsonElement> variables = new HashMap<>();
        for (File f : files(new File("config/modularmachinery/machinery/variables"))) {
            for (Map.Entry<String, JsonElement> e : parse(f).getAsJsonObject().entrySet()) variables.put(e.getKey(), e.getValue());
        }
        Map<String, String> names = new HashMap<>();
        for (File f : files(new File("config/modularmachinery/machinery"))) {
            JsonObject m;
            try {
                m = parse(f).getAsJsonObject();
            } catch (RuntimeException e) {
                errors.addProperty("not valid JSON " + f, String.valueOf(e.getMessage()));
                continue;
            }
            if (!m.has("registryname") || !loaded.contains(m.get("registryname").getAsString())) continue;
            String name = m.get("localizedname").getAsString();
            names.put(m.get("registryname").getAsString(), name);
            Map<BlockPos, JsonElement> cells = new HashMap<>();
            cells.put(BlockPos.field_177992_a, new JsonPrimitive("modularmachinery:blockcontroller:0"));
            for (JsonElement e : m.getAsJsonArray("parts")) {
                JsonObject part = e.getAsJsonObject();
                TreeSet<String> options = new TreeSet<>();
                JsonElement elements = part.get("elements");
                for (JsonElement x : elements.isJsonArray() ? elements.getAsJsonArray() : single(elements)) {
                    JsonElement variable = variables.get(x.getAsString());
                    if (variable == null) options.add(at(x.getAsString()));
                    else for (JsonElement v : variable.getAsJsonArray()) options.add(at(v.getAsString()));
                }
                for (int x : ints(part.get("x"))) for (int y : ints(part.get("y"))) for (int z : ints(part.get("z"))) {
                    cells.put(new BlockPos(x, y, z), options.size() == 1 ? new JsonPrimitive(options.first()) : GSON.toJsonTree(options));
                }
            }
            JsonObject o = layout(cells);
            o.addProperty("name", name);
            o.addProperty("note", "Modular Machinery. Any of the four horizontal rotations.");
            multiblocks.add("modularmachinery:" + m.get("registryname").getAsString(), o);
        }
        for (File f : files(new File("config/modularmachinery/recipes"))) {
            JsonObject r = parse(f).getAsJsonObject();
            if (!known.contains(r.get("registryName").getAsString() + " " + r.get("recipeTime").getAsInt())) {
                errors.addProperty("not loaded by the game: " + f, known.toString());
                continue;
            }
            String machine = r.get("machine").getAsString();
            int ticks = r.get("recipeTime").getAsInt();
            Line line = new Line("modular_machine").put("machine", machine).put("name", names.get(machine)).put("ticks", ticks);
            for (JsonElement e : r.getAsJsonArray("requirements")) {
                JsonObject q = e.getAsJsonObject();
                boolean in = q.get("io-type").getAsString().equals("input");
                double chance = q.has("chance") ? q.get("chance").getAsDouble() * 100 : 100;
                if (q.has("energyPerTick")) {
                    line.put(in ? "rf_per_tick" : "rf_out_per_tick", q.get("energyPerTick").getAsInt());
                    if (in) line.put("energy", (long) ticks * q.get("energyPerTick").getAsInt());
                } else if (q.has("fluid")) {
                    line.json(in ? "fluids_in" : "fluids_out", new JsonPrimitive(q.get("amount").getAsInt() + " " + q.get("fluid").getAsString()));
                } else {
                    String item = at(q.get("item").getAsString());
                    if (!q.get("item").getAsString().contains("@") && !item.startsWith("ore:")) item = item.replace(":*", ":0");
                    JsonElement x = new JsonPrimitive(number(q, "amount", 1) + "x " + item + (q.has("nbt") ? q.get("nbt") : ""));
                    if (in) line.json("in", x); else line.outJson(x, chance);
                    if (in && chance != 100) line.put("note", "input used with chance " + chance);
                }
            }
            line.add();
        }
    }

    private static JsonArray single(JsonElement e) {
        JsonArray a = new JsonArray();
        a.add(e);
        return a;
    }

    private static List<Integer> ints(JsonElement e) {
        List<Integer> out = new ArrayList<>();
        for (JsonElement x : e.isJsonArray() ? e.getAsJsonArray() : single(e)) out.add(x.getAsInt());
        return out;
    }

    // Integrated Dynamics, EnderIO, Bonsai, Galacticraft, Chisel.

    private void integratedDynamics() throws Exception {
        String[][] machines = {{"id_squeezer", "BlockSqueezer"}, {"id_mechanical_squeezer", "BlockMechanicalSqueezer"},
                {"id_drying_basin", "BlockDryingBasin"}, {"id_mechanical_drying_basin", "BlockMechanicalDryingBasin"}};
        for (String[] m : machines) {
            Object block = call(Class.forName("org.cyclops.integrateddynamics.block." + m[1]), "getInstance");
            for (Object r : list(call(call(block, "getRecipeRegistry"), "allRecipes"))) {
                Line line = new Line(m[0]);
                Object in = call(r, "getInput");
                if (call(in, "getIngredient") instanceof Ingredient) line.in(call(in, "getIngredient"));
                else line.in(call(in, "getItemStacks"));
                line.fluidIn((FluidStack) call(in, "getFluidStack"));
                Object out = call(r, "getOutput");
                List<Object> parts = list(call(out, "getSubIngredientComponents"));
                if (parts.isEmpty() && call(out, "getFirstItemStack") != null) parts.add(out);
                for (Object part : parts) line.out((ItemStack) call(part, "getFirstItemStack"), chance(call(part, "getChance")));
                line.fluidOut((FluidStack) call(out, "getFluidStack"));
                line.put("ticks", call(call(r, "getProperties"), "getDuration")).add();
            }
        }
    }

    /** Combined outputs leave the chance at 0 when there is none. */
    private static double chance(Object c) {
        return (Float) c > 0 ? (Float) c * 100 : 100;
    }

    private void enderIO() throws Exception {
        Class<?> c = Class.forName("crazypants.enderio.base.recipe.MachineRecipeRegistry");
        Map<?, ?> all = (Map<?, ?>) field(field(c, "instance"), "machineRecipes");
        for (Map.Entry<?, ?> e : all.entrySet()) counts.put("registry enderio " + e.getKey(), ((Map<?, ?>) e.getValue()).size());
        counts.put("registry enderio machines", all.size());
    }

    private void bonsai() throws Exception {
        for (net.minecraft.block.Block b : ForgeRegistries.BLOCKS) {
            if (!b.getClass().getSimpleName().equals("BlockBonsaiTree")) continue;
            String tree = b.getRegistryName().toString();
            Line line = new Line("bonsai_tree").put("name", tree).json("in", new JsonPrimitive("1x " + tree + "_sapling:0"));
            for (Object d : list(field(b, "_drops"))) {
                line.outJson(new JsonPrimitive(field(d, "count") + "x " + String.valueOf(field(d, "name")).replaceFirst("^item\\.", b.getRegistryName().func_110624_b() + ":") + ":0"), 100);
            }
            StringBuilder soils = new StringBuilder();
            for (net.minecraft.block.Block soil : ForgeRegistries.BLOCKS) {
                if (Boolean.TRUE.equals(call(b, "func_185514_i", soil.func_176223_P()))) soils.append(' ').append(soil.getRegistryName());
            }
            line.put("soil", soils.toString().trim()).put("growth_stages", call(b, "func_185526_g"))
                    .put("note", "a crop block: grows with random ticks and light like wheat");
            line.add();
        }
    }

    private void galacticraft() throws Exception {
        String p = "micdoodle8.mods.galacticraft.";
        for (Object r : list(call(Class.forName(p + "api.recipe.CompressorRecipes"), "getRecipeListAll"))) {
            IRecipe x = (IRecipe) r;
            Line line = new Line("gc_compressor");
            grid(line, parts(x), width(x));
            line.out(x.func_77571_b()).add();
        }
        new Line("gc_refinery").json("fluids_in", new JsonPrimitive("1000 oil")).json("fluids_out", new JsonPrimitive("1000 fuel"))
                .put("note", "continuous, 1 mB of fuel per mB of oil").add();
        Class<?> circuits = Class.forName(p + "api.recipe.CircuitFabricatorRecipes");
        List<Object> outputs = list(field(circuits, "recipeOutputs"));
        List<Object> inputs = list(call(circuits, "getRecipes"));
        for (int i = 0; i < inputs.size(); i++) {
            Line line = new Line("gc_circuit_fabricator");
            for (Object part : list(inputs.get(i))) line.in(part);
            line.out((ItemStack) outputs.get(i)).add();
        }
        Class<?> registry = Class.forName(p + "api.GalacticraftRegistry");
        String[][] benches = {{"rocket_t1", "getRocketT1Recipes"}, {"rocket_t2", "getRocketT2Recipes"},
                {"rocket_t3", "getRocketT3Recipes"}, {"cargo_rocket", "getCargoRocketRecipes"},
                {"moon_buggy", "getBuggyBenchRecipes"}, {"astro_miner", "getAstroMinerRecipes"}};
        for (String[] bench : benches) {
            for (Object r : list(call(registry, bench[1]))) {
                TreeMap<Integer, ItemStack> slots = new TreeMap<>();
                for (Map.Entry<?, ?> e : ((Map<?, ?>) call(r, "getRecipeInput")).entrySet()) {
                    if (!none((ItemStack) e.getValue()) && !((ItemStack) e.getValue()).func_190926_b()) slots.put((Integer) e.getKey(), (ItemStack) e.getValue());
                }
                Line line = new Line("gc_nasa_workbench").put("type", bench[0]);
                grid(line, new ArrayList<>(slots.values()), 0);
                JsonObject at = new JsonObject();
                for (Map.Entry<Integer, ItemStack> e : slots.entrySet()) at.addProperty(e.getKey().toString(), id(e.getValue()));
                line.o.add("slots", at);
                line.out((ItemStack) call(r, "getRecipeOutput")).add();
            }
        }
        for (Object s : list(call(registry, "getSpaceStationData"))) {
            Line line = new Line("gc_space_station").put("dimension", call(s, "getSpaceStationID"));
            Map<String, JsonElement> parts = new java.util.TreeMap<>();
            for (Map.Entry<?, ?> e : ((Map<?, ?>) call(call(s, "getRecipeForSpaceStation"), "getInput")).entrySet()) {
                JsonElement part = times(ingredient(e.getKey()), (Integer) e.getValue());
                parts.put(part.toString(), part);
            }
            for (JsonElement e : parts.values()) line.json("in", e);
            line.add();
        }
    }

    private void chisel() throws Exception {
        Object registry = call(Class.forName("team.chisel.api.carving.CarvingUtils"), "getChiselRegistry");
        for (Object name : list(call(registry, "getSortedGroupNames"))) {
            TreeSet<String> ids = new TreeSet<>();
            for (Object v : list(call(call(registry, "getGroup", name), "getVariations"))) {
                ItemStack s = (ItemStack) call(v, "getStack");
                if (!none(s) && !s.func_190926_b()) ids.add(plain(s));
            }
            new Line("chisel").put("group", name).put("members", ids).put("note", "a chisel turns any member into any other").add();
        }
    }

    // Scavenge: hitting blocks. The pools come from the files that config.cfg lists.

    private void scavenge() throws Exception {
        List<String> cfg = Files.readAllLines(new File("config/scavenge/config.cfg").toPath());
        for (String raw : cfg) {
            String name = raw.trim();
            if (!name.endsWith(".json")) continue;
            for (JsonElement e : parse(new File("config/scavenge", name)).getAsJsonObject().getAsJsonArray("block_pools")) {
                pool(e.getAsJsonObject(), name);
            }
        }
    }

    private static String named(JsonObject o) {
        String s = o.get("name").getAsString();
        return s + ":" + (o.has("meta") ? o.get("meta").getAsInt() : "0") + (o.has("nbt") && o.get("nbt").getAsString().startsWith("{") ? o.get("nbt").getAsString() : "");
    }

    private void pool(JsonObject p, String file) {
        Line line = new Line("scavenge").put("name", p.get("name").getAsString()).put("click", p.get("clicktype").getAsString());
        JsonObject type = p.getAsJsonObject("type");
        if (type.has("blocks")) {
            JsonArray any = new JsonArray();
            for (JsonElement b : type.getAsJsonArray("blocks")) any.add(at2(b.getAsJsonObject()));
            line.json("in", any);
        } else if (type.get("type").getAsString().equals("ore")) {
            line.json("in", ore(type.get("name").getAsString(), 1));
        } else {
            line.json("in", new JsonPrimitive(at2(type)));
        }
        JsonArray rules = new JsonArray();
        if (p.has("properties")) for (JsonElement e : p.getAsJsonArray("properties")) {
            JsonObject q = e.getAsJsonObject();
            String t = q.get("type").getAsString();
            if (t.equals("player_cooldown")) {
                line.put("cooldown_ticks", q.get("time").getAsInt());
            } else if (t.equals("require_item_list")) {
                JsonArray tools = new JsonArray();
                for (JsonElement i : q.getAsJsonArray("items")) tools.add(named(i.getAsJsonObject()));
                line.o.add("tool", tools);
            } else if (t.equals("require_item")) {
                line.put("tool", Collections.singletonList(named(q)));
            } else if (t.equals("require_empty_hand")) {
                line.put("tool", Collections.singletonList("empty hand"));
            } else if (t.equals("require_stage")) {
                line.put("stage", q.get("name").getAsString());
            } else if (!t.equals("play_sound") && !t.equals("swing_hand") && !t.equals("drop_items")
                    && !(t.startsWith("require_left") || t.startsWith("require_right"))) {
                rules.add(q);
            }
        }
        if (rules.size() > 0) line.o.add("rules", rules);
        double total = 0;
        if (p.has("drops")) for (JsonElement e : p.getAsJsonArray("drops")) {
            if (e.getAsJsonObject().has("weight")) total += e.getAsJsonObject().get("weight").getAsDouble();
        }
        if (p.has("drops")) for (JsonElement e : p.getAsJsonArray("drops")) {
            JsonObject d = e.getAsJsonObject();
            double chance = d.has("weight") ? 100 * d.get("weight").getAsDouble() / total : 100;
            if (d.has("chance")) chance = chance * d.get("chance").getAsDouble() / 100;
            line.outJson(new JsonPrimitive(number(d, "amount", 1) + "x " + named(d)), chance);
            for (Map.Entry<String, JsonElement> k : d.entrySet()) {
                if (!java.util.Arrays.asList("name", "meta", "weight", "chance", "amount", "nbt").contains(k.getKey())) line.json("drop_rules", d);
            }
        }
        boolean secret = p.has("disableJEI") && p.get("disableJEI").getAsBoolean();
        if (secret) line.put("file", file);
        line.add(secret ? hidden : recipes);
    }

    private static String at2(JsonObject block) {
        return "1x " + block.get("name").getAsString() + ":" + (block.has("meta") ? block.get("meta").getAsInt() : "*");
    }

    // Mob drops, as Just Enough Resources shows them from the loot tables.

    private void mobs() throws Exception {
        for (ResourceLocation name : EntityList.func_180124_b()) {
            try {
                Entity e = EntityList.func_188429_b(name, world);
                if (!(e instanceof EntityLiving)) continue;
                ResourceLocation table = (ResourceLocation) call(e, "func_184647_J");
                if (table != null) mob(name, table);
            } catch (Exception | LinkageError x) {
                errors.addProperty("mob " + name, x.toString());
            }
        }
    }

    private void mob(ResourceLocation name, ResourceLocation table) throws Exception {
        String path = "/assets/" + table.func_110624_b() + "/loot_tables/" + table.func_110623_a() + ".json";
        try (InputStream in = Item.class.getResourceAsStream(path)) {
            if (in == null) return;
            JsonObject json = new JsonParser().parse(new InputStreamReader(in, StandardCharsets.UTF_8)).getAsJsonObject();
            if (!json.has("pools")) return;
            Line line = new Line("mob_drop").put("mob", name.toString());
            for (JsonElement pool : json.getAsJsonArray("pools")) {
                JsonObject p = pool.getAsJsonObject();
                double total = 0;
                for (JsonElement e : p.getAsJsonArray("entries")) total += number(e.getAsJsonObject(), "weight", 1);
                for (JsonElement e : p.getAsJsonArray("entries")) {
                    JsonObject entry = e.getAsJsonObject();
                    if (!entry.get("type").getAsString().replace("minecraft:", "").equals("item")) continue;
                    String count = "1";
                    int meta = 0;
                    if (entry.has("functions")) for (JsonElement f : entry.getAsJsonArray("functions")) {
                        JsonObject q = f.getAsJsonObject();
                        String fn = q.get("function").getAsString().replace("minecraft:", "");
                        if (fn.equals("set_count")) count = range(q.get("count"));
                        if (fn.equals("set_data") && q.get("data").isJsonPrimitive()) meta = q.get("data").getAsInt();
                    }
                    double chance = 100 * number(entry, "weight", 1) / total;
                    boolean player = false;
                    if (p.has("conditions")) for (JsonElement c : p.getAsJsonArray("conditions")) {
                        JsonObject q = c.getAsJsonObject();
                        if (q.has("chance")) chance *= q.get("chance").getAsDouble();
                        player |= q.get("condition").getAsString().contains("killed_by_player");
                    }
                    String item = entry.get("name").getAsString();
                    line.outJson(new JsonPrimitive(count + "x " + (item.contains(":") ? "" : "minecraft:") + item + ":" + meta), chance);
                    if (player) line.json("player_kill_only", new JsonPrimitive(item));
                }
            }
            if (line.o.has("out")) line.add();
        }
    }

    private static String range(JsonElement e) {
        if (!e.isJsonObject()) return String.valueOf(e.getAsInt());
        return Math.max(0, e.getAsJsonObject().get("min").getAsInt()) + "-" + e.getAsJsonObject().get("max").getAsInt();
    }

    private void stages() throws Exception {
        for (Map.Entry<String, ItemStack> e : net.darkhax.itemstages.ItemStages.SORTED_STAGES.entries()) {
            new Line("item_stage").put("stage", e.getKey()).put("item", id(e.getValue()))
                    .put("note", "cannot be held or used before the stage").add();
        }
    }

    private void rules(String name, String... keys) {
        JsonArray texts = new JsonArray();
        for (String k : keys) if (lang.containsKey(k)) texts.add(lang.get(k));
        JsonObject o = new JsonObject();
        o.add("rules", texts);
        multiblocks.add(name, o);
    }

    // Multiblocks of the Engineer's Manual and the NuclearCraft limits.

    private void multiblocks() throws Exception {
        for (MultiblockHandler.IMultiblock m : MultiblockHandler.getMultiblocks()) {
            try {
                ItemStack[][][] s = m.getStructureManual();
                if (s == null) continue;
                Map<BlockPos, JsonElement> cells = new HashMap<>();
                for (int y = 0; y < s.length; y++) for (int l = 0; l < s[y].length; l++) for (int w = 0; w < s[y][l].length; w++) {
                    ItemStack x = s[y][l][w];
                    if (!none(x) && !x.func_190926_b()) cells.put(new BlockPos(w, y, l), new JsonPrimitive(id(x)));
                }
                JsonObject o = layout(cells);
                JsonArray total = new JsonArray();
                for (IngredientStack i : m.getTotalMaterials()) {
                    JsonElement e = ingredient(i);
                    if (e != null) total.add(e);
                }
                o.add("materials", total);
                multiblocks.add(m.getUniqueName(), o);
            } catch (Exception | LinkageError e) {
                errors.addProperty("multiblock " + m.getUniqueName(), e.toString());
            }
        }
        JsonObject limits = new JsonObject();
        for (Field f : Class.forName("nc.config.NCConfig").getFields()) {
            if (f.getName().matches("(fission|fusion|decay|processor|generator|salt_fission|heat_exchanger|turbine|radiation|rtg|solar)_.*")) {
                limits.add(f.getName(), GSON.toJsonTree(f.get(null)));
            }
        }
        multiblocks.add("nuclearcraft:config", limits);
        rules("nuclearcraft:fission_reactor", "tile.nuclearcraft.fission_controller_new_idle.desc",
                "tile.nuclearcraft.fission_block.casing.desc", "tile.nuclearcraft.fission_port.desc", "info.moderator.cell",
                "info.moderator.power", "info.moderator.heat", "tile.nuclearcraft.active_cooler.desc", "tile.nuclearcraft.buffer.desc");
        JsonObject coolers = new JsonObject();
        for (Map.Entry<String, String> e : lang.entrySet()) {
            if (e.getKey().matches("tile\\.nuclearcraft\\.cooler\\..*\\.desc")) coolers.addProperty(e.getKey().split("\\.")[3], e.getValue());
        }
        multiblocks.getAsJsonObject("nuclearcraft:fission_reactor").add("cooler_rules", coolers);
        rules("nuclearcraft:fusion_reactor", "tile.nuclearcraft.fusion_core.desc", "tile.nuclearcraft.fusion_connector.desc",
                "tile.nuclearcraft.fusion_electromagnet_idle.desc", "tile.nuclearcraft.active_cooler.desc");
        rules("galacticraft:launch_pad", "tile.landing_pad.description", "tile.fuel_loader.description", "tile.cargo_loader.description");
        rules("galacticraft:buggy_pad", "tile.buggy_pad.description");
        counts.put("multiblocks", multiblocks.entrySet().size());
    }
}
