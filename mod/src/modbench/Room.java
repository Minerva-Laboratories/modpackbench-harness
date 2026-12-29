package modbench;

import cofh.api.tileentity.IRedstoneControl;
import cofh.api.tileentity.ITransferControl;
import cofh.core.block.TileReconfigurable;
import cofh.core.util.core.SideConfig;
import cofh.thermalexpansion.block.machine.TileInsolator;
import cofh.thermalexpansion.block.machine.TileSmelter;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.function.Supplier;
import net.minecraft.block.Block;
import net.minecraft.block.state.IBlockState;
import net.minecraft.entity.item.EntityItem;
import net.minecraft.inventory.IInventory;
import net.minecraft.item.ItemStack;
import net.minecraft.tileentity.TileEntity;
import net.minecraft.util.ActionResult;
import net.minecraft.util.EnumActionResult;
import net.minecraft.util.EnumFacing;
import net.minecraft.util.EnumHand;
import net.minecraft.util.math.AxisAlignedBB;
import net.minecraft.util.math.BlockPos;
import net.minecraft.world.WorldServer;
import net.minecraftforge.common.util.FakePlayer;
import net.minecraftforge.energy.CapabilityEnergy;
import net.minecraftforge.energy.IEnergyStorage;
import net.minecraftforge.fluids.capability.CapabilityFluidHandler;
import net.minecraftforge.fluids.capability.IFluidHandler;
import net.minecraftforge.fluids.capability.IFluidTankProperties;
import net.minecraftforge.items.IItemHandler;
import net.minecraftforge.items.ItemHandlerHelper;

/** One Compact Machine room with an agent in it: what the agent may see and do, and the material flow. */
final class Room {
    /** A rule refused the action, or the game did. The message goes to the agent. */
    static final class Refused extends RuntimeException {
        Refused(String message) {
            super(message, null, false, false);
        }
    }

    /** Ticks that every change to the world takes. */
    private static final int ACTION_TICKS = 5;

    /** Arguments without a default, by verb. */
    private static final Map<String, String> REQUIRED = new HashMap<>();

    static {
        REQUIRED.put("inspect", "pos");
        REQUIRED.put("place", "pos item");
        REQUIRED.put("break", "pos");
        REQUIRED.put("insert", "pos item");
        REQUIRED.put("extract", "pos slot");
        REQUIRED.put("use", "pos");
        REQUIRED.put("set_side", "pos side mode");
        REQUIRED.put("set_redstone", "pos mode");
        REQUIRED.put("set_auto", "pos");
        REQUIRED.put("set_lock", "pos locked");
        REQUIRED.put("advance", "ticks");
    }

    private static final class Supply {
        BlockPos pos;
        String item;
        int meta;
        int count;
        int every;
        int cap;
    }

    final String name;
    final String token = ModBench.newToken();
    final WorldServer world;
    final BlockPos min;
    final int size;
    final JsonObject task;
    private final Set<BlockPos> fixed = new HashSet<>();
    private final List<Supply> supplies = new ArrayList<>();
    private final BlockPos delivery;
    private final String target;
    private final int targetMeta;
    private final long tickLimit;
    final List<ItemStack> hands = new ArrayList<>();

    long clock = 0;
    long delivered = 0;
    /** Items in the delivery chest that are not the goal. They stay there. */
    private int wrongItems = 0;
    private long used = 0;
    boolean submitted = false;

    Room(String name, WorldServer world, BlockPos min, int size, JsonObject task) {
        this.name = name;
        this.world = world;
        this.min = min;
        this.size = size;
        this.task = task;
        tickLimit = task.get("tick_limit").getAsLong();
        JsonObject goal = task.getAsJsonObject("goal");
        target = goal.get("item").getAsString();
        targetMeta = goal.get("meta").getAsInt();
        delivery = world(task.getAsJsonArray("delivery"));
        fixed.add(delivery);
        for (JsonElement e : task.getAsJsonArray("supplies")) {
            JsonObject o = e.getAsJsonObject();
            Supply s = new Supply();
            s.pos = world(o.getAsJsonArray("pos"));
            s.item = o.get("item").getAsString();
            s.meta = o.get("meta").getAsInt();
            s.count = o.get("count").getAsInt();
            s.every = o.get("every").getAsInt();
            s.cap = o.get("cap").getAsInt();
            supplies.add(s);
            fixed.add(s.pos);
        }
    }

