package modbench.play.adapters;

import java.util.ArrayList;
import java.util.List;
import modbench.play.Parts;
import net.minecraft.entity.player.EntityPlayerMP;

/** The table of adapters. The first one that handles a block is used. */
public final class Adapters {
    /** An adapter, and a class of its mod that shows that the mod is there. */
    private static final String[][] KNOWN = {
        {"ClickerAdapter", "shadows.click.block.TileAutoClick"},
        {"ThermalAdapter", "cofh.thermalexpansion.block.machine.TileSmelter"},
        {"StationAdapter", "betterquesting.blocks.TileSubmitStation"},
        {"MeterAdapter", "com.vladmarica.energymeters.tile.TileEntityEnergyMeterBase"},
        {"MachineRoomAdapter", "org.dave.compactmachines3.tile.TileEntityMachine"},
        {"GalacticraftAdapter", "micdoodle8.mods.galacticraft.core.tile.TileEntityNasaWorkbench"},
        {"NuclearAdapter", "nc.tile.generator.TileFissionController"},
        {"ModularMachineryAdapter", "hellfirepvp.modularmachinery.common.tiles.TileMachineController"},
        {"ComputerAdapter", "li.cil.oc.common.tileentity.Assembler"},
        {"StorageAdapter", "com.raoulvdberge.refinedstorage.tile.TileController"},
        {"ConduitAdapter", "crazypants.enderio.conduits.conduit.item.IItemConduit"},
        {"SidesAdapter", "crazypants.enderio.base.machine.interfaces.IIoConfigurable"},
        {"VanillaAdapter", "modbench.play.adapters.VanillaAdapter"},
    };
    private static final List<Adapter> ALL = new ArrayList<>();

    static {
        for (String[] known : KNOWN) {
            if (!Parts.has(known[1])) continue;
            try {
                ALL.add((Adapter) Class.forName("modbench.play.adapters." + known[0]).getDeclaredConstructor().newInstance());
                Parts.loaded(known[0]);
            } catch (ReflectiveOperationException | LinkageError e) {
                Parts.failed(known[0], e);
            }
        }
    }

    private Adapters() { }

    /** Loads this class, and with it the adapters. */
    public static void load() { }

    public static Adapter find(EntityPlayerMP player, Adapter.Target target) {
        for (Adapter a : ALL) if (a.handles(player, target)) return a;
        return null;
    }
}
