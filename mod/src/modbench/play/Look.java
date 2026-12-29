package modbench.play;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import modbench.Items;
import modbench.play.adapters.Adapter;
import modbench.play.adapters.Adapters;
import modbench.play.windows.WindowParts;
import net.minecraft.block.state.IBlockState;
import net.minecraft.entity.Entity;
import net.minecraft.entity.EntityLivingBase;
import net.minecraft.entity.item.EntityItem;
import net.minecraft.entity.item.EntityXPOrb;
import net.minecraft.entity.monster.IMob;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.item.ItemStack;
import net.minecraft.tileentity.TileEntity;
import net.minecraft.tileentity.TileEntitySign;
import net.minecraft.util.EnumFacing;
import net.minecraft.util.math.AxisAlignedBB;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.RayTraceResult;
import net.minecraft.util.text.ITextComponent;
import net.minecraft.world.WorldServer;
import net.minecraftforge.energy.CapabilityEnergy;
import net.minecraftforge.energy.IEnergyStorage;
import net.minecraftforge.fluids.capability.CapabilityFluidHandler;
import net.minecraftforge.fluids.capability.IFluidHandler;
import net.minecraftforge.fluids.capability.IFluidTankProperties;
import net.minecraftforge.items.IItemHandler;

/** What a player sees: the surroundings, one block with the overlay of the pack, and the settings of a machine. */
final class Look {
    /** The distance at which The One Probe works in Compact Claustrophobia (config/theoneprobe.cfg). */
    private static final double PROBE_DISTANCE = 6;
    private static final int MAX_BLOCKS = 600;
    private static final int MAX_RADIUS = 64;

    private Look() { }

    static void register(Map<String, Verb> verbs) {
        verbs.put("look", Look::look);
        verbs.put("inspect", Look::inspect);
        verbs.put("inspect_entity", Look::inspectEntity);
        verbs.put("configure", Look::configure);
    }

    // --- Surroundings ------------------------------------------------------------------------------------

    private static Plan look(Bot bot, Args a) {
        EntityPlayerMP p = bot.player();
        WorldServer w = bot.world();
        int radius = a.integer("radius", 16, 1, MAX_RADIUS);
        String wanted = a.text("block", "");
        String kind = a.text("kind", "all");
        if (!kind.matches("all|blocks|walls|entities|items")) {
            throw new Refused("kind must be all, blocks, walls, entities or items");
        }
        Sight sight = new Sight(bot, radius);
        JsonObject out = new JsonObject();
        if (kind.equals("all") || kind.equals("blocks") || kind.equals("walls")) {
            blocks(bot, out, sight.blocks(bot.world()), kind, wanted, a.flag("every", false) ? 0 : Rules.PACK.listUpTo);
        }
        if (kind.equals("all") || kind.equals("entities") || kind.equals("items")) entities(bot, out, sight, radius, kind);
        return Plan.now(out);
    }

    /** Many blocks of one kind, such as the leaves of a forest. */
    private static final class Group {
        final List<BlockPos> cells = new java.util.ArrayList<>();
        final String id;
        final String name;

        Group(String id, String name) {
            this.id = id;
            this.name = name;
        }

        JsonObject json() {
            JsonObject o = new JsonObject();
            o.addProperty("id", id);
            o.addProperty("name", name);
            o.addProperty("count", cells.size());
            JsonArray nearest = new JsonArray();
            for (BlockPos c : cells.subList(0, Math.min(3, cells.size()))) nearest.add(pos(c));
            o.add("nearest", nearest);
            BlockPos min = cells.get(0);
            BlockPos max = min;
            for (BlockPos c : cells) {
                min = new BlockPos(Math.min(min.func_177958_n(), c.func_177958_n()), Math.min(min.func_177956_o(), c.func_177956_o()),
                        Math.min(min.func_177952_p(), c.func_177952_p()));
                max = new BlockPos(Math.max(max.func_177958_n(), c.func_177958_n()), Math.max(max.func_177956_o(), c.func_177956_o()),
                        Math.max(max.func_177952_p(), c.func_177952_p()));
            }
            o.add("from", pos(min));
            o.add("to", pos(max));
            return o;
        }
    }

