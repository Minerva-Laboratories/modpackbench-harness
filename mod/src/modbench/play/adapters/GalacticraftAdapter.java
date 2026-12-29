package modbench.play.adapters;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;
import micdoodle8.mods.galacticraft.api.recipe.ISchematicPage;
import micdoodle8.mods.galacticraft.api.recipe.SchematicRegistry;
import micdoodle8.mods.galacticraft.api.tile.IDisableableMachine;
import micdoodle8.mods.galacticraft.core.energy.tile.TileBaseElectricBlock;
import micdoodle8.mods.galacticraft.core.entities.player.GCPlayerStats;
import micdoodle8.mods.galacticraft.core.inventory.ContainerSchematic;
import micdoodle8.mods.galacticraft.core.network.PacketSimple;
import micdoodle8.mods.galacticraft.core.tile.TileEntityMulti;
import micdoodle8.mods.galacticraft.core.tile.TileEntityNasaWorkbench;
import modbench.play.Refused;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.tileentity.TileEntity;
import net.minecraft.util.math.BlockPos;

/** Galacticraft windows: the pages of the NASA Workbench, and the on/off button of the machines that have one. */
public final class GalacticraftAdapter implements Adapter {
    /** The machines whose window sends S_UPDATE_DISABLEABLE_BUTTON with index 0. */
    private static final Set<String> SWITCHED = new HashSet<>(Arrays.asList("TileEntityFuelLoader",
            "TileEntityRefinery", "TileEntityOxygenSealer", "TileEntitySolar", "TileEntityCargoLoader",
            "TileEntityCargoUnloader"));

    /** The workbench has a second, invisible part above the table that belongs to it. */
    private static BlockPos workbench(EntityPlayerMP p, Target t) {
        if (t.tile instanceof TileEntityNasaWorkbench) return t.pos;
        if (t.tile instanceof TileEntityMulti) {
            BlockPos main = ((TileEntityMulti) t.tile).mainBlockPosition;
            if (main != null && p.field_70170_p.func_175625_s(main) instanceof TileEntityNasaWorkbench) return main;
        }
        return null;
    }

    private static boolean switched(TileEntity tile) {
        return tile instanceof IDisableableMachine && SWITCHED.contains(tile.getClass().getSimpleName());
    }

    @Override
    public boolean handles(EntityPlayerMP player, Target target) {
        return workbench(player, target) != null || switched(target.tile) || target.tile instanceof TileBaseElectricBlock;
    }

    /** "SchematicRocketT1" is shown as "RocketT1", the page to add new ones as "Add". */
    private static String name(ISchematicPage page) {
        return page.getClass().getSimpleName().replaceFirst("^Schematic", "");
    }

    /** The electric machines name interfaces of IC2, which Galacticraft removes when it loads. Without IC2 a direct call does not compile. */
    private static Object ask(TileEntity machine, String method, int... args) {
        try {
            return args.length == 0 ? TileBaseElectricBlock.class.getMethod(method).invoke(machine)
                    : TileBaseElectricBlock.class.getMethod(method, int.class).invoke(machine, args[0]);
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }

    @Override
    public JsonObject describe(EntityPlayerMP player, Target target) {
        JsonObject o = new JsonObject();
        JsonObject settings = new JsonObject();
        if (workbench(player, target) != null) {
            JsonObject page = new JsonObject();
            JsonArray allowed = new JsonArray();
            for (ISchematicPage s : GCPlayerStats.get(player).getUnlockedSchematics()) allowed.add(name(s));
            page.add("allowed", allowed);
            settings.add("page", page);
            JsonObject unlock = new JsonObject();
            JsonArray yes = new JsonArray();
            yes.add(true);
            unlock.add("allowed", yes);
            settings.add("unlock", unlock);
        }
        if (target.tile instanceof TileBaseElectricBlock) {
            o.addProperty("status", String.valueOf(ask(target.tile, "getGUIstatus")).replaceAll("\u00a7.", ""));
            o.addProperty("energy_percent", (Integer) ask(target.tile, "getScaledElecticalLevel", 100));
        }
        if (switched(target.tile)) {
            JsonObject enabled = new JsonObject();
            enabled.addProperty("value", !((IDisableableMachine) target.tile).getDisabled(0));
            JsonArray allowed = new JsonArray();
            allowed.add(true);
            allowed.add(false);
            enabled.add("allowed", allowed);
            settings.add("enabled", enabled);
        }
        o.add("settings", settings);
        return o;
    }

    @Override
    public void set(EntityPlayerMP player, Target target, String setting, JsonElement value) {
        BlockPos bench = workbench(player, target);
        if (bench != null && setting.equals("page")) {
            for (ISchematicPage s : GCPlayerStats.get(player).getUnlockedSchematics()) {
                if (!name(s).equalsIgnoreCase(value.getAsString())) continue;
                press(player, PacketSimple.EnumSimplePacket.S_OPEN_SCHEMATIC_PAGE, s.getPageID(),
                        bench.func_177958_n(), bench.func_177956_o(), bench.func_177952_p());
                return;
            }
            throw new Refused("you have not unlocked that page");
        }
        if (bench != null && setting.equals("unlock")) {
            if (!(player.field_71070_bA instanceof ContainerSchematic)) {
                throw new Refused("open the page Add first and put a schematic in its slot");
            }
            if (SchematicRegistry.getMatchingRecipeForItemStack(player.field_71070_bA.func_75139_a(0).func_75211_c()) == null) {
                throw new Refused("there is no schematic in the slot");
            }
            press(player, PacketSimple.EnumSimplePacket.S_UNLOCK_NEW_SCHEMATIC);
            return;
        }
        if (switched(target.tile) && setting.equals("enabled")) {
            if (((IDisableableMachine) target.tile).getDisabled(0) == value.getAsBoolean()) {
                press(player, PacketSimple.EnumSimplePacket.S_UPDATE_DISABLEABLE_BUTTON, target.pos, 0);
            }
            return;
        }
        throw new Refused("this block has no setting " + setting);
    }

    private static void press(EntityPlayerMP p, PacketSimple.EnumSimplePacket button, Object... data) {
        new PacketSimple(button, p.field_71093_bK, data).handleServerSide(p);
    }
}
