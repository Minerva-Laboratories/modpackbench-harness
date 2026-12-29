package modbench.play;

import java.lang.reflect.Constructor;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.lang.reflect.Modifier;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.regex.Pattern;
import modbench.core.ClientSide;
import net.minecraft.client.util.ITooltipFlag;
import net.minecraft.entity.player.EntityPlayer;
import net.minecraft.item.ItemStack;
import net.minecraftforge.event.entity.player.ItemTooltipEvent;
import net.minecraftforge.fml.common.Loader;
import net.minecraftforge.fml.common.ModContainer;

/**
 * Mods also write into the tooltips of items that are not theirs, such as the EMC value of ProjectE. The game tells them with an event, which only a
 * client sends, and most of them listen only in a client. So they are called here one by one. Only new lines are taken: nothing that a tooltip already
 * says is changed or lost, and one that fails costs only its own lines.
 */
final class TipEvents {
    /**
     * The mod, the class and the method. From all listeners of the pack those are left out that draw pictures, that need an open window, that repeat
     * what a tooltip has here already (aspects, the lines of the scripts, the name of the mod), and that show ids for the makers of packs.
     */
    private static final String[][] LISTENERS = {
        {"abyssalcraft", "com.shinoow.abyssalcraft.client.handlers.AbyssalCraftClientEventHooks", "tooltipStuff"},
        {"agricraft", "com.infinityraider.agricraft.handler.ItemToolTipHandler", "addSeedStatsTooltip"},
        {"agricraft", "com.infinityraider.agricraft.handler.ItemToolTipHandler", "addTrowelTooltip"},
        {"agricraft", "com.infinityraider.agricraft.handler.ItemToolTipHandler", "addClipperTooltip"},
        {"baubles", "baubles.client.ClientEventHandler", "tooltipEvent"},
        {"bewitchment", "com.bewitchment.client.handler.ClientHandler", "onTooltipAdd"},
        {"bewitchment", "com.bewitchment.common.handler.MaterialHandler", "materialToolTip"},
        {"botania", "vazkii.botania.client.core.handler.TooltipHandler", "onTooltipEvent"},
        {"endercore", "com.enderio.core.client.handlers.SpecialTooltipHandler", "addTooltip"},
        {"enderio", "crazypants.enderio.base.paint.PaintTooltipUtil", "addTooltip"},
        {"evilcraft", "org.cyclops.evilcraft.core.broom.BroomPartRegistry", "onTooltipEvent"},
        {"extracells", "extracells.util.ExtraCellsEventHandler", "onTooltip"},
        {"extrautils2", "com.rwtema.extrautils2.potion.PotionsHelper$TooltipHandler", "addPotionTooltips"},
        {"hammercore", "com.zeitheron.hammercore.TooltipAPI", "tooltipEvt"},
        {"industrialforegoing", "com.buuz135.industrial.proxy.event.SkullHandler", "onTooltip"},
        {"industrialforegoing", "com.buuz135.industrial.proxy.client.event.IFTooltipEvent", "onTooltip"},
        {"lightningcraft", "sblectric.lightningcraft.events.PlayerEvents", "onTooltipShow"},
        {"planetprogression", "com.mjr.planetprogression.client.handlers.MainHandlerClient", "onItemTooltip"},
        {"plustic", "landmaster.plustic.api.Portal", "tooltip"},
        {"plustic", "landmaster.plustic.api.Toggle", "tooltip"},
        {"plustic", "landmaster.plustic.modules.ModuleGems", "tooltip"},
        {"projecte", "moze_intel.projecte.events.ToolTipEvent", "tTipEvent"},
        {"tconstruct", "slimeknights.tconstruct.gadgets.WoodenHopperGUIDrawEvent", "addTooltip"},
        {"thaumcraft", "thaumcraft.common.lib.events.PlayerEvents", "tooltipEvent"},
        {"thaumicaugmentation", "thecodex6824.thaumicaugmentation.client.event.ClientEventHandler", "onTooltip"},
        {"toolprogression", "tyra314.toolprogression.handlers.TooltipEventHandler", "onGetToolTipEvent"},
        {"wawla", "net.darkhax.wawla.Wawla", "onItemTooltip"},
        {"zenutils", "youyihj.zenutils.api.item.ItemTooltipModification$TooltipEventHandler", "onItemTooltip"},
    };
    /** Where an object is that the mod fills and that no constructor makes: class, holder, field. */
    private static final String[][] HELD = {
        {"org.cyclops.evilcraft.core.broom.BroomPartRegistry", "org.cyclops.evilcraft.core.broom.BroomParts", "REGISTRY"},
    };
    /** Asks for a key that is held here already, or stands for a name that the player cannot read yet. */
    private static final Pattern NOT = Pattern.compile("(?i).*\\b(hold|holding|press|pressing)\\b.*(shift|control|ctrl|alt|key|more|details|info).*"
            + "|.*[<\\[](shift|ctrl|control)[>\\]].*|Lorem ipsum");
    /** Shift, control and alt, as in ClientSide.tooltip. */
    private static final Integer[] KEYS = {42, 29, 56};

