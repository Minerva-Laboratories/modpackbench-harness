package modbench.play;

import java.lang.reflect.Field;
import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.function.BiConsumer;
import modbench.ModBench;
import net.minecraft.block.state.IBlockState;
import net.minecraft.entity.Entity;
import net.minecraft.item.ItemStack;
import net.minecraft.util.ResourceLocation;
import net.minecraft.util.math.BlockPos;
import net.minecraft.world.World;

/**
 * For the export of the recipe viewer (JeiIndex.java): what its pages show only as a picture, in words, and the steps of mods that run only in a client.
 * Each piece fails for itself. A percent sign never stands here, because in the texts of a page it is the chance of a result.
 */
final class Pictures {
    /** Some blocks can be one of many. */
    private static final int MOST = 12;
    private static final String BOTANIA = "vazkii.botania.client.integration.jei.";
    private static final String ROOTS = "epicsquid.roots.integration.jei.";
    private static final String GROOVY = "com.cleanroommc.groovyscript.compat.mods.ModSupport";
    private static final String PROJECT_E = "moze_intel.projecte.integration.jei.PEJeiPlugin";
    private static final String MANUAL = "com.buuz135.industrial.book.IFManual";
    private static final String PATTERNS = "com.rwtema.extrautils2.structure.PatternRecipe";

    private Pictures() { }

    /** Adds the words for what a recipe draws. */
    static void words(Object recipe, World world, Collection<String> lines) throws ReflectiveOperationException {
        String type = recipe.getClass().getName();
        switch (type) {
            case BOTANIA + "manapool.ManaPoolRecipeWrapper": mana(recipe, "mana", 100000, lines); break;
            case BOTANIA + "runicaltar.RunicAltarRecipeWrapper": mana(recipe, "manaUsage", 100000, lines); break;
            case BOTANIA + "terrestrialagglomeration.TerrestrialAgglomerationRecipeWrapper": mana(recipe, "manaCost", 1000000, lines); break;
            case ROOTS + "shears.RunicShearsEntityWrapper":
            case ROOTS + "summon.SummonCreaturesWrapper":
                Object creature = Inside.call(Inside.get(recipe, "recipe"), "getEntity", world);
                if (creature != null) lines.add("Creature: " + Names.plain(((Entity) creature).func_70005_c_()));
                break;
            case ROOTS + "transmutation.TransmutationWrapper": transmutation(Inside.get(recipe, "recipe"), lines); break;
            case "crazypants.enderio.base.integration.jei.InfinityRecipeCategory$InfinityRecipeWrapper": scene(recipe, lines); break;
            case "crazypants.enderio.machines.integration.jei.WeatherObeliskRecipeCategory$WeatherObeliskRecipeWrapper":
                String file = ((ResourceLocation) Inside.get(Inside.get(recipe, "weather"), "resourceLocation")).func_110623_a();
                lines.add("Weather made: " + file.replaceAll(".*weather_|\\.png$", ""));
                break;
            case "com.possibletriangle.tinkersjei.StatsWrapper": stats(recipe, lines); break;
            case "slimeknights.tconstruct.plugin.jei.casting.CastingRecipeWrapper":  // the page draws the block below the faucet; import_jei.py knows these words
                Object basins = Inside.call(Inside.type("slimeknights.tconstruct.library.TinkerRegistry"), "getAllBasinCastingRecipes");
                lines.add(((List<?>) basins).contains(Inside.get(recipe, "recipe")) ? "in a Casting Basin" : "on a Casting Table");
                break;
            default:
                if (type.startsWith("org.cyclops.evilcraftcompat.modcompat.jei.") && type.contains("EnvironmentalAccumulatorRecipeJEI")) {
                    weather("Weather needed: ", Inside.call(recipe, "getInputWeather"), lines);
                    weather("Weather afterwards: ", Inside.call(recipe, "getOutputWeather"), lines);
                }
        }
    }

