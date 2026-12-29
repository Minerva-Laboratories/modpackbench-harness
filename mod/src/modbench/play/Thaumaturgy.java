package modbench.play;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import modbench.ModBench;
import net.minecraft.block.Block;
import net.minecraft.block.material.Material;
import net.minecraft.block.state.IBlockState;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.item.ItemStack;
import net.minecraft.item.crafting.IRecipe;
import net.minecraft.item.crafting.Ingredient;
import net.minecraft.nbt.NBTBase;
import net.minecraft.tileentity.TileEntity;
import net.minecraft.util.ResourceLocation;
import net.minecraft.util.math.BlockPos;
import net.minecraft.world.World;
import net.minecraftforge.common.DimensionManager;
import net.minecraftforge.common.crafting.IShapedRecipe;
import net.minecraftforge.fml.common.registry.ForgeRegistries;
import net.minecraftforge.oredict.OreIngredient;
import thaumcraft.api.ThaumcraftApi;
import thaumcraft.api.aspects.Aspect;
import thaumcraft.api.aspects.AspectList;
import thaumcraft.api.aspects.IAspectContainer;
import thaumcraft.api.capabilities.IPlayerWarp;
import thaumcraft.api.capabilities.ThaumcraftCapabilities;
import thaumcraft.api.crafting.CrucibleRecipe;
import thaumcraft.api.crafting.IArcaneRecipe;
import thaumcraft.api.crafting.IDustTrigger;
import thaumcraft.api.crafting.IThaumcraftRecipe;
import thaumcraft.api.crafting.InfusionRecipe;
import thaumcraft.api.items.IGogglesDisplayExtended;
import thaumcraft.api.research.ResearchCategories;
import thaumcraft.api.research.ResearchEntry;
import thaumcraft.common.items.tools.ItemSanityChecker;
import thaumcraft.common.items.tools.ItemThaumometer;
import thaumcraft.common.lib.crafting.DustTriggerOre;
import thaumcraft.common.lib.crafting.DustTriggerSimple;
import thaumcraft.common.lib.crafting.ThaumcraftCraftingManager;
import thaumcraft.common.lib.events.ServerEvents;
import thaumcraft.common.lib.utils.EntityUtils;
import thaumcraft.common.tiles.essentia.TileJarFillable;
import thaumcraft.common.world.aura.AuraChunk;
import thaumcraft.common.world.aura.AuraHandler;
import thaumcraft.common.world.aura.AuraThread;
import thaumcraft.common.world.aura.AuraWorld;

/** Thaumcraft: aspects of items and blocks, the aura, and the constructs that the Thaumonomicon shows. The client draws all this as pictures. */
final class Thaumaturgy implements Part {
    /** With shift held over an item in a window. */
    @Override
    public void tooltip(EntityPlayerMP p, ItemStack stack, List<String> lines) {
        AspectList all = ThaumcraftCraftingManager.getObjectTags(stack);
        if (all != null && all.size() > 0) lines.add("Aspects: " + text(all));
    }

    private static String text(AspectList all) {
        List<String> each = new ArrayList<>();
        for (Aspect a : all.getAspectsSortedByAmount()) if (a != null) each.add(all.getAmount(a) + " " + a.getTag());
        return String.join(", ", each);
    }

    // --- Time ----------------------------------------------------------------------------------------------

    private static final int AURA_STEP = 20;
    private final Clocks clock = new Clocks();
    private final Map<Integer, AuraThread> auras = new HashMap<>();
    private int ticks;

