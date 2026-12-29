package modbench.play;

import crafttweaker.api.formatting.IFormattedText;
import crafttweaker.api.item.IItemStack;
import crafttweaker.api.minecraft.CraftTweakerMC;
import crafttweaker.api.tooltip.ITooltipFunction;
import crafttweaker.api.tooltip.IngredientTooltips;
import crafttweaker.mc1120.formatting.IMCFormattedString;
import java.util.List;
import java.util.regex.Pattern;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.item.ItemStack;
import stanhebben.zenscript.util.Pair;

/** CraftTweaker: what the scripts of the pack add to tooltips and take out of them, in the order of its own client code. */
final class PackTips implements Part {
    @Override
    public void tooltip(EntityPlayerMP p, ItemStack stack, List<String> lines) {
        try {
            IItemStack item = CraftTweakerMC.getIItemStackForMatching(stack);
            if (item == null) return;
            if (IngredientTooltips.shouldClearToolTip(item) != null) lines.clear();
            for (Pattern pattern : IngredientTooltips.getTooltipsToRemove(item)) lines.removeIf(s -> pattern.matcher(s).find());
            for (Pair<IFormattedText, IFormattedText> t : IngredientTooltips.getTooltips(item)) add(lines, t.getKey());
            for (Pair<ITooltipFunction, ITooltipFunction> t : IngredientTooltips.getAdvancedTooltips(item)) add(lines, t.getKey(), item);
            for (Pair<IFormattedText, IFormattedText> t : IngredientTooltips.getShiftTooltips(item)) add(lines, t.getKey());
            for (Pair<ITooltipFunction, ITooltipFunction> t : IngredientTooltips.getAdvancedShiftTooltips(item)) add(lines, t.getKey(), item);
        } catch (RuntimeException | LinkageError e) {
            e.printStackTrace();
        }
    }

    private static void add(List<String> lines, IFormattedText text) {
        lines.add(((IMCFormattedString) text).getTooltipString());
    }

    private static void add(List<String> lines, ITooltipFunction text, IItemStack item) {
        String s = text.process(item);
        if (s != null) lines.add(s);
    }
}
