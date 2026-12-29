package net.minecraft.client.gui;

import java.awt.Rectangle;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Map;
import net.minecraft.item.ItemStack;

/** What a screen draws while somebody looks. Not a class of the game: play/Screens.java reads it. */
public final class Drawn {
    public static final class Text {
        public final String text;
        public final int x;
        public final int y;

        Text(String text, int x, int y) {
            this.text = text;
            this.x = x;
            this.y = y;
        }
    }

    public static final class Item {
        public final ItemStack item;
        public final int x;
        public final int y;

        Item(ItemStack item, int x, int y) {
            this.item = item;
            this.x = x;
            this.y = y;
        }
    }

    /** A constellation of Astral Sorcery: the middle of each star, and which of them are joined by a line. */
    public static final class Stars {
        public final List<int[]> points = new ArrayList<>();
        public final List<int[]> lines = new ArrayList<>();
        /** Whether some stars are outside of the frame. */
        public boolean cut;
    }

    /** Null while nobody looks. */
    public static List<Text> texts;
    public static List<Item> items;
    public static List<GuiTextField> fields;
    public static List<Stars> stars;
    /** The files of the pictures. */
    public static java.util.Set<String> pictures;
    /** The boxes with text that follow the pointer. */
    public static List<List<String>> boxes;
    /** Why something could not be drawn, or null. The rest of the screen is drawn all the same. */
    public static Throwable failed;
    /** Where the origin has been moved to (GlStateManager.translate), and the size of a pixel. Nobody turns a text. */
    public static double dx;
    public static double dy;
    private static double wide = 1;
    private static double high = 1;
    /** What glScissor lets through, or null. */
    private static Rectangle frame;
    private static boolean framed;
    private static final List<double[]> STACK = new ArrayList<>();

    private Drawn() { }

    /** Draw a part of the screen. */
    public static void part(Runnable draw) {
        int depth = STACK.size();
        try {
            draw.run();
        } catch (RuntimeException | LinkageError e) {
            if (failed == null) failed = e;
            while (STACK.size() > depth) pop();
        }
    }

    public static void start() {
        texts = new ArrayList<>();
        items = new ArrayList<>();
        fields = new ArrayList<>();
        stars = new ArrayList<>();
        pictures = new java.util.LinkedHashSet<>();
        boxes = new ArrayList<>();
        failed = null;
        STACK.clear();
        dx = 0;
        dy = 0;
        wide = 1;
        high = 1;
    }

    public static void stop() {
        texts = null;
        items = null;
        fields = null;
        stars = null;
        pictures = null;
        boxes = null;
    }

    static void text(String text, float x, float y) {
        if (texts != null && text != null && !text.trim().isEmpty()) texts.add(new Text(text, (int) Math.round(x * wide + dx), (int) Math.round(y * high + dy)));
    }

    public static void item(ItemStack item, int x, int y) {
        if (items != null && item != null && !item.func_190926_b()) items.add(new Item(item, (int) Math.round(x * wide + dx), (int) Math.round(y * high + dy)));
    }

    public static void picture(Object file) {
        if (pictures != null && file != null) pictures.add(file.toString());
    }

    static void field(GuiTextField field) {
        if (fields != null && !fields.contains(field)) fields.add(field);
    }

    /** Called by RenderConstellation of Astral Sorcery: where it has drawn the stars, and whether it has drawn the lines too. */
    public static void constellation(Map<?, Rectangle> where, Object drawn, boolean lines) {
        if (stars == null || where.isEmpty()) return;
        Stars s = new Stars();
        List<Object> known = new ArrayList<>(where.keySet());
        known.sort(Comparator.comparingInt((Object o) -> where.get(o).y).thenComparingInt(o -> where.get(o).x));
        for (Object star : new ArrayList<>(known)) {
            Rectangle r = where.get(star);
            int[] at = {(int) Math.round(r.getCenterX() * wide + dx), (int) Math.round(r.getCenterY() * high + dy)};
            if (framed && frame != null && !frame.contains(at[0], at[1])) {
                s.cut = true;
                known.remove(star);
            } else {
                s.points.add(at);
            }
        }
        if (s.points.isEmpty()) return;
        try {
            if (lines) {
                for (Object line : (List<?>) drawn.getClass().getMethod("getStarConnections").invoke(drawn)) {
                    int[] ends = {known.indexOf(line.getClass().getField("from").get(line)), known.indexOf(line.getClass().getField("to").get(line))};
                    if (ends[0] >= 0 && ends[1] >= 0) s.lines.add(ends);
                }
            }
        } catch (ReflectiveOperationException e) {
            if (failed == null) failed = e;
        }
        stars.add(s);
    }

    public static void box(List<String> lines) {
        if (boxes != null && lines != null && !lines.isEmpty()) boxes.add(new ArrayList<>(lines));
    }

    public static void push() {
        STACK.add(new double[] {dx, dy, wide, high});
    }

    public static void pop() {
        if (STACK.isEmpty()) return;
        double[] last = STACK.remove(STACK.size() - 1);
        dx = last[0];
        dy = last[1];
        wide = last[2];
        high = last[3];
    }

    public static void move(double x, double y) {
        dx += x * wide;
        dy += y * high;
    }

    /** Counted from the lower left corner, as the graphics do. */
    public static void frame(int x, int y, int width, int height) {
        frame = new Rectangle(x, GuiScreen.HEIGHT - y - height, width, height);
    }

    public static void framed(boolean on) {
        framed = on;
    }

    public static void scale(double x, double y) {
        wide *= Math.abs(x);
        high *= Math.abs(y);
    }
}
