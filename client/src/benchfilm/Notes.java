package benchfilm;

import com.google.gson.Gson;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.google.gson.JsonPrimitive;
import java.awt.image.BufferedImage;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.nio.IntBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.Consumer;
import javax.imageio.ImageIO;
import net.minecraft.client.Minecraft;
import net.minecraft.client.audio.ISound;
import net.minecraft.client.audio.Sound;
import net.minecraft.client.renderer.BufferBuilder;
import net.minecraft.client.renderer.GlStateManager;
import net.minecraft.client.renderer.RenderHelper;
import net.minecraft.client.renderer.Tessellator;
import net.minecraft.client.shader.Framebuffer;
import net.minecraft.entity.player.EntityPlayer;
import net.minecraft.entity.player.InventoryPlayer;
import net.minecraft.item.Item;
import net.minecraft.item.ItemStack;
import net.minecraft.nbt.JsonToNBT;
import net.minecraft.util.ResourceLocation;
import net.minecraft.util.SoundCategory;
import net.minecraft.util.text.TextFormatting;
import net.minecraftforge.client.event.sound.PlaySoundEvent;
import net.minecraftforge.common.MinecraftForge;
import net.minecraftforge.fml.common.eventhandler.EventPriority;
import net.minecraftforge.fml.common.eventhandler.SubscribeEvent;
import org.lwjgl.BufferUtils;
import org.lwjgl.opengl.GL11;
import org.lwjgl.opengl.GL12;

/**
 * What a page can show beside a film, by film time in seconds: the player's inventory, health and food, open menus, and the sounds.
 * Written to a JSON file, with pictures of the items and the sound files of the game in folders beside it.
 */
class Notes {
    private static final int ICON = 64;
    private static final int LINES = 8;  // of a tooltip

    private final Minecraft game = Minecraft.func_71410_x();
    private final File folder;
    private final Consumer<String> say;
    private final double fps;
    private final Map<String, ItemStack> stacks = new LinkedHashMap<>();
    private final Map<String, Integer> numbers = new LinkedHashMap<>();
    private final JsonArray items = new JsonArray();
    private final JsonArray inventory = new JsonArray();
    private final JsonArray states = new JsonArray();
    private final JsonArray menus = new JsonArray();
    private final JsonArray sounds = new JsonArray();
    private final Set<String> told = new HashSet<>();
    private final List<ItemStack> before = new ArrayList<>();
    private String state = "";
    private String menu;
    private EntityPlayer body;
    private int frames;

    Notes(File folder, double fps, Consumer<String> say) {
        this.folder = folder;
        this.fps = fps;
        this.say = say;
        MinecraftForge.EVENT_BUS.register(this);
    }

    void close() {
        MinecraftForge.EVENT_BUS.unregister(this);
    }

    private JsonPrimitive now() {
        return new JsonPrimitive(Math.round(Math.max(0, frames - 1) / fps * 1000) / 1000.0);
    }

    /** A new picture of the film begins. */
    void frame(EntityPlayer body) {
        this.body = body;
        frames++;
    }

    /** What the player has at this picture. MENU is the name of the open one, or null. */
    void look(EntityPlayer owner, InventoryPlayer has, float health, int food, int level, float progress, String menu) {
        List<ItemStack> all = new ArrayList<>(has.field_70462_a);
        all.addAll(has.field_70460_b);
        all.addAll(has.field_184439_c);
        boolean same = before.size() == all.size();
        for (int i = 0; same && i < all.size(); i++) {
            same = ItemStack.func_77989_b(before.get(i), all.get(i));
        }
        if (!same) {
            before.clear();
            JsonArray slots = new JsonArray();
            for (ItemStack each : all) {
                before.add(each.func_77946_l());
                slots.add(slot(owner, each));
            }
            JsonArray entry = new JsonArray();
            entry.add(now());
            entry.add(slots);
            inventory.add(entry);
        }
        String text = health + " " + food + " " + level + " " + Math.round(progress * 182) + " " + has.field_70461_c;
        if (!text.equals(state)) {
            state = text;
            JsonArray entry = new JsonArray();
            entry.add(now());
            entry.add(new JsonPrimitive(Math.round(health * 10) / 10.0));
            entry.add(new JsonPrimitive(body == null ? 20 : Math.round(body.func_110138_aP())));
            entry.add(new JsonPrimitive(food));
            entry.add(new JsonPrimitive(level));
            entry.add(new JsonPrimitive(Math.round(progress * 182)));
            entry.add(new JsonPrimitive(has.field_70461_c));
            states.add(entry);
        }
        if (menu == null ? this.menu != null : !menu.equals(this.menu)) {
            if (this.menu != null) {
                menus.get(menus.size() - 1).getAsJsonArray().add(now());
            }
            if (menu != null) {
                JsonArray entry = new JsonArray();
                entry.add(new JsonPrimitive(menu));
                entry.add(now());
                menus.add(entry);
            }
            this.menu = menu;
        }
    }

