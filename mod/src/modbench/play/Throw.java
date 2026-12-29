package modbench.play;

import java.util.Random;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.util.math.AxisAlignedBB;
import net.minecraft.util.math.BlockPos;

/** How to throw an item so that it falls into a basin: the flight as the game counts it (EntityPlayer.dropItem and EntityItem), tried for many angles. */
final class Throw {
    private static final double SPEED = 0.3;
    private static final double GRAVITY = 0.04;
    private static final double DRAG = 0.98;
    /** How far from the middle of the block the item may come down: the rim of a cauldron is two pixels wide, and half an item as well. */
    private static final double INSIDE = 0.25;
    private static final int TRIES = 60;
    private static final double SURE = 0.6;

    private Throw() { }

    /** Yaw and pitch. */
    static float[] aim(EntityPlayerMP p, BlockPos basin) {
        AxisAlignedBB box = p.field_70170_p.func_180495_p(basin).func_185890_d(p.field_70170_p, basin);
        double top = basin.func_177956_o() + (box == null ? 1 : box.field_72337_e);
        double x = basin.func_177958_n() + 0.5 - p.field_70165_t;
        double z = basin.func_177952_p() + 0.5 - p.field_70161_v;
        double away = Math.sqrt(x * x + z * z);
        double from = p.field_70163_u + p.func_70047_e() - 0.3 - top;
        if (away > 6) throw new Refused("that is too far for a throw; stand two blocks from it");
        int best = 0;
        double most = 0;
        for (int pitch = -84; pitch <= 88; pitch += 4) {
            double hits = hits(pitch, away, from);
            if (hits > most) {
                most = hits;
                best = pitch;
            }
        }
        if (most < SURE) throw new Refused("a throw from here would often miss; stand one or two blocks from it, at the same height or one higher");
        return new float[] {(float) Math.toDegrees(Math.atan2(-x, z)), best};
    }

    /** The part of the throws that come down inside. */
    private static double hits(int pitch, double away, double from) {
        Random random = new Random(1);
        int in = 0;
        for (int i = 0; i < TRIES; i++) {
            double turn = random.nextDouble() * 2 * Math.PI;
            double spread = 0.02 * random.nextDouble();
            double ahead = SPEED * Math.cos(Math.toRadians(pitch)) + Math.cos(turn) * spread;
            double side = Math.sin(turn) * spread;
            double up = -SPEED * Math.sin(Math.toRadians(pitch)) + 0.1 + (random.nextDouble() - random.nextDouble()) * 0.1;
            double a = 0;
            double s = 0;
            double y = from;
            for (int t = 0; t < 100; t++) {
                up -= GRAVITY;
                a += ahead;
                s += side;
                y += up;
                if (y <= 0) {
                    if (Math.abs(a - away) < INSIDE && Math.abs(s) < INSIDE) in++;
                    break;
                }
                ahead *= DRAG;
                side *= DRAG;
                up *= DRAG;
            }
        }
        return in / (double) TRIES;
    }
}
