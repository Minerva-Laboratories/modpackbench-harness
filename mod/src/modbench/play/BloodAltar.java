package modbench.play;

import WayofTime.bloodmagic.altar.AltarComponent;
import WayofTime.bloodmagic.altar.AltarTier;
import WayofTime.bloodmagic.altar.ComponentType;
import WayofTime.bloodmagic.api.impl.BloodMagicAPI;
import java.util.LinkedHashSet;
import java.util.Set;
import net.minecraft.block.state.IBlockState;
import net.minecraft.util.math.BlockPos;

/** Blood Magic: what stands around the blood altar in each tier. */
final class BloodAltar implements Part {
    @Override
    public void structures(Structures out) {
        for (AltarTier tier : AltarTier.values()) {
            if (tier == AltarTier.ONE) continue;
            Structures.Layout l = out.layout("bloodmagic:altar_tier_" + (tier.ordinal() + 1))
                    .note("Blood Magic. Any rune fits where a blood rune stands, but upgrades count only at some places. A pillar can be of any solid block.").put(0, 0, 0, "bloodmagic:altar:0");
            for (AltarComponent c : tier.getAltarComponents()) {
                BlockPos pos = c.getOffset();
                l.put(pos.func_177958_n(), pos.func_177956_o(), pos.func_177952_p(), name(c.getComponent()));
            }
            l.done();
        }
    }

    private static String name(ComponentType type) {
        if (type == ComponentType.NOTAIR) return "any solid block";
        if (type == ComponentType.BLOODRUNE) return "bloodmagic:blood_rune:*";
        Set<String> all = new LinkedHashSet<>();
        for (IBlockState s : BloodMagicAPI.INSTANCE.getComponentStates(type)) all.add(Structures.id(s));
        return String.join(" | ", all);
    }
}
