package modbench.play.windows;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import modbench.Items;
import modbench.play.Names;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.inventory.Container;
import net.minecraft.inventory.Slot;
import net.minecraft.item.Item;
import net.minecraft.item.ItemStack;
import net.minecraft.nbt.NBTTagCompound;
import net.minecraft.nbt.NBTTagList;
import net.minecraft.util.NonNullList;
import net.minecraftforge.fluids.FluidStack;
import slimeknights.mantle.inventory.BaseContainer;
import slimeknights.tconstruct.library.TinkerRegistry;
import slimeknights.mantle.util.RecipeMatch;
import slimeknights.tconstruct.library.materials.Material;
import slimeknights.tconstruct.library.modifiers.IModifier;
import slimeknights.tconstruct.library.modifiers.ModifierNBT;
import slimeknights.tconstruct.library.modifiers.TinkerGuiException;
import slimeknights.tconstruct.library.smeltery.ISmelteryTankHandler;
import slimeknights.tconstruct.library.tinkering.IToolStationDisplay;
import slimeknights.tconstruct.library.tinkering.PartMaterialType;
import slimeknights.tconstruct.library.tools.IToolPart;
import slimeknights.tconstruct.library.tools.ToolCore;
import slimeknights.tconstruct.library.utils.TagUtil;
import slimeknights.tconstruct.library.utils.ToolBuilder;
import slimeknights.tconstruct.smeltery.network.SmelteryFluidClicked;
import slimeknights.tconstruct.smeltery.tileentity.TileHeatingStructure;
import slimeknights.tconstruct.smeltery.tileentity.TileHeatingStructureFuelTank;
import slimeknights.tconstruct.smeltery.tileentity.TileMultiblock;
import slimeknights.tconstruct.smeltery.tileentity.TileTank;
import slimeknights.tconstruct.tools.common.inventory.ContainerPartBuilder;
import slimeknights.tconstruct.tools.common.inventory.ContainerStencilTable;
import slimeknights.tconstruct.tools.common.inventory.ContainerToolForge;
import slimeknights.tconstruct.tools.common.inventory.ContainerToolStation;
import slimeknights.tconstruct.tools.common.network.PartCrafterSelectionPacket;
import slimeknights.tconstruct.tools.common.network.StencilTableSelectionPacket;
import slimeknights.tconstruct.tools.common.network.ToolStationSelectionPacket;
import slimeknights.tconstruct.tools.common.network.ToolStationTextPacket;

/** Tinkers' Construct: the tables for patterns, parts and tools, and the smeltery. */
final class TinkerWindows implements WindowPart {
    private static final String REPAIR = "repair or modify";

    @Override
    public boolean add(EntityPlayerMP p, Container open, Buttons b) {
        if (open instanceof ContainerStencilTable) stencils(p, (ContainerStencilTable) open, b);
        else if (open instanceof ContainerPartBuilder) parts(p, (ContainerPartBuilder) open, b);
        else if (open instanceof ContainerToolStation) tools(p, (ContainerToolStation) open, b);
        else if (open instanceof BaseContainer && ((BaseContainer<?>) open).getTile() instanceof ISmelteryTankHandler) smeltery(p, (BaseContainer<?>) open, b);
        else return false;
        return true;
    }

    /** The part that a pattern is for. */
    private static String partOf(ItemStack pattern) {
        Item part = slimeknights.tconstruct.library.tools.Pattern.getPartFromTag(pattern);
        return part == null ? "blank" : String.valueOf(part.getRegistryName());
    }

    private static void stencils(EntityPlayerMP p, ContainerStencilTable c, Buttons b) {
        Map<String, ItemStack> all = new LinkedHashMap<>();
        for (ItemStack s : TinkerRegistry.getStencilTableCrafting()) all.put(partOf(s), s);
        ItemStack now = c.craftResult.func_70301_a(0);
        b.choice("pattern", now.func_190926_b() ? null : partOf(now), all.keySet(),
                name -> new StencilTableSelectionPacket(all.get(name)).handleServerSafe(p.field_71135_a));
        b.show("hint", "put blank patterns into slot 0, press pattern with the part that you want, and take the result from slot 1");
    }

