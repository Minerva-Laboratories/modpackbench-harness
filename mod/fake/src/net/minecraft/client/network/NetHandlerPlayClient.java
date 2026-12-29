package net.minecraft.client.network;

import modbench.core.ClientSide;
import net.minecraft.client.Minecraft;
import net.minecraft.client.multiplayer.ClientAdvancementManager;
import net.minecraft.network.INetHandler;
import net.minecraft.network.Packet;
import net.minecraft.util.text.ITextComponent;

/** Stands for the connection to the server. */
public class NetHandlerPlayClient implements INetHandler {
    public static final NetHandlerPlayClient ONLY = new NetHandlerPlayClient();

    public void func_147297_a(Packet<?> packet) {
        if (ClientSide.asked != null) ClientSide.asked.send(packet);
    }

    private ClientAdvancementManager known;
    private Object of;
    private long at;

    /** Read again when another player looks or time has gone on. */
    public ClientAdvancementManager func_191982_f() {
        Minecraft client = Minecraft.func_71410_x();
        long now = client.field_71441_e.func_82737_E();
        if (known == null || of != client.field_71439_g || at != now) {
            of = client.field_71439_g;
            at = now;
            known = new ClientAdvancementManager(client);
        }
        return known;
    }

    @Override
    public void func_147231_a(ITextComponent reason) { }
}
