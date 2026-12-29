package modbench.play;

import modbench.Items;
import net.darkhax.gamestages.GameStageHelper;
import net.darkhax.itemstages.ItemStages;
import net.minecraft.item.ItemStack;

/** Item Stages: the pack locks some items behind a stage. The game then swallows every click without a word. */
final class Stages implements Part {
    @Override
    public void checkHeld(Bot bot, ItemStack held) {
        String stage = held.func_190926_b() ? null : ItemStages.getStage(held);
        if (stage == null || bot.player().func_184812_l_() || GameStageHelper.hasStage(bot.player(), stage)) return;
        throw new Refused("you cannot use " + Items.id(held) + " yet: its tooltip says it needs the stage \"" + stage
                + "\". With it in hand every click does nothing; hold something else");
    }
}