    /** The aura of a dimension moves in a thread of its own once in a real second, and some waits are real seconds too. Both go by the game's time here. */
    @Override
    public void tick(ModBench bench) {
        long drift = clock.drift();
        try {
            for (String[] stamps : new String[][] {{"thaumcraft.common.lib.events.EssentiaHandler", "sourcesDelay"}, {"thaumcraft.common.items.casters.CasterManager", "cooldownServer"},
                {"thaumcraft.common.lib.events.PlayerEvents", "nextCycle"}}) {
                @SuppressWarnings("unchecked")
                Map<Object, Long> all = (Map<Object, Long>) ModBench.findField(Class.forName(stamps[0]), stamps[1]).get(null);
                Clocks.move(all, drift);
            }
            for (Map.Entry<Integer, AuraThread> e : ServerEvents.auraThreads.entrySet()) {
                if (auras.get(e.getKey()) == e.getValue()) continue;
                // The thread ends when its dimension is gone. Ours takes its place, so the mod starts no other one.
                AuraThread own = new AuraThread(e.getKey());
                auras.put(e.getKey(), own);
                AuraThread old = e.setValue(own);
                old.dim = Integer.MIN_VALUE;
            }
            if (++ticks % AURA_STEP != 0) return;
            auras.keySet().retainAll(ServerEvents.auraThreads.keySet());
            for (AuraThread own : auras.values()) step(own);
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }

    /** One round of AuraThread.run. */
    private static void step(AuraThread own) throws ReflectiveOperationException {
        AuraWorld auras = AuraHandler.getAuraWorld(own.dim);
        World world = DimensionManager.getWorld(own.dim);
        if (auras == null || world == null) return;
        int moon = world.field_73011_w.func_76559_b(world.func_72912_H().func_76073_f());
        float vis = ((float[]) ModBench.findField(AuraThread.class, "phaseTable").get(own))[moon];
        ModBench.findField(AuraThread.class, "phaseVis").setFloat(own, vis);
        ModBench.findField(AuraThread.class, "phaseMax").setFloat(own, 1 + ((float[]) ModBench.findField(AuraThread.class, "maxTable").get(own))[moon]);
        ModBench.findField(AuraThread.class, "phaseFlux").setFloat(own, 0.25f - vis);
        Method round = AuraThread.class.getDeclaredMethod("processAuraChunk", AuraWorld.class, AuraChunk.class);
        round.setAccessible(true);
        for (AuraChunk c : auras.getAuraChunks().values()) round.invoke(own, auras, c);
    }

    // --- Recipes of the Thaumonomicon -----------------------------------------------------------------------

    @Override
    public void recipes(Pages out) {
        String mod = "Thaumcraft";
        out.category("thaumcraft.arcane_workbench", "Arcane Workbench", mod, "thaumcraft:arcane_workbench:0");
        out.category("thaumcraft.crucible", "Crucible", mod, "thaumcraft:crucible:0");
        out.category("thaumcraft.infusion", "Arcane Infusion", mod, "thaumcraft:infusion_matrix:0");
        out.category("thaumcraft.salis_mundus", "Salis Mundus used on a block", mod, "thaumcraft:salis_mundus:0");
        for (IRecipe r : ForgeRegistries.RECIPES.getValuesCollection()) {
            if (!(r instanceof IArcaneRecipe) || r.func_77571_b().func_190926_b()) continue;
            IArcaneRecipe arcane = (IArcaneRecipe) r;
            Pages.Page page = out.page("thaumcraft.arcane_workbench");
            int wide = r instanceof IShapedRecipe ? ((IShapedRecipe) r).getRecipeWidth() : 3;
            if (!(r instanceof IShapedRecipe)) page.shapeless();
            List<Ingredient> in = r.func_192400_c();
            for (int i = 0; i < in.size(); i++) page.in(18 * (i % wide), 18 * (i / wide), in.get(i));
            if (arcane.getCrystals() != null) each(arcane.getCrystals(), " vis crystal of ", page);
            research(page.out(r.func_77571_b()).text("Vis: " + arcane.getVis()), arcane.getResearch());
        }
        for (IThaumcraftRecipe r : new LinkedHashSet<>(ThaumcraftApi.getCraftingRecipes().values())) {
            if (r instanceof CrucibleRecipe) {
                CrucibleRecipe c = (CrucibleRecipe) r;
                Pages.Page page = out.page("thaumcraft.crucible").in(0, 0, c.getCatalyst());
                each(c.getAspects(), " essentia ", page);
                research(page.out(c.getRecipeOutput()), c.getResearch());
            } else if (r instanceof InfusionRecipe) {
                InfusionRecipe c = (InfusionRecipe) r;
                ItemStack made = made(c);
                if (made == null || made.func_190926_b()) continue;
                Pages.Page page = out.page("thaumcraft.infusion").in(0, 0, c.getRecipeInput());
                for (Ingredient i : c.getComponents()) page.in(0, 0, i);
                each(c.getAspects(), " essentia ", page);
                if (!(c.getRecipeOutput() instanceof ItemStack)) page.text("The first item stays as it is and gets something more");
                research(page.out(made).text("Instability: " + c.instability).text("The first item goes on the pedestal in the middle"), c.getResearch());
            }
        }
        out.category("thaumcraft.compound_aspects", "Aspect Compounds", mod, null);
        for (Aspect a : Aspect.getCompoundAspects()) {
            Pages.Page page = out.page("thaumcraft.compound_aspects");
            for (Aspect part : a.getComponents()) page.needs("1 " + part.getTag());
            page.gives("1 " + a.getTag());
        }
        for (IDustTrigger t : IDustTrigger.triggers) dust(t, out);
    }

    /** The result of an infusion, or null. Some change the item in the middle: they put a tag into it, here into the first item that fits. */
    private static ItemStack made(InfusionRecipe c) {
        if (c.getRecipeInput() == null) return null;
        if (c.getRecipeOutput() instanceof ItemStack) return (ItemStack) c.getRecipeOutput();
        ItemStack[] first = c.getRecipeInput().func_193365_a();
        if (!(c.getRecipeOutput() instanceof Object[]) || first.length == 0) return null;
        Object[] tag = (Object[]) c.getRecipeOutput();
        ItemStack made = first[0].func_77946_l();
        made.func_77983_a((String) tag[0], (NBTBase) tag[1]);
        return made;
    }

    /** One use of the dust turns one block into another thing. Those that make a structure are in the index of structures. */
    private static void dust(IDustTrigger t, Pages out) {
        if (!(t instanceof DustTriggerSimple) && !(t instanceof DustTriggerOre)) return;
        try {
            Object target = ModBench.findField(t.getClass(), "target").get(t);
            Pages.Page page = out.page("thaumcraft.salis_mundus");
            if (target instanceof Block) page.in(new ItemStack((Block) target));
            else page.in(0, 0, new OreIngredient((String) target));
            research(page.out((ItemStack) ModBench.findField(t.getClass(), "result").get(t)), (String) ModBench.findField(t.getClass(), "research").get(t));
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }

    private static void each(AspectList all, String word, Pages.Page page) {
        for (Aspect a : all.getAspectsSortedByAmount()) if (a != null) page.needs(all.getAmount(a) + word + a.getTag());
    }

    /** The names of the entries in the book that have to be done, from a key such as FIRSTSTEPS@2&&BASEARTIFICE. */
    private static void research(Pages.Page page, String key) {
        if (key == null || key.isEmpty()) return;
        List<String> names = new ArrayList<>();
        for (String one : key.split("&&|\\|\\|")) {
            String[] stage = one.split("@");
            ResearchEntry entry = ResearchCategories.getResearch(stage[0]);
            if (entry != null) names.add(Names.plain(entry.getLocalizedName()) + (stage.length > 1 ? " (step " + stage[1] + ")" : ""));
        }
        if (!names.isEmpty()) page.text("Research: " + String.join(", ", names));
    }

    /** What goggles and the thaumometer show at a block. */
    @Override
    public void seen(Bot bot, BlockPos pos, JsonArray probe) {
        EntityPlayerMP p = bot.player();
        TileEntity tile = p.field_70170_p.func_175625_s(pos);
        boolean jar = tile instanceof TileJarFillable;  // a glass jar; everybody sees what is in it
        if (!jar && !EntityUtils.hasGoggles(p) && !thaumometer(p)) return;
        Block block = p.field_70170_p.func_180495_p(pos).func_177230_c();
        Object shows = tile instanceof IGogglesDisplayExtended ? tile : block instanceof IGogglesDisplayExtended ? block : null;
        if (shows != null && !jar) for (String s : ((IGogglesDisplayExtended) shows).getIGogglesText()) probe.add(Names.plain(s));
        if (tile instanceof IAspectContainer) {
            AspectList all = ((IAspectContainer) tile).getAspects();
            probe.add("Essentia: " + (all == null || all.size() == 0 ? "none" : text(all)));
        }
    }

    private static boolean thaumometer(EntityPlayerMP p) {
        return p.func_184614_ca().func_77973_b() instanceof ItemThaumometer || p.func_184592_cb().func_77973_b() instanceof ItemThaumometer;
    }

    @Override
    public void status(EntityPlayerMP p, JsonObject status) {
        if (thaumometer(p)) {
            JsonObject o = new JsonObject();
            o.addProperty("vis", Bot.round(AuraHandler.getVis(p.field_70170_p, p.func_180425_c())));
            o.addProperty("flux", Bot.round(AuraHandler.getFlux(p.field_70170_p, p.func_180425_c())));
            o.addProperty("usual_vis", AuraHandler.getAuraBase(p.field_70170_p, p.func_180425_c()));
            status.add("aura_of_the_chunk", o);
        }
        if (p.func_184614_ca().func_77973_b() instanceof ItemSanityChecker || p.func_184592_cb().func_77973_b() instanceof ItemSanityChecker) {
            JsonObject o = new JsonObject();
            for (IPlayerWarp.EnumWarpType t : IPlayerWarp.EnumWarpType.values()) o.addProperty(t.name().toLowerCase(Locale.ROOT), ThaumcraftCapabilities.getWarp(p).get(t));
            status.add("warp", o);
        }
    }

    @Override
    public void structures(Structures out) {
        for (Map.Entry<ResourceLocation, IThaumcraftRecipe> e : ThaumcraftApi.getCraftingRecipes().entrySet()) {
            if (!(e.getValue() instanceof ThaumcraftApi.BluePrint)) continue;
            ThaumcraftApi.BluePrint print = (ThaumcraftApi.BluePrint) e.getValue();
            thaumcraft.api.crafting.Part[][][] parts = print.getParts();
            Structures.Layout l = out.layout(e.getKey().toString())
                    .note("Thaumcraft. Needs the research " + print.getResearch() + ". Build it and use salis mundus on it. All four horizontal rotations work.");
            for (int h = 0; h < parts.length; h++) {
                for (int x = 0; x < parts[h].length; x++) {
                    for (int z = 0; z < parts[h][x].length; z++) {
                        String what = parts[h][x][z] == null ? null : name(parts[h][x][z].getSource());
                        if (what != null) l.put(x, parts.length - 1 - h, z, what);
                    }
                }
            }
            JsonArray materials = new JsonArray();
            for (ItemStack s : print.getIngredientList()) if (s != null && !s.func_190926_b()) materials.add(s.func_190916_E() + "x " + Structures.id(s));
            l.materials(materials).done();
        }
    }

    private static String name(Object source) {
        if (source instanceof ItemStack) return Structures.id((ItemStack) source);
        if (source instanceof IBlockState) return Structures.id((IBlockState) source);
        if (source instanceof Block) return ((Block) source).getRegistryName() + ":*";
        return source == Material.field_151587_i ? "minecraft:lava:0" : source == null ? null : String.valueOf(source);
    }
}
