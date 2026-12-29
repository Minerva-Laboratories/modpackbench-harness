package modbench.play;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonPrimitive;
import java.awt.Rectangle;
import java.io.BufferedWriter;
import java.io.IOException;
import java.lang.reflect.Field;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.IdentityHashMap;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.TreeMap;
import java.util.regex.Pattern;
import java.util.stream.Collectors;
import mezz.jei.Internal;
import mezz.jei.api.IModPlugin;
import mezz.jei.api.gui.IGuiIngredientGroup;
import mezz.jei.api.gui.ITooltipCallback;
import mezz.jei.api.ingredients.IIngredientHelper;
import mezz.jei.api.ingredients.VanillaTypes;
import mezz.jei.api.recipe.IIngredientType;
import mezz.jei.api.recipe.IRecipeCategory;
import mezz.jei.api.recipe.IRecipeWrapper;
import mezz.jei.gui.GuiHelper;
import mezz.jei.gui.recipes.RecipeLayout;
import mezz.jei.gui.textures.JeiTextureMap;
import mezz.jei.gui.textures.Textures;
import mezz.jei.ingredients.IngredientBlacklistInternal;
import mezz.jei.ingredients.IngredientFilter;
import mezz.jei.ingredients.IngredientRegistry;
import mezz.jei.ingredients.Ingredients;
import mezz.jei.recipes.RecipeRegistry;
import mezz.jei.runtime.JeiHelpers;
import mezz.jei.runtime.JeiRuntime;
import mezz.jei.runtime.SubtypeRegistry;
import mezz.jei.startup.AnnotatedInstanceUtil;
import mezz.jei.startup.ForgeModIdHelper;
import mezz.jei.startup.JeiStarter;
import mezz.jei.startup.ModIngredientRegistration;
import mezz.jei.startup.ModRegistry;
import mezz.jei.startup.StackHelper;
import mezz.jei.util.ErrorUtil;
import modbench.Items;
import modbench.ModBench;
import modbench.core.ClientSide;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Drawn;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.item.ItemFood;
import net.minecraft.item.ItemStack;
import net.minecraft.item.crafting.Ingredient;
import net.minecraftforge.fluids.Fluid;
import net.minecraftforge.fluids.FluidRegistry;
import net.minecraftforge.fluids.FluidStack;
import net.minecraftforge.fml.common.Loader;
import net.minecraftforge.fml.common.discovery.ModDiscoverer;

/**
 * Just Enough Items: everything that its windows would show, written to files. A server has the mod but never starts it, because it is for the
 * client. Here it starts on a stand-in for the client (mod/fake). harness/import_jei.py makes the recipe index from the files.
 */
final class JeiIndex implements Part {
    /** The pointer goes over a recipe in steps of so many pixels, to find texts that only show under it. */
    private static final int STEP = 8;
    private static final String EMC = "moze_intel.projecte.api.ProjectEAPI";
    /** So many names of one slot are still read. */
    private static final int MOST_NAMES = 6;
    private static final Pattern PERCENT = Pattern.compile("\\d ?%");

