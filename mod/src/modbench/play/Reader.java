package modbench.play;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.lang.reflect.Field;
import java.lang.reflect.Modifier;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.Stack;
import java.util.TreeMap;
import java.util.regex.Pattern;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Drawn;
import net.minecraft.client.gui.GuiButton;
import net.minecraft.client.gui.GuiScreen;

/**
 * Reads a book from the first page to the last. Every mod has its own kind of book, but all of them have pages, and places where a click leads to
 * another one. So this clicks on each such place, once on each page, and keeps every page that it has not seen yet. Screens.java runs it in the client's
 * thread and throws away what the clicks would send to the server: to read changes nothing.
 */
final class Reader {
    /** Hands the work of the mouse and the eyes over from Screens.java. */
    interface Hand {
        void click(GuiScreen g, int x, int y, int button) throws IOException;

        void draw(GuiScreen g);
    }

    private static final class Place {
        final int x;
        final int y;
        final String label;
        /** What to do instead of a click, or null. */
        Runnable act;
        /** 0 for a click, 1 for the right button, which goes back in most books. */
        int button;
        /** Leads to what was open before, so not always to the same page. */
        boolean back;
        /** The page behind it, once somebody has clicked. */
        Page leads;

        Place(int x, int y, String label) {
            this.x = x;
            this.y = y;
            this.label = label;
        }
    }

    private static final class Page {
        final String text;
        final List<Place> places;
        final List<String> path = new ArrayList<>();
        List<String> structures = new ArrayList<>();
        final Map<String, Integer> items = new LinkedHashMap<>();
        final Set<String> pictures = new LinkedHashSet<>();
        int tried;

        Page(String text, List<Place> places) {
            this.text = text;
            this.places = places;
        }
    }

    private static final int MOST_PAGES = 3000;
    private static final int MOST_CLICKS = 60000;
    /** Buttons that change the book or leave it, by the names of their classes: marks, notes, settings, links to the web. */
    private static final Pattern LEAVE = Pattern.compile("(?i)bookmark|note|share|online|url|option|config|resolution|resize|trial|history|eye|edit|markread|advancement|achievement|update");
    /** Books whose places to click are only texts for us, because their mods have buttons of their own kind. */
    private static final Pattern TEXTS = Pattern.compile("^(mcjty|com\\.zeitheron|com\\.brandon3055|com\\.infinityraider|com\\.valkyrieofnight)\\.");

    /** The title of Actually Additions shows another joke each time, and is the same page. */
    private static final Pattern CHANGES = Pattern.compile("\\.GuiMainPage$");

    private final Hand hand;
    private final GuiScreen first;
    private final Map<String, Page> pages = new LinkedHashMap<>();
    private Page now;
    private int clicks;
    /** How often the way to a page with places left did not end there. */
    private int lost;
    private boolean done;
    private final Set<String> problems = new LinkedHashSet<>();

    Reader(Hand hand, GuiScreen first) {
        this.hand = hand;
        this.first = first;
        remember();
    }

    /** Some books are one screen that changes, and what they had open before decides where "back" leads. So the first page is what its fields say. */
    private final Map<Field, Object> start = new LinkedHashMap<>();

    private void remember() {
        for (Class<?> c = first.getClass(); c != null && c != GuiScreen.class && c != Object.class; c = c.getSuperclass()) {
            for (Field f : c.getDeclaredFields()) {
                if (Modifier.isStatic(f.getModifiers()) || Modifier.isFinal(f.getModifiers())) continue;
                try {
                    f.setAccessible(true);
                    start.put(f, copy(f.get(first)));
                } catch (IllegalAccessException e) {
                    throw new IllegalStateException(e);
                }
            }
        }
    }

    private static Object copy(Object value) {
        if (value instanceof Stack) return ((Stack<?>) value).clone();
        return value != null && value.getClass() == ArrayList.class ? new ArrayList<>((ArrayList<?>) value) : value;
    }

    private Page title() {
        start.forEach((f, value) -> {
            try {
                f.set(first, copy(value));
            } catch (IllegalAccessException e) {
                throw new IllegalStateException(e);
            }
        });
        Minecraft.func_71410_x().func_147108_a(first);
        return see(null, null);
    }

    boolean done() {
        return done;
    }

    /** Go on for so many milliseconds. */
    void read(long most) throws IOException {
        long end = System.currentTimeMillis() + most;
        if (now == null) now = see(null, null);
        while (!done && System.currentTimeMillis() < end) {
            if (pages.size() >= MOST_PAGES || clicks >= MOST_CLICKS) {
                done = true;
            } else if (now != null && now.tried < now.places.size()) {
                follow(now.places.get(now.tried++));
            } else if (!back()) {
                done = true;
            }
        }
    }

