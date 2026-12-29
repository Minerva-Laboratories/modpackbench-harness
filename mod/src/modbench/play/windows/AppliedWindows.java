package modbench.play.windows;

import appeng.api.AEApi;
import appeng.api.config.CopyMode;
import appeng.api.config.FuzzyMode;
import appeng.api.config.Settings;
import appeng.api.networking.IGrid;
import appeng.api.networking.IGridNode;
import appeng.api.networking.crafting.ICraftingCPU;
import appeng.api.networking.crafting.ICraftingGrid;
import appeng.api.networking.crafting.ICraftingJob;
import appeng.api.networking.energy.IEnergyGrid;
import appeng.api.networking.security.IActionHost;
import appeng.api.storage.IMEMonitor;
import appeng.api.storage.channels.IItemStorageChannel;
import appeng.api.storage.data.IAEItemStack;
import appeng.api.storage.data.IItemList;
import appeng.api.util.IConfigManager;
import appeng.api.util.IConfigurableObject;
import appeng.container.AEBaseContainer;
import appeng.container.implementations.ContainerCellWorkbench;
import appeng.container.implementations.ContainerCraftAmount;
import appeng.container.implementations.ContainerCraftConfirm;
import appeng.container.implementations.ContainerCraftingCPU;
import appeng.container.implementations.ContainerCraftingStatus;
import appeng.container.implementations.ContainerLevelEmitter;
import appeng.container.implementations.ContainerMEMonitorable;
import appeng.container.implementations.ContainerNetworkStatus;
import appeng.container.implementations.ContainerPatternEncoder;
import appeng.container.implementations.ContainerPriority;
import appeng.container.implementations.ContainerQuartzKnife;
import appeng.container.implementations.ContainerRenamer;
import appeng.container.implementations.ContainerSecurityStation;
import appeng.container.implementations.ContainerStorageBus;
import appeng.container.slot.SlotCraftingTerm;
import appeng.container.slot.SlotFake;
import appeng.container.slot.SlotFakeCraftingMatrix;
import appeng.container.slot.SlotPatternOutputs;
import appeng.container.slot.SlotRestrictedInput;
import appeng.core.sync.GuiBridge;
import appeng.core.sync.packets.PacketCraftRequest;
import appeng.core.sync.packets.PacketSwitchGuis;
import appeng.helpers.IPriorityHost;
import appeng.helpers.InventoryAction;
import appeng.util.item.AEItemStack;
import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.TreeSet;
import modbench.Items;
import modbench.ModBench;
import modbench.play.Names;
import modbench.play.Refused;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.inventory.Container;
import net.minecraft.inventory.Slot;
import net.minecraft.item.ItemStack;

/** Applied Energistics 2: settings of every machine, the terminals, patterns, crafting jobs. */
final class AppliedWindows implements WindowPart {
    /** What only changes how the client shows a list. */
    private static final Set<Settings> VIEW = java.util.EnumSet.of(Settings.POWER_UNITS, Settings.SORT_DIRECTION, Settings.SORT_BY, Settings.SEARCH_TOOLTIPS,
            Settings.VIEW_MODE, Settings.SEARCH_MODE, Settings.TERMINAL_STYLE, Settings.ACTIONS);
    private static final int LISTED = 200;

