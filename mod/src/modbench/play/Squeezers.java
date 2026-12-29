package modbench.play;

import modbench.play.adapters.Gui;
import net.minecraft.block.state.IBlockState;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.util.math.BlockPos;
import net.minecraft.world.World;
import org.cyclops.integrateddynamics.block.BlockSqueezer;
import shadows.squeezer.MessageSetSqueeze;

/** The squeezer patch: the player's client finds out that he landed on a squeezer. The speed is that of his real movement. */
final class Squeezers implements Part {
    /** A slower fall does not press the squeezer (shadows.squeezer.SqueezerPatch.onLanded). */
    private static final double SOFT = -0.37;

    @Override
    public void onGround(Bot bot, double fall) {
        if (fall > SOFT) return;
        EntityPlayerMP p = bot.player();
        World w = p.field_70170_p;
        BlockPos pos = new BlockPos(p.field_70165_t, p.field_70163_u - 0.2, p.field_70161_v);
        IBlockState state = w.func_180495_p(pos);
        BlockSqueezer block = BlockSqueezer.getInstance();
        if (state.func_177230_c() != block) return;
        if (p.field_70163_u - pos.func_177956_o() - block.getRelativeTopPositionTop(w, pos, state) > 0.1f) return;
        int steps = 1 + (int) Math.floor((-fall + SOFT) * 5);
        int height = Math.min(7, state.func_177229_b(BlockSqueezer.HEIGHT) + steps);
        Gui.send(p, new MessageSetSqueeze.Handler(), new MessageSetSqueeze(pos, height));
    }
}
