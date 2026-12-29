package modbench.play;

import blusunrize.immersiveengineering.api.MultiblockHandler;
import blusunrize.immersiveengineering.api.crafting.IngredientStack;
import com.google.gson.JsonArray;
import net.minecraft.item.ItemStack;

/** Immersive Engineering: the machines that are built from many blocks, as its manual shows them. */
final class Multiblocks implements Part {
    @Override
    public void structures(Structures out) {
        for (MultiblockHandler.IMultiblock m : MultiblockHandler.getMultiblocks()) {
            ItemStack[][][] s = m.getStructureManual();
            if (s == null) continue;
            Structures.Layout l = out.layout(m.getUniqueName()).note("Immersive Engineering. The Engineer's Manual says which block to hit with the hammer to form it, and from which side.");
            for (int y = 0; y < s.length; y++) {
                for (int z = 0; z < s[y].length; z++) {
                    for (int x = 0; x < s[y][z].length; x++) {
                        if (s[y][z][x] != null && !s[y][z][x].func_190926_b()) l.put(x, y, z, Structures.id(s[y][z][x]));
                    }
                }
            }
            JsonArray materials = new JsonArray();
            for (IngredientStack i : m.getTotalMaterials()) {
                if (i == null) continue;
                if (i.oreName != null) materials.add(i.inputSize + "x ore:" + i.oreName);
                else if (!i.getExampleStack().func_190926_b()) materials.add(i.inputSize + "x " + Structures.id(i.getExampleStack()));
            }
            l.materials(materials).done();
        }
    }
}
