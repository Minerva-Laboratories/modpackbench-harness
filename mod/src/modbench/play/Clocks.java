package modbench.play;

import java.util.Map;

/**
 * Some mods measure a wait in real seconds. Here the world stands while the model thinks and runs faster than a clock while the player waits, so
 * before every tick their time stamps move as if the tick before had taken 50 ms.
 */
final class Clocks {
    private static final long TICK = 50;
    private long last;

    /** The milliseconds to add to each stamp now. Once for every tick. */
    long drift() {
        long now = System.currentTimeMillis();
        long drift = last == 0 ? 0 : now - last - TICK;
        last = now;
        return drift;
    }

    static <K> void move(Map<K, Long> stamps, long drift) {
        if (!stamps.isEmpty()) stamps.replaceAll((k, v) -> v + drift);
    }
}
