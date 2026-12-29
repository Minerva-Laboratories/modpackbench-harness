package modbench.play;

import java.util.ArrayDeque;
import java.util.BitSet;
import java.util.Iterator;
import java.util.Set;
import net.minecraft.block.state.IBlockState;
import net.minecraft.entity.Entity;
import net.minecraft.util.EnumFacing;
import net.minecraft.util.math.AxisAlignedBB;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.Vec3d;
import net.minecraft.world.WorldServer;

/**
 * What a player can see from one point, in all directions. In a pack of small rooms that is everything in the space that is
 * connected to the player. In an open world it is what a straight line from the eyes reaches: a cave under the ground is connected
 * to the surface as well, and nobody sees the ores in it from above.
 */
final class Sight {
    /** Points of a block's side that a line is drawn to: its middle and near its corners. */
    private static final double[][] SPOTS = {{0.5, 0.5}, {0.1, 0.1}, {0.9, 0.1}, {0.1, 0.9}, {0.9, 0.9}};

    /** A set of cells in a cube around the player. Outdoors it can hold a million cells. */
    static final class Cells extends java.util.AbstractSet<BlockPos> {
        final BlockPos middle;
        final int radius;
        final int side;
        final BitSet bits = new BitSet();

        Cells(BlockPos middle, int radius) {
            this.middle = middle;
            this.radius = radius;
            this.side = 2 * radius + 1;
        }

        private int index(int cx, int cy, int cz) {
            int x = cx - middle.func_177958_n() + radius;
            int y = cy - middle.func_177956_o() + radius;
            int z = cz - middle.func_177952_p() + radius;
            return x < 0 || y < 0 || z < 0 || x >= side || y >= side || z >= side ? -1 : (x * side + y) * side + z;
        }

        boolean has(int x, int y, int z) {
            int i = index(x, y, z);
            return i >= 0 && bits.get(i);
        }

        private BlockPos cell(int i) {
            return middle.func_177982_a(i / side / side - radius, i / side % side - radius, i % side - radius);
        }

        @Override
        public boolean add(BlockPos c) {
            int i = index(c.func_177958_n(), c.func_177956_o(), c.func_177952_p());
            boolean isNew = i >= 0 && !bits.get(i);
            if (isNew) bits.set(i);
            return isNew;
        }

        @Override
        public boolean contains(Object o) {
            BlockPos c = (BlockPos) o;
            return has(c.func_177958_n(), c.func_177956_o(), c.func_177952_p());
        }

        @Override
        public int size() {
            return bits.cardinality();
        }

        @Override
        public Iterator<BlockPos> iterator() {
            return bits.stream().mapToObj(this::cell).iterator();
        }
    }

    final Cells open;
    private final Vec3d eyes;
    private final boolean lines = Rules.PACK.lineOfSight;
    private WorldServer world;
    private BlockPos start;

    Sight(Bot bot, int radius) {
        eyes = bot.player().func_174824_e(1);
        open = openCells(bot.world(), new BlockPos(eyes), radius);
    }

    /** For a few entities in an open world: only the lines to them are looked at, so nothing else may be asked of it. */
    Sight(Bot bot) {
        eyes = bot.player().func_174824_e(1);
        if (!lines) throw new IllegalStateException("this pack needs all open cells");
        open = null;
        world = bot.world();
        start = new BlockPos(eyes);
    }

    private boolean isOpen(int x, int y, int z) {
        if (open != null) return open.has(x, y, z);
        BlockPos c = new BlockPos(x, y, z);
        return c.equals(start) || world.func_175667_e(c) && !blocksView(world.func_180495_p(c));
    }

    /** The cells that are connected to the player through anything a view or a player passes. */
    private static Cells openCells(WorldServer w, BlockPos start, int radius) {
        Cells open = new Cells(start, radius);
        ArrayDeque<BlockPos> next = new ArrayDeque<>();
        open.add(start);
        next.add(start);
        while (!next.isEmpty()) {
            BlockPos c = next.poll();
            for (EnumFacing f : EnumFacing.values()) {
                BlockPos n = c.func_177972_a(f);
                if (Math.abs(n.func_177958_n() - start.func_177958_n()) > radius
                        || Math.abs(n.func_177956_o() - start.func_177956_o()) > radius
                        || Math.abs(n.func_177952_p() - start.func_177952_p()) > radius) continue;
                if (open.contains(n) || !w.func_175667_e(n) || blocksView(w.func_180495_p(n))) continue;
                open.add(n);
                next.add(n);
            }
        }
        return open;
    }

    /** Room walls are not "opaque" for the game, but nobody sees through them. */
    private static boolean blocksView(IBlockState s) {
        return s.func_185914_p() || Rules.PACK.plainBlocks.contains(String.valueOf(s.func_177230_c().getRegistryName()));
    }

