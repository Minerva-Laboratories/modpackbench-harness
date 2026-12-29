package modbench.play;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.util.ArrayDeque;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;

/**
 * What an action does over the next ticks. Each step runs at the start of every tick until it returns true;
 * then the next one starts in the same tick.
 */
public final class Plan {
    final JsonObject result = new JsonObject();
    private final ArrayDeque<BooleanSupplier> steps = new ArrayDeque<>();
    private Consumer<JsonObject> last = o -> { };

    /** An answer that takes no game time. */
    static Plan now(JsonObject result) {
        Plan p = new Plan();
        result.entrySet().forEach(e -> p.result.add(e.getKey(), e.getValue()));
        return p;
    }

    static Plan now(String key, JsonElement value) {
        Plan p = new Plan();
        p.result.add(key, value);
        return p;
    }

    Plan step(BooleanSupplier step) {
        steps.add(step);
        return this;
    }

    Plan run(Runnable action) {
        return step(() -> {
            action.run();
            return true;
        });
    }

    Plan ticks(int n) {
        int[] left = {n};
        return step(() -> left[0]-- <= 0);
    }

    /** Wait for the condition, but not longer than max ticks. */
    Plan until(BooleanSupplier condition, int max) {
        int[] left = {max};
        return step(() -> condition.getAsBoolean() || left[0]-- <= 0);
    }

    /** Runs after the last tick, to fill in the result. */
    Plan end(Consumer<JsonObject> last) {
        this.last = last;
        return this;
    }

    boolean isInstant() {
        return steps.isEmpty();
    }

    /** True when all steps are done. */
    boolean advance() {
        while (!steps.isEmpty()) {
            if (!steps.peek().getAsBoolean()) return false;
            steps.poll();
        }
        return true;
    }

    JsonObject finish() {
        last.accept(result);
        return result;
    }
}
