package net.minecraftforge.fml.client;

import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiScreen;
import net.minecraft.entity.player.EntityPlayer;
import net.minecraft.world.World;

/** Stands for the part of Forge that is only on the client. */
public class FMLClientHandler {
    private static final FMLClientHandler INSTANCE = new FMLClientHandler();

    public static FMLClientHandler instance() {
        return INSTANCE;
    }

    public Minecraft getClient() {
        return Minecraft.func_71410_x();
    }

    public EntityPlayer getClientPlayerEntity() {
        return getClient().field_71439_g;
    }

    public World getWorldClient() {
        return getClient().field_71441_e;
    }

    public void displayGuiScreen(EntityPlayer player, GuiScreen screen) {
        getClient().func_147108_a(screen);
    }

    public boolean isGUIOpen(Class<? extends GuiScreen> type) {
        return getClient().field_71462_r != null && getClient().field_71462_r.getClass() == type;
    }
}