    /** Every block in sight that is not air. */
    Set<BlockPos> blocks(WorldServer w) {
        Cells seen = new Cells(open.middle, open.radius + 1);
        for (BlockPos c : open) {
            if (!w.func_175623_d(c) && (!lines || line(c.func_177958_n() + 0.5, c.func_177956_o() + 0.5, c.func_177952_p() + 0.5))) seen.add(c);
            for (EnumFacing f : EnumFacing.values()) {
                BlockPos n = c.func_177972_a(f);
                if (!open.contains(n) && !seen.contains(n) && w.func_175667_e(n) && !w.func_175623_d(n) && (!lines || side(c, f))) seen.add(n);
            }
        }
        return seen;
    }

    /** Whether the side of the next block that closes this open cell in a direction is in sight. */
    private boolean side(BlockPos c, EnumFacing f) {
        double x = c.func_177958_n() + (f.func_82601_c() + 1) / 2.0;
        double y = c.func_177956_o() + (f.func_96559_d() + 1) / 2.0;
        double z = c.func_177952_p() + (f.func_82599_e() + 1) / 2.0;
        // The side points away from the player.
        if ((x - eyes.field_72450_a) * f.func_82601_c() + (y - eyes.field_72448_b) * f.func_96559_d() + (z - eyes.field_72449_c) * f.func_82599_e() <= 0) return false;
        for (double[] s : SPOTS) {
            double a = s[0];
            double b = s[1];
            // A little before the side, so that the line ends in the open cell.
            if (line(f.func_82601_c() != 0 ? x - f.func_82601_c() * 0.01 : c.func_177958_n() + a,
                    f.func_96559_d() != 0 ? y - f.func_96559_d() * 0.01 : c.func_177956_o() + (f.func_82601_c() != 0 ? a : b),
                    f.func_82599_e() != 0 ? z - f.func_82599_e() * 0.01 : c.func_177952_p() + b)) return true;
        }
        return false;
    }

    /** Whether a straight line from the eyes to a point stays in open cells. */
    private boolean line(double tx, double ty, double tz) {
        double ox = eyes.field_72450_a;
        double oy = eyes.field_72448_b;
        double oz = eyes.field_72449_c;
        int x = (int) Math.floor(ox);
        int y = (int) Math.floor(oy);
        int z = (int) Math.floor(oz);
        int ex = (int) Math.floor(tx);
        int ey = (int) Math.floor(ty);
        int ez = (int) Math.floor(tz);
        double dx = tx - ox;
        double dy = ty - oy;
        double dz = tz - oz;
        int sx = dx > 0 ? 1 : -1;
        int sy = dy > 0 ? 1 : -1;
        int sz = dz > 0 ? 1 : -1;
        double gx = dx == 0 ? Double.MAX_VALUE : Math.abs(1 / dx);
        double gy = dy == 0 ? Double.MAX_VALUE : Math.abs(1 / dy);
        double gz = dz == 0 ? Double.MAX_VALUE : Math.abs(1 / dz);
        double nx = dx == 0 ? Double.MAX_VALUE : ((sx > 0 ? x + 1 - ox : ox - x) * gx);
        double ny = dy == 0 ? Double.MAX_VALUE : ((sy > 0 ? y + 1 - oy : oy - y) * gy);
        double nz = dz == 0 ? Double.MAX_VALUE : ((sz > 0 ? z + 1 - oz : oz - z) * gz);
        for (int left = Math.abs(ex - x) + Math.abs(ey - y) + Math.abs(ez - z); ; left--) {
            if (!isOpen(x, y, z)) return false;
            if (left <= 0) return true;
            if (nx <= ny && nx <= nz) {
                x += sx;
                nx += gx;
            } else if (ny <= nz) {
                y += sy;
                ny += gy;
            } else {
                z += sz;
                nz += gz;
            }
        }
    }

    /** An entity is seen when any part of it is; a corpse can lie half inside a block. */
    boolean sees(Entity e) {
        AxisAlignedBB b = e.func_174813_aQ();
        double x = (b.field_72340_a + b.field_72336_d) / 2;
        double z = (b.field_72339_c + b.field_72334_f) / 2;
        if (lines) {
            for (double up : new double[] {0.5, 0.95, 0.05}) {
                double y = b.field_72338_b + (b.field_72337_e - b.field_72338_b) * up;
                for (double[] s : new double[][] {{x, z}, {b.field_72340_a, b.field_72339_c}, {b.field_72336_d, b.field_72334_f},
                    {b.field_72340_a, b.field_72334_f}, {b.field_72336_d, b.field_72339_c}}) {
                    if (line(s[0], y, s[1])) return true;
                }
            }
            return false;
        }
        if (open.contains(new BlockPos(e.field_70165_t, e.field_70163_u + e.field_70131_O / 2, e.field_70161_v))) return true;
        b = b.func_186664_h(0.05);
        for (BlockPos c : BlockPos.func_177980_a(new BlockPos(b.field_72340_a, b.field_72338_b, b.field_72339_c),
                new BlockPos(b.field_72336_d, b.field_72337_e, b.field_72334_f))) {
            if (open.contains(c)) return true;
        }
        return false;
    }
}