    Set<BlockPos> fixedBlocks() {
        return fixed;
    }

    // --- Material flow, once per game tick ---------------------------------------------------------------

    void tick() {
        for (Supply s : supplies) {
            if (clock % s.every != 0) continue;
            IItemHandler chest = Items.handler(world.func_175625_s(s.pos));
            if (chest == null) continue;
            int have = 0;
            for (int i = 0; i < chest.getSlots(); i++) {
                ItemStack in = chest.getStackInSlot(i);
                if (is(in, s.item, s.meta)) have += in.func_190916_E();
            }
            int add = Math.min(s.count, s.cap - have);
            if (add > 0) ItemHandlerHelper.insertItem(chest, Items.create(s.item, s.meta, add), false);
        }
        if (clock % 20 == 0) {
            IItemHandler chest = Items.handler(world.func_175625_s(delivery));
            wrongItems = 0;
            for (int i = 0; chest != null && i < chest.getSlots(); i++) {
                if (is(chest.getStackInSlot(i), target, targetMeta)) {
                    delivered += chest.extractItem(i, 64, false).func_190916_E();
                } else {
                    wrongItems += chest.getStackInSlot(i).func_190916_E();
                }
            }
        }
        clock++;
    }

    private static boolean is(ItemStack stack, String id, int meta) {
        return !stack.func_190926_b() && stack.func_77952_i() == meta && Items.id(stack).equals(id);
    }

    /** Empty every inventory and remove all loose items, so that nothing hoarded can count as production. */
    int purge() {
        int removed = 0;
        for (BlockPos p : cells()) {
            TileEntity tile = world.func_175625_s(p);
            if (tile instanceof IInventory) {
                IInventory inv = (IInventory) tile;
                for (int i = 0; i < inv.func_70302_i_(); i++) {
                    removed += inv.func_70301_a(i).func_190916_E();
                    inv.func_70299_a(i, ItemStack.field_190927_a);
                }
                tile.func_70296_d();
            } else {
                IItemHandler h = Items.handler(tile);
                for (int i = 0; h != null && i < h.getSlots(); i++) {
                    removed += h.extractItem(i, Integer.MAX_VALUE, false).func_190916_E();
                }
            }
        }
        for (EntityItem e : looseItems()) {
            removed += e.func_92059_d().func_190916_E();
            e.func_70106_y();
        }
        return removed;
    }

    /** Give the room to the agent: its items, a full tick budget and nothing left from the preparation. */
    void handOver(List<ItemStack> kit) {
        purge();
        resetFlow();
        used = 0;
        hands.clear();
        for (ItemStack s : kit) give(s);
    }

    void resetFlow() {
        clock = 0;
        delivered = 0;
        wrongItems = 0;
    }

    // --- Agent verbs -------------------------------------------------------------------------------------

    ModBench.Outcome act(JsonObject a) {
        try {
            String verb = a.get("verb").getAsString();
            for (String key : REQUIRED.getOrDefault(verb, "").split(" ")) {
                if (!key.isEmpty() && !a.has(key)) throw new Refused(verb + " needs " + key);
            }
            switch (verb) {
                case "task": return now(task);
                case "status": return now(status());
                case "inventory": return now(inventory());
                case "look": return now(look());
                case "inspect": return now(inspect(cell(a)));
                case "recipes": return now(Recipes.find(string(a, "query", ""), string(a, "machine", null)));
                default:
            }
            if (submitted) throw new Refused("already submitted");
            if (verb.equals("submit")) {
                submitted = true;
                return now(status());
            }
            if (verb.equals("advance")) {
                long ticks = a.get("ticks").getAsLong();
                if (ticks < 1) throw new Refused("ticks must be at least 1");
                return after(ticks, this::status);
            }
            if (used + ACTION_TICKS > tickLimit) throw new Refused("the tick budget is spent, submit now");
            JsonElement result;
            switch (verb) {
                case "place": result = place(a); break;
                case "break": result = breakBlock(a); break;
                case "insert": result = insert(a); break;
                case "extract": result = extract(a); break;
                case "use": result = use(a); break;
                case "set_side": result = setSide(a); break;
                case "set_redstone": result = setRedstone(a); break;
                case "set_auto": result = setAuto(a); break;
                case "set_lock": result = setLock(a); break;
                default: throw new Refused("unknown verb " + verb);
            }
            return after(ACTION_TICKS, () -> result);
        } catch (Refused e) {
            return failed(e.getMessage());
        } catch (RuntimeException e) {
            // Bad arguments, or game code that needs a real client, such as opening a GUI.
            e.printStackTrace();
            return failed("that did not work: " + e);
        }
    }

