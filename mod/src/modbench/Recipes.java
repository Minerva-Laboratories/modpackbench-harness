package modbench;

import cofh.thermalexpansion.util.managers.machine.FurnaceManager;
import cofh.thermalexpansion.util.managers.machine.PulverizerManager;
import cofh.thermalexpansion.util.managers.machine.SawmillManager;
import cofh.thermalexpansion.util.managers.machine.SmelterManager;
import cofh.thermalexpansion.util.managers.machine.TransposerManager;
import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import net.minecraft.item.ItemStack;
import net.minecraftforge.fluids.FluidStack;

/** The live machine recipe table, as a player would read it in JEI. */
final class Recipes {
    private static final int LIMIT = 60;

    private final String query;
    private final List<JsonObject> found = new ArrayList<>();

    private Recipes(String query) {
        this.query = query.toLowerCase();
    }

    static JsonObject find(String query, String machine) {
        Recipes r = new Recipes(query);
        if (machine == null || machine.equals("furnace")) {
            for (FurnaceManager.FurnaceRecipe x : FurnaceManager.getRecipeList(false)) {
                r.add("furnace", x.getEnergy(), null, 0, x.getOutput(), null, x.getInput());
            }
        }
        if (machine == null || machine.equals("pulverizer")) {
            for (PulverizerManager.PulverizerRecipe x : PulverizerManager.getRecipeList()) {
                r.add("pulverizer", x.getEnergy(), x.getSecondaryOutput(), x.getSecondaryOutputChance(),
                        x.getPrimaryOutput(), null, x.getInput());
            }
        }
        if (machine == null || machine.equals("sawmill")) {
            for (SawmillManager.SawmillRecipe x : SawmillManager.getRecipeList()) {
                r.add("sawmill", x.getEnergy(), x.getSecondaryOutput(), x.getSecondaryOutputChance(),
                        x.getPrimaryOutput(), null, x.getInput());
            }
        }
        if (machine == null || machine.equals("smelter")) {
            for (SmelterManager.SmelterRecipe x : SmelterManager.getRecipeList()) {
                r.add("smelter", x.getEnergy(), x.getSecondaryOutput(), x.getSecondaryOutputChance(),
                        x.getPrimaryOutput(), null, x.getPrimaryInput(), x.getSecondaryInput());
            }
        }
        if (machine == null || machine.equals("transposer")) {
            for (TransposerManager.TransposerRecipe x : TransposerManager.getFillRecipeList()) {
                r.add("transposer", x.getEnergy(), null, 0, x.getOutput(), x.getFluid(), x.getInput());
            }
        }
        // The managers keep recipes in hash maps, so their order changes from one start to the next.
        r.found.sort(Comparator.comparing(JsonObject::toString));
        JsonArray shown = new JsonArray();
        for (JsonObject o : r.found.subList(0, Math.min(LIMIT, r.found.size()))) shown.add(o);
        JsonObject out = new JsonObject();
        out.add("recipes", shown);
        if (r.found.size() > LIMIT) out.addProperty("not_shown", r.found.size() - LIMIT);
        return out;
    }

    private void add(String machine, int energy, ItemStack secondary, int chance, ItemStack output,
                     FluidStack fluid, ItemStack... inputs) {
        boolean match = matches(output) || matches(secondary)
                || fluid != null && fluid.getFluid().getName().contains(query);
        for (ItemStack i : inputs) match |= matches(i);
        if (!match) return;
        JsonObject o = new JsonObject();
        o.addProperty("machine", machine);
        JsonArray in = new JsonArray();
        for (ItemStack i : inputs) in.add(Items.json(i));
        o.add("inputs", in);
        if (fluid != null) o.addProperty("fluid", fluid.getFluid().getName() + " " + fluid.amount + " mB");
        o.add("output", Items.json(output));
        if (secondary != null && !secondary.func_190926_b()) {
            o.add("secondary_output", Items.json(secondary));
            o.addProperty("secondary_chance_percent", chance);
        }
        o.addProperty("energy_rf", energy);
        found.add(o);
    }

    private boolean matches(ItemStack s) {
        if (s == null || s.func_190926_b()) return false;
        if (Items.id(s).contains(query) || s.func_82833_r().toLowerCase().contains(query)) return true;
        for (String g : Items.oreNames(s)) {
            if (g.toLowerCase().contains(query)) return true;
        }
        return false;
    }
}
