package modbench.play;

import io.netty.buffer.Unpooled;
import io.netty.channel.embedded.EmbeddedChannel;
import io.netty.util.concurrent.Future;
import io.netty.util.concurrent.GenericFutureListener;
import java.io.IOException;
import java.lang.reflect.Method;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.SocketAddress;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.function.Consumer;
import modbench.ModBench;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.network.EnumConnectionState;
import net.minecraft.network.EnumPacketDirection;
import net.minecraft.network.NetHandlerPlayServer;
import net.minecraft.network.NetworkManager;
import net.minecraft.network.Packet;
import net.minecraft.network.PacketBuffer;
import net.minecraft.network.play.INetHandlerPlayServer;
import net.minecraft.server.MinecraftServer;
import net.minecraft.util.text.ITextComponent;
import net.minecraftforge.fml.common.Loader;
import net.minecraftforge.fml.common.ModContainer;
import net.minecraftforge.fml.common.network.NetworkRegistry;
import net.minecraftforge.fml.common.network.handshake.NetworkDispatcher;

/** The place of a game client: a connection without a wire. Packets to the client go to the bot, packets from it are built here. */
final class Client {
    private static final class Wire extends NetworkManager {
        /** Astral Sorcery takes a player without an address for a machine, and keeps nothing of what they learn. */
        private static final SocketAddress HERE = new InetSocketAddress(InetAddress.getLoopbackAddress(), 1);
        private final Consumer<Packet<?>> receiver;

        Wire(Consumer<Packet<?>> receiver) {
            super(EnumPacketDirection.SERVERBOUND);
            this.receiver = receiver;
        }

        @Override
        public SocketAddress func_74430_c() {
            return HERE;
        }

        @Override
        public void func_179290_a(Packet<?> packet) {
            receiver.accept(packet);
        }

        @Override
        @SafeVarargs
        public final void func_179288_a(Packet<?> packet, GenericFutureListener<? extends Future<? super Void>> first,
                                        GenericFutureListener<? extends Future<? super Void>>... more) {
            receiver.accept(packet);
        }
    }

    /** The vanilla handler for a player's packets, except that the player moves here and not in a client. */
    private static final class Handler extends NetHandlerPlayServer {
        private final Bot bot;

        Handler(MinecraftServer server, NetworkManager wire, EntityPlayerMP player, Bot bot) {
            super(server, wire, player);
            this.bot = bot;
        }

        @Override
        public void func_73660_a() {
            bot.playerTick();
            Recorder recorder = bot.client.recorder;
            if (recorder != null) recorder.body();
        }

        @Override
        public void func_194028_b(ITextComponent reason) {
            bot.note("system", "The server wanted to disconnect you: " + reason.func_150260_c());
        }
    }

    interface Fill {
        void write(PacketBuffer buf);
    }

    final NetHandlerPlayServer handler;
    /** Writes the packets to disk, when switched on (docs/recording.md). */
    volatile Recorder recorder;
    /** What the mods told the client during the login. Every segment of a recording starts with it. */
    final List<Packet<?>> loginMessages = new ArrayList<>();
    /** The part of it that comes before the world: the mod's own dimensions. */
    final List<Packet<?>> dimensionMessages = new ArrayList<>();
    private boolean joining = true;
    private final MinecraftServer server;
    private final EmbeddedChannel channel;

    /** Joins the server the way a login ends after the handshake with a client that has the same mods. */
    Client(MinecraftServer server, EntityPlayerMP player, Bot bot) throws Exception {
        this.server = server;
        Wire wire = new Wire(packet -> {
            bot.receive(packet);
            Recorder r = recorder;
            if (r != null) r.packet(packet);
            if (joining) (Recorder.namesDimensions(packet) ? dimensionMessages : loginMessages).addAll(Recorder.loginMessage(packet));
        });
        channel = new EmbeddedChannel(wire);
        channel.attr(NetworkManager.field_150739_c).set(EnumConnectionState.PLAY);
        // The handshake sets this for a client with Forge.
        channel.attr(NetworkRegistry.FML_MARKER).set(true);
        handler = new Handler(server, wire, player, bot);
        NetworkDispatcher fml = NetworkDispatcher.allocAndSet(wire, server.func_184103_al());
        ModBench.findField(NetworkDispatcher.class, "player").set(fml, player);
        ModBench.findField(NetworkDispatcher.class, "serverHandler").set(fml, handler);
        Map<String, String> mods = new TreeMap<>();
        for (ModContainer mod : Loader.instance().getActiveModList()) mods.put(mod.getModId(), mod.getVersion());
        ModBench.findField(NetworkDispatcher.class, "modList").set(fml, mods);
        bot.connected(this);
        for (Method m : NetworkDispatcher.class.getDeclaredMethods()) {
            if (!m.getName().equals("completeServerSideConnection")) continue;
            m.setAccessible(true);
            m.invoke(fml, NetworkDispatcher.ConnectionType.MODDED);
        }
        joining = false;
        List<NetworkManager> all = connections();
        synchronized (all) {
            all.add(wire);
        }
    }

    @SuppressWarnings("unchecked")
    private List<NetworkManager> connections() throws Exception {
        return (List<NetworkManager>) ModBench.findField(server.func_147137_ag().getClass(), "field_151272_f")
                .get(server.func_147137_ag());
    }

    void leave() throws Exception {
        handler.func_147231_a(new net.minecraft.util.text.TextComponentString("left"));
        List<NetworkManager> all = connections();
        synchronized (all) {
            all.remove(handler.field_147371_a);
        }
        channel.close();
    }

    /** Send a packet as the client would. Client packets have no usable constructors on a server, so it is filled from bytes. */
    void send(Packet<INetHandlerPlayServer> packet, Fill fill) {
        PacketBuffer buf = new PacketBuffer(Unpooled.buffer());
        fill.write(buf);
        try {
            packet.func_148837_a(buf);
        } catch (IOException e) {
            throw new IllegalStateException(e);
        }
        packet.func_148833_a(handler);
    }
}
