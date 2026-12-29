package modbench.play;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.nio.file.Path;
import java.util.Collection;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.BiConsumer;
import java.util.function.Function;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;
import modbench.ModBench;
import net.minecraft.entity.Entity;
import net.minecraft.entity.EntityList;
import net.minecraft.item.ItemStack;
import net.minecraft.launchwrapper.Launch;
import net.minecraft.util.ResourceLocation;
import net.minecraft.util.text.translation.LanguageMap;
import net.minecraftforge.fml.common.ModContainer;
import net.minecraftforge.fml.common.discovery.ASMDataTable;

/**
 * Just Enough Resources: its pages of mobs, chests and plants for the export of the recipe viewer. It is a mod for clients only, so the server does not have
 * it. The export gets its jar from a client of the pack, and the mod itself fills its lists from the loot tables of this server, which have the changes of
 * the scripts. So exactly the entries of the pages come out, with the numbers of the pages.
 */
final class Resources {
    private static final String ROOT = "jeresources.";
    /** What other mods tell it: the name of the mod, its class, and the methods that do it. Ores are left out, because the pack has its own list of them. */
    private static final String[][] TELLERS = {
        {"DivineRPG", "divinerpg.compat.JERCompat", "initDungeonLoot", "initMobDrops", "initPlants"},
        {"Mystical World", "epicsquid.mysticalworld.integration.jer.JERIntegration", "init"},
        {"Roots", "epicsquid.roots.integration.jer.JERIntegration", "init"},
    };

    private final Function<ItemStack, String> id;
    private final BiConsumer<String, Throwable> problem;
    private final Map<String, String> owners = new HashMap<>();

    Resources(Function<ItemStack, String> id, BiConsumer<String, Throwable> problem) {
        this.id = id;
        this.problem = problem;
    }

    private interface Step {
        void run() throws ReflectiveOperationException, IOException;
    }

    private void each(String what, Step step) {
        try {
            step.run();
        } catch (ReflectiveOperationException | IOException | RuntimeException | LinkageError e) {
            problem.accept(what, e);
        }
    }

    /** One line for each entry: {"mob": ...}, {"chest": ...} or {"plant": ...}. The world and the player of the stand-in for the client must be set. */
    JsonArray all(Path jar, ASMDataTable notes) {
        JsonArray out = new JsonArray();
        each("the jar of Just Enough Resources", () -> load(jar));
        each("the interface of Just Enough Resources", () -> give(notes));
        // From here on as CommonProxy.initCompatibility and Compatibility.init of the mod, but one step that fails does not stop the others.
        for (String registry : new String[] {"DungeonRegistry", "MobRegistry", "PlantRegistry"}) {
            each(registry, () -> Inside.call(registry(registry), "clear"));
        }
        for (String[] teller : TELLERS) {
            for (int i = 2; i < teller.length; i++) {
                String step = teller[i];
                each(teller[1] + "." + step, () -> Inside.call(Inside.type(teller[1]), step));
            }
            each("chests of " + teller[0], () -> {
                for (Object chest : ((Map<?, ?>) Inside.get(Inside.type(ROOT + "compatibility.DungeonRegistryImpl"), "rawRegisters")).keySet()) owners.putIfAbsent(String.valueOf(chest), teller[0]);
            });
        }
        for (String step : new String[] {"registerVanillaMobs", "registerDungeonLoot", "registerVanillaPlants"}) {
            each(step, () -> Inside.call(Inside.type(ROOT + "compatibility.minecraft.MinecraftCompat").getDeclaredConstructor().newInstance(), step));
        }
        for (String kind : new String[] {"Dungeon", "Mob", "Plant"}) {
            each(kind + " entries", () -> Inside.call(Inside.type(ROOT + "compatibility." + kind + "RegistryImpl"), "commit"));
        }
        each("mobs", () -> list("MobRegistry", "getMobs", out, this::mob));
        each("chests", () -> list("DungeonRegistry", "getDungeons", out, this::chest));
        each("plants", () -> list("PlantRegistry", "getAllPlants", out, this::plant));
        return out;
    }

    private static Object registry(String name) throws ReflectiveOperationException {
        return Inside.call(Inside.type(ROOT + "registry." + name), "getInstance");
    }

    /** Puts the jar on the class path. Mods have asked for these classes before, and the class loader remembers that there were none. */
    private static void load(Path jar) throws ReflectiveOperationException, IOException {
        URL found = Launch.classLoader.findResource("jeresources/JEResources.class");
        if (found == null) Launch.classLoader.addURL(jar.toUri().toURL());
        for (String field : new String[] {"invalidClasses", "negativeResourceCache"}) ((Set<?>) ModBench.findField(Launch.classLoader.getClass(), field).get(Launch.classLoader)).clear();
        try (ZipFile z = new ZipFile(jar.toFile())) {
            ZipEntry e = z.getEntry("assets/jeresources/lang/en_us.lang");
            if (e == null) return;
            try (InputStream in = z.getInputStream(e)) {
                LanguageMap.inject(in);
            }
        }
    }