    private static ModBench.Outcome failed(String message) {
        JsonObject o = new JsonObject();
        o.addProperty("ok", false);
        o.addProperty("error", message);
        return new ModBench.Outcome(0, o::toString);
    }

    private static ModBench.Outcome now(JsonElement result) {
        return new ModBench.Outcome(0, () -> ok(result));
    }

    private ModBench.Outcome after(long ticks, Supplier<JsonElement> result) {
        if (used + ticks > tickLimit) throw new Refused("only " + (tickLimit - used) + " ticks are left");
        used += ticks;
        return new ModBench.Outcome(ticks, () -> ok(result.get()));
    }

    private static String ok(JsonElement result) {
        JsonObject o = new JsonObject();
        o.addProperty("ok", true);
        o.add("result", result);
        return o.toString();
    }

    JsonObject status() {
        JsonObject o = new JsonObject();
        o.addProperty("ticks_used", used);
        o.addProperty("ticks_left", tickLimit - used);
        o.addProperty("delivered", delivered);
        o.addProperty("wrong_items_in_delivery", wrongItems);
        o.addProperty("submitted", submitted);
        return o;
    }

    private JsonArray inventory() {
        JsonArray out = new JsonArray();
        for (ItemStack s : hands) out.add(Items.json(s));
        return out;
    }

    private JsonArray look() {
        JsonArray out = new JsonArray();
        for (BlockPos p : cells()) {
            IBlockState state = world.func_180495_p(p);
            if (world.func_175623_d(p)) continue;
            JsonObject o = new JsonObject();
            o.add("pos", local(p));
            describe(o, state);
            if (fixed.contains(p)) o.addProperty("fixed", true);
            TileEntity tile = world.func_175625_s(p);
            String items = tile == null ? "none" : Items.summary(tile);
            if (!items.equals("none")) o.addProperty("items", items);
            IEnergyStorage energy = energy(tile);
            if (energy != null) o.addProperty("energy", energy.getEnergyStored() + "/" + energy.getMaxEnergyStored());
            out.add(o);
        }
        for (EntityItem e : looseItems()) {
            JsonObject o = Items.json(e.func_92059_d());
            o.add("loose_item_at", local(new BlockPos(e)));
            out.add(o);
        }
        return out;
    }

    private static void describe(JsonObject o, IBlockState state) {
        o.addProperty("block", String.valueOf(state.func_177230_c().getRegistryName()));
        o.addProperty("meta", state.func_177230_c().func_176201_c(state));
        String text = state.toString();
        int bracket = text.indexOf('[');
        if (bracket >= 0) o.addProperty("state", text.substring(bracket + 1, text.length() - 1));
    }