    /** The page of a tool material shows one of its parts for two seconds each: head, handle, extra and so on. Here are all of them. */
    private static void stats(Object recipe, Collection<String> lines) throws ReflectiveOperationException {
        Class<?> type = Inside.type("slimeknights.tconstruct.library.materials.Material");
        for (Field f : recipe.getClass().getDeclaredFields()) {
            f.setAccessible(true);
            Object material = f.get(recipe);
            if (!type.isInstance(material)) continue;
            for (Object part : (Collection<?>) Inside.call(material, "getAllStats")) {
                List<String> all = new ArrayList<>();
                for (Object line : (Collection<?>) Inside.call(part, "getLocalizedInfo")) all.add(Names.plain(String.valueOf(line)));
                lines.add("As " + Names.plain(String.valueOf(Inside.call(part, "getLocalizedName"))) + ": " + String.join(", ", all));
            }
        }
    }

    /** The bar of Botania, which has 100 steps (HUDHandler.renderManaBar). The numbers are off in the pack, so a player does not see them. */
    private static void mana(Object recipe, String field, int full, Collection<String> lines) throws ReflectiveOperationException {
        int mana = (Integer) Inside.get(recipe, field);
        lines.add("Mana: " + Math.min(100, Math.max(mana > 0 ? 1 : 0, (int) (mana * 100.0 / full))) + "/100 of the bar");
    }

    private static void weather(String what, Object weather, Collection<String> lines) {
        String name = String.valueOf(weather).toLowerCase(Locale.ROOT);
        if (!name.equals("any")) lines.add(what + (name.equals("lightning") ? "thunderstorm" : name));  // for any weather there is no picture
    }

    /** The block that changes, and the one above or below it that the change needs. */
    private static void transmutation(Object recipe, Collection<String> lines) throws ReflectiveOperationException {
        String start = blocks((List<?>) Inside.call(Inside.call(recipe, "getStartPredicate"), "matchingStates"));
        if (start != null) lines.add("Block that changes: " + start);
        Object condition = Inside.call(recipe, "getCondition");
        String place = String.valueOf(Inside.call(condition, "getPosition"));
        String there = blocks((List<?>) Inside.call(condition, "matchingStates"));
        if (there != null && !place.equals("NULL")) lines.add("Needs " + (place.equals("BELOW") ? "below" : "above") + " it: " + there);
    }

    private static String blocks(List<?> states) {
        if (states == null) return null;
        Set<String> all = new LinkedHashSet<>();
        for (Object s : states) if (s != null) all.add(Structures.id((IBlockState) s));
        List<String> some = new ArrayList<>(all).subList(0, Math.min(MOST, all.size()));
        return all.isEmpty() ? null : String.join(" or ", some) + (all.size() > MOST ? " or " + (all.size() - MOST) + " more" : "");
    }

    /** Ender IO: blocks in the world, from bottom to top. */
    private static void scene(Object recipe, Collection<String> lines) throws ReflectiveOperationException {
        Map<Integer, String> byHeight = new TreeMap<>();
        for (Object pair : (List<?>) Inside.get(Inside.get(recipe, "bsr"), "blocks")) {
            byHeight.put(((BlockPos) Inside.call(pair, "getLeft")).func_177956_o(), Structures.id((IBlockState) Inside.call(pair, "getRight")));
        }
        lines.add("In the world, from bottom to top: " + String.join(", ", byHeight.values()));
    }

    /** Some pages have a button for more of the same recipe. Each of these turns the page on; the last one goes back to the first page. */
    static List<Runnable> pages(Object recipe) throws ReflectiveOperationException {
        List<Runnable> all = new ArrayList<>();
        if (!recipe.getClass().getName().equals("com.buuz135.industrial.jei.laser.LaserRecipeWrapper")) return all;
        Field pointer = ModBench.findField(recipe.getClass(), "pointer");
        int n = ((List<?>) Inside.call(Inside.get(recipe, "entryExtended"), "getRarities")).size();
        for (int i = 1; n > 1 && i <= n; i++) {
            int page = i % n;
            all.add(() -> {
                try {
                    pointer.setInt(recipe, page);
                } catch (IllegalAccessException e) {
                    throw new IllegalStateException(e);
                }
            });
        }
        return all;
    }

    // --- Steps that JeiStarter of a client has and that are not in the interface of the viewer --------------------

    interface Step {
        void run() throws ReflectiveOperationException;
    }