    /** The mods that tell it something wait for its interface in a field with a note. */
    private void give(ASMDataTable notes) throws ReflectiveOperationException {
        Object api = Inside.call(Inside.type(ROOT + "compatibility.JERAPI"), "getInstance");
        for (ASMDataTable.ASMData d : notes.getAll(ROOT + "api.JERPlugin")) {
            each("the interface for " + d.getClassName(), () -> ModBench.findField(Inside.type(d.getClassName()), d.getObjectName()).set(null, api));
        }
    }

    private interface Entry {
        JsonObject read(Object entry) throws ReflectiveOperationException;
    }

    private void list(String registry, String method, JsonArray out, Entry read) throws ReflectiveOperationException {
        for (Object entry : (Collection<?>) Inside.call(registry(registry), method)) {
            each("an entry of " + registry, () -> out.add(read.read(entry)));
        }
    }

    private JsonObject mob(Object entry) throws ReflectiveOperationException {
        JsonObject o = new JsonObject();
        o.addProperty("mob", Names.plain((String) Inside.call(entry, "getMobName")));
        ResourceLocation key = EntityList.func_191301_a((Entity) Inside.call(entry, "getEntity"));
        ModContainer mod = key == null ? null : Proxies.mod(key.func_110624_b());
        o.addProperty("mod", mod != null ? mod.getName() : key == null ? "" : key.func_110624_b());
        if (key != null) o.addProperty("entity", key.toString());
        o.addProperty("light", Names.plain(String.valueOf(Inside.call(entry, "getLightLevel"))));
        JsonArray biomes = new JsonArray();
        for (String b : (String[]) Inside.call(entry, "getBiomes")) biomes.add(Names.plain(b));
        o.add("biomes", biomes);
        o.addProperty("xp", Names.plain((String) Inside.call(entry, "getExp")));
        JsonArray drops = new JsonArray();
        for (Object drop : (Object[]) Inside.call(entry, "getDrops")) loot(drop, drops);
        o.add("drops", drops);
        return o;
    }

    private JsonObject chest(Object entry) throws ReflectiveOperationException {
        JsonObject o = new JsonObject();
        o.addProperty("chest", Names.translated((String) Inside.call(entry, "getName")));
        o.addProperty("mod", owners.getOrDefault(String.valueOf(Inside.get(entry, "name")), "Minecraft"));
        o.addProperty("stacks", Names.plain((String) Inside.call(registry("DungeonRegistry"), "getNumStacks", entry)));
        JsonArray items = new JsonArray();
        for (Object drop : (Collection<?>) Inside.get(entry, "drops")) loot(drop, items);
        o.add("drops", items);
        return o;
    }

    /** {"id", "min", "max", "chance": share of 1, "when": [...]}. What comes out cooked when the mob burns is a second one, as on the page. */
    private void loot(Object drop, JsonArray to) throws ReflectiveOperationException {
        ItemStack cooked = (ItemStack) Inside.get(drop, "smeltedItem");
        for (boolean burns : new boolean[] {false, true}) {
            ItemStack item = burns ? cooked : (ItemStack) Inside.get(drop, "item");
            if (item == null || item.func_190926_b()) continue;
            JsonObject o = new JsonObject();
            o.addProperty("id", id.apply(item));
            o.addProperty("min", (Integer) Inside.get(drop, "minDrop"));
            o.addProperty("max", (Integer) Inside.get(drop, "maxDrop"));
            o.addProperty("chance", (Float) Inside.get(drop, "chance"));
            Set<String> when = new HashSet<>();
            for (Object line : (List<?>) Inside.call(drop, "getTooltipText", burns)) when.add(Names.plain(String.valueOf(line)));
            if ((Boolean) Inside.get(drop, "enchanted")) when.add("Enchanted");
            JsonArray sorted = new JsonArray();
            when.stream().sorted().forEach(sorted::add);
            if (sorted.size() > 0) o.add("when", sorted);
            to.add(o);
        }
    }

    private JsonObject plant(Object entry) throws ReflectiveOperationException {
        JsonObject o = new JsonObject();
        ItemStack plant = (ItemStack) Inside.call(entry, "getPlantItemStack");
        o.addProperty("plant", Names.of(plant));
        o.addProperty("id", id.apply(plant));
        int all = (Integer) Inside.call(entry, "getTotalWeight");
        JsonArray drops = new JsonArray();
        for (Object drop : (Collection<?>) Inside.call(entry, "getDrops")) {
            JsonObject d = new JsonObject();
            ItemStack item = (ItemStack) Inside.call(drop, "getDrop");
            d.addProperty("id", id.apply(item));
            String kind = String.valueOf(Inside.call(drop, "getDropKind"));
            if (kind.equals("minMax")) {
                d.addProperty("min", (Integer) Inside.call(drop, "getMinDrop"));
                d.addProperty("max", (Integer) Inside.call(drop, "getMaxDrop"));
            } else {  // PlantWrapper.getChance
                d.addProperty("chance", kind.equals("weight") ? (Integer) Inside.call(drop, "getWeight") / (float) all : (Float) Inside.call(drop, "getChance"));
            }
            drops.add(d);
        }
        o.add("drops", drops);
        return o;
    }
}