    @Override
    public JsonObject admin(String verb, Bot bot, JsonObject args) {
        if (!verb.equals("campaign_jei")) return null;
        try {
            return new Export(bot.player(), Paths.get(args.get("folder").getAsString()), args.has("resources") ? Paths.get(args.get("resources").getAsString()) : null).run();
        } catch (IOException | ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }

    /** The patterns of blocks that a page of the viewer turns around. */
    @Override
    public void structures(Structures out) {
        Pictures.structures(out);
    }

    private static final class Export {
        private final EntityPlayerMP player;
        private final Path folder;
        /** The jar of Just Enough Resources, or null. */
        private final Path resources;
        private final Map<String, Integer> lists = new LinkedHashMap<>();
        private final Map<String, Integer> problems = new TreeMap<>();
        private final Minecraft client;
        private IngredientRegistry ingredients;
        /** What is in a slot, without amounts and tags, to compare it with what the recipe says about itself. */
        private final Map<JsonObject, Set<String>> contents = new IdentityHashMap<>();

        Export(EntityPlayerMP player, Path folder, Path resources) {
            this.player = player;
            this.folder = folder;
            this.resources = resources;
            client = ClientSide.of(player);
        }

        private void problem(String where, Throwable e) {
            Throwable cause = e instanceof InvocationTargetException && e.getCause() != null ? e.getCause() : e;
            StackTraceElement[] at = cause.getStackTrace();
            if (problems.merge(where + ": " + cause + (at.length == 0 ? "" : " at " + at[0]), 1, Integer::sum) == 1) cause.printStackTrace();
        }

        private interface Step {
            void run(IModPlugin plugin) throws Exception;
        }

        /** Like JeiStarter, but a plugin that fails in one step still does the others. */
        private void each(List<IModPlugin> plugins, String what, Step step) {
            for (IModPlugin p : plugins) {
                try {
                    step.run(p);
                } catch (AbstractMethodError e) {
                    // An old plugin without this step.
                } catch (Exception | LinkageError e) {
                    problem(what + " of " + p.getClass().getName(), e);
                }
            }
        }

        JsonObject run() throws IOException, ReflectiveOperationException {
            Files.createDirectories(folder);
            ModDiscoverer mods = (ModDiscoverer) ModBench.findField(Loader.class, "discoverer").get(Loader.instance());
            List<IModPlugin> plugins = AnnotatedInstanceUtil.getModPlugins(mods.getASMTable());
            plugins.sort((a, b) -> Boolean.compare(b.getClass().getName().endsWith(".VanillaPlugin"), a.getClass().getName().endsWith(".VanillaPlugin")));
            RecipeRegistry recipes = start(plugins);

            JsonArray categories = new JsonArray();
            int[] count = {0, 0};
            try (BufferedWriter out = Files.newBufferedWriter(folder.resolve("jei_recipes.jsonl"), StandardCharsets.UTF_8)) {
                for (IRecipeCategory<?> c : recipes.getRecipeCategories()) categories.add(category(recipes, c, out, count));
                books(categories, out);
            }
            write("jei_categories.jsonl", categories);
            Files.write(folder.resolve("jei_lists.jsonl"), lists.keySet(), StandardCharsets.UTF_8);
            write("jei_ingredients.jsonl", all());
            if (resources != null) {
                ClientSide.of(player);
                // harness/jei_dump.py makes jei_sources.jsonl from it, in the form of sources.jsonl.
                write("jei_loot.jsonl", new Resources(Export::id, this::problem).all(resources, mods.getASMTable()));
            }
            TipEvents.PROBLEMS.forEach((what, times) -> problems.merge(what, times, Integer::sum));
            JsonObject o = new JsonObject();
            o.addProperty("plugins", plugins.size());
            o.addProperty("categories", categories.size());
            o.addProperty("recipes", count[0]);
            o.addProperty("without_layout", count[1]);
            JsonObject failed = new JsonObject();
            problems.forEach(failed::addProperty);
            o.add("problems", failed);
            JsonArray report = new JsonArray();
            report.add(o);
            write("jei_report.jsonl", report);
            return o;
        }

        /** What the parts add. */
        private void books(JsonArray categories, BufferedWriter out) throws IOException {
            List<JsonObject> rows = new ArrayList<>();
            Map<String, JsonObject> known = new LinkedHashMap<>();
            Pages pages = new Pages() {
                @Override
                public void category(String uid, String title, String mod, String machine) {
                    JsonObject o = new JsonObject();
                    o.addProperty("uid", uid);
                    o.addProperty("title", title);
                    o.addProperty("mod", mod);
                    JsonArray machines = new JsonArray();
                    if (machine != null) machines.add(machine);
                    o.add("machines", machines);
                    o.addProperty("recipes", 0);
                    known.put(uid, o);
                    categories.add(o);
                }

                @Override
                public Pages.Page page(String uid) {
                    known.get(uid).addProperty("recipes", known.get(uid).get("recipes").getAsInt() + 1);
                    JsonObject r = new JsonObject();
                    r.addProperty("c", uid);
                    JsonArray slots = new JsonArray();
                    r.add("slots", slots);
                    JsonArray texts = new JsonArray();
                    r.add("text", texts);
                    rows.add(r);
                    return new Pages.Page() {
                        @Override
                        public Pages.Page in(int x, int y, Ingredient what) {
                            int before = slots.size();
                            slot(VanillaTypes.ITEM, Arrays.asList(what.func_193365_a()), false, slots);
                            if (slots.size() == before) return this;
                            JsonArray at = new JsonArray();
                            at.add(x);
                            at.add(y);
                            slots.get(before).getAsJsonObject().add("at", at);
                            return this;
                        }

                        @Override
                        public Pages.Page in(ItemStack what) {
                            slot(VanillaTypes.ITEM, Collections.singletonList(what), false, slots);
                            return this;
                        }

                        @Override
                        public Pages.Page needs(String what) {
                            JsonObject s = new JsonObject();
                            s.addProperty("is", what);
                            slots.add(s);
                            return this;
                        }

                        @Override
                        public Pages.Page out(ItemStack what) {
                            slot(VanillaTypes.ITEM, Collections.singletonList(what), true, slots);
                            return this;
                        }

                        @Override
                        public Pages.Page gives(String what) {
                            JsonObject s = new JsonObject();
                            s.addProperty("out", true);
                            s.addProperty("is", what);
                            slots.add(s);
                            return this;
                        }

                        @Override
                        public Pages.Page text(String line) {
                            texts.add(line);
                            return this;
                        }

                        @Override
                        public Pages.Page shapeless() {
                            r.addProperty("shapeless", true);
                            return this;
                        }
                    };
                }
            };
            for (Part part : Parts.ALL) {
                try {
                    part.recipes(pages);
                } catch (RuntimeException | LinkageError e) {
                    problem("book of " + part.getClass().getSimpleName(), e);
                }
            }
            Pictures.manual(pages, this::problem);
            for (JsonObject r : rows) {
                out.write(r.toString());
                out.write('\n');
            }
        }

        private void write(String name, JsonArray rows) throws IOException {
            List<String> lines = new ArrayList<>();
            rows.forEach(r -> lines.add(r.toString()));
            Files.write(folder.resolve(name), lines, StandardCharsets.UTF_8);
        }

        /** JeiStarter.start without the windows. */
        private RecipeRegistry start(List<IModPlugin> plugins) throws ReflectiveOperationException {
            ErrorUtil.setModIdHelper(ForgeModIdHelper.getInstance());
            SubtypeRegistry subtypes = new SubtypeRegistry();
            each(plugins, "subtypes", p -> p.registerItemSubtypes(subtypes));
            StackHelper stacks = new StackHelper(subtypes);
            stacks.enableUidCache();
            Internal.setStackHelper(stacks);
            IngredientBlacklistInternal hidden = new IngredientBlacklistInternal();
            ModIngredientRegistration registration = new ModIngredientRegistration();
            each(plugins, "ingredients", p -> p.registerIngredients(registration));
            ingredients = registration.createIngredientRegistry(ForgeModIdHelper.getInstance(), hidden);
            Internal.setIngredientRegistry(ingredients);
            GuiHelper gui = new GuiHelper(ingredients, new Textures(new JeiTextureMap("textures")));
            JeiHelpers helpers = new JeiHelpers(gui, ingredients, hidden, stacks);
            Internal.setHelpers(helpers);
            ModRegistry registry = new ModRegistry(helpers, ingredients);
            each(plugins, "categories", p -> p.registerCategories(registry));
            each(plugins, "recipes", p -> p.register(registry));
            Pictures.registered(registry, this::problem);
            RecipeRegistry recipes = registry.createRecipeRegistry(ingredients);
            IngredientFilter filter = new IngredientFilter(hidden);
            Internal.setIngredientFilter(filter);
            JeiRuntime runtime = new JeiRuntime(recipes, null, null, null, filter);
            Internal.setRuntime(runtime);
            // The scripts of the pack hide items and recipes in this step.
            each(plugins, "runtime", p -> p.onRuntimeAvailable(runtime));
            Pictures.started(ingredients, recipes, this::problem);
            for (Part part : Parts.ALL) {
                try {
                    part.viewer();
                } catch (RuntimeException | LinkageError e) {
                    problem("viewer of " + part.getClass().getSimpleName(), e);
                }
            }
            return recipes;
        }

        private <T extends IRecipeWrapper> JsonObject category(RecipeRegistry recipes, IRecipeCategory<T> c, BufferedWriter out, int[] count) throws IOException {
            JsonObject o = new JsonObject();
            o.addProperty("uid", c.getUid());
            o.addProperty("title", Names.plain(c.getTitle()));
            o.addProperty("mod", c.getModName());
            JsonArray machines = new JsonArray();
            for (Object x : recipes.getRecipeCatalysts(c)) machines.add(x instanceof ItemStack ? id((ItemStack) x) : String.valueOf(x));
            o.add("machines", machines);
            int n = 0;
            List<T> all = Collections.emptyList();
            try {
                all = recipes.getRecipeWrappers(c);
            } catch (RuntimeException | LinkageError e) {
                problem("recipes of " + c.getUid(), e);
            }
            for (T wrapper : all) {
                JsonObject r = recipe(c, wrapper, count);
                if (r == null) continue;
                out.write(r.toString());
                out.write('\n');
                n++;
            }
            o.addProperty("recipes", n);
            count[0] += n;
            return o;
        }

        @SuppressWarnings({"rawtypes", "unchecked"})
        private <T extends IRecipeWrapper> JsonObject recipe(IRecipeCategory<T> c, T wrapper, int[] count) {
            JsonObject r = new JsonObject();
            r.addProperty("c", c.getUid());
            JsonArray slots = new JsonArray();
            RecipeLayout layout = null;
            try {
                layout = RecipeLayout.create(-1, c, wrapper, null, 0, 0);
            } catch (RuntimeException | LinkageError e) {
                problem("layout of " + c.getUid(), e);
            }
            if (layout == null) {
                count[1]++;
                problems.merge("no layout of " + c.getUid(), 1, Integer::sum);
                try {
                    Ingredients plain = new Ingredients();
                    wrapper.getIngredients(plain);
                    for (IIngredientType type : ingredients.getRegisteredIngredientTypes()) {
                        for (Object options : plain.getInputs(type)) slot(type, (List) options, false, slots);
                        for (Object options : plain.getOutputs(type)) slot(type, (List) options, true, slots);
                    }
                } catch (RuntimeException | LinkageError e) {
                    problem("ingredients of " + c.getUid(), e);
                }
            }
            try {
                if (layout != null) for (Map.Entry<?, ?> e : ((Map<?, ?>) ModBench.findField(RecipeLayout.class, "guiIngredientGroups").get(layout)).entrySet()) {
                    group((IIngredientType) e.getKey(), (IGuiIngredientGroup) e.getValue(), slots);
                }
            } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
                problem("slots of " + c.getUid(), e);
            }
            if (layout != null) {
                results(c, wrapper, slots);
                sides(c, wrapper, slots);
            }
            contents.clear();
            r.add("slots", slots);
            try {
                if (layout != null && ModBench.findField(RecipeLayout.class, "shapelessIcon").get(layout) != null) r.addProperty("shapeless", true);
            } catch (ReflectiveOperationException e) {
                problem("shape of " + c.getUid(), e);
            }
            Set<String> texts = new LinkedHashSet<>();
            int width = 160;
            int height = 60;
            try {
                width = c.getBackground().getWidth();
                height = c.getBackground().getHeight();
            } catch (RuntimeException | LinkageError e) {
                problem("size of " + c.getUid(), e);
            }
            int w = width;
            int h = height;
            JsonArray percents = new JsonArray();
            texts.addAll(drawn(() -> draw("texts of " + c.getUid(), wrapper, IRecipeWrapper.class, "drawInfo", w, h, -1, -1), percents));
            texts.addAll(drawn(() -> draw("extras of " + c.getUid(), c, IRecipeCategory.class, "drawExtras"), percents));
            if (percents.size() > 0) r.add("percents", percents);
            for (Part part : Parts.ALL) {
                try {
                    part.viewerText(wrapper, texts);
                } catch (RuntimeException | LinkageError e) {
                    problem("picture of " + c.getUid(), e);
                }
            }
            try {
                Pictures.words(wrapper, player.field_70170_p, texts);
            } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
                problem("picture of " + c.getUid(), e);
            }
            Set<String> hover = hover(c, wrapper, width, height);
            try {
                int page = 1;
                List<Runnable> turns = Pictures.pages(wrapper);
                for (Runnable turn : turns) {
                    turn.run();
                    if (page++ == turns.size()) break;  // the first one again
                    Set<String> more = new LinkedHashSet<>(drawn(() -> draw("more texts of " + c.getUid(), wrapper, IRecipeWrapper.class, "drawInfo", w, h, -1, -1), new JsonArray()));
                    more.addAll(hover(c, wrapper, width, height));
                    more.removeIf(t -> t.contains("Rarity Information"));  // the names of the buttons
                    texts.add("Page " + page + ": " + more.stream().map(Names::plain).filter(t -> !t.isEmpty()).collect(Collectors.joining(", ")));
                }
            } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
                problem("more pages of " + c.getUid(), e);
            }
            hover.removeAll(texts);
            add(r, "text", texts);
            add(r, "hover", hover);
            return r;
        }

        /** The texts that only show under the pointer. */
        private <T extends IRecipeWrapper> Set<String> hover(IRecipeCategory<T> c, T wrapper, int width, int height) {
            Set<String> hover = new LinkedHashSet<>();
            try {
                for (int x = STEP / 2; x < width; x += STEP) {
                    for (int y = STEP / 2; y < height; y += STEP) {
                        List<String> a = wrapper.getTooltipStrings(x, y);
                        if (a != null) hover.addAll(a);
                        a = c.getTooltipStrings(x, y);
                        if (a != null) hover.addAll(a);
                    }
                }
            } catch (RuntimeException | LinkageError e) {
                problem("hover texts of " + c.getUid(), e);
            }
            return hover;
        }

        /** The texts that something draws. Those with a percentage also come with their place, [text, x, y], because it tells which slot they belong to. */
        private static List<String> drawn(Runnable draw, JsonArray percents) {
            Drawn.start();
            try {
                draw.run();
                List<String> all = new ArrayList<>();
                for (Drawn.Text t : Drawn.texts) {
                    all.add(t.text);
                    if (!PERCENT.matcher(t.text).find()) continue;
                    JsonArray at = new JsonArray();
                    at.add(Names.plain(t.text));
                    at.add(t.x);
                    at.add(t.y);
                    percents.add(at);
                }
                return all;
            } finally {
                Drawn.stop();
            }
        }

        private static void add(JsonObject r, String name, Set<String> texts) {
            JsonArray a = new JsonArray();
            for (String t : texts) {
                String plain = Names.plain(t);
                if (!plain.isEmpty()) a.add(plain);
            }
            if (a.size() > 0) r.add(name, a);
        }

        private void draw(String what, Object target, Class<?> type, String method, Object... more) {
            try {
                Object[] args = new Object[more.length + 1];
                args[0] = client;
                System.arraycopy(more, 0, args, 1, more.length);
                for (Method m : type.getMethods()) {
                    if (m.getName().equals(method) && m.getParameterCount() == args.length) m.invoke(target, args);
                }
            } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
                problem(what, e);
            }
        }

        private <V> void group(IIngredientType<V> type, IGuiIngredientGroup<V> group, JsonArray slots) throws ReflectiveOperationException {
            Field f = ModBench.findField(group.getClass(), "tooltipCallback");
            @SuppressWarnings("unchecked")
            ITooltipCallback<V> tip = (ITooltipCallback<V>) f.get(group);
            Map<Integer, ? extends mezz.jei.api.gui.IGuiIngredient<V>> all = new TreeMap<>(group.getGuiIngredients());
            for (Map.Entry<Integer, ? extends mezz.jei.api.gui.IGuiIngredient<V>> e : all.entrySet()) {
                List<V> options = e.getValue().getAllIngredients();
                if (options.isEmpty()) continue;
                JsonObject s = new JsonObject();
                s.addProperty("i", e.getKey());
                if (!e.getValue().isInput()) s.addProperty("out", true);
                Rectangle at = (Rectangle) ModBench.findField(e.getValue().getClass(), "rect").get(e.getValue());
                JsonArray xy = new JsonArray();
                xy.add(at.x);
                xy.add(at.y);
                s.add("at", xy);
                if (!options(type, options, s)) continue;
                Set<String> names = new HashSet<>();
                for (V v : options) if (v != null) names.add(bare(type, v));
                contents.put(s, names);
                if (tip != null) {
                    List<String> lines = new ArrayList<>();
                    try {
                        V first = options.stream().filter(java.util.Objects::nonNull).findFirst().get();
                        lines.add("");  // callbacks change or follow the name of the item
                        tip.onTooltip(e.getKey(), e.getValue().isInput(), first, lines);
                    } catch (RuntimeException | LinkageError x) {
                        problem("slot texts of " + type.getIngredientClass().getName(), x);
                    }
                    add(s, "tip", new LinkedHashSet<>(lines));
                }
                potion(options, s);
                slots.add(s);
            }
        }

        /** Some categories call every slot an input. What the recipe itself says about its results is right. */
        @SuppressWarnings({"rawtypes", "unchecked"})
        private <T extends IRecipeWrapper> void results(IRecipeCategory<T> c, T wrapper, JsonArray slots) {
            for (JsonElement s : slots) if (s.getAsJsonObject().has("out")) return;
            JsonArray results = new JsonArray();
            try {
                Ingredients plain = new Ingredients();
                wrapper.getIngredients(plain);
                for (IIngredientType type : ingredients.getRegisteredIngredientTypes()) {
                    for (Object options : plain.getOutputs(type)) slot(type, (List) options, true, results);
                }
            } catch (RuntimeException | LinkageError e) {
                problem("results of " + c.getUid(), e);
            }
            for (JsonElement result : results) {
                JsonObject x = result.getAsJsonObject();
                boolean found = false;
                for (int i = slots.size() - 1; i >= 0 && !found; i--) {
                    JsonObject s = slots.get(i).getAsJsonObject();
                    found = !s.has("out") && Objects.equals(s.get("is"), x.get("is")) && Objects.equals(s.get("list"), x.get("list"));
                    if (found) s.addProperty("out", true);
                }
                if (!found) slots.add(x);
            }
        }

        /**
         * Some pages put fuel, an upgrade or blocks of the structure where the results are, and a few mix up the two sides. "side" is what the recipe itself
         * says about such a slot: "in", "out", or "none" when the recipe names it nowhere. harness/jei_dump.py uses it. Slots that agree have no such field.
         */
        @SuppressWarnings({"rawtypes", "unchecked"})
        private <T extends IRecipeWrapper> void sides(IRecipeCategory<T> c, T wrapper, JsonArray slots) {
            Set<String> in = new HashSet<>();
            Set<String> out = new HashSet<>();
            try {
                Ingredients plain = new Ingredients();
                wrapper.getIngredients(plain);
                for (IIngredientType type : ingredients.getRegisteredIngredientTypes()) {
                    for (Object options : plain.getInputs(type)) for (Object v : (List) options) if (v != null) in.add(bare(type, v));
                    for (Object options : plain.getOutputs(type)) for (Object v : (List) options) if (v != null) out.add(bare(type, v));
                }
            } catch (RuntimeException | LinkageError e) {
                problem("sides of " + c.getUid(), e);
                return;
            }
            if (out.isEmpty()) return;
            for (JsonElement e : slots) {
                JsonObject s = e.getAsJsonObject();
                Set<String> here = contents.get(s);
                if (here == null) continue;
                boolean isIn = !Collections.disjoint(in, here);
                boolean isOut = !Collections.disjoint(out, here);
                if (s.has("out") && !isOut) s.addProperty("side", isIn ? "in" : "none");
                else if (!s.has("out") && isOut && !isIn) s.addProperty("side", "out");
            }
        }

        /** The name of something without its amount and tag. */
        private <V> String bare(IIngredientType<V> type, V v) {
            if (v instanceof ItemStack) return Items.id((ItemStack) v) + ":" + ((ItemStack) v).func_77960_j();
            if (v instanceof FluidStack) return "fluid " + ((FluidStack) v).getFluid().getName();
            try {
                return ingredients.getIngredientHelper(type).getUniqueId(v);
            } catch (RuntimeException | LinkageError e) {
                return String.valueOf(v);
            }
        }

        /** A fluid with a tag, such as a potion, has a name of its own that its id does not tell. */
        private void potion(List<?> options, JsonObject s) {
            Set<String> names = new LinkedHashSet<>();
            for (Object v : options) {
                if (!(v instanceof FluidStack) || ((FluidStack) v).tag == null) continue;
                try {
                    names.add(((FluidStack) v).getLocalizedName());
                } catch (RuntimeException | LinkageError e) {
                    problem("name of the fluid " + ((FluidStack) v).getFluid().getName(), e);
                }
            }
            if (names.isEmpty() || names.size() > MOST_NAMES) return;
            if (s.has("tip")) for (JsonElement line : s.getAsJsonArray("tip")) names.add(line.getAsString());
            add(s, "tip", names);
        }

        private <V> void slot(IIngredientType<V> type, List<V> options, boolean out, JsonArray slots) {
            JsonObject s = new JsonObject();
            if (out) s.addProperty("out", true);
            if (options(type, options, s)) slots.add(s);
        }

        /** Writes what fits into a slot. Lists come back in many recipes, so they get a number. */
        private <V> boolean options(IIngredientType<V> type, List<V> options, JsonObject s) {
            List<String> names = new ArrayList<>();
            for (V v : options) if (v != null) names.add(text(type, v));
            if (names.isEmpty()) return false;
            if (names.size() == 1) {
                s.addProperty("is", names.get(0));
            } else {
                JsonArray a = new JsonArray();
                names.forEach(a::add);
                Integer known = lists.get(a.toString());
                if (known == null) lists.put(a.toString(), known = lists.size());
                s.addProperty("list", known);
            }
            return true;
        }

        private static String id(ItemStack s) {
            return Items.id(s) + ":" + (s.func_77960_j() == 32767 ? "*" : s.func_77960_j()) + (s.func_77942_o() ? s.func_77978_p().toString() : "");
        }

        /** "3x mod:name:meta{tag}" for items, "1000 water" for fluids, and "TYPE 5 name" for what else there is, such as gases. */
        private <V> String text(IIngredientType<V> type, V v) {
            if (v instanceof ItemStack) return ((ItemStack) v).func_190916_E() + "x " + id((ItemStack) v);
            if (v instanceof FluidStack) return "fluid " + ((FluidStack) v).amount + " " + ((FluidStack) v).getFluid().getName();
            IIngredientHelper<V> helper = ingredients.getIngredientHelper(type);
            String name = v.getClass().getSimpleName();
            try {
                name += amount(v) + " " + Names.plain(helper.getDisplayName(v)) + " [" + helper.getUniqueId(v) + "]";
            } catch (RuntimeException | LinkageError e) {
                problem("name of " + v.getClass().getName(), e);
                name += " " + v;
            }
            return name;
        }

        private static String amount(Object v) {
            for (String field : new String[] {"amount", "count", "quantity"}) {
                try {
                    return " " + ModBench.findField(v.getClass(), field).get(v);
                } catch (ReflectiveOperationException | RuntimeException e) {
                    // It has another name.
                }
            }
            for (String method : new String[] {"getAmount", "getCount", "getQuantity"}) {
                try {
                    return " " + v.getClass().getMethod(method).invoke(v);
                } catch (ReflectiveOperationException | RuntimeException e) {
                    // It has none.
                }
            }
            return "";
        }

        /** Every item and fluid of the list at the side of the screen, with its name and tooltip. */
        private JsonArray all() {
            JsonArray out = new JsonArray();
            IngredientBlacklistInternal hidden;
            try {
                hidden = (IngredientBlacklistInternal) ModBench.findField(IngredientRegistry.class, "blacklist").get(ingredients);
            } catch (ReflectiveOperationException e) {
                throw new IllegalStateException(e);
            }
            for (IIngredientType<?> type : ingredients.getRegisteredIngredientTypes()) list(type, hidden, out);
            Set<String> had = new HashSet<>();
            for (JsonElement e : out) had.add(e.getAsJsonObject().get("id").getAsString());
            for (Fluid f : FluidRegistry.getRegisteredFluids().values()) {
                if (had.contains(f.getName())) continue;  // the viewer lists only some of them, but recipes show the names of all
                JsonObject o = new JsonObject();
                o.addProperty("type", "FluidStack");
                o.addProperty("id", f.getName());
                try {
                    o.addProperty("name", Names.plain(new FluidStack(f, 1000).getLocalizedName()));
                } catch (RuntimeException | LinkageError e) {
                    problem("name of the fluid " + f.getName(), e);
                }
                out.add(o);
            }
            return out;
        }

        /** What a client writes under every item that has it, as numbers: the value in EMC, and what a food fills. */
        private static void values(ItemStack s, Object emc, JsonObject o) throws ReflectiveOperationException {
            if (emc != null) {
                long value = (Long) Inside.call(emc, "getValue", s);
                if (value > 0) o.addProperty("emc", value);
            }
            if (s.func_77973_b() instanceof ItemFood) {
                ItemFood food = (ItemFood) s.func_77973_b();
                o.addProperty("food", food.func_150905_g(s));
                o.addProperty("saturation", Math.round(food.func_150906_h(s) * 100) / 100.0);
            }
        }

        private <V> void list(IIngredientType<V> type, IngredientBlacklistInternal hidden, JsonArray out) {
            Object emc = null;
            try {
                if (Parts.has(EMC)) emc = Inside.call(Inside.type(EMC), "getEMCProxy");
            } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
                problem("EMC", e);
            }
            IIngredientHelper<V> helper = ingredients.getIngredientHelper(type);
            for (V v : ingredients.getAllIngredients(type)) {
                try {
                    JsonObject o = new JsonObject();
                    if (v instanceof ItemStack) {
                        ItemStack s = (ItemStack) v;
                        o.addProperty("id", id(s));
                        o.addProperty("name", Names.of(s));
                        JsonArray tip = new JsonArray();
                        for (String line : Tips.lines(s, player)) tip.add(line);
                        if (tip.size() > 0) o.add("tip", tip);
                        JsonArray ores = new JsonArray();
                        for (String g : Items.oreNames(s)) ores.add(g);
                        if (ores.size() > 0) o.add("ores", ores);
                        if (s.func_77976_d() != 64) o.addProperty("stack", s.func_77976_d());
                        if (s.func_77984_f()) o.addProperty("durability", s.func_77958_k());
                        try {
                            values(s, emc, o);
                        } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
                            problem("values of an item", e);
                        }
                    } else {
                        o.addProperty("type", type.getIngredientClass().getSimpleName());
                        o.addProperty("id", v instanceof FluidStack ? ((FluidStack) v).getFluid().getName() : helper.getUniqueId(v));
                        o.addProperty("name", Names.plain(helper.getDisplayName(v)));
                    }
                    if (hidden.isIngredientBlacklisted(v, helper)) o.add("hidden", new JsonPrimitive(true));
                    out.add(o);
                } catch (RuntimeException | LinkageError e) {
                    problem("list of " + type.getIngredientClass().getName(), e);
                }
            }
        }
    }
}
