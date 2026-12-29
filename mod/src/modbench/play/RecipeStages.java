package modbench.play;

import com.blamejared.recipestages.recipes.RecipeStage;
import net.minecraft.item.crafting.IRecipe;

/** Recipe Stages: a recipe behind a stage is wrapped in one of the mod. */
final class RecipeStages implements Part {
    @Override
    public IRecipe unwrap(IRecipe recipe) {
        return recipe instanceof RecipeStage ? ((RecipeStage) recipe).getRecipe() : null;
    }

    @Override
    public int[] size(IRecipe recipe) {
        if (!(recipe instanceof RecipeStage) || ((RecipeStage) recipe).isShapeless()) return null;
        return new int[] {((RecipeStage) recipe).getWidth(), ((RecipeStage) recipe).getHeight()};
    }
}
