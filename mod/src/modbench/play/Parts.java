package modbench.play;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/**
 * The parts of the campaign that belong to single mods. The classes of a mod that a pack may lack are named only in
 * parts, in adapters and in RecipeIndex (tests/test_mod_parts.py), because a missing one ends the code that names it.
 */
public final class Parts {
    /** The class of a part, and a class of its mod that shows that the mod is there. They are called in this order. */
    private static final String[][] KNOWN = {
        {"Quests", "betterquesting.api.api.QuestingAPI"},
        {"Excavation", "oreexcavation.network.PacketExcavation"},
        {"Overlay", "mcp.mobius.waila.api.impl.MetaDataProvider"},
        {"Screens", "modbench.core.CorePlugin"},
        {"PackTips", "crafttweaker.api.tooltip.IngredientTooltips"},
        {"JeiIndex", "mezz.jei.api.IModPlugin"},
        {"Multiblocks", "blusunrize.immersiveengineering.api.MultiblockHandler"},
        {"Thaumaturgy", "thaumcraft.api.ThaumcraftApi"},
        {"Lexicon", "vazkii.botania.common.lexicon.page.PageMultiblock"},
        {"PlacesOfPower", "com.shinoow.abyssalcraft.api.energy.structure.StructureHandler"},
        {"Witchcraft", "com.bewitchment.api.registry.Ritual"},
        {"BloodAltar", "WayofTime.bloodmagic.altar.AltarTier"},
        {"Ceremonies", "pokefenn.totemic.tileentity.totem.StateStartup"},
        {"Teams", "com.feed_the_beast.ftblib.lib.data.Universe"},
        {"Claims", "com.feed_the_beast.ftbutilities.net.MessageClaimedChunksModify"},
        {"Teleports", "com.feed_the_beast.ftbutilities.data.FTBUtilitiesPlayerData"},
        {"Stages", "net.darkhax.itemstages.ItemStages"},
        {"RecipeStages", "com.blamejared.recipestages.recipes.RecipeStage"},
        {"Probe", "mcjty.theoneprobe.network.PacketGetInfo"},
        {"Dimensions", "fi.dy.masa.justenoughdimensions.config.DimensionConfig"},
        {"Computers", "li.cil.oc.server.machine.Machine"},
        {"Storage", "com.raoulvdberge.refinedstorage.container.ContainerGrid"},
        {"Logic", "org.cyclops.integrateddynamics.inventory.container.ContainerLogicProgrammerBase"},
        {"Space", "micdoodle8.mods.galacticraft.core.entities.player.GCPlayerStats"},
        {"Discoveries", "com.mjr.planetprogression.handlers.capabilities.CapabilityStatsHandler"},
        {"Elevators", "xyz.vsngamer.elevator.network.TeleportHandler"},
        {"Squeezers", "shadows.squeezer.MessageSetSqueeze"},
        {"Attunement", "hellfirepvp.astralsorcery.common.tile.TileAttunementAltar"},
        {"Radiation", "nc.radiation.RadiationHelper"},
    };

    /** These run on the client code of the mods, which only a pack with "client" in pack.json has. */
    private static final List<String> OF_CLIENT = Arrays.asList("Overlay", "JeiIndex", "Screens", "Attunement", "Witchcraft");

    static final List<Part> ALL = new ArrayList<>();
    private static final JsonArray LOADED = new JsonArray();
    private static final JsonObject FAILED = new JsonObject();

    static {
        for (String[] known : KNOWN) {
            if (!has(known[1]) || OF_CLIENT.contains(known[0]) && !has("modbench.core.ClientSide")) continue;
            try {
                ALL.add((Part) Class.forName("modbench.play." + known[0]).getDeclaredConstructor().newInstance());
                loaded(known[0]);
            } catch (ReflectiveOperationException | LinkageError e) {
                failed(known[0], e);
            }
        }
    }

    private Parts() { }

    /** Whether the game has this class. It is only looked for, not loaded. */
    public static boolean has(String type) {
        return Parts.class.getClassLoader().getResource(type.replace('.', '/') + ".class") != null;
    }

    public static void loaded(String name) {
        LOADED.add(name);
    }

    /** The mod is there in a version that this code does not fit. The game goes on without the part. */
    public static void failed(String name, Throwable e) {
        e.printStackTrace();
        FAILED.addProperty(name, String.valueOf(e));
    }

    /** For the harness: a part that failed must not go unnoticed. */
    static JsonObject report() {
        JsonObject o = new JsonObject();
        o.add("loaded", LOADED);
        o.add("failed", FAILED);
        return o;
    }
}