    private void follow(Place place) throws IOException {
        Page from = now;
        clicks++;
        GuiScreen g = Minecraft.func_71410_x().field_71462_r;
        try {
            if (place.act != null) place.act.run();
            else hand.click(g, place.x, place.y, place.button);
            now = see(from, place);
        } catch (RuntimeException | LinkageError e) {
            if (problems.size() < 20) problems.add(place.label + ": " + e + " at " + java.util.Arrays.asList(e.getStackTrace()).subList(0, Math.min(5, e.getStackTrace().length)));
            now = null;
        }
        place.leads = now;
        if (now == null) now = title();  // that closed the book
    }

    /** Go to the nearest page on which something is left to click: forward from here, forward from the title, or over a "back". */
    private boolean back() throws IOException {
        List<Place> way = now == null ? null : way(now, false);
        if (way == null) {
            now = title();
            if (now == null) return false;
            way = way(now, false);
        }
        if (way == null) way = way(now, true);
        if (way == null) return false;
        for (Place p : way) {
            Page expected = p.leads;
            follow(p);
            if (now != expected) return ++lost < 3000;
        }
        return true;
    }

    private List<Place> way(Page from, boolean overBack) {
        Map<Page, Page> before = new HashMap<>();
        Map<Page, Place> by = new HashMap<>();
        ArrayDeque<Page> next = new ArrayDeque<>();
        before.put(from, from);
        next.add(from);
        while (!next.isEmpty()) {
            Page p = next.remove();
            if (p.tried < p.places.size()) {
                List<Place> way = new ArrayList<>();
                for (Page q = p; q != from; q = before.get(q)) way.add(0, by.get(q));
                return way;
            }
            for (Place place : p.places) {
                if (place.leads == null || before.containsKey(place.leads) || place.back && !overBack) continue;
                before.put(place.leads, p);
                by.put(place.leads, place);
                next.add(place.leads);
            }
        }
        return null;
    }

    /** The page that is open now. Null without one. */
    private Page see(Page from, Place by) {
        GuiScreen g = Minecraft.func_71410_x().field_71462_r;
        if (g == null || !family(g).equals(family(first)) || g.getClass().getSuperclass().getName().startsWith("net.minecraftforge.")) return null;  // the settings of the mod, or a question of the game
        for (int i = 0; i < 3; i++) g.func_73876_c();
        hand.draw(g);
        if (Drawn.failed != null && problems.size() < 20) problems.add(g.getClass().getSimpleName() + ": " + Drawn.failed + (Drawn.failed.getStackTrace().length > 0 ? " at " + Drawn.failed.getStackTrace()[0] : ""));
        List<Drawn.Text> texts = new ArrayList<>(Drawn.texts);
        // Guide-API keeps its lists in no order: the same page comes out in another one each time.
        if (g.getClass().getName().startsWith("amerifrance.guideapi.")) texts.sort(java.util.Comparator.comparingInt((Drawn.Text t) -> t.y).thenComparingInt(t -> t.x));
        StringBuilder all = new StringBuilder();
        Set<String> had = new HashSet<>();
        Drawn.Text last = null;
        for (Drawn.Text t : texts) {
            String line = Names.plain(t.text);
            if (line.isEmpty() || !had.add(t.x + " " + t.y + " " + line)) continue;  // a shadow
            // Some books draw each word by itself.
            boolean goesOn = last != null && (t.y == last.y && t.x > last.x || t.x == last.x && t.y > last.y && t.y - last.y <= 12 && !inButton(g, t) && !inButton(g, last));
            if (last != null) all.append(goesOn ? ' ' : '\n');
            all.append(line);
            last = t;
        }
        String key = g.getClass().getName() + (CHANGES.matcher(g.getClass().getName()).find() ? "" : "\n" + all);
        Page page = pages.get(key);
        if (page != null) return page;
        page = new Page(all.toString(), places(g, texts));
        page.structures = Drawings.of(g);
        for (Drawn.Item i : Drawn.items) if (!onButton(g, i.x + 8, i.y + 8)) page.items.merge(Names.of(i.item), 1, Integer::sum);
        page.pictures.addAll(Drawn.pictures);
        if (from != null) {
            page.path.addAll(from.path);
            if (!by.label.isEmpty() && (page.path.isEmpty() || !page.path.get(page.path.size() - 1).equals(by.label))) page.path.add(by.label);
        }
        pages.put(key, page);
        return page;
    }

    /** The first two parts of the name of its class. */
    private static String family(GuiScreen g) {
        String[] n = g.getClass().getName().split("\\.");
        return n[0] + "." + n[1];
    }

