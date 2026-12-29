package modbench;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import net.minecraft.block.state.IBlockState;
import net.minecraft.item.ItemStack;
import net.minecraft.tileentity.TileEntity;
import net.minecraft.util.EnumFacing;
import net.minecraft.util.math.BlockPos;
import net.minecraft.world.WorldServer;
import org.dave.compactmachines3.tile.TileEntityMachine;
import org.dave.compactmachines3.world.tools.DimensionTools;

/** Referee verbs: build rooms, attach to rooms of a restored world, and prepare them for grading. */
final class Referee implements ModBench.OldTrack {
    /** Rooms in creation order. Only touched on the server thread. */
    private final Map<String, Room> rooms = new LinkedHashMap<>();
    /** The same rooms by agent token, read by the HTTP threads. */
    private final Map<String, Room> roomsByToken = new ConcurrentHashMap<>();

    @Override
    public void tick() {
        for (Room room : rooms.values()) room.tick();
    }

    @Override
    public ModBench.Agent agent(String token) {
        Room room = roomsByToken.get(token);
        return room == null ? null : room::act;
    }

    @Override
    public ModBench.Outcome run(ModBench bench, JsonObject a) throws Exception {
        JsonObject out;
        switch (a.get("verb").getAsString()) {
            case "create_room": out = create(bench, a); break;
            case "attach_room": out = attach(bench, a); break;
            case "give": room(a).hands.addAll(kit(a)); out = new JsonObject(); break;
            case "hand_over": room(a).handOver(kit(a)); out = new JsonObject(); break;
            case "status": out = room(a).status(); break;
            case "start_grading": out = startGrading(bench, a); break;
            case "fixed_ok": out = fixedOk(room(a)); break;
            default: throw new IllegalArgumentException("unknown admin verb");
        }
        return new ModBench.Outcome(0, out::toString);
    }

    private Room room(JsonObject a) {
        Room room = rooms.get(a.get("room").getAsString());
        if (room == null) throw new IllegalArgumentException("no such room");
        return room;
    }

    /** Place a real Compact Machine in the overworld and let it build its own room. */
    private JsonObject create(ModBench bench, JsonObject a) throws Exception {
        WorldServer overworld = bench.server.func_71218_a(0);
        int index = rooms.size();
        BlockPos at = new BlockPos(66 + 2 * (index % 6), 100, 66 + 2 * (index / 6));
        if (index == 0) bench.forceChunk(overworld, 4, 4);
        JsonObject task = a.getAsJsonObject("task");
        Items.place(overworld, at, Items.create("compactmachines3:machine", task.get("machine_meta").getAsInt(), 1),
                EnumFacing.UP, EnumFacing.NORTH);
        TileEntity tile = overworld.func_175625_s(at);
        if (!(tile instanceof TileEntityMachine)) throw new IllegalStateException("the machine was not placed");
        TileEntityMachine machine = (TileEntityMachine) tile;
        machine.initStructure();

        // Find the free space inside the walls instead of assuming its size.
        WorldServer world = DimensionTools.getServerMachineWorld();
        BlockPos corner = new BlockPos(machine.coords * 1024, 40, 0);
        BlockPos min = null;
        int size = 0;
        for (int i = 0; i < 16 && min == null; i++) {
            if (world.func_175623_d(corner.func_177982_a(i, i, i))) min = corner.func_177982_a(i, i, i);
        }
        if (min == null) throw new IllegalStateException("no free space in the room");
        while (world.func_175623_d(min.func_177982_a(size, 0, 0)) && size < 16) size++;

        Room room = register(bench, a, world, min, size);
        for (BlockPos p : room.fixedBlocks()) {
            Items.place(world, p, Items.create("minecraft:chest", 0, 1), EnumFacing.UP, EnumFacing.NORTH);
        }
        return info(room);
    }

    private static List<ItemStack> kit(JsonObject a) {
        List<ItemStack> out = new ArrayList<>();
        for (JsonElement e : a.getAsJsonArray("kit")) {
            JsonObject o = e.getAsJsonObject();
            out.add(Items.create(o.get("item").getAsString(), o.get("meta").getAsInt(), o.get("count").getAsInt()));
        }
        return out;
    }

    private JsonObject attach(ModBench bench, JsonObject a) throws Exception {
        JsonArray m = a.getAsJsonArray("min");
        return info(register(bench, a, DimensionTools.getServerMachineWorld(),
                new BlockPos(m.get(0).getAsInt(), m.get(1).getAsInt(), m.get(2).getAsInt()), a.get("size").getAsInt()));
    }

    private Room register(ModBench bench, JsonObject a, WorldServer world, BlockPos min, int size) {
        bench.forceChunk(world, min.func_177958_n() >> 4, min.func_177952_p() >> 4);
        Room room = new Room(a.get("room").getAsString(), world, min, size, a.getAsJsonObject("task"));
        if (rooms.containsKey(room.name)) throw new IllegalArgumentException("room name in use: " + room.name);
        rooms.put(room.name, room);
        roomsByToken.put(room.token, room);
        return room;
    }

    private static JsonObject info(Room room) {
        JsonObject o = new JsonObject();
        o.addProperty("token", room.token);
        JsonArray min = new JsonArray();
        min.add(room.min.func_177958_n());
        min.add(room.min.func_177956_o());
        min.add(room.min.func_177952_p());
        o.add("min", min);
        o.addProperty("size", room.size);
        return o;
    }

    /** Cold start: no hoarded material, no agent, a known random state. */
    private JsonObject startGrading(ModBench bench, JsonObject a) throws Exception {
        Room room = room(a);
        JsonObject o = new JsonObject();
        o.addProperty("purged", room.purge());
        room.resetFlow();
        room.submitted = true;
        bench.reseed(room.world, a.get("seed").getAsLong());
        return o;
    }

    private static JsonObject fixedOk(Room room) {
        boolean ok = true;
        for (BlockPos p : room.fixedBlocks()) {
            IBlockState s = room.world.func_180495_p(p);
            ok &= String.valueOf(s.func_177230_c().getRegistryName()).equals("minecraft:chest");
        }
        // The walls around the free space, too.
        for (int x = -1; x <= room.size; x++) for (int y = -1; y <= room.size; y++) for (int z = -1; z <= room.size; z++) {
            boolean shell = x < 0 || y < 0 || z < 0 || x == room.size || y == room.size || z == room.size;
            IBlockState s = room.world.func_180495_p(room.min.func_177982_a(x, y, z));
            ok &= !shell || String.valueOf(s.func_177230_c().getRegistryName()).equals("compactmachines3:wall");
        }
        JsonObject o = new JsonObject();
        o.addProperty("ok", ok);
        return o;
    }
}