    @Override
    public boolean add(EntityPlayerMP p, Container open, Buttons b) {
        if (!(open instanceof AEBaseContainer)) return false;
        AEBaseContainer c = (AEBaseContainer) open;
        Object host = c.getTarget();
        if (host instanceof IConfigurableObject) settings(((IConfigurableObject) host).getConfigManager(), b);
        if (host instanceof IPriorityHost && !(c instanceof ContainerPriority)) b.push("priority", "opens the window with the priority", () -> go(p, GuiBridge.GUI_PRIORITY));
        if (c instanceof ContainerMEMonitorable) {
            b.show("powered", ((ContainerMEMonitorable) c).isPowered());
            b.show("different_items", monitor(c).getStorageList().size());
            b.show("hint", "network() lists what is stored");
            b.push("crafting_status", "opens the window with the crafting jobs", () -> go(p, GuiBridge.GUI_CRAFTING_STATUS));
        }
        if (c instanceof ContainerPatternEncoder) patterns((ContainerPatternEncoder) c, b);
        else if (c instanceof ContainerCraftConfirm) plan((ContainerCraftConfirm) c, b);
        else if (c instanceof ContainerCraftAmount) b.number("amount", 1, 1, Integer.MAX_VALUE, n -> ask(p, n));
        else if (c instanceof ContainerCraftingCPU) jobs((ContainerCraftingCPU) c, b);
        else if (c instanceof ContainerPriority) b.number("priority", ((ContainerPriority) c).PriorityValue, Integer.MIN_VALUE, Integer.MAX_VALUE, n -> ((ContainerPriority) c).setPriority(n, p));
        else if (c instanceof ContainerLevelEmitter) b.number("level", ((ContainerLevelEmitter) c).EmitterValue, 0, Integer.MAX_VALUE, n -> ((ContainerLevelEmitter) c).setLevel(n, p));
        else if (c instanceof ContainerRenamer) b.text("name", null, "a name", ((ContainerRenamer) c)::setNewName);
        else if (c instanceof ContainerQuartzKnife) b.text("name", null, "the name that the cutting knife presses", ((ContainerQuartzKnife) c)::setName);
        else if (c instanceof ContainerStorageBus) {
            b.push("partition", "fills the filter with what is stored now", ((ContainerStorageBus) c)::partition);
            b.push("clear", "empties the filter", ((ContainerStorageBus) c)::clear);
        } else if (c instanceof ContainerCellWorkbench) workbench((ContainerCellWorkbench) c, b);
        else if (c instanceof ContainerSecurityStation) security(p, (ContainerSecurityStation) c, b);
        else if (c instanceof ContainerNetworkStatus) status((ContainerNetworkStatus) c, b);
        for (Slot s : c.field_75151_b) {
            if (s instanceof SlotCraftingTerm) {
                b.choice("take_result", null, java.util.Arrays.asList("one", "stack", "as_many_as_possible"), how -> c.doAction(p,
                        how.equals("one") ? InventoryAction.CRAFT_ITEM : how.equals("stack") ? InventoryAction.CRAFT_STACK : InventoryAction.CRAFT_SHIFT, s.field_75222_d, 0));
                break;
            }
        }
        return true;
    }

    /** The buttons at the side of a window. A click there takes the next value; here it is chosen. */
    private static void settings(IConfigManager m, Buttons b) {
        for (Settings s : m.getSettings()) {
            if (VIEW.contains(s)) continue;
            Set<String> names = new TreeSet<>();
            for (Enum<?> e : s.getPossibleValues()) names.add(e.name().toLowerCase(Locale.ROOT));
            b.choice(s.name().toLowerCase(Locale.ROOT), m.getSetting(s).name().toLowerCase(Locale.ROOT), names, name -> {
                for (Enum<?> e : s.getPossibleValues()) if (e.name().equalsIgnoreCase(name)) m.putSetting(s, e);
            });
        }
    }

    private static void go(EntityPlayerMP p, GuiBridge window) {
        new PacketSwitchGuis(window).serverPacketData(null, null, p);
    }

    // --- Terminals -----------------------------------------------------------------------------------------

