package net.minecraft.client;

import com.google.common.util.concurrent.Futures;
import com.google.common.util.concurrent.ListenableFuture;
import java.util.concurrent.Callable;
import net.minecraft.client.gui.FontRenderer;
import net.minecraft.client.gui.GuiScreen;
import net.minecraft.client.multiplayer.PlayerControllerMP;
import net.minecraft.client.network.NetHandlerPlayClient;
import net.minecraft.client.renderer.RenderItem;
import net.minecraft.client.resources.IResourceManager;
import net.minecraft.client.resources.LanguageManager;
import net.minecraft.client.resources.SimpleReloadableResourceManager;
import net.minecraft.client.settings.GameSettings;
import net.minecraft.entity.Entity;
import net.minecraft.entity.player.EntityPlayer;
import net.minecraft.util.IThreadListener;
import net.minecraft.util.math.RayTraceResult;
import net.minecraft.world.World;

/** Stands for the client. The player and the world are those of the server, so a window reads the true state and needs no messages for it. */
public class Minecraft implements IThreadListener {
    private static final Minecraft ONLY = new Minecraft();

    public EntityPlayer field_71439_g;
    public World field_71441_e;
    public GameSettings field_71474_y = new GameSettings();
    public FontRenderer field_71466_p = new FontRenderer();
    public FontRenderer field_71464_q = field_71466_p;
    public GuiScreen field_71462_r;
    public PlayerControllerMP field_71442_b = new PlayerControllerMP();
    public RayTraceResult field_71476_x;
    public int field_71443_c = GuiScreen.WIDTH;
    public int field_71440_d = GuiScreen.HEIGHT;
    public boolean field_71415_G = true;
    public java.io.File field_71412_D = new java.io.File(".");
    private final RenderItem items = new RenderItem();
    private final IResourceManager files = new SimpleReloadableResourceManager();
    private final LanguageManager languages = new LanguageManager();

    private Minecraft() { }

    public static Minecraft func_71410_x() {
        return ONLY;
    }

    public IResourceManager func_110442_L() {
        return files;
    }

    public LanguageManager func_135016_M() {
        return languages;
    }

    public RenderItem func_175599_af() {
        return items;
    }

    public NetHandlerPlayClient func_147114_u() {
        return NetHandlerPlayClient.ONLY;
    }

    /** Opens a screen, or closes the one that is open. */
    public void func_147108_a(GuiScreen screen) {
        GuiScreen old = field_71462_r;
        if (old != null && old != screen) old.func_146281_b();
        field_71462_r = screen;
        if (screen != null) screen.func_146280_a(this, GuiScreen.WIDTH, GuiScreen.HEIGHT);
    }

    @Override
    public ListenableFuture<Object> func_152344_a(Runnable task) {
        task.run();
        return Futures.immediateFuture(null);
    }

    public <V> ListenableFuture<V> func_152343_a(Callable<V> task) {
        try {
            return Futures.immediateFuture(task.call());
        } catch (Exception e) {
            return Futures.immediateFailedFuture(e);
        }
    }

    @Override
    public boolean func_152345_ab() {
        return true;
    }

    public Entity func_175606_aa() {
        return field_71439_g;
    }

    public static long func_71386_F() {
        return System.currentTimeMillis();
    }

    public boolean func_71387_A() {
        return false;
    }

    public boolean func_71356_B() {
        return false;
    }
}
