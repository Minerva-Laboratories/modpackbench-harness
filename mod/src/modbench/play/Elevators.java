package modbench.play;

import modbench.play.adapters.Gui;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.util.math.BlockPos;
import net.minecraft.world.World;
import xyz.vsngamer.elevator.init.ModConfig;
import xyz.vsngamer.elevator.network.TeleportHandler;
import xyz.vsngamer.elevator.network.TeleportRequest;

/** The elevator mod: the player's client asks for the trip when he jumps or sneaks on an elevator (ElevatorHandler.onInput). */
final class Elevators implements Part {
    @Override
    public void keys(Bot bot, boolean sneak, boolean jump) {
        if (sneak) elevator(bot.player(), -1);
        if (jump) elevator(bot.player(), 1);
    }

    /** ElevatorHandler.tryTeleport: from the elevator under the feet to the next one that has room above it. */
    private static void elevator(EntityPlayerMP p, int step) {
        World w = p.field_70170_p;
        BlockPos from = new BlockPos(p.field_70165_t, p.field_70163_u + 0.5, p.field_70161_v);
        for (int i = 0; !TeleportHandler.isElevator(w.func_180495_p(from)); i++) {
            if (i == 2) return;
            from = from.func_177977_b();
        }
        ModConfig.Options o = ModConfig.serverConfig;
        for (int d = 1; d <= o.range; d++) {
            BlockPos to = from.func_177981_b(step * d);
            if (to.func_177956_o() < 0 || to.func_177956_o() > 255) return;
            if (!TeleportHandler.isElevator(w.func_180495_p(to))) continue;
            if (TeleportHandler.validateTarget(w, to)) {
                if (o.sameColor && w.func_180495_p(from).func_177230_c() != w.func_180495_p(to).func_177230_c()) continue;
                Gui.send(p, new TeleportHandler(), new TeleportRequest(from, to));
                return;
            }
            if (!o.skipUnreachable) return;
        }
    }
}