    @SuppressWarnings("unchecked")
    private static IMEMonitor<IAEItemStack> monitor(AEBaseContainer c) {
        try {
            return (IMEMonitor<IAEItemStack>) ModBench.findField(ContainerMEMonitorable.class, "monitor").get(c);
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }

    private static ContainerMEMonitorable terminal(EntityPlayerMP p) {
        if (!(p.field_71070_bA instanceof ContainerMEMonitorable)) throw new Refused("open a terminal of the network first");
        return (ContainerMEMonitorable) p.field_71070_bA;
    }

    @Override
    public JsonObject network(EntityPlayerMP p, String search) {
        if (!(p.field_71070_bA instanceof ContainerMEMonitorable)) return null;
        List<IAEItemStack> found = new ArrayList<>();
        String[] words = search.toLowerCase(Locale.ROOT).split("\\s+");
        for (IAEItemStack s : monitor(terminal(p)).getStorageList()) {
            String text = (Names.of(s.getDefinition()) + " " + Items.id(s.getDefinition())).toLowerCase(Locale.ROOT);
            boolean fits = true;
            for (String w : words) fits &= text.contains(w);
            if (fits) found.add(s);
        }
        found.sort((x, y) -> Long.compare(y.getStackSize(), x.getStackSize()));
        JsonObject o = new JsonObject();
        o.addProperty("powered", terminal(p).isPowered());
        o.addProperty("found", found.size());
        JsonArray items = new JsonArray();
        for (IAEItemStack s : found.subList(0, Math.min(LISTED, found.size()))) {
            JsonObject i = describe(s);
            i.addProperty("count", s.getStackSize());
            if (s.isCraftable()) i.addProperty("craftable", true);
            items.add(i);
        }
        o.add("items", items);
        return o;
    }

    private static JsonObject describe(IAEItemStack s) {
        JsonObject i = new JsonObject();
        ItemStack d = s.getDefinition();
        i.addProperty("item", Items.id(d));
        i.addProperty("meta", d.func_77952_i());
        i.addProperty("name", Names.of(d));
        if (d.func_77942_o()) {
            String nbt = d.func_77978_p().toString();
            i.addProperty("nbt", nbt.length() > 200 ? nbt.substring(0, 200) + "..." : nbt);
        }
        return i;
    }

    private static IAEItemStack find(EntityPlayerMP p, String id, int meta, String nbt, boolean craftable) {
        IAEItemStack best = null;
        for (IAEItemStack s : monitor(terminal(p)).getStorageList()) {
            ItemStack d = s.getDefinition();
            if (!Items.id(d).equals(id) || meta >= 0 && d.func_77952_i() != meta || craftable && !s.isCraftable()) continue;
            if (nbt != null && !(d.func_77942_o() && d.func_77978_p().toString().contains(nbt))) continue;
            if (best == null || s.getStackSize() > best.getStackSize()) best = s;
        }
        if (best == null) throw new Refused("the network " + (craftable ? "cannot craft " : "has no ") + id + (meta >= 0 ? ":" + meta : ""));
        return best;
    }

    @Override
    public int take(EntityPlayerMP p, String id, int meta, String nbt, int count) {
        if (!(p.field_71070_bA instanceof ContainerMEMonitorable)) return -1;
        ContainerMEMonitorable c = terminal(p);
        IAEItemStack s = find(p, id, meta, nbt, false);
        c.setTargetStack(s);
        int most = s.getDefinition().func_77976_d();
        if (count >= most) {
            c.doAction(p, InventoryAction.SHIFT_CLICK, c.field_75151_b.size(), 0);
            return most;
        }
        // One at a time onto the cursor, as with the wheel of the mouse.
        for (int i = 0; i < count; i++) c.doAction(p, InventoryAction.PICKUP_SINGLE, c.field_75151_b.size(), 0);
        return count;
    }

    @Override
    public boolean request(EntityPlayerMP p, String id, int meta, String nbt, int count) {
        if (!(p.field_71070_bA instanceof ContainerMEMonitorable)) return false;
        terminal(p).setTargetStack(find(p, id, meta, nbt, true));
        appeng.container.ContainerOpenContext context = terminal(p).getOpenContext();
        if (context == null || context.getTile() == null) throw new Refused("a crafting job can be asked for only at a terminal that is a block");
        IAEItemStack wanted = terminal(p).getTargetStack();
        appeng.util.Platform.openGUI(p, context.getTile(), context.getSide(), GuiBridge.GUI_CRAFTING_AMOUNT);
        ContainerCraftAmount amount = (ContainerCraftAmount) p.field_71070_bA;
        amount.getCraftingItem().func_75215_d(wanted.asItemStackRepresentation());
        amount.setItemToCraft(wanted);
        ask(p, count);
        return true;
    }

    private static void ask(EntityPlayerMP p, int count) {
        new PacketCraftRequest(count, false).serverPacketData(null, null, p);
    }

    /** The window that comes after a request: what the job takes. */
    private static void plan(ContainerCraftConfirm c, Buttons b) {
        ICraftingJob job;
        try {
            job = (ICraftingJob) ModBench.findField(ContainerCraftConfirm.class, "result").get(c);
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
        if (job == null) {
            b.show("plan", "still being calculated; look again with window() after some ticks");
            return;
        }
        IItemList<IAEItemStack> all = AEApi.instance().storage().getStorageChannel(IItemStorageChannel.class).createList();
        job.populatePlan(all);
        IGrid grid = grid(c);
        IMEMonitor<IAEItemStack> stored = grid == null ? null
                : ((appeng.api.networking.storage.IStorageGrid) grid.getCache(appeng.api.networking.storage.IStorageGrid.class)).getInventory(
                        AEApi.instance().storage().getStorageChannel(IItemStorageChannel.class));
        JsonArray rows = new JsonArray();
        for (IAEItemStack s : all) {
            JsonObject o = describe(s);
            if (s.getCountRequestable() > 0) o.addProperty("to_craft", s.getCountRequestable());
            if (s.getStackSize() > 0) {
                o.addProperty("needed", s.getStackSize());
                IAEItemStack have = stored == null ? null : stored.getStorageList().findPrecise(s);
                long missing = s.getStackSize() - (have == null ? 0 : have.getStackSize());
                if (job.isSimulation() && missing > 0) o.addProperty("missing", missing);
            }
            rows.add(o);
        }
        b.show("plan", rows);
        b.show("bytes", job.getByteTotal());
        b.show("can_start", !job.isSimulation() && !c.hasNoCPU());
        if (c.hasNoCPU()) b.show("problem", "the network has no free crafting computer that is large enough");
        else if (job.isSimulation()) b.show("problem", "items are missing");
        else b.push("start", "starts the job and goes back to the terminal", c::startJob);
        b.push("next_cpu", "chooses another crafting computer", () -> c.cycleCpu(true));
        b.show("cpu", c.getSelectedCpu() == -1 ? "automatic" : c.getName());
    }

    private static IGrid grid(AEBaseContainer c) {
        Object host = c.getTarget();
        IGridNode node = host instanceof IActionHost ? ((IActionHost) host).getActionableNode() : null;
        return node == null ? null : node.getGrid();
    }

    private static void jobs(ContainerCraftingCPU c, Buttons b) {
        IGrid grid = grid(c);
        if (grid != null) {
            JsonArray cpus = new JsonArray();
            for (ICraftingCPU cpu : ((ICraftingGrid) grid.getCache(ICraftingGrid.class)).getCpus()) {
                JsonObject o = new JsonObject();
                o.addProperty("bytes", cpu.getAvailableStorage());
                o.addProperty("co_processors", cpu.getCoProcessors());
                o.addProperty("busy", cpu.isBusy());
                if (cpu.getFinalOutput() != null) {
                    o.add("makes", describe(cpu.getFinalOutput()));
                    o.addProperty("count", cpu.getFinalOutput().getStackSize());
                }
                cpus.add(o);
            }
            b.show("cpus", cpus);
        }
        if (c instanceof ContainerCraftingStatus) {
            List<String> numbers = new ArrayList<>();
            ((ContainerCraftingStatus) c).getCPUs().forEach(x -> numbers.add(String.valueOf(x.getSerial())));
            if (!numbers.isEmpty()) {
                b.choice("cpu", String.valueOf(((ContainerCraftingStatus) c).selectedCpuSerial), numbers, n -> ((ContainerCraftingStatus) c).selectCPU(Integer.parseInt(n)));
            }
        }
        b.push("cancel", "cancels the job of the chosen crafting computer", c::cancelCrafting);
    }

    // --- Patterns, cells and the rest ------------------------------------------------------------------------

    private static void patterns(ContainerPatternEncoder c, Buttons b) {
        b.flag("crafting", c.isCraftingMode(), c::setCraftingMode);
        b.flag("substitute", c.substitute, c::setSubstitute);
        b.push("encode", "writes the pattern from the ghost slots; it needs a blank pattern", c::encode);
        b.push("encode_and_take", "the same, and puts the pattern into your inventory", c::encodeAndMoveToInventory);
        b.push("clear", "empties the ghost slots", c::clear);
        b.push("double", "twice as much of everything", () -> c.multiply(2));
        b.push("halve", "half of everything", () -> c.divide(2));
        b.show("hint", "crafting true: the pattern of a crafting recipe; false: of any machine, with inputs and outputs. Fill the ghost slots with ghost()");
    }

    private static void workbench(ContainerCellWorkbench c, Buttons b) {
        b.push("partition", "limits the cell to what it holds now", c::partition);
        b.push("clear", "empties the filter", c::clear);
        b.choice("copy_mode", c.getCopyMode(), CopyMode.values(), i -> {
            for (int n = 0; n < CopyMode.values().length && c.getCopyMode() != CopyMode.values()[i]; n++) c.nextWorkBenchCopyMode();
        });
        b.choice("fuzzy", c.getFuzzyMode(), FuzzyMode.values(), i -> c.setFuzzy(FuzzyMode.values()[i]));
    }

    private static void security(EntityPlayerMP p, ContainerSecurityStation c, Buttons b) {
        for (appeng.api.config.SecurityPermissions s : appeng.api.config.SecurityPermissions.values()) {
            boolean on = (c.getPermissionMode() & 1 << s.ordinal()) != 0;
            b.flag(s.name().toLowerCase(Locale.ROOT), on, wanted -> {
                if (wanted != on) c.toggleSetting(s.name(), p);
            });
        }
    }

    private static void status(ContainerNetworkStatus c, Buttons b) {
        IGrid grid;
        try {
            grid = (IGrid) ModBench.findField(ContainerNetworkStatus.class, "network").get(c);
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
        if (grid == null) return;
        IEnergyGrid energy = grid.getCache(IEnergyGrid.class);
        b.show("stored_ae", energy.getStoredPower());
        b.show("most_ae", energy.getMaxStoredPower());
        b.show("used_ae_per_tick", energy.getAvgPowerUsage());
        b.show("gained_ae_per_tick", energy.getAvgPowerInjection());
        JsonObject machines = new JsonObject();
        for (Class<? extends appeng.api.networking.IGridHost> type : grid.getMachinesClasses()) machines.addProperty(type.getSimpleName(), grid.getMachines(type).size());
        b.show("machines", machines);
    }

    @Override
    public String accepts(Container open, Slot s) {
        if (!(open instanceof AEBaseContainer)) return null;
        if (s instanceof SlotPatternOutputs) return "ghost: output";
        if (s instanceof SlotFakeCraftingMatrix) return "ghost: input";
        if (s instanceof SlotFake) return "ghost";
        if (s instanceof SlotRestrictedInput) return ((SlotRestrictedInput) s).getPlaceableItemType().name().toLowerCase(Locale.ROOT);
        return null;
    }

    @Override
    public boolean ghost(EntityPlayerMP p, Container open, Slot slot, ItemStack item) {
        if (!(open instanceof AEBaseContainer) || !(slot instanceof SlotFake)) return false;
        // As when the item is dragged there from the recipe viewer (PLACE_JEI_GHOST_ITEM).
        slot.func_75215_d(item.func_190926_b() ? ItemStack.field_190927_a : AEItemStack.fromItemStack(item).createItemStack());
        open.func_75142_b();
        return true;
    }
}