    private static void each(String what, BiConsumer<String, Throwable> problem, Step step) {
        try {
            step.run();
        } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
            problem.accept(what, e);
        }
    }

    /** What the scripts of GroovyScript change in the viewer. In a client it puts itself between the steps of the start; the server has no such place. */
    private static Object groovy() throws ReflectiveOperationException {
        return Inside.call(Inside.get(Inside.type(GROOVY), "JEI"), "get");
    }

    /** After all mods have named their recipes: the machines that the scripts add to a page and take away. */
    static void registered(Object registry, BiConsumer<String, Throwable> problem) {
        if (!Parts.has(GROOVY)) return;
        each("GroovyScript: machines", problem, () -> Inside.call(Inside.get(groovy(), "catalyst"), "applyChanges", registry));
    }

    /** After the viewer has started: pages, items and texts that the scripts hide, and recipes that a mod adds only then. */
    static void started(Object ingredients, Object recipes, BiConsumer<String, Throwable> problem) {
        if (Parts.has(GROOVY)) {
            each("GroovyScript: items", problem, () -> Inside.call(Inside.get(groovy(), "ingredient"), "applyChanges", ingredients));
            each("GroovyScript: pages", problem, () -> Inside.call(Inside.get(groovy(), "category"), "applyChanges", recipes));
            each("GroovyScript: texts", problem, () -> Inside.call(Inside.get(groovy(), "description"), "applyRemovals", recipes));
        }
        if (Parts.has(PROJECT_E)) {  // PEJeiPlugin.refresh does it only in a client
            each("ProjectE: collector", problem, () -> {
                for (Object mapper : (List<?>) Inside.get(Inside.type(PROJECT_E), "mappers")) Inside.call(mapper, "refresh");
            });
        }
    }

    /** The manual of Industrial Foregoing, whose entries the viewer opens from its page of a machine. Only the client of the mod makes it. */
    static void manual(Pages out, BiConsumer<String, Throwable> problem) {
        if (!Parts.has(MANUAL)) return;
        each("Industrial Foregoing: manual", problem, () -> {
            Proxies.with(Proxies.mod("industrialforegoing"), () -> {
                each("Industrial Foregoing: making the manual", problem, () -> Inside.call(Inside.type(MANUAL), "buildManual"));
                return null;
            });
            out.category("if_manual_category", "Industrial Foregoing Manual", "Industrial Foregoing", "industrialforegoing:book_manual:0");
            for (Object category : Inside.type("com.buuz135.industrial.book.BookCategory").getEnumConstants()) {
                for (Object entry : ((Map<?, ?>) Inside.call(category, "getEntries")).values()) {
                    StringBuilder text = new StringBuilder();
                    for (Object page : (List<?>) Inside.call(entry, "getPages")) {
                        if (page.getClass().getName().endsWith(".PageText")) text.append(text.length() == 0 ? "" : " ").append(Inside.call(page, "getText"));
                    }
                    out.page("if_manual_category").in((ItemStack) Inside.call(entry, "getDisplay")).text(Names.plain(text.toString()).replaceAll("\\s+", " "));
                }
            }
        });
    }

    /** The patterns of blocks that Extra Utilities 2 turns around on a page of the viewer. */
    static void structures(Structures out) {
        if (!Parts.has(PATTERNS)) return;
        try {
            Map<String, Integer> names = new LinkedHashMap<>();
            for (Object recipe : (List<?>) Inside.get(Inside.type(PATTERNS), "recipeList")) {
                List<?> stacks = (List<?>) Inside.get(recipe, "stacks");
                String name = stacks.isEmpty() ? "extrautils2:pattern" : Structures.id((ItemStack) stacks.get(0));
                int n = names.merge(name, 1, Integer::sum);
                Structures.Layout l = out.layout(n == 1 ? name : name + " " + n).note("Extra Utilities 2. A page of the recipe viewer shows it.");
                for (Map.Entry<?, ?> block : ((Map<?, ?>) Inside.get(recipe, "posMap")).entrySet()) {
                    BlockPos pos = (BlockPos) block.getKey();
                    l.put(pos.func_177958_n(), pos.func_177956_o(), pos.func_177952_p(), (IBlockState) block.getValue());
                }
                l.done();
            }
        } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
            e.printStackTrace();
        }
    }
}