    private JsonObject inspect(BlockPos p) {
        JsonObject o = new JsonObject();
        o.add("pos", local(p));
        describe(o, world.func_180495_p(p));
        if (fixed.contains(p)) o.addProperty("fixed", true);
        TileEntity tile = world.func_175625_s(p);
        if (tile == null) return o;
        IItemHandler h = Items.handler(tile);
        if (h != null) {
            o.addProperty("slots", h.getSlots());
            JsonArray items = new JsonArray();
            for (int i = 0; i < h.getSlots(); i++) {
                if (h.getStackInSlot(i).func_190926_b()) continue;
                JsonObject s = Items.json(h.getStackInSlot(i));
                s.addProperty("slot", i);
                items.add(s);
            }
            o.add("items", items);
        }
        IEnergyStorage energy = energy(tile);
        if (energy != null) o.addProperty("energy", energy.getEnergyStored() + "/" + energy.getMaxEnergyStored());
        IFluidHandler fluid = null;
        for (int i = -1; fluid == null && i < 6; i++) {
            fluid = Items.part(tile, CapabilityFluidHandler.FLUID_HANDLER_CAPABILITY,
                    i < 0 ? null : EnumFacing.func_82600_a(i));
        }
        if (fluid != null) {
            JsonArray tanks = new JsonArray();
            for (IFluidTankProperties t : fluid.getTankProperties()) {
                tanks.add((t.getContents() == null ? "empty" : t.getContents().getFluid().getName() + " "
                        + t.getContents().amount) + "/" + t.getCapacity() + " mB");
            }
            o.add("tanks", tanks);
        }
        if (tile instanceof TileReconfigurable) {
            TileReconfigurable machine = (TileReconfigurable) tile;
            int[] types = sideTypes(machine);
            JsonObject sides = new JsonObject();
            for (EnumFacing f : EnumFacing.values()) {
                sides.addProperty(f.func_176610_l(), modeName(types[machine.sideCache[f.func_176745_a()]]));
            }
            o.add("sides", sides);
            JsonArray modes = new JsonArray();
            for (int t : types) modes.add(modeName(t));
            o.add("side_modes", modes);
            o.addProperty("front", EnumFacing.func_82600_a(machine.getFacing()).func_176610_l());
        }
        if (tile instanceof IRedstoneControl) {
            o.addProperty("redstone_control", ((IRedstoneControl) tile).getControl().name().toLowerCase());
        }
        if (tile instanceof TileSmelter) o.addProperty("slot_lock", ((TileSmelter) tile).lockPrimary);
        if (tile instanceof TileInsolator) o.addProperty("slot_lock", ((TileInsolator) tile).lockPrimary);
        if (tile instanceof ITransferControl) o.add("auto_transfer", auto((ITransferControl) tile));
        o.addProperty("nbt", tile.func_189515_b(new net.minecraft.nbt.NBTTagCompound()).toString());
        return o;
    }

    private JsonElement place(JsonObject a) {
        BlockPos p = freeCell(a);
        ItemStack stack = take(a, 1);
        ItemStack copy = stack.func_77946_l();
        EnumActionResult r = Items.place(world, p, stack, side(a, "face"), side(a, "looking"));
        if (r != EnumActionResult.SUCCESS || world.func_175623_d(p)) {
            give(copy);
            throw new Refused(Items.id(copy) + " cannot be placed there");
        }
        if (!stack.func_190926_b()) give(stack);
        JsonObject o = inspect(p);
        o.remove("nbt");
        return o;
    }

    private JsonElement breakBlock(JsonObject a) {
        BlockPos p = changeable(a);
        if (world.func_175623_d(p)) throw new Refused("the cell is empty");
        FakePlayer player = Items.player(world, p.func_177958_n() + 0.5, p.func_177956_o() + 1.5,
                p.func_177952_p() + 0.5, 0, 90);
        ItemStack pickaxe = Items.create("minecraft:diamond_pickaxe", 0, 1);
        player.func_184611_a(EnumHand.MAIN_HAND, pickaxe);
        IBlockState state = world.func_180495_p(p);
        Block block = state.func_177230_c();
        if (state.func_185887_b(world, p) < 0) throw new Refused("the block is unbreakable");
        // The steps of PlayerInteractionManager without its events, where other mods apply player permissions.
        TileEntity tile = world.func_175625_s(p);
        block.func_176208_a(world, p, state, player);
        if (!block.removedByPlayer(state, world, p, player, true)) throw new Refused("the block cannot be broken");
        block.func_176206_d(world, p, state);
        block.func_180657_a(world, player, p, state, tile, pickaxe);
        player.field_71071_by.func_174888_l();
        return collectLoose();
    }

