package modbench.play;

import com.feed_the_beast.ftblib.lib.data.ForgePlayer;
import com.feed_the_beast.ftblib.lib.data.Universe;
import com.feed_the_beast.ftbutilities.data.FTBUtilitiesPlayerData;
import java.lang.reflect.Field;
import java.util.List;
import modbench.ModBench;

/** FTB Utilities: the seconds of standing still before /home and /back, and the time until the next use, go by the game's time. */
final class Teleports implements Part {
    private final Clocks clock = new Clocks();
    private final Field[] waiting = {ModBench.findField(Universe.class, "scheduledTasks"), ModBench.findField(Universe.class, "scheduledTaskQueue")};
    private final Field used = ModBench.findField(FTBUtilitiesPlayerData.class, "lastTeleport");
    private Field type;
    private Field time;

    Teleports() throws NoSuchFieldException { }

    @Override
    public void tick(ModBench bench) {
        long drift = clock.drift();
        if (!Universe.loaded()) return;
        Universe all = Universe.get();
        try {
            for (Field f : waiting) {
                for (Object task : (List<?>) f.get(all)) {
                    if (type == null) {
                        type = ModBench.findField(task.getClass(), "type");
                        time = ModBench.findField(task.getClass(), "time");
                    }
                    if (String.valueOf(type.get(task)).equalsIgnoreCase("MILLIS")) time.setLong(task, time.getLong(task) + drift);
                }
            }
            for (ForgePlayer p : all.getPlayers()) {
                long[] stamps = (long[]) used.get(FTBUtilitiesPlayerData.get(p));
                for (int i = 0; i < stamps.length; i++) stamps[i] += drift;
            }
        } catch (NoSuchFieldException | IllegalAccessException e) {
            throw new IllegalStateException(e);
        }
    }
}