    /** [number of the item, count, rest of its durability bar], or 0 for nothing. */
    private JsonElement slot(EntityPlayer owner, ItemStack stack) {
        if (stack.func_190926_b()) {
            return new JsonPrimitive(0);
        }
        JsonArray out = new JsonArray();
        try {
            String key = key(stack);
            Integer number = numbers.get(key);
            if (number == null) {
                number = items.size();
                numbers.put(key, number);
                stacks.put(key, stack.func_77946_l());
                JsonObject item = new JsonObject();
                item.addProperty("icon", key);
                item.addProperty("name", TextFormatting.func_110646_a(stack.func_82833_r()));
                JsonArray tip = new JsonArray();
                tip(owner, stack).forEach(line -> tip.add(new JsonPrimitive(line)));
                item.add("tip", tip);
                items.add(item);
            }
            out.add(new JsonPrimitive(number));
            out.add(new JsonPrimitive(stack.func_190916_E()));
            if (stack.func_77973_b().showDurabilityBar(stack)) {
                out.add(new JsonPrimitive(Math.round((1 - stack.func_77973_b().getDurabilityForDisplay(stack)) * 100) / 100.0));
            }
            return out;
        } catch (Throwable e) {
            complain("item " + stack, e);
            return new JsonPrimitive(0);
        }
    }

    private static String key(ItemStack stack) throws Exception {
        String text = stack.func_77973_b().getRegistryName() + ":" + (stack.func_77984_f() ? 0 : stack.func_77960_j())
            + (stack.func_77942_o() ? stack.func_77978_p().toString() : "");
        byte[] hash = MessageDigest.getInstance("SHA-1").digest(text.getBytes(StandardCharsets.UTF_8));
        StringBuilder out = new StringBuilder();
        for (int i = 0; i < 8; i++) {
            out.append(String.format("%02x", hash[i]));
        }
        return out.toString();
    }

    /** Also called for sounds that nobody hears, because the Replay Mod makes no sound while it films. */
    @SubscribeEvent(priority = EventPriority.LOWEST)
    public void sound(PlaySoundEvent event) {
        ISound sound = event.getResultSound();
        // Before the first picture everything since the start of the recording goes by at once.
        if (sound == null || frames == 0 || body == null || sound.func_147657_c() || sound.func_184365_d() == SoundCategory.MUSIC) {
            return;
        }
        try {
            if (sound.func_184366_a(game.func_147118_V()) == null) {
                return;
            }
            Sound file = sound.func_184364_b();
            if (file == null || file == net.minecraft.client.audio.SoundHandler.field_147700_a) {
                return;
            }
            float volume = sound.func_147653_e();
            double gain = Math.min(1, volume);
            if (!String.valueOf((Object) sound.func_147656_j()).equals("NONE")) {
                double away = Math.sqrt(body.func_70092_e(sound.func_147649_g(), sound.func_147654_h(), sound.func_147651_i()));
                gain *= Math.max(0, 1 - away / (16 * Math.max(1, volume)));
            }
            if (gain < 0.01) {
                return;
            }
            ResourceLocation where = file.func_188721_b();
            if (where.func_110624_b().equals("replaymod")) {
                return;
            }
            String name = (where.func_110624_b() + "_" + where.func_110623_a()).replaceAll("[^A-Za-z0-9_.-]", "_");
            copy(where, new File(folder, "sounds/" + name));
            JsonArray entry = new JsonArray();
            entry.add(new JsonPrimitive(Math.round(frames / fps * 1000) / 1000.0));
            entry.add(new JsonPrimitive(name));
            entry.add(new JsonPrimitive(Math.round(gain * 1000) / 1000.0));
            entry.add(new JsonPrimitive(Math.round(Math.max(0.5, Math.min(2, sound.func_147655_f())) * 1000) / 1000.0));
            sounds.add(entry);
        } catch (Throwable e) {
            complain("sound " + sound.func_147650_b(), e);
        }
    }

