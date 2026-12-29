package benchfilm;

import com.google.gson.JsonObject;
import java.lang.reflect.Method;
import net.minecraftforge.fml.relauncher.ReflectionHelper;

/** Only for the very first start: waits for the main menu, loads the classes that the real one is compiled against, closes. */
class Director {
    private static final String[] CLASSES = {
        "net.minecraft.client.multiplayer.WorldClient", "net.minecraft.client.entity.EntityPlayerSP",
        "net.minecraft.client.entity.AbstractClientPlayer", "net.minecraft.client.entity.EntityOtherPlayerMP",
        "net.minecraft.client.network.NetHandlerPlayClient", "net.minecraft.client.renderer.EntityRenderer",
        "net.minecraft.client.renderer.RenderGlobal", "net.minecraft.client.shader.Framebuffer",
        "net.minecraft.util.ScreenShotHelper", "net.minecraft.client.renderer.chunk.RenderChunk",
        "net.minecraft.client.renderer.chunk.ChunkRenderDispatcher", "net.minecraft.client.settings.GameSettings",
        "net.minecraft.client.renderer.ViewFrustum", "net.minecraft.client.renderer.chunk.CompiledChunk"};
    private final Class<?> minecraft;
    private String last = "";
    private int same;

    Director(JsonObject job) throws Exception {
        minecraft = Class.forName("net.minecraft.client.Minecraft");
    }

    void frame() {
    }

    void tick() throws Exception {
        Object game = minecraft.getMethod("func_71410_x").invoke(null);
        Object screen = ReflectionHelper.findField(minecraft, "field_71462_r").get(game);
        String name = screen == null ? "none" : screen.getClass().getName();
        same = name.equals(last) ? same + 1 : 0;
        if (same == 0) {
            BenchFilm.say("screen " + name);
        }
        last = name;
        if (same == 200) {
            for (String each : CLASSES) {
                Class.forName(each);
            }
            BenchFilm.say("closing from " + name);
            Method close = minecraft.getMethod("func_71400_g");
            close.invoke(game);
        }
    }
}