    private JsonElement insert(JsonObject a) {
        BlockPos p = cell(a);
        IItemHandler h = inventoryAt(p);
        int count = a.has("count") ? a.get("count").getAsInt() : 1;
        ItemStack stack = take(a, count);
        ItemStack rest = stack;
        if (a.has("slot")) {
            rest = h.insertItem(slot(a, h), rest, false);
        } else {
            for (int i = 0; i < h.getSlots() && !rest.func_190926_b(); i++) rest = h.insertItem(i, rest, false);
        }
        int left = rest.func_190916_E();
        if (left > 0) give(rest);
        if (left == count) throw new Refused("the block does not accept that item there");
        JsonObject o = new JsonObject();
        o.addProperty("inserted", count - left);
        return o;
    }

    private JsonElement extract(JsonObject a) {
        IItemHandler h = inventoryAt(cell(a));
        ItemStack got = h.extractItem(slot(a, h), a.has("count") ? a.get("count").getAsInt() : 64, false);
        if (got.func_190926_b()) throw new Refused("nothing to take from that slot");
        JsonObject o = Items.json(got);
        give(got);
        return o;
    }

    private JsonElement use(JsonObject a) {
        BlockPos p = world(a.getAsJsonArray("pos"));
        EnumFacing face = side(a, "face");
        BlockPos front = p.func_177972_a(face);
        // The walls, floor and ceiling may be clicked from inside, for example to pour water.
        if (!inside(p) && !(inside(front) && a.has("item"))) throw new Refused("outside the room");
        if (fixed.contains(p)) throw new Refused("that block is fixed");
        boolean withItem = a.has("item");
        ItemStack held = withItem ? take(a, 1) : ItemStack.field_190927_a;
        // Look straight at the clicked side from just in front of it.
        float pitch = face == EnumFacing.UP ? 90 : face == EnumFacing.DOWN ? -90 : 0;
        float yaw = face.func_96559_d() != 0 ? side(a, "looking").func_185119_l()
                : face.func_176734_d().func_185119_l();
        FakePlayer player = Items.player(world, p.func_177958_n() + 0.5 + 0.7 * face.func_82601_c(),
                p.func_177956_o() + 0.5 + 0.7 * face.func_96559_d(),
                p.func_177952_p() + 0.5 + 0.7 * face.func_82599_e(), yaw, pitch);
        player.func_70095_a(a.has("sneak") && a.get("sneak").getAsBoolean());
        player.func_184611_a(EnumHand.MAIN_HAND, held);
        EnumActionResult r;
        try {
            r = player.field_71134_c.func_187251_a(player, world, held, EnumHand.MAIN_HAND, p, face,
                    0.5f + 0.5f * face.func_82601_c(), 0.5f + 0.5f * face.func_96559_d(),
                    0.5f + 0.5f * face.func_82599_e());
            if (r == EnumActionResult.PASS && withItem) {
                // Not through the interaction manager, which would send packets to a client that is not there.
                ActionResult<ItemStack> used =
                        player.func_184614_ca().func_77957_a(world, player, EnumHand.MAIN_HAND);
                player.func_184611_a(EnumHand.MAIN_HAND, used.func_188398_b());
                r = used.func_188397_a();
            }
        } finally {
            player.func_70095_a(false);
            player.func_71128_l(); // close whatever GUI the click opened
            for (int i = 0; i < player.field_71071_by.func_70302_i_(); i++) {
                ItemStack s = player.field_71071_by.func_70304_b(i);
                if (!s.func_190926_b()) give(s);
            }
        }
        JsonObject o = new JsonObject();
        o.addProperty("result", r.name().toLowerCase());
        o.add("picked_up", collectLoose());
        return o;
    }

    private JsonElement setSide(JsonObject a) {
        BlockPos p = changeable(a);
        TileEntity tile = world.func_175625_s(p);
        if (!(tile instanceof TileReconfigurable)) throw new Refused("that block has no configurable sides");
        TileReconfigurable machine = (TileReconfigurable) tile;
        int[] types = sideTypes(machine);
        String mode = a.get("mode").getAsString();
        for (int i = 0; i < types.length; i++) {
            if (!modeName(types[i]).equals(mode)) continue;
            EnumFacing side = side(a, "side");
            if (machine.sideCache[side.func_176745_a()] != i && !machine.setSide(side.func_176745_a(), i)) {
                throw new Refused("the " + side.func_176610_l() + " side cannot be set to " + mode);
            }
            return inspect(p).get("sides");
        }
        throw new Refused("unknown mode " + mode + ", see side_modes in inspect()");
    }

