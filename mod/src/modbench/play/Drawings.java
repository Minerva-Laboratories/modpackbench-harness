package modbench.play;

import java.lang.reflect.Array;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import net.minecraft.block.Block;
import net.minecraft.block.properties.IProperty;
import net.minecraft.block.state.IBlockState;
import net.minecraft.client.gui.GuiScreen;
import net.minecraft.init.Blocks;
import net.minecraft.item.Item;
import net.minecraft.item.ItemStack;
import net.minecraft.util.math.BlockPos;

/**
 * What the open page of a book draws and does not write: a structure of blocks. A player turns it and looks at it from all sides, or steps through its
 * layers; here it becomes a text with one letter for each block. The mods are named by texts, so that a pack without one loses nothing.
 */
final class Drawings {
    private static final String LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";

    private Drawings() { }

    /** The structures on this page. */
    static List<String> of(GuiScreen g) {
        List<String> out = new ArrayList<>();
        try {
            for (Object page : pages(g)) {
                if (page == null) continue;
                Map<BlockPos, String> blocks = blocks(page);
                if (blocks != null && !blocks.isEmpty()) out.add(text(blocks));
            }
        } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
            out.add("a drawing that could not be put into words: " + e);
        }
        return out;
    }

    private static Object get(Object of, String name) throws ReflectiveOperationException {
        for (Class<?> c = of.getClass(); c != null; c = c.getSuperclass()) {
            for (Field f : c.getDeclaredFields()) {
                if (!f.getName().equals(name)) continue;
                f.setAccessible(true);
                return f.get(of);
            }
        }
        throw new NoSuchFieldException(of.getClass().getName() + "." + name);
    }

    private static Object call(Object of, String name, Object... with) throws ReflectiveOperationException {
        for (Class<?> c = of.getClass(); c != null; c = c.getSuperclass()) {
            for (Method m : c.getDeclaredMethods()) {
                if (!m.getName().equals(name) || m.getParameterTypes().length != with.length) continue;
                m.setAccessible(true);
                return m.invoke(of, with);
            }
        }
        for (Method m : of.getClass().getMethods()) if (m.getName().equals(name) && m.getParameterTypes().length == with.length) return m.invoke(of, with);
        throw new NoSuchMethodException(of.getClass().getName() + "." + name);
    }

    /** The pages that the screen shows now, one or two. */
    private static List<Object> pages(GuiScreen g) throws ReflectiveOperationException {
        List<Object> out = new ArrayList<>();
        String type = g.getClass().getName();
        if (type.equals("blusunrize.lib.manual.gui.GuiManual")) {
            Object entry = get(g, "selectedEntry") == null ? null : call(get(g, "manual"), "getEntry", get(g, "selectedEntry"));
            Object[] all = entry == null ? new Object[0] : (Object[]) call(entry, "getPages");
            int n = (int) get(g, "page");
            if (n >= 0 && n < all.length) out.add(all[n]);
        } else if (type.equals("vazkii.patchouli.client.book.gui.GuiBookEntry")) {
            out.add(get(g, "leftPage"));
            out.add(get(g, "rightPage"));
        } else if (type.equals("vazkii.botania.client.gui.lexicon.GuiLexiconEntry")) {
            List<?> all = (List<?>) get(get(g, "entry"), "pages");
            int n = (int) get(g, "page");
            if (n >= 0 && n < all.size()) out.add(all.get(n));
        } else if (type.equals("hellfirepvp.astralsorcery.client.gui.journal.GuiJournalPages")) {
            Object node = get(g, "researchNode");
            List<?> all = node == null ? new ArrayList<>() : (List<?>) call(node, "getPages");
            int n = 2 * (int) get(g, "currentPageOffset");
            for (int i = n; i < Math.min(n + 2, all.size()); i++) out.add(all.get(i));
        }
        return out;
    }

    /** Null for a page without a structure. */
    private static Map<BlockPos, String> blocks(Object page) throws ReflectiveOperationException {
        Map<BlockPos, String> out = new LinkedHashMap<>();
        switch (page.getClass().getName()) {
            case "blusunrize.immersiveengineering.api.ManualPageMultiblock": {
                Object m = get(page, "multiblock");
                ItemStack[][][] s = (ItemStack[][][]) call(m, "getStructureManual");
                int n = 0;
                for (int y = 0; y < s.length; y++) {
                    for (int z = 0; z < s[y].length; z++) {
                        for (int x = 0; x < s[y][z].length; x++, n++) {
                            ItemStack stack = s[y][z][x];
                            if (stack == null || stack.func_190926_b()) continue;
                            Object state = call(m, "getBlockstateFromStack", n, stack);
                            out.put(new BlockPos(x, y, z), state instanceof IBlockState ? name(stack) + looks((IBlockState) state) : name(stack));
                        }
                    }
                }
                return out;
            }
            case "vazkii.patchouli.client.book.page.PageMultiblock": {
                Object m = get(page, "multiblockObj");
                Object all = m == null ? null : get(m, "stateTargets");
                for (int x = 0; all != null && x < Array.getLength(all); x++) {
                    for (int y = 0; y < Array.getLength(Array.get(all, x)); y++) {
                        for (int z = 0; z < Array.getLength(Array.get(Array.get(all, x), y)); z++) {
                            Object target = Array.get(Array.get(Array.get(all, x), y), z);
                            IBlockState state = target == null ? null : (IBlockState) call(target, "getDisplayedState");
                            if (state != null && state.func_177230_c() != Blocks.field_150350_a) out.put(new BlockPos(x, y, z), name(state));
                        }
                    }
                }
                return out;
            }
            case "vazkii.botania.common.lexicon.page.PageMultiblock":
                for (Object part : (Collection<?>) call(get(page, "mb"), "getComponents")) {
                    out.put((BlockPos) call(part, "getRelativePosition"), name((IBlockState) call(part, "getBlockState")));
                }
                return out;
            case "hellfirepvp.astralsorcery.client.gui.journal.page.JournalPageStructure":
                for (Map.Entry<?, ?> e : ((Map<?, ?>) call(get(page, "structure"), "getPattern")).entrySet()) {
                    IBlockState state = (IBlockState) get(e.getValue(), "state");
                    if (state.func_177230_c() != Blocks.field_150350_a) out.put((BlockPos) e.getKey(), name(state));
                }
                return out;
            default:
                return null;
        }
    }

    private static String name(ItemStack stack) {
        return Names.of(stack) + " (" + Structures.id(stack) + ")";
    }

    private static String name(IBlockState state) {
        Block b = state.func_177230_c();
        Item item = Item.func_150898_a(b);
        ItemStack stack = item == null ? ItemStack.field_190927_a : new ItemStack(item, 1, b.func_180651_a(state));
        return (stack.func_190926_b() ? "" : Names.of(stack) + " ") + "(" + Structures.id(state) + ")" + looks(state);
    }

    /** Which way it looks, where that is something that one sees. */
    private static String looks(IBlockState state) {
        StringBuilder out = new StringBuilder();
        for (Map.Entry<IProperty<?>, Comparable<?>> e : state.func_177228_b().entrySet()) {
            String name = e.getKey().func_177701_a();
            if (name.equals("facing") || name.equals("axis") || name.equals("half")) out.append(", ").append(name).append(' ').append(String.valueOf(e.getValue()).toLowerCase(java.util.Locale.ROOT));
        }
        return out.toString();
    }

    private static String text(Map<BlockPos, String> blocks) {
        int[] low = {Integer.MAX_VALUE, Integer.MAX_VALUE, Integer.MAX_VALUE};
        int[] high = {Integer.MIN_VALUE, Integer.MIN_VALUE, Integer.MIN_VALUE};
        for (BlockPos p : blocks.keySet()) {
            int[] at = {p.func_177958_n(), p.func_177956_o(), p.func_177952_p()};
            for (int i = 0; i < 3; i++) {
                low[i] = Math.min(low[i], at[i]);
                high[i] = Math.max(high[i], at[i]);
            }
        }
        Map<String, Character> key = new LinkedHashMap<>();
        Map<String, Integer> count = new LinkedHashMap<>();
        Map<Integer, char[][]> layers = new TreeMap<>();
        for (int y = low[1]; y <= high[1]; y++) {
            char[][] rows = new char[high[2] - low[2] + 1][high[0] - low[0] + 1];
            for (char[] row : rows) java.util.Arrays.fill(row, '.');
            layers.put(y, rows);
        }
        List<Map.Entry<BlockPos, String>> all = new ArrayList<>(blocks.entrySet());
        all.sort(java.util.Comparator.comparingInt((Map.Entry<BlockPos, String> e) -> e.getKey().func_177956_o()).thenComparingInt(e -> e.getKey().func_177952_p()).thenComparingInt(e -> e.getKey().func_177958_n()));
        for (Map.Entry<BlockPos, String> e : all) {
            BlockPos p = e.getKey();
            char letter = key.computeIfAbsent(e.getValue(), k -> key.size() < LETTERS.length() ? LETTERS.charAt(key.size()) : '?');
            count.merge(e.getValue(), 1, Integer::sum);
            layers.get(p.func_177956_o())[p.func_177952_p() - low[2]][p.func_177958_n() - low[0]] = letter;
        }
        StringBuilder out = new StringBuilder("Structure. Layers from bottom to top, rows by z, letters by x, \".\" is empty.");
        int n = 0;
        for (char[][] rows : layers.values()) {
            out.append("\nlayer ").append(++n).append(": ");
            for (int i = 0; i < rows.length; i++) out.append(i == 0 ? "" : " / ").append(rows[i]);
        }
        key.forEach((what, letter) -> out.append('\n').append(letter).append(" = ").append(count.get(what)).append("x ").append(what));
        return out.toString();
    }
}