    /** Takes the kinds with more than so many blocks out of the list, nearest first. Blocks with contents or a text stay in it. */
    private static JsonArray group(Bot bot, List<BlockPos> seen, String wanted, int listUpTo) {
        WorldServer w = bot.world();
        Map<IBlockState, String> names = new java.util.HashMap<>();
        Map<String, Group> groups = new java.util.LinkedHashMap<>();
        for (BlockPos c : seen) {
            IBlockState s = w.func_180495_p(c);
            String id = String.valueOf(s.func_177230_c().getRegistryName());
            if (!id.contains(wanted) || plain(id, wanted) || w.func_175625_s(c) != null) continue;
            String name = names.computeIfAbsent(s, k -> name(bot, c, s, EnumFacing.UP));
            groups.computeIfAbsent(id + " " + name, k -> new Group(id, name)).cells.add(c);
        }
        JsonArray out = new JsonArray();
        Set<BlockPos> grouped = new java.util.HashSet<>();
        for (Group g : groups.values()) {
            if (g.cells.size() <= listUpTo) continue;
            out.add(g.json());
            grouped.addAll(g.cells);
        }
        seen.removeIf(grouped::contains);
        return out;
    }

    /** Whether a block only counts for the summary. In an open world the ground does, unless somebody asks for it by name. */
    private static boolean plain(String id, String wanted) {
        return Rules.PACK.plainBlocks.contains(id) && (Rules.PACK.listUpTo == 0 || wanted.isEmpty());
    }

    private static void blocks(Bot bot, JsonObject out, Set<BlockPos> all, String kind, String wanted, int listUpTo) {
        boolean open = Rules.PACK.listUpTo > 0;
        WorldServer w = bot.world();
        JsonArray list = new JsonArray();
        Map<String, int[]> walls = new TreeMap<>();
        int more = 0;
        // The nearest first, so that a cut list still shows what is close.
        BlockPos me = new BlockPos(bot.player().func_174824_e(1));
        List<BlockPos> seen = new java.util.ArrayList<>(all);
        seen.sort((l, r) -> Double.compare(l.func_177951_i(me), r.func_177951_i(me)));
        if (listUpTo > 0 && !kind.equals("walls")) out.add("groups", group(bot, seen, wanted, listUpTo));
        for (BlockPos c : seen) {
            IBlockState s = w.func_180495_p(c);
            String id = String.valueOf(s.func_177230_c().getRegistryName());
            if (!id.contains(wanted)) continue;
            boolean plain = plain(id, wanted);
            if (plain) {
                int[] b = walls.computeIfAbsent(id, k -> new int[] {0, c.func_177958_n(), c.func_177956_o(), c.func_177952_p(),
                        c.func_177958_n(), c.func_177956_o(), c.func_177952_p()});
                b[0]++;
                int[] v = {c.func_177958_n(), c.func_177956_o(), c.func_177952_p()};
                for (int i = 0; i < 3; i++) {
                    b[1 + i] = Math.min(b[1 + i], v[i]);
                    b[4 + i] = Math.max(b[4 + i], v[i]);
                }
            }
            if (open ? plain || kind.equals("walls") : plain != kind.equals("walls")) continue;
            if (list.size() >= MAX_BLOCKS) {
                more++;
                continue;
            }
            JsonObject o = new JsonObject();
            o.add("pos", pos(c));
            o.addProperty("id", id);
            o.addProperty("meta", s.func_177230_c().func_176201_c(s));
            o.addProperty("name", name(bot, c, s, EnumFacing.UP));
            TileEntity tile = w.func_175625_s(c);
            if (tile != null) o.addProperty("tile", true);
            if (tile instanceof TileEntitySign) o.addProperty("text", signText(tile));
            list.add(o);
        }
        if (open || !kind.equals("walls")) {
            JsonArray plain = new JsonArray();
            walls.forEach((id, b) -> {
                JsonObject o = new JsonObject();
                o.addProperty("id", id);
                o.addProperty("count", b[0]);
                JsonArray min = new JsonArray();
                JsonArray max = new JsonArray();
                for (int i = 0; i < 3; i++) {
                    min.add(b[1 + i]);
                    max.add(b[4 + i]);
                }
                o.add("from", min);
                o.add("to", max);
                plain.add(o);
            });
            out.add("walls", plain);
        }
        out.add("blocks", list);
        if (more > 0) out.addProperty("more_blocks", more + " more; use a smaller radius");
    }