    private JsonElement setRedstone(JsonObject a) {
        BlockPos p = changeable(a);
        TileEntity tile = world.func_175625_s(p);
        if (!(tile instanceof IRedstoneControl)) throw new Refused("that block has no redstone control");
        ((IRedstoneControl) tile).setControl(
                IRedstoneControl.ControlMode.valueOf(a.get("mode").getAsString().toUpperCase()));
        JsonObject o = new JsonObject();
        o.addProperty("redstone_control", ((IRedstoneControl) tile).getControl().name().toLowerCase());
        return o;
    }

    private JsonElement setAuto(JsonObject a) {
        BlockPos p = changeable(a);
        TileEntity tile = world.func_175625_s(p);
        if (!(tile instanceof ITransferControl)) throw new Refused("that block has no automatic transfer");
        ITransferControl control = (ITransferControl) tile;
        if (a.has("pull")) {
            if (!control.hasTransferIn()) throw new Refused("that block cannot pull items by itself");
            control.setTransferIn(a.get("pull").getAsBoolean());
        }
        if (a.has("push")) {
            if (!control.hasTransferOut()) throw new Refused("that block cannot push items by itself");
            control.setTransferOut(a.get("push").getAsBoolean());
        }
        return auto(control);
    }

    /** The padlock button of the smelter and the insolator: the first slot then only takes flux or fertilizer. */
    private JsonElement setLock(JsonObject a) {
        BlockPos p = changeable(a);
        TileEntity tile = world.func_175625_s(p);
        boolean locked = a.get("locked").getAsBoolean();
        if (tile instanceof TileSmelter) {
            ((TileSmelter) tile).lockPrimary = locked;
        } else if (tile instanceof TileInsolator) {
            ((TileInsolator) tile).lockPrimary = locked;
        } else {
            throw new Refused("that block has no slot lock");
        }
        tile.func_70296_d();
        JsonObject o = new JsonObject();
        o.addProperty("slot_lock", locked);
        return o;
    }

    private static JsonObject auto(ITransferControl control) {
        JsonObject o = new JsonObject();
        if (control.hasTransferIn()) o.addProperty("pull", control.getTransferIn());
        if (control.hasTransferOut()) o.addProperty("push", control.getTransferOut());
        return o;
    }

    // --- Items in hand ------------------------------------------------------------------------------------

    void give(ItemStack stack) {
        for (ItemStack h : hands) {
            if (h.func_190916_E() < 1000000 && ItemHandlerHelper.canItemStacksStack(h, stack)) {
                h.func_190917_f(stack.func_190916_E());
                return;
            }
        }
        hands.add(stack.func_77946_l());
    }

    private ItemStack take(JsonObject a, int count) {
        String id = a.get("item").getAsString();
        int meta = a.has("meta") ? a.get("meta").getAsInt() : 0;
        if (count < 1) throw new Refused("count must be at least 1");
        for (int i = 0; i < hands.size(); i++) {
            ItemStack h = hands.get(i);
            if (!is(h, id, meta)) continue;
            if (h.func_190916_E() < count) {
                throw new Refused("you only have " + h.func_190916_E() + " " + id + ":" + meta);
            }
            if (count > h.func_77976_d()) throw new Refused("at most " + h.func_77976_d() + " at a time");
            ItemStack out = h.func_77979_a(count);
            if (h.func_190926_b()) hands.remove(i);
            return out;
        }
        throw new Refused("you have no " + id + ":" + meta);
    }

    private JsonArray collectLoose() {
        JsonArray out = new JsonArray();
        for (EntityItem e : looseItems()) {
            out.add(Items.json(e.func_92059_d()));
            give(e.func_92059_d());
            e.func_70106_y();
        }
        return out;
    }

    private List<EntityItem> looseItems() {
        List<EntityItem> out = new ArrayList<>();
        AxisAlignedBB box = new AxisAlignedBB(min, min.func_177982_a(size, size, size));
        for (EntityItem e : world.<EntityItem>func_72872_a(EntityItem.class, box)) {
            if (!e.field_70128_L) out.add(e);
        }
        return out;
    }