    private static void parts(EntityPlayerMP p, ContainerPartBuilder c, Buttons b) {
        if (c.patternChest != null) {
            Map<String, ItemStack> all = new LinkedHashMap<>();
            for (int i = 0; i < c.patternChest.func_70302_i_(); i++) {
                ItemStack s = c.patternChest.func_70301_a(i);
                if (!s.func_190926_b()) all.put(partOf(s), s);
            }
            // The part crafter is a part builder next to a stencil table and a crafting station: only then the buttons are there.
            if (c.isPartCrafter() && !all.isEmpty()) {
                b.choice("pattern", null, all.keySet(), name -> new PartCrafterSelectionPacket(all.get(name)).handleServerSafe(p.field_71135_a));
            }
        }
        List<Slot> slots = c.field_75151_b;
        ItemStack pattern = slots.get(2).func_75211_c();
        b.show("hint", "slot 2 takes the pattern, slots 3 and 4 the material; the part comes out of slot 0 and the rest of slot 1");
        if (pattern.func_190926_b()) return;
        b.show("pattern", partOf(pattern));
        NonNullList<ItemStack> material = NonNullList.func_191196_a();
        for (int i = 3; i <= 4; i++) material.add(slots.get(i).func_75211_c().func_77946_l());
        try {
            ToolBuilder.tryBuildToolPart(pattern.func_77946_l(), material, false);
        } catch (TinkerGuiException e) {
            b.show("error", clean(e.getMessage()));
        }
        Item part = slimeknights.tconstruct.library.tools.Pattern.getPartFromTag(pattern);
        if (!(part instanceof IToolPart)) return;
        b.show("cost", ((IToolPart) part).getCost() / (float) Material.VALUE_Ingot);
        for (Material m : TinkerRegistry.getAllMaterials()) {
            java.util.Optional<RecipeMatch.Match> found = m.matches(material);
            if (!found.isPresent()) continue;
            b.show("material", Names.plain(m.getLocalizedName()));
            // As many as the slots hold, not only the first match.
            int one = 0;
            for (ItemStack s : material) {
                java.util.Optional<RecipeMatch.Match> each = m.matches(s);
                if (each.isPresent()) one += each.get().amount * s.func_190916_E();
            }
            b.show("material_value", one / (float) Material.VALUE_Ingot);
            break;
        }
    }

    private static void tools(EntityPlayerMP p, ContainerToolStation c, Buttons b) {
        Set<ToolCore> all = new LinkedHashSet<>(c instanceof ContainerToolForge ? TinkerRegistry.getToolForgeCrafting() : TinkerRegistry.getToolStationCrafting());
        Map<String, ToolCore> names = new LinkedHashMap<>();
        for (ToolCore t : all) names.put(String.valueOf(t.getRegistryName()), t);
        List<String> choices = new ArrayList<>(names.keySet());
        choices.add(REPAIR);
        ToolCore now = selected(c);
        b.choice("tool", now == null ? REPAIR : String.valueOf(now.getRegistryName()), choices, name -> {
            ToolCore tool = names.get(name);
            new ToolStationSelectionPacket(tool, tool == null ? 6 : tool.getRequiredComponents().size()).handleServerSafe(p.field_71135_a);
        });
        b.text("name", c.toolName, "the name of the tool, or an empty text", name -> new ToolStationTextPacket(name).handleServerSafe(p.field_71135_a));
        ItemStack first = c.func_75139_a(0).func_75211_c();
        ItemStack result = c.getResult();
        if (now != null && result.func_190926_b()) {
            JsonArray parts = new JsonArray();
            List<PartMaterialType> needed = now.getRequiredComponents();
            for (int i = 0; i < needed.size(); i++) {
                JsonObject o = new JsonObject();
                o.addProperty("slot", i);
                JsonArray any = new JsonArray();
                for (IToolPart part : needed.get(i).getPossibleParts()) if (part instanceof Item) any.add(String.valueOf(((Item) part).getRegistryName()));
                o.add("takes", any);
                o.addProperty("filled", needed.get(i).isValid(c.func_75139_a(i).func_75211_c()));
                parts.add(o);
            }
            b.show("parts", parts);
        } else if (now == null) {
            b.show("hint", "slot 0 takes the tool, the slots after it what repairs, changes or improves it");
        }
        // The window tells why there is no result.
        if (result.func_190926_b() && !first.func_190926_b()) {
            NonNullList<ItemStack> inputs = NonNullList.func_191196_a();
            for (int i = 1; i < 6 && c.func_75139_a(i).field_75224_c == c.func_75139_a(0).field_75224_c; i++) inputs.add(c.func_75139_a(i).func_75211_c().func_77946_l());
            try {
                if (first.func_77973_b() instanceof ToolCore) {
                    ToolBuilder.tryReplaceToolParts(first.func_77946_l(), inputs, false);
                    ToolBuilder.tryModifyTool(inputs, first.func_77946_l(), false);
                }
            } catch (TinkerGuiException e) {
                b.show("error", clean(e.getMessage()));
            }
        }
        ItemStack shown = result.func_190926_b() ? first : result;
        if (shown.func_77973_b() instanceof IToolStationDisplay) {
            List<String> lines = new ArrayList<>();
            for (String line : ((IToolStationDisplay) shown.func_77973_b()).getInformation(shown)) lines.add(clean(line));
            NBTTagList modifiers = TagUtil.getModifiersTagList(shown);
            for (int i = 0; i < modifiers.func_74745_c(); i++) {
                NBTTagCompound tag = modifiers.func_150305_b(i);
                IModifier m = TinkerRegistry.getModifier(ModifierNBT.readTag(tag).identifier);
                if (m != null && !m.isHidden()) lines.add(clean(m.getTooltip(tag, true) + ": " + m.getLocalizedDesc()));
            }
            b.show(result.func_190926_b() ? "tool" : "result", lines);
        }
    }

