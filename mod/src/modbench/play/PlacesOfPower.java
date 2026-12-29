package modbench.play;

import com.shinoow.abyssalcraft.api.energy.structure.IPlaceOfPower;
import com.shinoow.abyssalcraft.api.energy.structure.StructureHandler;
import com.shinoow.abyssalcraft.lib.util.RitualUtil;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import modbench.ModBench;
import net.minecraft.block.state.IBlockState;
import net.minecraft.util.math.BlockPos;

/** AbyssalCraft: the ritual altar and the places of power in the Necronomicon. */
final class PlacesOfPower implements Part {
    @Override
    public void structures(Structures out) {
        for (IPlaceOfPower place : StructureHandler.instance().getStructures()) {
            IBlockState[][][] data = place.getRenderData();
            if (data == null) continue;
            BlockPos on = place.getActivationPointForRender();
            Structures.Layout l = out.layout("abyssalcraft:" + place.getIdentifier()).note("AbyssalCraft, " + Names.translated("ac.structure." + place.getIdentifier() + ".name")
                    + ". " + Names.translated(place.getDescription()) + " Blocks: " + Names.translated(place.getRequiredBlockNames())
                    + " Sneak and use the Necronomicon (book type " + place.getBookType() + " or higher) on the block at x " + on.func_177958_n() + ", y " + on.func_177956_o() + ", z " + on.func_177952_p() + ".");
            for (int y = 0; y < data.length; y++) {
                for (int x = 0; x < data[y].length; x++) {
                    for (int z = 0; z < data[y][x].length; z++) if (data[y][x][z] != null) l.put(x, y, z, data[y][x][z]);
                }
            }
            l.done();
        }
        altar(out);
    }

    /** The nine blocks that become the altar and its pedestals (RitualUtil.tryAltar). The book shows them as a picture. */
    private static void altar(Structures out) {
        Map<?, ?> blocks;
        try {
            blocks = (Map<?, ?>) ModBench.findField(RitualUtil.class, "ritualBlocks").get(null);
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
        List<String> names = new ArrayList<>();
        blocks.forEach((state, book) -> names.add(Structures.id((IBlockState) state) + " (book type " + book + ")"));
        Collections.sort(names);
        Structures.Layout l = out.layout("abyssalcraft:ritual_altar").note("AbyssalCraft. All nine blocks of the same kind, nothing else on their level inside the circle and one block around it. "
                + "Sneak and use the Necronomicon on the one in the middle: it becomes the altar and the others pedestals. The same click starts the ritual later. The book has to be yours: open it once. Each kind wants a book of its type or higher: " + String.join(", ", names) + ".");
        l.put(0, 0, 0, "ritual block, the altar");
        for (int[] at : new int[][] {{3, 0}, {-3, 0}, {0, 3}, {0, -3}, {2, 2}, {2, -2}, {-2, 2}, {-2, -2}}) l.put(at[0], 0, at[1], "ritual block, a pedestal");
        l.done();
    }
}