    private static final class Listener {
        private final ModContainer mod;
        private final Object target;
        private final Method method;

        Listener(ModContainer mod, Object target, Method method) {
            this.mod = mod;
            this.target = target;
            this.method = method;
        }
    }

    /** What went wrong, and how often. The export writes it into its report. */
    static final Map<String, Integer> PROBLEMS = new TreeMap<>();
    private static final List<Listener> ALL = new ArrayList<>();

    static {
        for (String[] known : LISTENERS) {
            if (!Parts.has(known[1])) continue;  // the pack does not have the mod
            ModContainer mod = Proxies.mod(known[0]);
            if (mod == null) PROBLEMS.put("tooltips: there is no mod with the id " + known[0], 1);
            try {
                Class<?> type = Inside.type(known[1]);
                Method m = type.getDeclaredMethod(known[2], ItemTooltipEvent.class);
                m.setAccessible(true);
                ALL.add(new Listener(mod, Modifier.isStatic(m.getModifiers()) ? null : target(type), m));
            } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
                PROBLEMS.put("tooltips of " + known[1] + ": " + e, 1);
            }
        }
    }

    private TipEvents() { }

    /** The object that listens: the one that the mod keeps, the mod itself, or a new one. */
    private static Object target(Class<?> type) throws ReflectiveOperationException {
        for (String[] held : HELD) if (held[0].equals(type.getName())) return Inside.get(Inside.type(held[1]), held[2]);
        for (ModContainer m : Loader.instance().getActiveModList()) if (type.isInstance(m.getMod())) return m.getMod();
        Constructor<?> c = type.getDeclaredConstructor();
        c.setAccessible(true);
        return c.newInstance();
    }

    /** Adds to the lines what the listeners have to say. The first line that they get is the name of the item, as in a client. */
    static void add(ItemStack stack, EntityPlayer player, List<String> lines) {
        ClientSide.of(player);
        ClientSide.holding(() -> {
            tell(stack, player, lines);
            return null;
        }, KEYS);
        tell(stack, player, lines);
    }

    private static void tell(ItemStack stack, EntityPlayer player, List<String> lines) {
        for (Listener l : ALL) {
            List<String> whole = new ArrayList<>();
            whole.add(stack.func_82833_r());
            whole.addAll(lines);
            Set<String> known = new HashSet<>(whole);
            try {
                Proxies.with(l.mod, () -> {
                    try {
                        return l.method.invoke(l.target, new ItemTooltipEvent(stack, player, whole, ITooltipFlag.TooltipFlags.NORMAL));
                    } catch (IllegalAccessException | InvocationTargetException e) {
                        throw new IllegalStateException(e.getCause() == null ? e : e.getCause());
                    }
                });
            } catch (RuntimeException | LinkageError e) {
                Throwable cause = e instanceof IllegalStateException && e.getCause() != null ? e.getCause() : e;
                PROBLEMS.merge("tooltips of " + l.method.getDeclaringClass().getName() + ": " + cause.getClass().getName(), 1, Integer::sum);
                continue;  // what it wrote before may be half a text
            }
            for (String line : whole) {
                if (line != null && known.add(line) && !NOT.matcher(Names.plain(line)).matches()) lines.add(line);
            }
        }
    }
}