    private static ToolCore selected(ContainerToolStation c) {
        try {
            return (ToolCore) modbench.ModBench.findField(c.getClass(), "selectedTool").get(c);
        } catch (ReflectiveOperationException e) {
            return null;
        }
    }

    private static void smeltery(EntityPlayerMP p, BaseContainer<?> c, Buttons b) {
        Object tile = c.getTile();
        List<FluidStack> fluids = ((ISmelteryTankHandler) tile).getTank().getFluids();
        JsonArray a = new JsonArray();
        List<String> names = new ArrayList<>();
        int all = 0;
        for (FluidStack f : fluids) {
            names.add(f.getFluid().getName());
            JsonObject o = new JsonObject();
            o.addProperty("fluid", f.getFluid().getName());
            o.addProperty("name", Names.plain(f.getLocalizedName()));
            o.addProperty("mb", f.amount);
            all += f.amount;
            a.add(o);
        }
        b.show("fluids_from_the_bottom", a);
        b.show("mb", all + " of " + ((ISmelteryTankHandler) tile).getTank().getCapacity());
        if (names.size() > 1) {
            b.choice("bottom_fluid", names.get(0), names, name -> new SmelteryFluidClicked(names.indexOf(name)).handleServerSafe(p.field_71135_a));
        }
        if (tile instanceof TileMultiblock) b.show("formed", ((TileMultiblock<?>) tile).isActive());
        if (tile instanceof TileHeatingStructureFuelTank) {
            TileHeatingStructureFuelTank<?> heated = (TileHeatingStructureFuelTank<?>) tile;
            JsonArray fuel = new JsonArray();
            for (net.minecraft.util.math.BlockPos pos : heated.tanks) {
                net.minecraft.tileentity.TileEntity tank = p.func_71121_q().func_175625_s(pos);
                if (!(tank instanceof TileTank)) continue;
                FluidStack f = ((TileTank) tank).getInternalTank().getFluid();
                fuel.add(f == null ? "an empty tank" : f.amount + " mB " + f.getFluid().getName());
            }
            b.show("fuel", fuel);
            b.show("temperature", heated.getTemperature());
        }
        if (tile instanceof TileHeatingStructure && tile instanceof net.minecraft.inventory.IInventory) {
            TileHeatingStructure<?> heating = (TileHeatingStructure<?>) tile;
            JsonArray items = new JsonArray();
            for (int i = 0; i < heating.func_70302_i_(); i++) {
                ItemStack s = heating.func_70301_a(i);
                if (s.func_190926_b()) continue;
                JsonObject o = new JsonObject();
                o.addProperty("item", Items.id(s));
                o.addProperty("melted", heating.canHeat(i) ? Math.round(100 * heating.getProgress(i)) + "%" : "cannot melt here, the fuel is too cold or there is no recipe");
                items.add(o);
            }
            b.show("melting", items);
        }
    }

    private static String clean(String text) {
        return Names.plain(text);
    }
}
