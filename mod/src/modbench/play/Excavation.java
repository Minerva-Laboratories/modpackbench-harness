package modbench.play;

import com.google.gson.JsonArray;
import io.netty.buffer.ByteBuf;
import java.util.HashMap;
import java.util.Map;
import java.util.UUID;
import modbench.play.adapters.Gui;
import net.minecraft.nbt.NBTTagCompound;
import net.minecraftforge.fml.common.network.ByteBufUtils;
import oreexcavation.handlers.MiningScheduler;
import oreexcavation.network.PacketExcavation;
import oreexcavation.shapes.ExcavateShape;
import oreexcavation.shapes.ShapeRegistry;

/**
 * Ore Excavation: breaking a block while its key is held also breaks what is connected to it. After every broken block the
 * server asks the client whether the key is down, and the client answers with the shape that the player has chosen.
 */
final class Excavation implements Part {
    private static final String CHANNEL = "OE_CHAN";
    /** The mod breaks up to 127 blocks and stops by itself (config/oreexcavation.cfg). */
    private static final int LONGEST = 1200;

    /** The key of one player. */
    private static final class Key {
        ExcavateShape shape;
        NBTTagCompound question;
    }

    /** Only the players that hold the key now. */
    private final Map<UUID, Key> held = new HashMap<>();

    @Override
    public void register(Map<String, Verb> verbs) {
        verbs.put("excavate", this::excavate);
    }

    private static UUID id(Bot bot) {
        return bot.player().func_110124_au();
    }

    private static boolean busy(Bot bot) {
        return MiningScheduler.INSTANCE.getActiveAgent(id(bot)) != null;
    }

    private Plan excavate(Bot bot, Args a) {
        Key key = new Key();
        String wanted = a.text("shape", "connected");
        JsonArray names = new JsonArray();
        names.add("connected");
        for (ExcavateShape s : ShapeRegistry.INSTANCE.getShapeList()) {
            names.add(s.getName());
            if (s.getName().equals(wanted)) key.shape = s;
        }
        if (key.shape == null && !wanted.equals("connected")) throw new Refused("no shape " + wanted + "; there are " + names);
        Plan plan = Hands.mine(bot, a);
        held.put(id(bot), key);
        plan.ticks(2);
        plan.until(() -> !busy(bot), LONGEST);
        return plan.run(() -> release(bot)).ticks(2);
    }

    /** The key goes up at the end of every action. The mod then stops where it is. */
    @Override
    public void letGo(Bot bot) {
        release(bot);
    }

    private void release(Bot bot) {
        if (held.remove(id(bot)) != null && busy(bot)) {
            NBTTagCompound tags = new NBTTagCompound();
            tags.func_74757_a("cancel", true);
            answer(bot, tags);
        }
    }

    @Override
    public void fromServer(Bot bot, String channel, ByteBuf data) {
        Key key = held.get(id(bot));
        if (key == null || !channel.equals(CHANNEL)) return;
        data.skipBytes(1);  // the number of the message
        key.question = ByteBufUtils.readTag(data);
    }

    /** The client answers in its next tick. */
    @Override
    public void clientTick(Bot bot) {
        Key key = held.get(id(bot));
        if (key == null || key.question == null) return;
        NBTTagCompound tags = key.question;
        key.question = null;
        if (key.shape != null) {
            tags.func_74768_a("shape", key.shape.getShapeMask());
            tags.func_74768_a("depth", key.shape.getMaxDepth());
            tags.func_74768_a("origin", key.shape.getReticle());
        }
        answer(bot, tags);
    }

    private static void answer(Bot bot, NBTTagCompound tags) {
        Gui.send(bot.player(), new PacketExcavation.ServerHandler(), new PacketExcavation(tags));
    }
}
