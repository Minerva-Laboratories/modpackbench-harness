package modbench.play;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.util.ArrayDeque;
import java.util.HashSet;
import java.util.Set;
import net.minecraft.block.Block;
import net.minecraft.block.BlockLeaves;
import net.minecraft.block.BlockLog;
import net.minecraft.block.state.IBlockState;
import net.minecraft.entity.player.EntityPlayer;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.nbt.NBTTagCompound;
import net.minecraft.util.math.BlockPos;
import net.minecraft.world.World;
import net.minecraftforge.event.world.BlockEvent;

/**
 * The referee's own proof that a player is out: a log of a grown tree, broken by hand in dimension 0 under the open sky.
 * The first one is kept in the player's data.
 */
public final class Escape {
    private static final String KEY = "modbench_escape";
    private static final String PLACED = "modbench_placed_logs";
    private static final int LARGEST_TREE = 400;
    private static final int SKY = 32;

    private final Campaign campaign;

    Escape(Campaign campaign) {
        this.campaign = campaign;
    }

    /** What campaign_status reports; null while the player is not out. */
    static JsonObject of(EntityPlayerMP p) {
        String saved = kept(p).func_74779_i(KEY);
        return saved.isEmpty() ? null : new JsonParser().parse(saved).getAsJsonObject();
    }

    /** The part of the player's data that outlives a death. */
    private static NBTTagCompound kept(EntityPlayer p) {
        NBTTagCompound data = p.getEntityData();
        if (!data.func_74764_b(EntityPlayer.PERSISTED_NBT_TAG)) {
            data.func_74782_a(EntityPlayer.PERSISTED_NBT_TAG, new NBTTagCompound());
        }
        return data.func_74775_l(EntityPlayer.PERSISTED_NBT_TAG);
    }

    private static String key(BlockPos c) {
        return "[" + c.func_177958_n() + " " + c.func_177956_o() + " " + c.func_177952_p() + "]";
    }

    /** Logs put down outside do not count, even when they touch a tree. */
    void onPlace(BlockEvent.PlaceEvent event) {
        EntityPlayer p = event.getPlayer();
        if (!campaign.plays(p) || p.field_71093_bK != 0 || !(event.getPlacedBlock().func_177230_c() instanceof BlockLog)) return;
        kept(p).func_74778_a(PLACED, kept(p).func_74779_i(PLACED) + key(event.getPos()));
    }

    void onBreak(BlockEvent.BreakEvent event) {
        EntityPlayer p = event.getPlayer();
        World w = event.getWorld();
        if (!campaign.plays(p) || p.field_71093_bK != 0 || p.func_184812_l_()) return;
        if (!(event.getState().func_177230_c() instanceof BlockLog) || kept(p).func_74764_b(KEY)) return;
        if (kept(p).func_74779_i(PLACED).contains(key(event.getPos()))) return;
        if (!openSky(w, event.getPos()) || !grown(w, event.getPos())) return;
        JsonObject o = new JsonObject();
        o.addProperty("tick", campaign.bench.ticks());
        o.addProperty("block", String.valueOf(event.getState().func_177230_c().getRegistryName()));
        o.add("pos", Look.pos(event.getPos()));
        o.add("player", Bot.vec(p.func_174791_d()));
        kept(p).func_74778_a(KEY, o.toString());
    }

    /** Nothing but the tree itself above the log. The meteor, 50 blocks higher, does not make a roof. */
    private static boolean openSky(World w, BlockPos log) {
        for (BlockPos c = log.func_177984_a(); c.func_177956_o() < log.func_177956_o() + SKY; c = c.func_177984_a()) {
            IBlockState s = w.func_180495_p(c);
            Block b = s.func_177230_c();
            if (b instanceof BlockLog || b instanceof BlockLeaves) continue;
            if (s.func_185904_a().func_76220_a()) return false;
        }
        return true;
    }

    /** Logs a player puts down have no leaves that grew: placed leaves carry decayable=false. */
    private static boolean grown(World w, BlockPos first) {
        Set<BlockPos> seen = new HashSet<>();
        ArrayDeque<BlockPos> next = new ArrayDeque<>();
        seen.add(first);
        next.add(first);
        while (!next.isEmpty() && seen.size() < LARGEST_TREE) {
            for (BlockPos c : BlockPos.func_177980_a(next.peek().func_177982_a(-1, -1, -1), next.poll().func_177982_a(1, 1, 1))) {
                IBlockState s = w.func_180495_p(c);
                if (s.func_177230_c() instanceof BlockLeaves
                        && s.func_177228_b().containsKey(BlockLeaves.field_176237_a)
                        && s.func_177229_b(BlockLeaves.field_176237_a)) return true;
                if (s.func_177230_c() instanceof BlockLog && seen.add(c)) next.add(c);
            }
        }
        return false;
    }
}