    /** Whether look would list this entity: near enough, and in the space that is connected to the player. */
    static boolean lists(Bot bot, Entity e) {
        BlockPos eyes = new BlockPos(bot.player().func_174824_e(1));
        BlockPos at = new BlockPos(e);
        int radius = 3 + Math.max(Math.abs(at.func_177956_o() - eyes.func_177956_o()), Math.max(
                Math.abs(at.func_177958_n() - eyes.func_177958_n()), Math.abs(at.func_177952_p() - eyes.func_177952_p())));
        return radius <= MAX_RADIUS && new Sight(bot, radius).sees(e);
    }

    private static void entities(Bot bot, JsonObject out, Sight sight, int radius, String kind) {
        EntityPlayerMP p = bot.player();
        JsonArray items = new JsonArray();
        JsonArray others = new JsonArray();
        AxisAlignedBB box = new AxisAlignedBB(new BlockPos(p)).func_186662_g(radius);
        for (Entity e : bot.world().func_72839_b(p, box)) {
            if (!sight.sees(e)) continue;
            if (e.func_82150_aj() || e.field_70128_L) continue;
            JsonObject o = new JsonObject();
            o.addProperty("entity", e.func_145782_y());
            if (e instanceof EntityItem) {
                ItemStack s = ((EntityItem) e).func_92059_d();
                o.addProperty("item", Items.id(s));
                o.addProperty("meta", s.func_77960_j());
                o.addProperty("count", s.func_190916_E());
                o.addProperty("name", Names.of(s));
                o.add("at", Bot.vec(e.func_174791_d()));
                items.add(o);
                continue;
            }
            o.addProperty("name", e.func_70005_c_());
            o.addProperty("type", e instanceof EntityXPOrb ? "xp_orb" : String.valueOf(
                    net.minecraft.entity.EntityList.func_191301_a(e)));
            o.add("at", Bot.vec(e.func_174791_d()));
            o.addProperty("distance", Bot.round(Hands.away(p, e)));
            if (e instanceof IMob) o.addProperty("hostile", true);
            if (e instanceof EntityLivingBase) o.addProperty("health", Bot.round(((EntityLivingBase) e).func_110143_aJ()));
            others.add(o);
        }
        if (!kind.equals("entities")) out.add("items", items);
        if (!kind.equals("items")) out.add("entities", others);
    }

    static JsonArray pos(BlockPos c) {
        JsonArray a = new JsonArray();
        a.add(c.func_177958_n());
        a.add(c.func_177956_o());
        a.add(c.func_177952_p());
        return a;
    }

    /** The item a middle click would give, which is also what The One Probe names. */
    private static ItemStack pick(Bot bot, BlockPos c, IBlockState s, EnumFacing side) {
        try {
            RayTraceResult r = new RayTraceResult(new net.minecraft.util.math.Vec3d(c).func_72441_c(0.5, 0.5, 0.5), side, c);
            return s.func_177230_c().getPickBlock(s, r, bot.world(), c, bot.player());
        } catch (RuntimeException | LinkageError e) {
            return ItemStack.field_190927_a;
        }
    }

    private static String name(Bot bot, BlockPos c, IBlockState s, EnumFacing side) {
        ItemStack i = pick(bot, c, s, side);
        String name = i.func_190926_b() ? s.func_177230_c().func_149732_F() : Names.of(i);
        return Names.known(name, String.valueOf(s.func_177230_c().getRegistryName()));
    }

    private static String signText(TileEntity tile) {
        StringBuilder all = new StringBuilder();
        for (ITextComponent line : ((TileEntitySign) tile).field_145915_a) {
            if (line != null) all.append(line.func_150260_c()).append(' ');
        }
        return all.toString().trim();
    }

    // --- One block ---------------------------------------------------------------------------------------

    private static Plan inspectEntity(Bot bot, Args a) {
        Entity e = bot.world().func_73045_a(a.integer("entity"));
        if (e == null || e.field_70128_L || !lists(bot, e)) throw new Refused("that entity is not in sight");
        JsonObject o = new JsonObject();
        o.addProperty("entity", e.func_145782_y());
        o.addProperty("name", e.func_70005_c_());
        o.addProperty("distance", Bot.round(Hands.away(bot.player(), e)));
        JsonArray overlay = new JsonArray();
        for (Part part : Parts.ALL) {
            JsonArray rows = part.overlay(bot, e);
            if (rows != null) overlay = rows;
        }
        o.add("probe", overlay);
        return Plan.now(o);
    }

