package modbench.play;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.lang.reflect.Method;
import java.lang.reflect.Modifier;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import modbench.Items;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Drawn;
import net.minecraft.client.gui.ScaledResolution;
import net.minecraftforge.client.event.RenderGameOverlayEvent;
import net.minecraftforge.fml.common.ModContainer;
import net.minecraftforge.fml.common.eventhandler.Event;
import net.minecraftforge.fml.common.gameevent.TickEvent;

/**
 * What mods draw over the game while no window is open: the recipe on a pyre, the content of a tank under the hammer, the fuel of a jetpack. The class
 * of the mod that draws it runs here (Screens.java), and we read its texts and items. A bar without words is lost.
 */
final class Displays {
    /** The id of a mod, and its classes that listen to the drawing of the screen. */
    private static final String[][] KNOWN = {
        {"roots", "epicsquid.roots.client.hud.RenderHUD", "epicsquid.roots.client.hud.RenderHerbHUD"},
        {"botania", "vazkii.botania.client.core.handler.HUDHandler"},
        {"immersiveengineering", "blusunrize.immersiveengineering.client.ClientEventHandler"},
        {"actuallyadditions", "de.ellpeck.actuallyadditions.mod.event.ClientEvents"},
        {"bloodmagic", "WayofTime.bloodmagic.client.hud.ElementRegistry"},
        {"extrautils2", "com.rwtema.extrautils2.hud.HUDHandler"},
        {"simplyjetpacks", "tonius.simplyjetpacks.client.handler.HUDTickHandler"},
        {"draconicevolution", "com.brandon3055.draconicevolution.client.handler.HudHandler"},
        {"mekanism", "mekanism.client.render.RenderTickHandler"},
        {"thaumcraft", "thaumcraft.client.lib.events.RenderEventHandler"},
        {"rftools", "mcjty.rftools.RenderGameOverlayEventHandler"},
        {"evilcraft", "org.cyclops.evilcraft.event.RenderOverlayEventHook", "org.cyclops.evilcraft.item.Broom"},
        {"enderio", "crazypants.enderio.base.item.yetawrench.YetaWrenchOverlayRenderer", "crazypants.enderio.base.item.conduitprobe.ConduitProbeOverlayRenderer"},
        {"uberconduitprobe", "portb.mod.uberconduitprobe.item.ProbeOverlayRenderer"},
        {"enderutilities", "fi.dy.masa.enderutilities.event.RenderEventHandler"},
        {"danknull", "p455w0rd.danknull.init.ModEvents"},
        {"akashictome", "vazkii.akashictome.client.HUDHandler"},
        {"projecte", "moze_intel.projecte.events.TransmutationRenderingEvent"},
        {"astralsorcery", "hellfirepvp.astralsorcery.client.event.ClientRenderEventHandler"},
        {"thaumicaugmentation", "thecodex6824.thaumicaugmentation.client.event.HUDEventHandler"},
        {"industrialforegoing", "com.buuz135.industrial.proxy.client.event.IFWorldRenderLastEvent"},
    };

    private static final Map<String, Object> MADE = new HashMap<>();

    private Displays() { }

    static List<ModContainer> mods() {
        List<ModContainer> out = new ArrayList<>();
        for (String[] k : KNOWN) if (Proxies.mod(k[0]) != null) out.add(Proxies.mod(k[0]));
        return out;
    }

    /** What one mod draws, or null. This runs its code for the client. */
    static JsonObject of(ModContainer mod, List<String> problems) {
        Drawn.start();
        for (String[] k : KNOWN) {
            if (!k[0].equals(mod.getModId())) continue;
            for (int i = 1; i < k.length; i++) {
                String name = k[i];
                Drawn.part(() -> {
                    try {
                        draw(ModKeys.type(name), MADE.computeIfAbsent(name, n -> made(n)));
                    } catch (ReflectiveOperationException e) {
                        throw new IllegalStateException(e.getCause() == null ? e : e.getCause());
                    }
                });
            }
        }
        if (Drawn.failed != null) {
            problems.add(mod.getModId() + ": " + Drawn.failed);
            Drawn.failed.printStackTrace();
        }
        Set<String> texts = new LinkedHashSet<>();
        for (Drawn.Text t : Drawn.texts) if (!Names.plain(t.text).isEmpty()) texts.add(Names.plain(t.text));
        Map<String, JsonObject> items = new HashMap<>();
        JsonArray pictures = new JsonArray();
        for (Drawn.Item i : Drawn.items) {
            JsonObject x = Items.json(i.item);
            x.remove("groups");
            if (items.put(x + " " + i.x + " " + i.y, x) == null) pictures.add(x);
        }
        Drawn.stop();
        if (texts.isEmpty() && pictures.size() == 0) return null;
        JsonObject o = new JsonObject();
        o.addProperty("mod", mod.getModId());
        if (!texts.isEmpty()) o.add("texts", Screens.texts(new ArrayList<>(texts)));
        if (pictures.size() > 0) o.add("pictures", pictures);
        return o;
    }

    private static Object made(String name) {
        try {
            Object o = ModKeys.object(ModKeys.type(name));
            return o == null ? Displays.class : o;
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }

    private static void draw(Class<?> type, Object listener) throws ReflectiveOperationException {
        for (Method m : type.getDeclaredMethods()) {
            if (m.getParameterCount() != 1 || !Event.class.isAssignableFrom(m.getParameterTypes()[0])) continue;
            if (listener == Displays.class && !Modifier.isStatic(m.getModifiers())) continue;
            m.setAccessible(true);
            for (Event e : events(m.getParameterTypes()[0])) {
                Drawn.part(() -> {
                    try {
                        m.invoke(Modifier.isStatic(m.getModifiers()) ? null : listener, e);
                    } catch (ReflectiveOperationException x) {
                        throw new IllegalStateException(x.getCause() == null ? x : x.getCause());
                    }
                });
            }
        }
    }

    private static List<Event> events(Class<?> wanted) {
        List<Event> out = new ArrayList<>();
        RenderGameOverlayEvent frame = new RenderGameOverlayEvent(1, new ScaledResolution(Minecraft.func_71410_x()));
        boolean any = wanted == RenderGameOverlayEvent.class;
        for (RenderGameOverlayEvent.ElementType t : RenderGameOverlayEvent.ElementType.values()) {
            if (any || wanted == RenderGameOverlayEvent.Pre.class) out.add(new RenderGameOverlayEvent.Pre(frame, t));
            if (any || wanted == RenderGameOverlayEvent.Post.class) out.add(new RenderGameOverlayEvent.Post(frame, t));
        }
        if (wanted == TickEvent.RenderTickEvent.class) for (TickEvent.Phase p : TickEvent.Phase.values()) out.add(new TickEvent.RenderTickEvent(p, 1));
        return out;
    }
}
