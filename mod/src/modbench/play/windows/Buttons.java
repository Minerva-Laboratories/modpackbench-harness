package modbench.play.windows;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonPrimitive;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;
import java.util.function.IntConsumer;
import modbench.play.Refused;
import modbench.play.adapters.Gui;

/** The buttons, fields and lists of an open window, and what else it shows besides its slots. */
public final class Buttons {
    private static final class Button {
        final JsonObject shown = new JsonObject();
        Consumer<JsonElement> press;
    }

    /** More choices than this are not listed; the refusal of a wrong one still names them. */
    private static final int LISTED = 120;

    private final Map<String, Button> all = new LinkedHashMap<>();
    private final JsonObject shows = new JsonObject();

    /** A button without a value. */
    public void push(String name, String what, Runnable press) {
        Button b = add(name, value -> press.run());
        b.shown.addProperty("does", what);
    }

    /** One of a list of names. now can be null. */
    public void choice(String name, String now, Collection<String> names, Consumer<String> press) {
        Button b = add(name, value -> {
            String wanted = text(value);
            for (String n : names) if (n.equalsIgnoreCase(wanted)) {
                press.accept(n);
                return;
            }
            throw new Refused("the value of " + name + " must be one of " + names);
        });
        if (now != null) b.shown.addProperty("value", now);
        JsonArray a = new JsonArray();
        names.stream().limit(LISTED).forEach(a::add);
        b.shown.add("allowed", a);
        if (names.size() > LISTED) b.shown.addProperty("more", names.size() - LISTED);
    }

    public void choice(String name, Enum<?> now, Enum<?>[] values, IntConsumer press) {
        List<String> names = new java.util.ArrayList<>();
        for (Enum<?> e : values) names.add(e.name().toLowerCase(java.util.Locale.ROOT));
        choice(name, now == null ? null : now.name().toLowerCase(java.util.Locale.ROOT), names, n -> press.accept(names.indexOf(n)));
    }

    public void flag(String name, boolean now, Consumer<Boolean> press) {
        Button b = add(name, value -> press.accept(Gui.flag(value)));
        b.shown.addProperty("value", now);
        b.shown.addProperty("allowed", "true, false");
    }

    public void number(String name, long now, int min, int max, IntConsumer press) {
        Button b = add(name, value -> press.accept(Gui.integer(value, min, max)));
        b.shown.addProperty("value", now);
        b.shown.addProperty("allowed", min + " to " + max);
    }

    /** A text field. now can be null. */
    public void text(String name, String now, String what, Consumer<String> press) {
        Button b = add(name, value -> press.accept(text(value)));
        if (now != null) b.shown.addProperty("value", now);
        b.shown.addProperty("allowed", what);
    }

    /** Something the window shows. */
    public void show(String name, Object value) {
        if (value == null) return;
        shows.add(name, value instanceof JsonElement ? (JsonElement) value : value instanceof Number ? new JsonPrimitive((Number) value)
                : value instanceof Boolean ? new JsonPrimitive((Boolean) value) : value instanceof Collection ? list((Collection<?>) value)
                : new JsonPrimitive(String.valueOf(value)));
    }

    private static JsonArray list(Collection<?> values) {
        JsonArray a = new JsonArray();
        for (Object v : values) if (v instanceof JsonElement) a.add((JsonElement) v); else a.add(String.valueOf(v));
        return a;
    }

    private Button add(String name, Consumer<JsonElement> press) {
        Button b = new Button();
        b.press = press;
        all.put(name, b);
        return b;
    }

    private static String text(JsonElement value) {
        if (value == null || !value.isJsonPrimitive()) throw new Refused("this button needs a value");
        return value.getAsString();
    }

    public boolean isEmpty() {
        return all.isEmpty();
    }

    /** Adds "buttons" and "shows" to what a window says. */
    public void describe(JsonObject window) {
        if (!all.isEmpty()) {
            JsonObject o = new JsonObject();
            all.forEach((name, b) -> o.add(name, b.shown));
            window.add("buttons", o);
        }
        if (shows.size() > 0) window.add("shows", shows);
    }

    public void press(String name, JsonElement value) {
        Button b = all.get(name);
        if (b == null) throw new Refused(all.isEmpty() ? "this window has no buttons here; use the slots" : "no button " + name + "; there are " + all.keySet());
        b.press.accept(value);
    }
}
