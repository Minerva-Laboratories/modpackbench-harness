package modbench.play;

import java.lang.reflect.Field;
import modbench.ModBench;
import net.minecraft.util.math.BlockPos;
import vazkii.botania.api.BotaniaAPI;
import vazkii.botania.api.lexicon.LexiconEntry;
import vazkii.botania.api.lexicon.LexiconPage;
import vazkii.botania.api.lexicon.multiblock.Multiblock;
import vazkii.botania.api.lexicon.multiblock.component.MultiblockComponent;
import vazkii.botania.common.lexicon.page.PageMultiblock;

/** Botania: the structures in the Lexica Botania. */
final class Lexicon implements Part {
    private final Field shown;

    Lexicon() throws NoSuchFieldException {
        shown = ModBench.findField(PageMultiblock.class, "mb");
    }

    @Override
    public void structures(Structures out) {
        for (LexiconEntry entry : BotaniaAPI.getAllEntries()) {
            for (LexiconPage page : entry.pages) {
                if (!(page instanceof PageMultiblock)) continue;
                String name = entry.getUnlocalizedName().replaceFirst("^.*\\.", "");
                Structures.Layout l = out.layout("botania:" + name).note("Botania, " + Names.translated(entry.getUnlocalizedName()) + " in the Lexica Botania.");
                try {
                    for (MultiblockComponent c : ((Multiblock) shown.get(page)).getComponents()) {
                        BlockPos pos = c.getRelativePosition();
                        l.put(pos.func_177958_n(), pos.func_177956_o(), pos.func_177952_p(), c.getBlockState());
                    }
                } catch (IllegalAccessException e) {
                    throw new IllegalStateException(e);
                }
                l.done();
            }
        }
    }
}