    private void copy(ResourceLocation from, File to) throws IOException {
        if (!to.isFile()) {
            to.getParentFile().mkdirs();
            try (InputStream in = game.func_110442_L().func_110536_a(from).func_110527_b()) {
                Files.copy(in, to.toPath(), StandardCopyOption.REPLACE_EXISTING);
            }
        }
    }

    private void complain(String what, Throwable e) {
        if (told.add(what)) {
            say.accept("notes problem: " + what + ": " + e + (e.getStackTrace().length > 0 ? " at " + e.getStackTrace()[0] : ""));
        }
    }

    /** After the film: the pictures of the items and the JSON file. */
    void write(String name) throws IOException {
        if (menu != null) {
            menus.get(menus.size() - 1).getAsJsonArray().add(new JsonPrimitive(frames / fps));
        }
        for (String each : new String[] {"icons", "widgets"}) {
            copy(new ResourceLocation("textures/gui/" + each + ".png"), new File(folder, "icons/gui-" + each + ".png"));
        }
        int drawn = 0;
        for (Map.Entry<String, ItemStack> each : stacks.entrySet()) {
            File file = new File(folder, "icons/" + each.getKey() + ".png");
            if (!file.isFile()) {
                try {
                    ImageIO.write(picture(each.getValue()), "png", file);
                    drawn++;
                } catch (Throwable e) {
                    complain("picture of " + each.getValue(), e);
                }
            }
        }
        JsonObject out = new JsonObject();
        out.addProperty("seconds", frames / fps);
        out.add("items", items);
        out.add("inventory", inventory);
        out.add("states", states);
        out.add("menus", menus);
        out.add("sounds", sounds);
        Files.write(new File(folder, name).toPath(), new Gson().toJson(out).getBytes(StandardCharsets.UTF_8));
        say.accept("notes: " + frames + " pictures, " + inventory.size() + " inventories, " + items.size() + " items (" + drawn + " drawn), "
            + menus.size() + " menus, " + sounds.size() + " sounds");
    }

    private static List<String> tip(EntityPlayer owner, ItemStack stack) {
        List<String> out = new ArrayList<>();
        List<String> lines = stack.func_82840_a(owner, () -> false);
        for (int i = 1; i < lines.size() && out.size() < LINES; i++) {
            String line = TextFormatting.func_110646_a(lines.get(i));
            if (line != null && !line.trim().isEmpty()) {
                out.add(line);
            }
        }
        return out;
    }

