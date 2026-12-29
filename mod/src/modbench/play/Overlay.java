package modbench.play;

import com.google.gson.JsonArray;
import java.util.ArrayList;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import mcp.mobius.waila.api.IWailaDataProvider;
import mcp.mobius.waila.api.IWailaEntityProvider;
import mcp.mobius.waila.api.impl.DataAccessorCommon;
import mcp.mobius.waila.api.impl.MetaDataProvider;
import mcp.mobius.waila.api.impl.ModuleRegistrar;
import mcp.mobius.waila.api.impl.TipList;
import mcp.mobius.waila.cbcore.Layout;
import mcp.mobius.waila.utils.NBTUtil;
import modbench.core.ClientSide;
import net.minecraft.block.state.IBlockState;
import net.minecraft.entity.Entity;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.item.ItemStack;
import net.minecraft.nbt.NBTTagCompound;
import net.minecraft.tileentity.TileEntity;
import net.minecraft.util.math.RayTraceResult;
import net.minecraft.util.text.translation.I18n;
import net.minecraft.world.WorldServer;
import net.minecraftforge.common.ForgeHooks;

/** Hwyla: the overlay for what the player looks at. Its providers are registered on a server too, only nobody asks them there. */
final class Overlay implements Part {
    /** AgriCraft writes its lines for The One Probe, which translates such a code. */
    private static final Pattern KEY = Pattern.compile("\\{\\*([^*}]+)\\*\\}");
    /** Hwyla draws a picture for such a code: a name and its arguments. */
    private static final Pattern PICTURE = Pattern.compile("\u00a4\u00a6a\\{([^,+}]*)\\+?,?([^}]*)\\}");

    @Override
    public JsonArray overlay(Bot bot, Hands.Aim aim, ItemStack pick) {
        WorldServer w = bot.world();
        EntityPlayerMP p = bot.player();
        TileEntity tile = w.func_175625_s(aim.pos);
        IBlockState state = w.func_180495_p(aim.pos);
        ClientSide.of(p);
        DataAccessorCommon looked = new DataAccessorCommon();
        try {
            looked.set(w, p, new RayTraceResult(aim.point, aim.face, aim.pos));
            if (tile != null) looked.setNBTData(data(p, w, tile, state));
        } catch (RuntimeException | LinkageError e) {
            e.printStackTrace();
            return null;
        }
        List<String> lines = new ArrayList<>();
        for (Layout part : new Layout[] {Layout.HEADER, Layout.BODY, Layout.FOOTER}) {
            looked.resetTimer();  // it would ask the server for the data again
            lines.addAll(new MetaDataProvider().handleBlockTextData(pick, w, p, looked.getMOP(), looked, new TipList<String, String>(), part));
        }
        JsonArray out = rows(lines);
        String tool = state.func_177230_c().getHarvestTool(state);
        if (state.func_185887_b(w, aim.pos) >= 0) {
            out.add("Harvest: " + (tool == null ? "any tool" : tool + " of level " + Math.max(0, state.func_177230_c().getHarvestLevel(state)))
                    + (ForgeHooks.canHarvestBlock(state.func_177230_c(), p, w, aim.pos) ? "; the item in your hand gets the drop" : "; not with the item in your hand"));
        }
        return out;
    }

    /** What the server answers when the client asks for a block (MessageRequestTile). */
    private static NBTTagCompound data(EntityPlayerMP p, WorldServer w, TileEntity tile, IBlockState state) {
        ModuleRegistrar all = ModuleRegistrar.instance();
        NBTTagCompound tag = new NBTTagCompound();
        if (all.hasNBTProviders(state.func_177230_c()) || all.hasNBTProviders(tile)) {
            for (List<IWailaDataProvider> l : all.getNBTProviders(state.func_177230_c()).values()) {
                for (IWailaDataProvider x : l) tag = x.getNBTData(p, tile, tag, w, tile.func_174877_v());
            }
            for (List<IWailaDataProvider> l : all.getNBTProviders(tile).values()) {
                for (IWailaDataProvider x : l) tag = x.getNBTData(p, tile, tag, w, tile.func_174877_v());
            }
        } else {
            tag = NBTUtil.createTag(tile.func_189517_E_(), new java.util.HashSet<>());
        }
        tag.func_74768_a("WailaX", tile.func_174877_v().func_177958_n());
        tag.func_74768_a("WailaY", tile.func_174877_v().func_177956_o());
        tag.func_74768_a("WailaZ", tile.func_174877_v().func_177952_p());
        return tag;
    }

    @Override
    public JsonArray overlay(Bot bot, Entity e) {
        WorldServer w = bot.world();
        EntityPlayerMP p = bot.player();
        DataAccessorCommon looked = new DataAccessorCommon();
        List<String> lines = new ArrayList<>();
        try {
            looked.set(w, p, new RayTraceResult(e));
            NBTTagCompound tag = new NBTTagCompound();
            for (List<IWailaEntityProvider> l : ModuleRegistrar.instance().getNBTEntityProviders(e).values()) {
                for (IWailaEntityProvider x : l) tag = x.getNBTData(p, e, tag, w);
            }
            tag.func_74768_a("WailaEntityID", e.func_145782_y());
            looked.setNBTData(tag);
            for (Layout part : new Layout[] {Layout.HEADER, Layout.BODY, Layout.FOOTER}) {
                looked.resetTimer();
                lines.addAll(new MetaDataProvider().handleEntityTextData(e, w, p, looked.getMOP(), looked, new TipList<String, String>(), part));
            }
        } catch (RuntimeException | LinkageError x) {
            x.printStackTrace();
        }
        return rows(lines);
    }

    @SuppressWarnings("deprecation")
    private static JsonArray rows(List<String> lines) {
        JsonArray out = new JsonArray();
        for (String line : lines) {
            if (line == null) continue;
            // Columns and hearts have codes of their own.
            Matcher m = PICTURE.matcher(line.replaceAll("\u00a4[\u00a4\u00a5\u03d6].?", " ").replaceAll("\u00a7.", ""));
            StringBuffer text = new StringBuffer();
            while (m.find()) m.appendReplacement(text, Matcher.quoteReplacement(picture(m.group(1), m.group(2))));
            m.appendTail(text);
            Matcher key = KEY.matcher(text.toString());
            StringBuffer words = new StringBuffer();
            while (key.find()) key.appendReplacement(words, Matcher.quoteReplacement(I18n.func_74838_a(key.group(1))));
            String plain = key.appendTail(words).toString().replaceAll("\\s+", " ").trim();
            if (!plain.isEmpty()) out.add(plain);
        }
        return out;
    }

    private static String picture(String name, String arguments) {
        String words = arguments.replaceAll("\\+?,", " ").trim();
        return " [" + name.substring(name.lastIndexOf('.') + 1) + (words.isEmpty() ? "" : " " + words) + "] ";
    }
}
