package benchfilm;

import com.replaymod.core.ReplayMod;
import com.replaymod.core.versions.MCVer;
import com.replaymod.replay.FullReplaySender;
import com.replaymod.replay.ReplayHandler;
import com.replaymod.replaystudio.io.ReplayInputStream;
import com.replaymod.replaystudio.lib.viaversion.api.protocol.packet.State;
import com.replaymod.replaystudio.replay.ReplayFile;
import java.io.File;
import java.io.IOException;
import java.lang.reflect.Constructor;
import java.lang.reflect.Field;

/**
 * Gives an open recording the packets that were written since it was opened. The recorder only adds to the end, so in the longer file all
 * packets up to the time that is on the screen are the same, and they are left out.
 */
class More {
    private final FullReplaySender sender;
    private ReplayFile file;

    More(ReplayHandler replay) {
        sender = (FullReplaySender) replay.getReplaySender();
    }

    /** The files must have other names than the one that is open, which the Replay Mod keeps to itself. */
    void take(File longer) throws ReflectiveOperationException, IOException {
        if (sender.isAsyncMode()) {
            sender.setSyncModeAndWait();
        }
        ReplayFile next = ReplayMod.instance.files.open(longer.toPath());
        try {
            ReplayInputStream in = next.getPacketData(MCVer.getPacketTypeRegistry(State.LOGIN));
            Class<?> type = Class.forName("com.replaymod.replay.FullReplaySender$PacketData");
            Constructor<?> read = type.getDeclaredConstructor(ReplayInputStream.class);
            Field when = type.getDeclaredField("timestamp");
            read.setAccessible(true);
            when.setAccessible(true);
            int shown = field("lastTimeStamp").getInt(sender);
            Object packet;
            do {
                packet = read.newInstance(in);
            } while (when.getInt(packet) <= shown);
            ReplayInputStream before = (ReplayInputStream) field("replayIn").get(sender);
            field("replayFile").set(sender, next);
            field("replayIn").set(sender, in);
            field("nextPacket").set(sender, packet);
            if (before != null) {
                before.close();
            }
        } catch (ReflectiveOperationException | IOException | RuntimeException e) {
            next.close();
            throw e;
        }
        close();
        file = next;
    }

    /**
     * Before a film the Replay Mod sends the packets of the second before it once more. For that it would begin the whole recording again, which takes
     * ten seconds. All of them have been sent already, so it is told that it stands at MS. Then it finds nothing to send, and goes on.
     */
    void standAt(int ms) throws ReflectiveOperationException {
        Field shown = field("lastTimeStamp");
        shown.setInt(sender, Math.min(shown.getInt(sender), Math.max(0, ms)));
    }

    void close() throws IOException {
        if (file != null) {
            file.close();
        }
        file = null;
    }

    private static Field field(String name) throws NoSuchFieldException {
        Field field = FullReplaySender.class.getDeclaredField(name);
        field.setAccessible(true);
        return field;
    }
}