    /**
     * Pictures and names of any items, for the quest book of the page. FROM: [{"key", "id", "damage", "nbt"}], TO: {key: {"name", "tip"}},
     * and a picture KEY.png each in the folder ICONS.
     */
    static void items(File from, File to, File icons, Consumer<String> say) throws IOException {
        JsonObject out = new JsonObject();
        JsonArray items = new JsonParser().parse(new String(Files.readAllBytes(from.toPath()), StandardCharsets.UTF_8)).getAsJsonArray();
        icons.mkdirs();
        for (JsonElement each : items) {
            JsonObject item = each.getAsJsonObject();
            String key = item.get("key").getAsString();
            try {
                Item kind = Item.func_111206_d(item.get("id").getAsString());
                if (kind == null) {
                    say.accept("no item " + item);
                    continue;
                }
                int damage = item.get("damage").getAsInt();
                ItemStack stack = new ItemStack(kind, 1, damage == 32767 ? 0 : damage);
                if (!item.get("nbt").getAsString().isEmpty()) {
                    stack.func_77982_d(JsonToNBT.func_180713_a(item.get("nbt").getAsString()));
                }
                JsonObject told = new JsonObject();
                told.addProperty("name", TextFormatting.func_110646_a(stack.func_82833_r()));
                JsonArray tip = new JsonArray();
                try {
                    tip(null, stack).forEach(line -> tip.add(new JsonPrimitive(line)));
                } catch (Throwable e) {
                    say.accept("no tip for " + item + ": " + e);
                }
                told.add("tip", tip);
                out.add(key, told);
                ImageIO.write(picture(stack), "png", new File(icons, key + ".png"));
            } catch (Throwable e) {
                say.accept("problem with " + item + ": " + e);
            }
        }
        Files.write(to.toPath(), new Gson().toJson(out).getBytes(StandardCharsets.UTF_8));
        say.accept("items: " + out.entrySet().size() + " of " + items.size());
    }

    private static BufferedImage picture(ItemStack stack) {
        Minecraft game = Minecraft.func_71410_x();
        Framebuffer to = new Framebuffer(ICON, ICON, true);
        int depth = -1;
        boolean good = false;
        try {
            to.func_147604_a(0, 0, 0, 0);
            to.func_147614_f();
            to.func_147610_a(true);
            GlStateManager.func_179128_n(GL11.GL_PROJECTION);
            GlStateManager.func_179094_E();
            GlStateManager.func_179096_D();
            GlStateManager.func_179130_a(0, 16, 16, 0, 1000, 3000);
            GlStateManager.func_179128_n(GL11.GL_MODELVIEW);
            GlStateManager.func_179094_E();
            depth = GL11.glGetInteger(GL11.GL_MODELVIEW_STACK_DEPTH);
            GlStateManager.func_179096_D();
            GlStateManager.func_179109_b(0, 0, -2000);
            Windows.plain();
            GlStateManager.func_179126_j();
            RenderHelper.func_74520_c();
            game.func_175599_af().func_180450_b(stack, 0, 0);
            IntBuffer pixels = BufferUtils.createIntBuffer(ICON * ICON);
            GL11.glReadPixels(0, 0, ICON, ICON, GL12.GL_BGRA, GL12.GL_UNSIGNED_INT_8_8_8_8_REV, pixels);
            BufferedImage out = new BufferedImage(ICON, ICON, BufferedImage.TYPE_INT_ARGB);
            for (int y = 0; y < ICON; y++) {
                for (int x = 0; x < ICON; x++) {
                    out.setRGB(x, ICON - 1 - y, pixels.get(y * ICON + x));
                }
            }
            good = true;
            return out;
        } finally {
            if (!good) {
                tidy(depth);
            }
            Windows.plain();
            GlStateManager.func_179128_n(GL11.GL_PROJECTION);
            GlStateManager.func_179121_F();
            GlStateManager.func_179128_n(GL11.GL_MODELVIEW);
            GlStateManager.func_179121_F();
            to.func_147608_a();
            game.func_147110_a().func_147610_a(true);
        }
    }

    /** Some items cannot be drawn without a world and stop in the middle: end what they began, or the next thing that is drawn fails too. */
    private static void tidy(int depth) {
        BufferBuilder buffer = Tessellator.func_178181_a().func_178180_c();
        try {
            buffer.func_178977_d();
        } catch (IllegalStateException e) {
            // it was not building
        }
        buffer.func_178965_a();
        GlStateManager.func_179128_n(GL11.GL_MODELVIEW);
        while (depth > 0 && GL11.glGetInteger(GL11.GL_MODELVIEW_STACK_DEPTH) > depth) {
            GlStateManager.func_179121_F();
        }
    }
}
