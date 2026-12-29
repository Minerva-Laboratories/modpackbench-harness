package net.minecraft.client.multiplayer;

import io.netty.buffer.Unpooled;
import java.io.IOException;
import modbench.core.ClientSide;
import net.minecraft.client.network.NetHandlerPlayClient;
import net.minecraft.entity.player.EntityPlayer;
import net.minecraft.inventory.ClickType;
import net.minecraft.item.ItemStack;
import net.minecraft.network.PacketBuffer;
import net.minecraft.network.play.client.CPacketEnchantItem;

/** Stands for what turns the clicks of the player into messages to the server. */
public class PlayerControllerMP {
    public void func_78756_a(int window, int button) {
        CPacketEnchantItem p = new CPacketEnchantItem();
        try {
            p.func_148837_a(new PacketBuffer(Unpooled.wrappedBuffer(new byte[] {(byte) window, (byte) button})));
        } catch (IOException e) {
            throw new IllegalStateException(e);
        }
        NetHandlerPlayClient.ONLY.func_147297_a(p);
    }

    public ItemStack func_187098_a(int window, int slot, int button, ClickType type, EntityPlayer player) {
        if (ClientSide.asked != null) ClientSide.asked.click(slot, button, type);
        return ItemStack.field_190927_a;
    }

    public boolean func_78758_h() {
        return false;
    }

    public boolean func_78755_b() {
        return true;
    }
}