    private static boolean onButton(GuiScreen g, int x, int y) {
        for (GuiButton b : g.buttons()) {
            if (b.field_146125_m && x >= b.field_146128_h && x < b.field_146128_h + b.field_146120_f && y >= b.field_146129_i && y < b.field_146129_i + b.field_146121_g) return true;
        }
        return false;
    }

    private static boolean inButton(GuiScreen g, Drawn.Text t) {
        for (GuiButton b : g.buttons()) {
            if (b.field_146125_m && t.x >= b.field_146128_h - 2 && t.x < b.field_146128_h + b.field_146120_f && t.y >= b.field_146129_i - 2 && t.y < b.field_146129_i + b.field_146121_g) return true;
        }
        return TEXTS.matcher(g.getClass().getName()).find();
    }

    private List<Place> places(GuiScreen g, List<Drawn.Text> texts) {
        List<Place> out = new ArrayList<>();
        Map<String, Runnable> research = Research.places(g);
        if (research != null) {
            research.forEach((label, act) -> {
                Place p = new Place(0, 0, label.startsWith("turn ") ? "" : label);
                p.act = act;
                out.add(p);
            });
            return out;
        }
        if (TEXTS.matcher(g.getClass().getName()).find() || g.getClass().getName().startsWith("slimeknights.")) {
            for (Drawn.Text t : texts) {
                String line = Names.plain(t.text);
                if (!line.isEmpty() && line.length() <= 40) out.add(new Place(t.x + Math.min(3, 3 * line.length()), t.y + 4, line));
            }
        }
        for (GuiButton b : new ArrayList<>(g.buttons())) {
            if (!b.field_146125_m || !b.field_146124_l || LEAVE.matcher(b.getClass().getSimpleName()).find() || "+".equals(b.field_146126_j)) continue;
            // A list of entries can be one button.
            Map<Integer, Drawn.Text> rows = new TreeMap<>();
            for (Drawn.Text t : texts) {
                if (t.x >= b.field_146128_h - 2 && t.x < b.field_146128_h + b.field_146120_f && t.y >= b.field_146129_i - 2 && t.y + 4 < b.field_146129_i + b.field_146121_g) rows.putIfAbsent(t.y, t);
            }
            if (rows.size() > 1) {
                for (Drawn.Text t : rows.values()) out.add(new Place(Math.max(t.x, b.field_146128_h) + 3, Math.max(t.y, b.field_146129_i) + 4, Names.plain(t.text)));
                continue;
            }
            int[] middle = ClientStart.middle(b);
            boolean back = b.getClass().getSimpleName().contains("Back");
            String label = rows.isEmpty() ? b.field_146126_j == null ? "" : Names.plain(Names.translated(b.field_146126_j)) : Names.plain(rows.values().iterator().next().text);
            Place place = new Place(middle[0], middle[1], label);
            place.back = back;
            out.add(place);
        }
        for (ClientStart.Region r : ClientStart.areas(g)) out.add(new Place((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2, r.lines.isEmpty() ? "" : Names.plain(r.lines.get(0))));
        Place up = new Place(GuiScreen.WIDTH / 2, GuiScreen.HEIGHT / 2, "");
        up.button = 1;
        up.back = true;
        out.add(up);
        return out;
    }

    JsonObject result() {
        JsonObject o = new JsonObject();
        JsonArray all = new JsonArray();
        int left = 0;
        Map<String, Integer> seen = new HashMap<>();
        for (Page p : pages.values()) for (String f : p.pictures) seen.merge(f, 1, Integer::sum);
        for (Page p : pages.values()) {
            left += p.places.size() - p.tried;
            if (p.text.isEmpty()) continue;
            JsonObject x = new JsonObject();
            x.add("path", Screens.texts(p.path));
            x.addProperty("text", p.text);
            if (!p.structures.isEmpty()) x.add("structures", Screens.texts(p.structures));
            List<String> items = new ArrayList<>();
            p.items.forEach((name, n) -> items.add(n + "x " + name));
            if (!items.isEmpty()) x.add("items", Screens.texts(items));
            List<String> pictures = new ArrayList<>();
            for (String f : p.pictures) if (seen.get(f) * 5 < pages.size() || pages.size() < 5) pictures.add(f);  // not the paper and the buttons
            if (!pictures.isEmpty()) x.add("pictures", Screens.texts(pictures));
            all.add(x);
        }
        o.add("pages", all);
        o.addProperty("clicks", clicks);
        o.addProperty("screen", first.getClass().getName());
        if (!problems.isEmpty()) o.add("problems", Screens.texts(new ArrayList<>(problems)));
        if (left > 0) o.addProperty("not_tried", left);
        return o;
    }
}
