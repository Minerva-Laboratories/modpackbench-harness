package benchfilm;

import net.minecraft.entity.Entity;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.RayTraceResult;
import net.minecraft.util.math.Vec3d;
import net.minecraft.world.World;

/**
 * A camera that keeps the player in view inside small rooms. It looks from his head in many directions and takes the one
 * with the most free space, preferring the space behind him, and stays there until another one is clearly better.
 */
class Follow {
    private static final double FAR = 4.5;
    private static final double MARGIN = 0.25;
    private Vec3d place;
    private Vec3d wanted;
    private Vec3d focus;

    /** x, y, z of the lens, yaw, pitch. "seconds" is the film time since the last call; 0 or less jumps to the best place. */
    double[] next(World world, Entity body, float partial, double seconds) {
        double x = mix(body.field_70142_S, body.field_70165_t, partial);
        double y = mix(body.field_70137_T, body.field_70163_u, partial);
        double z = mix(body.field_70136_U, body.field_70161_v, partial);
        Vec3d head = new Vec3d(x, y + body.func_70047_e(), z);
        double yaw = Math.toRadians(body.field_70177_z);
        Vec3d ahead = new Vec3d(-Math.sin(yaw), 0, Math.cos(yaw));
        Vec3d look = head.func_72441_c(ahead.field_72450_a * 0.5, -0.45, ahead.field_72449_c * 0.5);
        boolean cut = seconds <= 0 || place == null || place.func_72438_d(head) > 12;

        Vec3d best = null;
        double most = -1;
        for (int turn = 0; turn < 24; turn++) {
            for (int up = 0; up < 5; up++) {
                double a = turn * Math.PI / 12;
                double b = Math.toRadians(5 + 15 * up);
                Vec3d way = new Vec3d(-Math.sin(a) * Math.cos(b), Math.sin(b), Math.cos(a) * Math.cos(b));
                double free = free(world, head, way);
                double score = score(world, head, way, free, ahead);
                if (score > most) {
                    most = score;
                    best = head.func_178787_e(way.func_186678_a(free));
                }
            }
        }
        if (cut) {
            wanted = place = best;
            focus = look;
        } else {
            Vec3d now = wanted.func_178788_d(head);
            double length = Math.max(0.01, now.func_72433_c());
            Vec3d way = now.func_186678_a(1 / length);
            double free = free(world, head, way);
            double score = score(world, head, way, free, ahead);
            wanted = most > score + 1.0 ? best : head.func_178787_e(way.func_186678_a(free));
            place = place.func_178787_e(wanted.func_178788_d(place).func_186678_a(1 - Math.exp(-2.5 * seconds)));
            focus = focus.func_178787_e(look.func_178788_d(focus).func_186678_a(1 - Math.exp(-5 * seconds)));
        }
        Vec3d out = place.func_178788_d(head);
        double length = Math.max(0.01, out.func_72433_c());
        Vec3d way = out.func_186678_a(1 / length);
        // On its way to a better place the lens can pass a wall, which would press it against his head: go there at once instead.
        if (free(world, head, way) < 1.5 && wanted.func_72438_d(head) > 2) {
            place = wanted;
            focus = look;
            out = place.func_178788_d(head);
            length = Math.max(0.01, out.func_72433_c());
            way = out.func_186678_a(1 / length);
        }
        Vec3d lens = head.func_178787_e(way.func_186678_a(Math.min(length, free(world, head, way))));
        Vec3d view = focus.func_178788_d(lens);
        double flat = Math.sqrt(view.field_72450_a * view.field_72450_a + view.field_72449_c * view.field_72449_c);
        return new double[] {lens.field_72450_a, lens.field_72448_b, lens.field_72449_c,
            Math.toDegrees(Math.atan2(-view.field_72450_a, view.field_72449_c)),
            Math.toDegrees(-Math.atan2(view.field_72448_b, flat))};
    }

    /** Far away, behind the player, a little from above, and nothing in front of his body. */
    private static double score(World world, Vec3d head, Vec3d way, double free, Vec3d ahead) {
        double out = free - 0.9 * (way.field_72450_a * ahead.field_72450_a + way.field_72449_c * ahead.field_72449_c)
            - Math.abs(Math.asin(way.field_72448_b) - 0.45) * 0.8;
        Vec3d lens = head.func_178787_e(way.func_186678_a(free));
        for (int side = -1; side <= 1; side++) {
            Vec3d part = head.func_72441_c(-way.field_72449_c * 0.3 * side, side == 0 ? -0.9 : -0.4, way.field_72450_a * 0.3 * side);
            if (world.func_147447_a(lens, part, false, true, false) != null) {
                out -= 0.7;
            }
        }
        return out;
    }

    /** How far the lens can go from the head in this direction. */
    private static double free(World world, Vec3d head, Vec3d way) {
        Vec3d end = head.func_178787_e(way.func_186678_a(FAR + MARGIN));
        RayTraceResult hit = world.func_147447_a(head, end, false, true, false);
        BlockPos inside = new BlockPos(head);
        if (hit != null && inside.equals(hit.func_178782_a())) {
            // his head is in a block that does not fill its space, like a cocoa pod: it does not count
            double out = 0;
            while (out < 1.8 && inside.equals(new BlockPos(head.func_178787_e(way.func_186678_a(out))))) {
                out += 0.05;
            }
            hit = world.func_147447_a(head.func_178787_e(way.func_186678_a(out)), end, false, true, false);
        }
        double far = hit == null ? FAR + MARGIN : hit.field_72307_f.func_72438_d(head);
        return Math.max(0.3, far - MARGIN);
    }

    static double mix(double from, double to, float part) {
        return from + (to - from) * part;
    }
}
