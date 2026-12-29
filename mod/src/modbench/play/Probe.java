package modbench.play;

import com.google.gson.JsonArray;
import java.lang.reflect.Method;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import mcjty.theoneprobe.api.IElement;
import mcjty.theoneprobe.api.IProgressStyle;
import mcjty.theoneprobe.api.ProbeMode;
import mcjty.theoneprobe.network.PacketGetInfo;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.item.ItemStack;
import net.minecraft.util.text.translation.I18n;
import net.minecraft.world.World;

/** The One Probe: the overlay for the block that the player looks at. */
final class Probe implements Part {
    private static final Pattern KEY = Pattern.compile("\\{\\*([^*]*)\\*\\}");

    @Override
    public JsonArray overlay(Bot bot, Hands.Aim aim, ItemStack pick) {
        EntityPlayerMP p = bot.player();
        JsonArray out = new JsonArray();
        try {
            for (Method m : PacketGetInfo.class.getDeclaredMethods()) {
                if (!m.getName().equals("getProbeInfo")) continue;
                m.setAccessible(true);
                Object info = m.invoke(null, p, p.func_70093_af() ? ProbeMode.EXTENDED : ProbeMode.NORMAL, (World) bot.world(), aim.pos,
                        aim.face, aim.point, pick);
                if (info != null) lines(info, out);
            }
        } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
            e.printStackTrace();
        }
        return out;
    }

    /** One text per row of the overlay. */
    @SuppressWarnings("unchecked")
    private static void lines(Object panel, JsonArray out) {
        for (IElement e : (List<IElement>) Bot.field(panel, "children")) {
            if (e.getClass().getSimpleName().equals("ElementVertical")) {
                lines(e, out);
            } else {
                String s = words(e).trim();
                if (!s.isEmpty()) out.add(s);
            }
        }
    }

    @SuppressWarnings("unchecked")
    private static String words(IElement e) {
        switch (e.getClass().getSimpleName()) {
            case "ElementText":
                return plain((String) Bot.field(e, "text"));
            case "ElementProgress":
                IProgressStyle style = (IProgressStyle) Bot.field(e, "style");
                return style.getPrefix() + Bot.field(e, "current") + style.getSuffix() + " of " + Bot.field(e, "max");
            case "ElementItemLabel":
                return Names.of((ItemStack) Bot.field(e, "itemStack"));
            case "ElementItemStack":
                ItemStack s = (ItemStack) Bot.field(e, "itemStack");
                return s.func_190926_b() ? "" : s.func_190916_E() + "x " + Names.of(s);
            case "ElementHorizontal":
            case "ElementVertical":
                StringBuilder all = new StringBuilder();
                for (IElement c : (List<IElement>) Bot.field(e, "children")) all.append(words(c)).append(' ');
                return all.toString();
            default:
                return "";
        }
    }

    /** Remove the probe's style codes ({=...=}) and the colour codes, and translate its {*...*} keys. */
    @SuppressWarnings("deprecation")
    private static String plain(String s) {
        Matcher m = KEY.matcher(s.replaceAll("\\{=[a-zA-Z]+=\\}", ""));
        StringBuffer out = new StringBuffer();
        while (m.find()) m.appendReplacement(out, Matcher.quoteReplacement(I18n.func_74838_a(m.group(1))));
        return m.appendTail(out).toString().replaceAll("\u00a7.", "");
    }
}
