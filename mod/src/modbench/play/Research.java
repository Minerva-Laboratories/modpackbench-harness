package modbench.play;

import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.Map;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiScreen;
import net.minecraft.entity.player.EntityPlayer;
import net.minecraft.launchwrapper.Launch;

/**
 * The books of Thaumcraft and Astral Sorcery, for Reader.java. Their title is a map on which each entry lies like a star, and one moves and enlarges it to
 * find them all. So their entries come from the lists of the mods here: those that the player has, and no others.
 */
final class Research {
    private Research() { }

    /** What one can open on this screen, and how. Null for the screen of another mod. */
    static Map<String, Runnable> places(GuiScreen g) {
        Map<String, Runnable> out = new LinkedHashMap<>();
        try {
            switch (g.getClass().getName()) {
                case "thaumcraft.client.gui.GuiResearchBrowser":
                    thaumcraft(out);
                    return out;
                case "thaumcraft.client.gui.GuiResearchPage":
                    out.put("turn the page", () -> turn(g));
                    return out;
                case "hellfirepvp.astralsorcery.client.gui.GuiJournalProgression":
                    astral(out);
                    return out;
                default:
                    return null;
            }
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e.getCause() == null ? e : e.getCause());
        }
    }

    private static Class<?> type(String name) throws ClassNotFoundException {
        return Class.forName(name, true, Launch.classLoader);
    }

    private static Object call(Object of, String name) throws ReflectiveOperationException {
        return of.getClass().getMethod(name).invoke(of);
    }

    private static void turn(GuiScreen g) {
        try {
            Method next = g.getClass().getDeclaredMethod("nextPage");
            next.setAccessible(true);
            next.invoke(g);
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e.getCause() == null ? e : e.getCause());
        }
    }

    private static void show(java.lang.reflect.Constructor<?> screen, Object... with) {
        try {
            Minecraft.func_71410_x().func_147108_a((GuiScreen) screen.newInstance(with));
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e.getCause() == null ? e : e.getCause());
        }
    }

    private static void thaumcraft(Map<String, Runnable> out) throws ReflectiveOperationException {
        EntityPlayer p = Minecraft.func_71410_x().field_71439_g;
        Class<?> entryType = type("thaumcraft.api.research.ResearchEntry");
        Method knows = type("thaumcraft.api.capabilities.ThaumcraftCapabilities").getMethod("knowsResearch", EntityPlayer.class, String[].class);
        java.lang.reflect.Constructor<?> page = type("thaumcraft.client.gui.GuiResearchPage").getConstructor(entryType, net.minecraft.util.ResourceLocation.class, double.class, double.class);
        Map<?, ?> all = (Map<?, ?>) type("thaumcraft.api.research.ResearchCategories").getField("researchCategories").get(null);
        for (Map.Entry<?, ?> category : all.entrySet()) {
            for (Object entry : ((Map<?, ?>) category.getValue().getClass().getField("research").get(category.getValue())).values()) {
                if (!(boolean) knows.invoke(null, p, new String[] {(String) call(entry, "getKey")})) continue;
                String name = Names.plain(Names.translated("tc.research_category." + category.getKey())) + ": " + Names.plain((String) call(entry, "getLocalizedName"));
                out.put(name, () -> show(page, entry, null, 0.0, 0.0));
            }
        }
    }

    private static void astral(Map<String, Runnable> out) throws ReflectiveOperationException {
        Field known = type("hellfirepvp.astralsorcery.common.data.research.ResearchManager").getDeclaredField("clientProgress");
        known.setAccessible(true);
        Object progress = known.get(null);
        Class<?> nodeType = type("hellfirepvp.astralsorcery.common.data.research.ResearchNode");
        Method sees = nodeType.getMethod("canSee", type("hellfirepvp.astralsorcery.common.data.research.PlayerProgress"));
        java.lang.reflect.Constructor<?> page = type("hellfirepvp.astralsorcery.client.gui.journal.GuiJournalPages").getConstructor(GuiScreen.class, nodeType, int.class);
        for (Object chapter : (Collection<?>) call(progress, "getResearchProgression")) {
            for (Object node : (Collection<?>) call(chapter, "getResearchNodes")) {
                if (!(boolean) sees.invoke(node, progress)) continue;
                String name = Names.plain(Names.translated((String) call(chapter, "getUnlocalizedName"))) + ": " + Names.plain(Names.translated((String) call(node, "getUnLocalizedName")));
                out.put(name, () -> show(page, null, node, 0));
            }
        }
    }
}
