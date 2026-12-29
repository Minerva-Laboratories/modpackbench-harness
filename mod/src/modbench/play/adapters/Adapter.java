package modbench.play.adapters;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.minecraft.block.state.IBlockState;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.tileentity.TileEntity;
import net.minecraft.util.math.BlockPos;

/**
 * What one mod shows and lets a player change in its own windows. A player reaches the block when these methods
 * run. set() must do no more than the server does for a click on the real button.
 */
public interface Adapter {
    /** The block an adapter works on. The tile entity can be null. */
    final class Target {
        public final BlockPos pos;
        public final IBlockState state;
        public final TileEntity tile;

        public Target(BlockPos pos, IBlockState state, TileEntity tile) {
            this.pos = pos;
            this.state = state;
            this.tile = tile;
        }
    }

    boolean handles(EntityPlayerMP player, Target target);

    /** Whether a setting is one of this adapter. The others are buttons of the window. */
    default boolean takes(String setting) {
        return true;
    }

    /** Details of the window. "settings" maps each setting to its present value and the allowed values. */
    JsonObject describe(EntityPlayerMP player, Target target);

    /** Change a setting. Throws modbench.play.Refused with a reason that a player could know. */
    void set(EntityPlayerMP player, Target target, String setting, JsonElement value);
}