    private static Plan inspect(Bot bot, Args a) {
        BlockPos pos = a.pos();
        EntityPlayerMP p = bot.player();
        WorldServer w = bot.world();
        Hands.Aim aim = Hands.aim(bot, pos, a.face(), null, PROBE_DISTANCE);
        IBlockState s = w.func_180495_p(pos);
        JsonObject o = new JsonObject();
        o.add("pos", pos(pos));
        o.addProperty("id", String.valueOf(s.func_177230_c().getRegistryName()));
        o.addProperty("meta", s.func_177230_c().func_176201_c(s));
        // What a client draws: facings and connections that live in the tile entity are only in the actual state.
        String text;
        try {
            text = s.func_185899_b(w, pos).toString();
        } catch (RuntimeException e) {
            text = s.toString();
        }
        if (text.indexOf('[') > 0) o.addProperty("state", text.substring(text.indexOf('[') + 1, text.length() - 1));
        ItemStack pick = pick(bot, pos, s, aim.face);
        o.addProperty("name", name(bot, pos, s, aim.face));
        o.addProperty("breakable", s.func_185887_b(w, pos) >= 0);
        JsonArray overlay = new JsonArray();
        for (Part part : Parts.ALL) {
            JsonArray rows = part.overlay(bot, aim, pick);
            if (rows != null) overlay = rows;
        }
        for (Part part : Parts.ALL) part.seen(bot, pos, overlay);
        o.add("probe", overlay);
        TileEntity tile = w.func_175625_s(pos);
        if (tile != null && aim.point.func_72438_d(p.func_174824_e(1)) <= Hands.reach(p)) contents(o, tile);
        Adapter.Target target = new Adapter.Target(pos, s, tile);
        Adapter adapter = Adapters.find(p, target);
        if (adapter != null) o.add("details", adapter.describe(p, target));
        return Plan.now(o);
    }

    /** The levels and items that the block's window shows. */
    private static void contents(JsonObject o, TileEntity tile) {
        IEnergyStorage energy = null;
        IFluidHandler tanks = null;
        EnumFacing[] sides = {null, EnumFacing.DOWN, EnumFacing.UP, EnumFacing.NORTH, EnumFacing.SOUTH, EnumFacing.WEST,
            EnumFacing.EAST};
        for (EnumFacing f : sides) {
            if (energy == null) energy = Items.part(tile, CapabilityEnergy.ENERGY, f);
            if (tanks == null) tanks = Items.part(tile, CapabilityFluidHandler.FLUID_HANDLER_CAPABILITY, f);
        }
        if (energy != null && energy.getMaxEnergyStored() > 0) o.addProperty("energy", energy.getEnergyStored() + "/" + energy.getMaxEnergyStored());
        if (tanks != null) {
            JsonArray list = new JsonArray();
            for (IFluidTankProperties t : tanks.getTankProperties()) {
                list.add((t.getContents() == null ? "empty" : t.getContents().amount + " mB "
                        + t.getContents().getLocalizedName()) + " of " + t.getCapacity() + " mB");
            }
            if (list.size() > 0) o.add("tanks", list);
        }
        IItemHandler items = Items.handler(tile);
        if (items == null) return;
        JsonArray list = new JsonArray();
        for (int i = 0; i < items.getSlots() && list.size() < 200; i++) {
            ItemStack s = items.getStackInSlot(i);
            if (s.func_190926_b()) continue;
            JsonObject x = Windows.item(s);
            x.addProperty("slot", i);
            list.add(x);
        }
        if (items.getSlots() > 0) o.add("contents", list);
    }

    // --- Machine windows ---------------------------------------------------------------------------------

    private static Plan configure(Bot bot, Args a) {
        BlockPos pos = a.pos();
        EntityPlayerMP p = bot.player();
        Hands.aim(bot, pos, null, null, Hands.reach(p));
        WorldServer w = bot.world();
        Adapter.Target target = new Adapter.Target(pos, w.func_180495_p(pos), w.func_175625_s(pos));
        Adapter adapter = Adapters.find(p, target);
        if (adapter == null || !adapter.takes(a.text("setting"))) {
            return new Plan().run(() -> WindowParts.press(bot.player(), target, a.text("setting"), a.json.get("value"))).ticks(5);
        }
        if (!a.has("value")) throw new Refused("missing argument value");
        // Opening the window, one button, closing it.
        return new Plan().run(() -> adapter.set(bot.player(), target, a.text("setting"), a.json.get("value"))).ticks(5)
                .end(o -> o.add("details", adapter.describe(bot.player(), target)));
    }
}
