package modbench.play;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import hellfirepvp.astralsorcery.common.base.WellLiquefaction;
import hellfirepvp.astralsorcery.common.constellation.IConstellation;
import hellfirepvp.astralsorcery.common.constellation.IMajorConstellation;
import hellfirepvp.astralsorcery.common.constellation.star.StarLocation;
import hellfirepvp.astralsorcery.common.crafting.altar.AltarRecipeRegistry;
import hellfirepvp.astralsorcery.common.crafting.altar.recipes.TraitRecipe;
import hellfirepvp.astralsorcery.common.crafting.grindstone.GrindstoneRecipeRegistry;
import hellfirepvp.astralsorcery.common.crafting.infusion.InfusionRecipeRegistry;
import hellfirepvp.astralsorcery.common.data.research.ResearchManager;
import hellfirepvp.astralsorcery.common.integrations.ModIntegrationJEI;
import hellfirepvp.astralsorcery.common.integrations.mods.jei.altar.AltarTraitRecipeWrapper;
import hellfirepvp.astralsorcery.common.item.ItemConstellationPaper;
import hellfirepvp.astralsorcery.common.lib.MultiBlockArrays;
import hellfirepvp.astralsorcery.common.structure.array.PatternBlockArray;
import hellfirepvp.astralsorcery.common.tile.TileAttunementAltar;
import io.netty.buffer.ByteBuf;
import java.lang.reflect.Field;
import java.util.Collection;
import java.util.HashMap;
import java.util.Map;
import java.util.UUID;
import modbench.ModBench;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.item.ItemStack;
import net.minecraft.tileentity.TileEntity;
import net.minecraft.util.math.BlockPos;
import net.minecraftforge.fml.relauncher.Side;

/** Astral Sorcery: its structures, and a player on the attunement altar. The client answers the altar, flies the camera around it and then asks for the attunement. */
final class Attunement implements Part {
    /** Two circles of 200 points with two ticks for each. */
    private static final int FLIGHT = 800;
    private final Field constellation;

    /** The recipes of the scripts are in lists of their own, and only a client gives them to the recipe viewer. */
    @Override
    public void viewer() {
        InfusionRecipeRegistry.mtRecipes.forEach(ModIntegrationJEI::addRecipe);
        GrindstoneRecipeRegistry.mtRecipes.forEach(ModIntegrationJEI::addRecipe);
        WellLiquefaction.mtLiquefactions.values().forEach(ModIntegrationJEI::addRecipe);
        AltarRecipeRegistry.mtRecipes.values().forEach(l -> l.forEach(ModIntegrationJEI::addRecipe));
    }

    /** The viewer draws the stars of the constellation behind the recipe. */
    @Override
    public void viewerText(Object recipe, Collection<String> lines) {
        if (!(recipe instanceof AltarTraitRecipeWrapper)) return;
        try {
            IConstellation c = ((TraitRecipe) ModBench.findField(AltarTraitRecipeWrapper.class, "recipe").get(recipe)).getRequiredConstellation();
            if (c != null) lines.add("Constellation in focus: " + Names.translated(c.getUnlocalizedName()));
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }

    private static final class Flight {
        final TileAttunementAltar altar;
        int left = FLIGHT;

        Flight(TileAttunementAltar altar) {
            this.altar = altar;
        }
    }

    private final Map<UUID, Flight> flights = new HashMap<>();
    private final Map<UUID, Boolean> asked = new HashMap<>();

    Attunement() throws NoSuchFieldException {
        constellation = ModBench.findField(TileAttunementAltar.class, "activeFound");
    }

    private IConstellation found(TileAttunementAltar altar) {
        try {
            return (IConstellation) constellation.get(altar);
        } catch (IllegalAccessException e) {
            throw new IllegalStateException(e);
        }
    }

    @Override
    public void fromServer(Bot bot, String channel, ByteBuf data) {
        Class<?> message = Bot.message(channel, data);
        if (message != null && message.getSimpleName().equals("PktAttunementAltarState")) asked.put(bot.player().func_110124_au(), true);
    }

    @Override
    public void clientTick(Bot bot) {
        EntityPlayerMP p = bot.player();
        UUID id = p.func_110124_au();
        Flight f = flights.get(id);
        if (asked.remove(id) != null && f == null) {
            for (BlockPos pos : BlockPos.func_177980_a(p.func_180425_c().func_177982_a(-2, -2, -2), p.func_180425_c().func_177982_a(2, 2, 2))) {
                TileEntity t = p.field_70170_p.func_175625_s(pos);
                if (!(t instanceof TileAttunementAltar) || ((TileAttunementAltar) t).getMode() != 0) continue;
                ((TileAttunementAltar) t).markPlayerStartCameraFlight(p);
                flights.put(id, new Flight((TileAttunementAltar) t));
                return;
            }
        }
        if (f == null) return;
        IConstellation found = found(f.altar);
        if (f.altar.func_145837_r() || f.altar.getMode() != 1 || p.field_70128_L) {
            flights.remove(id);
        } else if (--f.left <= 0) {
            flights.remove(id);
            if (found instanceof IMajorConstellation) f.altar.askForAttunement(p, (IMajorConstellation) found);
        }
    }

    @Override
    public void structures(Structures out) {
        for (Field f : MultiBlockArrays.class.getDeclaredFields()) {
            if (f.getType() != PatternBlockArray.class) continue;
            try {
                f.setAccessible(true);
                PatternBlockArray pattern = (PatternBlockArray) f.get(null);
                if (pattern == null) continue;
                Structures.Layout l = out.layout("astralsorcery:" + f.getName().replaceFirst("^pattern", "")).note("Astral Sorcery.");
                pattern.getPattern().forEach((pos, block) -> l.put(pos.func_177958_n(), pos.func_177956_o(), pos.func_177952_p(), block.state));
                l.done();
            } catch (IllegalAccessException e) {
                throw new IllegalStateException(e);
            }
        }
    }

    @Override
    public void status(EntityPlayerMP p, JsonObject status) {
        Flight f = flights.get(p.func_110124_au());
        if (f != null) status.addProperty("attuning", "the altar lifts you; stay here for " + (f.left + 19) / 20 + " more seconds");
        sparks(p, status);
    }

    /** A player who holds the paper of a constellation that is discovered sees sparks around the altar, where the relays belong. */
    private void sparks(EntityPlayerMP p, JsonObject status) {
        IConstellation held = paper(p.func_184614_ca());
        if (held == null) held = paper(p.func_184592_cb());
        if (held == null || !ResearchManager.getProgress(p, Side.SERVER).hasConstellationDiscovered(held.getUnlocalizedName())) return;
        for (TileEntity t : p.field_70170_p.field_147482_g) {
            if (!(t instanceof TileAttunementAltar) || p.func_174818_b(t.func_174877_v()) > 250 || found((TileAttunementAltar) t) != null) continue;
            JsonArray places = new JsonArray();
            for (StarLocation star : held.getStars()) {
                BlockPos pos = t.func_174877_v().func_177982_a(star.x / 2 - 7, 0, star.y / 2 - 7);
                JsonArray xyz = new JsonArray();
                for (int i : new int[] {pos.func_177958_n(), pos.func_177956_o(), pos.func_177952_p()}) xyz.add(i);
                if (!places.contains(xyz)) places.add(xyz);
            }
            status.add("blue_sparks", places);
            return;
        }
    }

    private static IConstellation paper(ItemStack s) {
        return s.func_77973_b() instanceof ItemConstellationPaper ? ItemConstellationPaper.getConstellation(s) : null;
    }
}