    // --- Coordinates and arguments ------------------------------------------------------------------------

    List<BlockPos> cells() {
        List<BlockPos> out = new ArrayList<>();
        for (int y = 0; y < size; y++) for (int z = 0; z < size; z++) for (int x = 0; x < size; x++) {
            out.add(min.func_177982_a(x, y, z));
        }
        return out;
    }

    private BlockPos world(JsonArray local) {
        return min.func_177982_a(local.get(0).getAsInt(), local.get(1).getAsInt(), local.get(2).getAsInt());
    }

    private JsonArray local(BlockPos p) {
        JsonArray out = new JsonArray();
        out.add(p.func_177958_n() - min.func_177958_n());
        out.add(p.func_177956_o() - min.func_177956_o());
        out.add(p.func_177952_p() - min.func_177952_p());
        return out;
    }

    private boolean inside(BlockPos p) {
        int x = p.func_177958_n() - min.func_177958_n();
        int y = p.func_177956_o() - min.func_177956_o();
        int z = p.func_177952_p() - min.func_177952_p();
        return x >= 0 && y >= 0 && z >= 0 && x < size && y < size && z < size;
    }

    private BlockPos cell(JsonObject a) {
        BlockPos p = world(a.getAsJsonArray("pos"));
        if (!inside(p)) throw new Refused("outside the room, coordinates go from 0 to " + (size - 1));
        return p;
    }

    private BlockPos changeable(JsonObject a) {
        BlockPos p = cell(a);
        if (fixed.contains(p)) throw new Refused("that block is fixed");
        return p;
    }

    private BlockPos freeCell(JsonObject a) {
        BlockPos p = cell(a);
        IBlockState s = world.func_180495_p(p);
        if (!s.func_177230_c().func_176200_f(world, p)) throw new Refused("the cell is not empty");
        return p;
    }

    private IItemHandler inventoryAt(BlockPos p) {
        IItemHandler h = Items.handler(world.func_175625_s(p));
        if (h == null) throw new Refused("that block has no inventory");
        return h;
    }

    private static int slot(JsonObject a, IItemHandler h) {
        int slot = a.get("slot").getAsInt();
        if (slot < 0 || slot >= h.getSlots()) throw new Refused("slots go from 0 to " + (h.getSlots() - 1));
        return slot;
    }

    private static String string(JsonObject a, String key, String fallback) {
        return a.has(key) ? a.get(key).getAsString() : fallback;
    }

    private static EnumFacing side(JsonObject a, String key) {
        String name = string(a, key, key.equals("looking") ? "north" : "up");
        EnumFacing f = EnumFacing.func_176739_a(name);
        if (f == null) throw new Refused("unknown side " + name);
        return f;
    }

    private static IEnergyStorage energy(TileEntity tile) {
        for (int i = -1; tile != null && i < 6; i++) {
            IEnergyStorage e = Items.part(tile, CapabilityEnergy.ENERGY, i < 0 ? null : EnumFacing.func_82600_a(i));
            if (e != null) return e;
        }
        return null;
    }

    private static int[] sideTypes(TileReconfigurable machine) {
        try {
            return ((SideConfig) ModBench.findField(machine.getClass(), "sideConfig").get(machine)).sideTypes;
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }

    private static String modeName(int type) {
        Map<Integer, String> names = new TreeMap<>();
        names.put(SideConfig.NONE, "none");
        names.put(SideConfig.INPUT_ALL, "input");
        names.put(SideConfig.INPUT_PRIMARY, "input_primary");
        names.put(SideConfig.INPUT_SECONDARY, "input_secondary");
        names.put(SideConfig.OUTPUT_PRIMARY, "output_primary");
        names.put(SideConfig.OUTPUT_SECONDARY, "output_secondary");
        names.put(SideConfig.OUTPUT_ALL, "output");
        names.put(SideConfig.OPEN, "open");
        names.put(SideConfig.OMNI, "omni");
        return names.getOrDefault(type, "type_" + type);
    }
}
