package modbench.play;

import io.netty.channel.ChannelHandler;
import io.netty.channel.ChannelPipeline;
import java.awt.geom.Rectangle2D;
import java.lang.reflect.Constructor;
import java.lang.reflect.Field;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.lang.reflect.Proxy;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.inventory.Container;
import net.minecraft.launchwrapper.Launch;
import net.minecraft.util.math.BlockPos;
import net.minecraft.world.World;
import net.minecraftforge.common.capabilities.Capability;
import net.minecraftforge.common.capabilities.ICapabilityProvider;
import net.minecraftforge.fml.common.FMLCommonHandler;
import net.minecraftforge.fml.common.IFMLSidedHandler;
import net.minecraftforge.fml.common.ModContainer;
import net.minecraftforge.fml.common.network.FMLEmbeddedChannel;
import net.minecraftforge.fml.common.network.IGuiHandler;
import net.minecraftforge.fml.relauncher.Side;

/**
 * What some mods do only when a client starts, and what their screens need of it. The mods are named by texts, so that a pack without one loses
 * nothing. All of it runs in the client's thread (Screens.java).
 */
final class ClientStart {
    private static final Set<String> DONE = new HashSet<>();

    private ClientStart() { }

    private static Class<?> type(String name) throws ClassNotFoundException {
        return Class.forName(name, true, Launch.classLoader);
    }

    private static Field field(Class<?> type, String name) throws NoSuchFieldException {
        for (Class<?> c = type; c != null; c = c.getSuperclass()) {
            for (Field f : c.getDeclaredFields()) {
                if (!f.getName().equals(name)) continue;
                f.setAccessible(true);
                return f;
            }
        }
        throw new NoSuchFieldException(type.getName() + "." + name);
    }

    private static Object call(Object of, Class<?> type, String name) throws ReflectiveOperationException {
        Method m = type.getDeclaredMethod(name);
        m.setAccessible(true);
        return m.invoke(of);
    }

    /** An object whose methods answer with more of the same, or with null. */
    private static Object nothing(Class<?> type) {
        return Proxy.newProxyInstance(Launch.classLoader, new Class<?>[] {type}, (self, method, args) -> {
            Class<?> out = method.getReturnType();
            if (out.isInterface() && !out.getName().startsWith("java.")) return nothing(out);
            return out == boolean.class ? (Object) false : out == int.class ? (Object) 0 : null;
        });
    }

    /** Books whose right click does nothing here: the server opens them with a message, or their method is only for clients. */
    static boolean opened(net.minecraft.item.ItemStack held, EntityPlayerMP p) throws ReflectiveOperationException {
        net.minecraft.client.Minecraft mc = net.minecraft.client.Minecraft.func_71410_x();
        String id = String.valueOf(held.func_77973_b().getRegistryName());
        String pages = id.equals("roots:roots_guide") ? id : id.equals("patchouli:guide_book") && held.func_77942_o() ? held.func_77978_p().func_74779_i("patchouli:book") : "";
        if (!pages.isEmpty()) {
            prepare(Proxies.mod("patchouli"));
            Object all = field(type("vazkii.patchouli.client.book.ClientBookRegistry"), "INSTANCE").get(null);
            all.getClass().getMethod("displayBookGui", String.class).invoke(all, pages);
        } else if (held.func_77973_b() == net.minecraft.init.Items.field_151164_bB) {
            mc.func_147108_a(new net.minecraft.client.gui.GuiScreenBook(p, held, false));
        } else if (id.equals("extrautils2:book")) {
            mc.func_147108_a(new net.minecraft.client.gui.GuiScreenBook(p, (net.minecraft.item.ItemStack) type("com.rwtema.extrautils2.book.BookHandler").getMethod("newStack").invoke(null), false));
        } else if (id.equals("lightningcraft:guide")) {
            mc.func_147108_a((net.minecraft.client.gui.GuiScreen) type("sblectric.lightningcraft.gui.client.GuiLightningGuide").getConstructor(int.class).newInstance(held.func_77960_j()));
        }
        return mc.field_71462_r != null;
    }

    /** Some books open where they were closed. For somebody who reads all of it they open at the title, and go back to that page afterwards. */
    static Runnable atTheTitle(ModContainer mod) {
        String name = mod == null ? "" : mod.getModId().equals("botania") ? "vazkii.botania.client.gui.lexicon.GuiLexicon" : mod.getModId().equals("totemic") ? "pokefenn.totemic.client.gui.GuiLexicon" : "";
        if (name.isEmpty()) return () -> { };
        try {
            Field open = field(type(name), "currentOpenLexicon");
            Object before = open.get(null);
            open.set(null, type(name).getConstructor().newInstance());
            return () -> put(open, null, before);
        } catch (ReflectiveOperationException | LinkageError e) {
            e.printStackTrace();
            return () -> { };
        }
    }

    private static net.minecraft.client.resources.SimpleReloadableResourceManager files() {
        return (net.minecraft.client.resources.SimpleReloadableResourceManager) net.minecraft.client.Minecraft.func_71410_x().func_110442_L();
    }

    /** Before the first screen of a mod. */
    static void prepare(ModContainer mod) {
        if (mod == null) return;
        boolean first = DONE.add(mod.getModId());
        try {
            // What the player has done since the last time opens pages of these books.
            if (!first && mod.getModId().equals("patchouli")) type("vazkii.patchouli.client.base.ClientAdvancements").getMethod("updateLockStatus", boolean.class).invoke(null, false);
            if (!first) return;
            switch (mod.getModId()) {
                case "appliedenergistics2":  // the classes of the screens
                    for (Object bridge : type("appeng.core.sync.GuiBridge").getEnumConstants()) {
                        Field gui = field(bridge.getClass(), "guiClass");
                        if (gui.get(bridge) == null && field(bridge.getClass(), "containerClass").get(bridge) != null) call(bridge, bridge.getClass(), "getGui");
                    }
                    // The recipe viewer does not run, so nothing is dragged out of it.
                    Field viewer = field(type("appeng.integration.modules.jei.JEIPlugin"), "runtime");
                    if (viewer.get(null) == null) viewer.set(null, nothing(viewer.getType()));
                    Object network = field(type("appeng.core.sync.network.NetworkHandler"), "instance").get(null);
                    field(network.getClass(), "clientHandler").set(network, type("appeng.core.sync.network.AppEngClientPacketHandler").newInstance());
                    break;
                case "rftools": case "rftoolsdim":  // each block gets its screen
                    call(null, type("mcjty." + mod.getModId() + ".blocks.ModBlocks"), "initClient");
                    break;
                case "galacticraftplanets":
                    @SuppressWarnings("unchecked")
                    List<Object> planets = (List<Object>) field(type("micdoodle8.mods.galacticraft.planets.GalacticraftPlanets"), "clientModules").get(null);
                    for (String planet : new String[] {"mars.MarsModuleClient", "asteroids.AsteroidsModuleClient", "venus.VenusModuleClient"}) {
                        planets.add(type("micdoodle8.mods.galacticraft.planets." + planet).getDeclaredConstructor().newInstance());
                    }
                    break;
                case "mekanism":  // its own list of those who make screens
                    @SuppressWarnings("unchecked")
                    List<Object> makers = (List<Object>) field(type("mekanism.common.network.PacketSimpleGui"), "handlers").get(null);
                    makers.replaceAll(Proxies::client);
                    break;
                case "bigreactors":  // the pictures of its buttons
                    Object pictures = field(type("erogenousbeef.bigreactors.client.ClientProxy"), "GuiIcons").get(null);
                    Class<?> map = type("net.minecraft.client.renderer.texture.TextureMap");
                    pictures.getClass().getMethod("registerIcons", map).invoke(pictures, map.getConstructor().newInstance());
                    break;
                case "astralsorcery":  // where the chapters are on the map of the journal
                    type("hellfirepvp.astralsorcery.client.util.mappings.ClientJournalMapping").getMethod("init").invoke(null);
                    break;
                case "projecte":  // the pages of its book
                    type("moze_intel.projecte.manual.ManualPageHandler").getMethod("init").invoke(null);
                    break;
                case "jecalculation":  // what its calculator kept
                    type("me.towdium.jecalculation.data.Controller").getMethod("loadFromLocal").invoke(null);
                    break;
                case "botania":  // where the book keeps its marks
                    field(type("vazkii.botania.client.core.handler.PersistentVariableHelper"), "cacheFile").set(null, new java.io.File(System.getProperty("java.io.tmpdir"), "BotaniaVars.dat"));
                    break;
                case "totemic":  // the entries of its book
                    type("pokefenn.totemic.totempedia.LexiconData").getMethod("init").invoke(null);
                    break;
                case "immersiveengineering":  // its manual is made by the client's proxy, which is in its place now
                    Object engineer = field(type("blusunrize.immersiveengineering.ImmersiveEngineering"), "proxy").get(null);
                    files().tell(() -> engineer.getClass().getMethod("postInit").invoke(engineer));
                    break;
                case "patchouli":  // the books of several mods
                    Object pages = field(type("vazkii.patchouli.client.book.ClientBookRegistry"), "INSTANCE").get(null);
                    pages.getClass().getMethod("init").invoke(pages);
                    field(pages.getClass(), "currentLang").set(pages, "en_us");
                    type("vazkii.patchouli.client.base.PersistentData").getMethod("setup", java.io.File.class).invoke(null, java.nio.file.Files.createTempDirectory("patchouli").toFile());
                    Object books = field(type("vazkii.patchouli.common.book.BookRegistry"), "INSTANCE").get(null);
                    books.getClass().getMethod("reload").invoke(books);
                    break;
                case "extrautils2":  // its book, and the channel, which has the server's end on both sides
                    Constructor<?> loads = type("com.rwtema.extrautils2.book.BookHandler$1").getDeclaredConstructor();
                    loads.setAccessible(true);
                    ((net.minecraft.client.resources.IResourceManagerReloadListener) loads.newInstance()).func_110549_a(files());
                    @SuppressWarnings("unchecked")
                    Map<Side, FMLEmbeddedChannel> ends = (Map<Side, FMLEmbeddedChannel>) field(type("com.rwtema.extrautils2.network.NetworkHandler"), "channels").get(null);
                    ChannelPipeline line = ends.get(Side.CLIENT).pipeline();
                    for (Map.Entry<String, ChannelHandler> e : line.toMap().entrySet()) {
                        if (!e.getValue().getClass().getName().equals("com.rwtema.extrautils2.network.PacketHandler")) continue;
                        line.replace(e.getKey(), e.getKey(), (ChannelHandler) type("com.rwtema.extrautils2.network.PacketHandlerClient").newInstance());
                    }
                    break;
                case "industrialforegoing":  // the entries of its book
                    type("com.buuz135.industrial.book.IFManual").getMethod("buildManual").invoke(null);
                    break;
                case "abyssalcraft":  // the worlds of the rituals; and what the player does not understand yet stands in the book in letters of its own
                    Object rituals = type("com.shinoow.abyssalcraft.api.ritual.RitualRegistry").getMethod("instance").invoke(null);
                    String[] worlds = {"", "abyssal_wasteland_id", "dreadlands_id", "omothol_id", "dark_realm_id"};
                    String[] labels = {"OVERWORLD", "ABYSSAL_WASTELAND", "DREADLANDS", "OMOTHOL", "DARK_REALM"};
                    for (int i = 0; i < worlds.length; i++) {
                        int world = i == 0 ? 0 : field(type("com.shinoow.abyssalcraft.lib.ACLib"), worlds[i]).getInt(null);
                        String label = (String) field(type("com.shinoow.abyssalcraft.lib.NecronomiconText"), "LABEL_INFORMATION_" + labels[i] + "_TITLE").get(null);
                        rituals.getClass().getMethod("addDimensionToBookTypeAndName", int.class, int.class, String.class).invoke(rituals, world, Math.min(i, 3), Names.translated(label));
                    }
                    // The list of those who gave the author money comes from the internet, and without it a whole chapter does not open.
                    Class<?> leaf = type("com.shinoow.abyssalcraft.api.necronomicon.NecroData$Page");
                    field(type("com.shinoow.abyssalcraft.client.gui.necronomicon.GuiNecronomicon"), "patreon").set(null, type("com.shinoow.abyssalcraft.api.necronomicon.NecroData$Chapter")
                            .getConstructor(String.class, String.class, int.class, java.lang.reflect.Array.newInstance(leaf, 0).getClass()).newInstance("patreon", "", 0, java.lang.reflect.Array.newInstance(leaf, 0)));
                    field(type("com.shinoow.abyssalcraft.api.AbyssalCraftAPI"), "aklo_font").set(null, new net.minecraft.client.gui.FontRenderer() {
                        @Override
                        public void func_78279_b(String text, int x, int y, int width, int colour) {
                            super.func_78279_b("(letters that you cannot read yet)", x, y, width, colour);
                        }

                        @Override
                        public int func_175065_a(String text, float x, float y, int colour, boolean shadow) {
                            return super.func_175065_a("(letters that you cannot read yet)", x, y, colour, shadow);
                        }
                    });
                    break;
                case "mantle":  // the kinds of pages of its books
                    type("slimeknights.mantle.client.book.BookLoader").getConstructor().newInstance();
                    break;
                case "tconstruct":  // its book, and the font of the texts beside the tables
                    prepare(Proxies.mod("mantle"));
                    type("slimeknights.tconstruct.common.ClientProxy").getMethod("initRenderMaterials").invoke(null);
                    Object tinker = field(type("slimeknights.tconstruct.library.book.TinkerBook"), "INSTANCE").get(null);
                    field(tinker.getClass(), "fontRenderer").set(tinker, net.minecraft.client.Minecraft.func_71410_x().field_71466_p);
                    type("slimeknights.tconstruct.library.book.TinkerBook").getMethod("init").invoke(null);
                    Field font = field(type("slimeknights.tconstruct.common.ClientProxy"), "fontRenderer");
                    net.minecraft.client.Minecraft mc = net.minecraft.client.Minecraft.func_71410_x();
                    for (Constructor<?> c : font.getType().getConstructors()) if (font.get(null) == null) font.set(null, c.newInstance(mc.field_71474_y, null, null));
                    break;
                default:
            }
        } catch (ReflectiveOperationException | java.io.IOException | RuntimeException | LinkageError e) {
            (e instanceof InvocationTargetException && e.getCause() != null ? e.getCause() : e).printStackTrace();
        }
    }

    /** What a mod keeps on the client about the player. It is asked for every time, because the player is another object after a death. */
    static void player(ModContainer mod, EntityPlayerMP p) {
        if (mod != null && mod.getModId().equals("astralsorcery")) sky(p);
        if (mod != null && mod.getModId().startsWith("wrcbe")) ether(p);
        if (mod == null || !mod.getSource().getName().startsWith("Galacticraft")) return;
        try {
            Capability<?> kept = (Capability<?>) field(type("micdoodle8.mods.galacticraft.core.entities.player.GCCapabilities"), "GC_STATS_CLIENT_CAPABILITY").get(null);
            if (kept == null) return;
            if (p.getCapability(kept, null) == null) {
                Object more = type("micdoodle8.mods.galacticraft.core.entities.player.CapabilityProviderStatsClient").getConstructors()[0].newInstance(p);
                Object all = field(p.getClass(), "capabilities").get(p);
                Field list = field(all.getClass(), "caps");
                ICapabilityProvider[] had = (ICapabilityProvider[]) list.get(all);
                ICapabilityProvider[] now = Arrays.copyOf(had, had.length + 1);
                now[had.length] = (ICapabilityProvider) more;
                list.set(all, now);
            }
            Object ofServer = type("micdoodle8.mods.galacticraft.core.entities.player.GCPlayerStats").getMethod("get", net.minecraft.entity.Entity.class).invoke(null, p);
            Object pages = ofServer.getClass().getMethod("getUnlockedSchematics").invoke(ofServer);
            Object ofClient = p.getCapability(kept, null);
            ofClient.getClass().getMethod("setUnlockedSchematics", ArrayList.class).invoke(ofClient, new ArrayList<>((java.util.Collection<?>) pages));
        } catch (ReflectiveOperationException | RuntimeException e) {
            e.printStackTrace();
        }
    }

    /** Wireless Redstone: the client's own list of the frequencies. */
    private static void ether(EntityPlayerMP p) {
        try {
            Class<?> type = type("codechicken.wirelessredstone.manager.RedstoneEther");
            if (type.getMethod("client").invoke(null) == null) type.getMethod("loadClientEther", World.class).invoke(null, p.field_70170_p);
        } catch (ReflectiveOperationException | RuntimeException e) {
            e.printStackTrace();
        }
    }

    /** Astral Sorcery: what the player knows, and which constellations are in the sky. */
    private static void sky(EntityPlayerMP p) {
        try {
            Class<?> known = type("hellfirepvp.astralsorcery.common.data.research.ResearchManager");
            field(known, "clientProgress").set(null, known.getMethod("getProgress", net.minecraft.entity.player.EntityPlayer.class, Side.class).invoke(null, p, Side.SERVER));
            Class<?> type = type("hellfirepvp.astralsorcery.common.constellation.distribution.ConstellationSkyHandler");
            Object sky = type.getMethod("getInstance").invoke(null);
            field(type, "worldHandlersClient").set(sky, field(type, "worldHandlersServer").get(sky));
            @SuppressWarnings("unchecked")
            Map<Integer, Long> seeds = (Map<Integer, Long>) field(type, "cacheSeedLookup").get(sky);
            seeds.put(p.field_71093_bK, new java.util.Random(p.field_70170_p.func_72905_C()).nextLong());
        } catch (ReflectiveOperationException | RuntimeException e) {
            e.printStackTrace();
        }
    }

    /** The screen for a window whose mod makes it in another way than Forge asks for, or null. */
    static Object screen(IGuiHandler handler, EntityPlayerMP p, World w, int x, int y, int z, Container window) throws ReflectiveOperationException {
        for (Class<?> c = window == null ? Object.class : window.getClass(); c != Object.class; c = c.getSuperclass()) {
            for (Field f : c.getDeclaredFields()) {
                f.setAccessible(true);
                Object tile = f.get(window);
                if (tile == null || !tile.getClass().getName().equals("crazypants.enderio.conduits.conduit.TileConduitBundle")) continue;
                // Its conduits are for both sides, and only a client keeps them in this list.
                field(tile.getClass(), "clientConduits").set(tile, new ArrayList<>((java.util.Collection<?>) tile.getClass().getMethod("getServerConduits").invoke(tile)));
            }
        }
        String type = handler.getClass().getName();
        if (type.equals("openmods.gui.CommonGuiHandler")) {
            IGuiHandler client = (IGuiHandler) type("openmods.gui.ClientGuiHandler").getConstructor(IGuiHandler.class).newInstance(field(handler.getClass(), "wrappedHandler").get(handler));
            return client.getClientGuiElement(-1, p, w, x, y, z);
        }
        if (!Parts.has("org.cyclops.cyclopscore.client.gui.GuiHandler") || !type("org.cyclops.cyclopscore.client.gui.GuiHandler").isInstance(handler)) return null;
        // Cyclops: the screen belongs to a block, a tile, an item or a part. Its window has them, and its class has almost the same name.
        String name = window == null ? "" : window.getClass().getName();
        Class<?> screen = null;
        for (Object provider : of(window, p, w, x, y, z)) {
            if (type("org.cyclops.cyclopscore.inventory.IGuiContainerProvider").isInstance(provider) && provider.getClass().getMethod("getContainer").invoke(provider) == (window == null ? null : window.getClass())) {
                screen = (Class<?>) provider.getClass().getMethod("getGui").invoke(provider);
            }
        }
        if (screen == null) screen = type(name.replaceFirst("\\.inventory\\.container\\.", ".client.gui.").replaceFirst("\\.Container", ".Gui"));
        for (Constructor<?> c : screen.getConstructors()) {
            Object[] made = fill(c.getParameterTypes(), of(window, p, w, x, y, z));
            if (made != null) return c.newInstance(made);
        }
        throw new IllegalStateException("no constructor of " + screen.getName() + " fits " + name);
    }

    /** What a screen could want to know: the player, the place, and all that its window has. */
    private static List<Object> of(Container window, EntityPlayerMP p, World w, int x, int y, int z) throws IllegalAccessException {
        BlockPos pos = new BlockPos(x, y, z);
        List<Object> all = new ArrayList<>(Arrays.asList(p, p.field_71071_by, w, pos, w.func_175625_s(pos), w.func_180495_p(pos).func_177230_c(), p.func_184614_ca().func_77973_b()));
        all.add(p.field_71071_by.field_70461_c);
        all.add(net.minecraft.util.EnumHand.MAIN_HAND);
        for (Class<?> c = window == null ? Container.class : window.getClass(); c != Container.class; c = c.getSuperclass()) {
            for (Field f : c.getDeclaredFields()) {
                if (java.lang.reflect.Modifier.isStatic(f.getModifiers()) || f.getType().isPrimitive() && !f.getName().equals("itemIndex")) continue;
                f.setAccessible(true);
                all.add(f.get(window));
            }
        }
        return all;
    }

    private static Object[] fill(Class<?>[] types, List<Object> with) {
        List<Object> left = new ArrayList<>(with);
        Object[] out = new Object[types.length];
        for (int i = 0; i < types.length; i++) {
            Class<?> t = types[i] == int.class ? Integer.class : types[i];
            for (Object o : left) if (out[i] == null && t.isInstance(o)) out[i] = o;
            if (out[i] == null) return null;
            left.remove(out[i]);
        }
        return out;
    }

    /** Choices that a screen shows as pictures without any text. */
    static List<Region> popups(net.minecraft.client.gui.GuiScreen gui) {
        List<Region> out = new ArrayList<>();
        try {
            if (!Parts.has("com.enderio.core.client.gui.GuiContainerBase") || !type("com.enderio.core.client.gui.GuiContainerBase").isInstance(gui)) return out;
            int left = (int) gui.getClass().getMethod("getGuiRootLeft").invoke(gui);
            int top = (int) gui.getClass().getMethod("getGuiRootTop").invoke(gui);
            for (Object overlay : (List<?>) field(gui.getClass(), "overlays").get(gui)) {
                if (overlay.getClass().getName().equals(SIDES) && (boolean) overlay.getClass().getMethod("isVisible").invoke(overlay)) {
                    java.awt.Rectangle model = (java.awt.Rectangle) overlay.getClass().getMethod("getBounds").invoke(overlay);
                    out.add(new Region(Arrays.asList("A model of the machine turns here.", "inspect() lists its sides as side_up, side_north and so on; configure() changes them."),
                            left + model.x + model.width / 2, top + model.y + model.height / 2));
                }
                if (!overlay.getClass().getName().endsWith("CycleButton$PickerOverlay") || !field(overlay.getClass(), "visible").getBoolean(overlay)) continue;
                java.awt.Rectangle at = (java.awt.Rectangle) field(overlay.getClass(), "bounds").get(overlay);
                for (Object pair : (List<?>) field(overlay.getClass(), "modes").get(overlay)) {
                    java.awt.Rectangle r = (java.awt.Rectangle) ((Map.Entry<?, ?>) pair).getKey();
                    Object mode = ((Map.Entry<?, ?>) pair).getValue();
                    List<String> lines = new ArrayList<>();
                    for (Object l : (List<?>) mode.getClass().getMethod("getTooltipLines").invoke(mode)) lines.add("Choose: " + Names.plain(String.valueOf(l)));
                    out.add(new Region(lines, left + at.x + r.x + r.width / 2, top + at.y + r.y + r.height / 2));
                }
            }
        } catch (ReflectiveOperationException | RuntimeException e) {
            e.printStackTrace();
        }
        return out;
    }

    /** Astral Sorcery draws arrows, bookmarks and maps without buttons, and its screens remember where. */
    static List<Region> areas(net.minecraft.client.gui.GuiScreen gui) {
        List<Region> out = new ArrayList<>();
        try {
            if (gui.getClass().getName().startsWith(SKY)) areas(gui, 0, out);
            if (gui.getClass().getName().startsWith("amerifrance.guideapi.gui.Gui")) entries(gui, out);
            if (gui.getClass().getName().equals("blusunrize.lib.manual.gui.GuiManual")) corners(gui, out);
            if (gui.getClass().getName().equals("com.infinityraider.agricraft.gui.AgriGuiWrapper")) parts((net.minecraft.client.gui.inventory.GuiContainer) gui, out);
            if (gui.getClass().getName().equals("thaumcraft.client.gui.GuiResearchTable")) cards(gui, out);
            if (gui.getClass().getName().equals("thaumcraft.client.gui.GuiFocalManipulator")) spinners(gui, out);
        } catch (ReflectiveOperationException | RuntimeException e) {
            e.printStackTrace();
        }
        return out;
    }

    /** Where to click on a button. Thaumcraft counts from the middle of some. */
    static int[] middle(net.minecraft.client.gui.GuiButton b) {
        boolean centered = b.getClass().getName().startsWith("thaumcraft.") && b.getClass().getSimpleName().matches("GuiImageButton|GuiHoverButton");
        return new int[] {b.field_146128_h + (centered ? 0 : b.field_146120_f / 2), b.field_146129_i + (centered ? 0 : b.field_146121_g / 2)};
    }

    /** Thaumcraft has a switch of its own. */
    static boolean off(net.minecraft.client.gui.GuiButton b) {
        try {
            return b.getClass().getName().equals("thaumcraft.client.gui.plugins.GuiImageButton") && !field(b.getClass(), "active").getBoolean(b);
        } catch (ReflectiveOperationException e) {
            return false;
        }
    }

    /** The research table of Thaumcraft: a click on the pile draws new cards, and a click on a card takes it. The rest are small pictures. */
    private static void cards(net.minecraft.client.gui.GuiScreen gui, List<Region> out) throws ReflectiveOperationException {
        Object data = field(field(gui.getClass(), "table").get(gui).getClass(), "data").get(field(gui.getClass(), "table").get(gui));
        int left = ((net.minecraft.client.gui.inventory.GuiContainer) gui).getGuiLeft();
        int top = ((net.minecraft.client.gui.inventory.GuiContainer) gui).getGuiTop();
        if (data == null) {
            out.add(new Region("inspiration: " + field(gui.getClass(), "dummyInspirationStart").getInt(gui), new java.awt.Rectangle(left + 100, top + 55, 56, 8)));
            java.util.Collection<?> chosen = (java.util.Collection<?>) field(gui.getClass(), "selectedAids").get(gui);
            Map<?, ?> all = (Map<?, ?>) field(type("thaumcraft.api.research.theorycraft.TheorycraftManager"), "aids").get(null);
            List<Object> near = new ArrayList<>((java.util.Collection<?>) field(gui.getClass(), "currentAids").get(gui));
            near.removeIf(key -> all.get(key) == null);
            int side = Math.min(near.size(), 6);
            for (int i = 0; i < near.size(); i++) {
                Object aid = type("thaumcraft.api.research.theorycraft.ITheorycraftAid").getMethod("getAidObject").invoke(all.get(near.get(i)));
                String name = aid instanceof net.minecraft.item.ItemStack ? name(aid) : aid instanceof net.minecraft.block.Block ? ((net.minecraft.block.Block) aid).func_149732_F() : String.valueOf(aid);
                out.add(new Region("help for one inspiration: " + name + (chosen.contains(near.get(i)) ? " (chosen)" : ""),
                        new java.awt.Rectangle(left + 128 + 20 * (i % 6) - side * 10, top + 85 + 35 * (i / 6), 16, 16)));
            }
            return;
        }
        out.add(new Region("inspiration left: " + field(data.getClass(), "inspiration").getInt(data) + " of " + field(data.getClass(), "inspirationStart").getInt(data)
                + ", bonus draws: " + field(data.getClass(), "bonusDraws").getInt(data), new java.awt.Rectangle(left + 100, top + 16, 56, 8)));
        List<?> choices = (List<?>) field(gui.getClass(), "cardChoices").get(gui);
        int n = choices.size();
        for (int i = 0; i < n; i++) {
            Object card = field(choices.get(i).getClass(), "card").get(choices.get(i));
            Class<?> type = type("thaumcraft.api.research.theorycraft.TheorycraftCard");
            int cost = (int) type.getMethod("getInspirationCost").invoke(card);
            Region r = new Region("card " + (i + 1), new java.awt.Rectangle(left + 133 - 55 * n + 110 * i, top + 40, 100, 120));
            r.lines = new ArrayList<>(r.lines);
            r.lines.add(cost < 0 ? "gives " + -cost + " inspiration" : "costs " + cost + " inspiration");
            net.minecraft.item.ItemStack[] needs = (net.minecraft.item.ItemStack[]) type.getMethod("getRequiredItems").invoke(card);
            boolean[] uses = (boolean[]) type.getMethod("getRequiredItemsConsumed").invoke(card);
            for (int k = 0; needs != null && k < needs.length; k++) {
                r.lines.add("needs " + (needs[k] == null || needs[k].func_190926_b() ? "something unknown" : needs[k].func_190916_E() + "x " + Names.of(needs[k]))
                        + (uses != null && uses.length > k && uses[k] ? ", used up" : ""));
            }
            out.add(r);
        }
        if (n == 0 && !(boolean) call(data, data.getClass(), "isComplete")) out.add(new Region("the pile: draw cards", new java.awt.Rectangle(left + 25, top + 55, 75, 90)));
    }

    /**
     * What a screen changes in its copy of a block before the server hears of it. Here it is the same block, so the result puts it back.
     * The table also refuses clicks that come within a third of a second of the real clock, which says nothing here.
     */
    private static Runnable research(net.minecraft.client.gui.GuiScreen gui) {
        if (gui == null || !gui.getClass().getName().equals("thaumcraft.client.gui.GuiResearchTable")) return () -> { };
        try {
            ((Map<?, ?>) field(type("thaumcraft.common.container.ContainerResearchTable"), "antiSpam").get(null)).clear();
            Object table = field(gui.getClass(), "table").get(gui);
            Field data = field(table.getClass(), "data");
            Object now = data.get(table);
            if (now == null) return () -> { };
            Field draws = field(now.getClass(), "bonusDraws");
            int left = draws.getInt(now);
            return () -> {
                try {
                    data.set(table, now);
                    draws.setInt(now, left);
                } catch (IllegalAccessException e) {
                    throw new IllegalStateException(e);
                }
            };
        } catch (ReflectiveOperationException e) {
            e.printStackTrace();
            return () -> { };
        }
    }

    /** The server's part before the client's thread looks at a window. The result puts back what was only lent. */
    static Runnable keep(net.minecraft.client.gui.GuiScreen gui, Container window) {
        List<Runnable> back = new ArrayList<>();
        try {
            for (Class<?> c = window == null ? Container.class : window.getClass(); c != Container.class; c = c.getSuperclass()) {
                for (Field f : c.getDeclaredFields()) {
                    if (java.lang.reflect.Modifier.isStatic(f.getModifiers()) || f.getType().isPrimitive()) continue;
                    f.setAccessible(true);
                    Object tile = f.get(window);
                    if (tile instanceof net.minecraft.tileentity.TileEntity) lend(tile, back);
                }
            }
            still(gui);
        } catch (ReflectiveOperationException | RuntimeException e) {
            e.printStackTrace();
        }
        back.add(research(gui));
        return () -> back.forEach(Runnable::run);
    }

    /** The network of a capacitor bank whose window is open, and the client's copy of it. */
    private static final Object[] BANK = new Object[2];

    private static void lend(Object tile, List<Runnable> back) throws ReflectiveOperationException {
        String name = tile.getClass().getName();
        if (Parts.has("openmods.tileentity.SyncedTileEntity") && type("openmods.tileentity.SyncedTileEntity").isInstance(tile)) {
            // It makes the list of its values when somebody first asks. Made by the client's thread, it could never be saved.
            tile.getClass().getMethod("getSyncMap").invoke(tile);
        } else if (name.equals("crazypants.enderio.powertools.machine.capbank.TileCapBank")) {
            Field network = field(tile.getClass(), "network");
            Object real = network.get(tile);
            Class<?> copy = type("crazypants.enderio.powertools.machine.capbank.network.CapBankClientNetwork");
            if (real == null || copy.isInstance(real)) return;
            if (BANK[0] != real) {
                BANK[1] = copy.getConstructor(int.class).newInstance(call(real, "getId"));
                for (Object member : (java.util.Collection<?>) call(real, "getMembers")) copy.getMethod("addMember", tile.getClass()).invoke(BANK[1], member);
                BANK[0] = real;
            }
            Object state = call(real, "getState");
            copy.getMethod("setState", state.getClass()).invoke(BANK[1], state);
            network.set(tile, BANK[1]);
            back.add(() -> put(network, tile, real));
        } else if (name.equals("mcjty.rftools.blocks.shaper.ScannerTileEntity")) {
            Field size = field(tile.getClass(), "dataDim");
            if (size.get(tile) != null) return;
            BlockPos none = new BlockPos(0, 0, 0);  // what a client reads when nothing is there
            size.set(tile, none);
            back.add(() -> put(size, tile, null));
        }
    }

    private static Object call(Object of, String name) throws ReflectiveOperationException {
        Method m = of.getClass().getMethod(name);
        m.setAccessible(true);
        return m.invoke(of);
    }

    private static void put(Field f, Object of, Object value) {
        try {
            f.set(of, value);
        } catch (IllegalAccessException e) {
            throw new IllegalStateException(e);
        }
    }

    /** Ender IO shows the sides of a machine on a model that turns. Nobody sees it here, and drawing it needs the graphics. */
    private static void still(net.minecraft.client.gui.GuiScreen gui) throws ReflectiveOperationException {
        for (Object overlay : overlays(gui)) {
            if (!overlay.getClass().getName().equals(SIDES)) continue;
            Object model = field(overlay.getClass(), "renderer").get(overlay);
            for (String blocks : new String[] {"configurables", "neighbours"}) {
                Field list = field(model.getClass(), blocks);
                list.set(model, list.getType().getConstructor().newInstance());
            }
        }
    }

    private static final String SIDES = "crazypants.enderio.base.machine.gui.GuiOverlayIoConfig";

    private static List<?> overlays(net.minecraft.client.gui.GuiScreen gui) throws ReflectiveOperationException {
        String type = "com.enderio.core.client.gui.GuiContainerBase";
        return gui == null || !Parts.has(type) || !type(type).isInstance(gui) ? new ArrayList<>() : (List<?>) field(gui.getClass(), "overlays").get(gui);
    }

    private static final String SKY = "hellfirepvp.astralsorcery.client.gui.";

    /** Two arrows with a number between them. The mod sees one button. */
    private static void spinners(net.minecraft.client.gui.GuiScreen gui, List<Region> out) {
        for (net.minecraft.client.gui.GuiButton b : gui.buttons()) {
            if (!b.field_146125_m || !b.getClass().getSimpleName().equals("GuiFocusSettingSpinnerButton")) continue;
            out.add(new Region("less " + Names.plain(Names.translated(b.field_146126_j)), new java.awt.Rectangle(b.field_146128_h, b.field_146129_i, 10, b.field_146121_g)));
            out.add(new Region("more " + Names.plain(Names.translated(b.field_146126_j)), new java.awt.Rectangle(b.field_146128_h + b.field_146120_f, b.field_146129_i, 10, b.field_146121_g)));
        }
    }

    /** AgriCraft: its own kind of buttons. */
    private static void parts(net.minecraft.client.gui.inventory.GuiContainer gui, List<Region> out) throws ReflectiveOperationException {
        for (Field f : gui.getClass().getDeclaredFields()) {
            f.setAccessible(true);
            if (!(f.get(gui) instanceof java.util.Deque) || ((java.util.Deque<?>) f.get(gui)).isEmpty()) continue;
            Object shown = ((java.util.Deque<?>) f.get(gui)).getLast();
            for (Object part : (java.util.Collection<?>) shown.getClass().getMethod("getComponents").invoke(shown)) {
                if (field(part.getClass(), "mouseClickAction").get(part) == null) continue;  // the arrows are not drawn until the pointer is there
                java.awt.Rectangle at = new java.awt.Rectangle((java.awt.Rectangle) part.getClass().getMethod("getBounds").invoke(part));
                at.translate(gui.getGuiLeft(), gui.getGuiTop());
                out.add(new Region("", at));
            }
        }
    }

    /** Immersive Engineering: the corners of a page turn it. They are part of the picture, without a button. */
    private static void corners(net.minecraft.client.gui.GuiScreen gui, List<Region> out) throws ReflectiveOperationException {
        Object entry = field(gui.getClass(), "selectedEntry").get(gui);
        if (entry == null) return;
        Object manual = field(gui.getClass(), "manual").get(gui);
        Object open = manual.getClass().getMethod("getEntry", String.class).invoke(manual, entry);
        if (open == null) return;
        int page = field(gui.getClass(), "page").getInt(gui);
        int last = ((Object[]) open.getClass().getMethod("getPages").invoke(open)).length - 1;
        int left = field(gui.getClass(), "guiLeft").getInt(gui);
        int top = field(gui.getClass(), "guiTop").getInt(gui);
        if (page < last) out.add(new Region("next page", new java.awt.Rectangle(left + 136, top + 180, 14, 8)));
        if (page > 0) out.add(new Region("page before", new java.awt.Rectangle(left + 33, top + 180, 14, 8)));
    }

    /** Guide-API, for the book of Blood Magic: the chapters are icons and the entries are lines, both without a button. */
    private static void entries(net.minecraft.client.gui.GuiScreen gui, List<Region> out) throws ReflectiveOperationException {
        for (String kind : new String[] {"category", "entry"}) {
            Field all;
            try {
                all = field(gui.getClass(), kind + "WrapperMap");
            } catch (NoSuchFieldException e) {
                continue;
            }
            Object shown = Class.forName("com.google.common.collect.Multimap").getMethod("get", Object.class).invoke(all.get(gui), field(gui.getClass(), kind + "Page").get(gui));
            for (Object w : (java.util.Collection<?>) shown) {
                if (!(boolean) w.getClass().getMethod("canPlayerSee").invoke(w)) continue;
                Object what = field(w.getClass(), kind).get(w);
                out.add(new Region(String.valueOf(what.getClass().getMethod("getLocalizedName").invoke(what)), new java.awt.Rectangle(field(w.getClass(), "x").getInt(w), field(w.getClass(), "y").getInt(w),
                        field(w.getClass(), "width").getInt(w), field(w.getClass(), "height").getInt(w))));
            }
        }
    }

    private static void areas(Object of, int depth, List<Region> out) throws IllegalAccessException {
        for (Class<?> c = of.getClass(); c != null && c.getName().startsWith(SKY); c = c.getSuperclass()) {
            for (Field f : c.getDeclaredFields()) {
                if (java.lang.reflect.Modifier.isStatic(f.getModifiers())) continue;
                f.setAccessible(true);
                Object v = f.get(of);
                if (v instanceof Rectangle2D) {
                    out.add(new Region(f.getName().replaceFirst("^(rect|rct|r)(?=[A-Z])", "").replaceAll("(?<=[a-z])(?=[A-Z])", " ").toLowerCase(java.util.Locale.ROOT), (Rectangle2D) v));
                } else if (v instanceof Map) {
                    for (Map.Entry<?, ?> e : ((Map<?, ?>) v).entrySet()) {
                        if (e.getKey() instanceof Rectangle2D) out.add(new Region(name(e.getValue()), (Rectangle2D) e.getKey()));
                        else if (e.getValue() instanceof Rectangle2D) out.add(new Region(name(e.getKey()), (Rectangle2D) e.getValue()));
                    }
                } else if (v != null && depth < 3 && !(v instanceof net.minecraft.client.gui.GuiScreen) && v.getClass().getName().startsWith(SKY)) {
                    areas(v, depth + 1, out);
                }
            }
        }
    }

    private static String name(Object of) {
        if (of instanceof net.minecraft.item.ItemStack) return Names.of((net.minecraft.item.ItemStack) of);
        for (String getter : new String[] {"getUnlocalizedName", "getUnLocalizedName", "getLocalizedName"}) {
            try {
                Method m = of.getClass().getMethod(getter);
                m.setAccessible(true);
                return Names.translated(String.valueOf(m.invoke(of)));
            } catch (ReflectiveOperationException e) {
                // the next one
            }
        }
        return of instanceof Enum || of instanceof Number ? of.toString() : of.getClass().getSimpleName();
    }

    /** A place of a screen where the pointer brings up some lines. */
    static final class Region {
        List<String> lines;
        int x0;
        int y0;
        int x1;
        int y1;

        Region(List<String> lines, int x, int y) {
            this.lines = lines;
            x0 = x1 = x;
            y0 = y1 = y;
        }

        Region(String line, Rectangle2D at) {
            lines = java.util.Collections.singletonList(line);
            x0 = (int) at.getMinX();
            y0 = (int) at.getMinY();
            x1 = (int) at.getMaxX();
            y1 = (int) at.getMaxY();
        }

        boolean near(int x, int y, int step) {
            return x >= x0 - step && x <= x1 + step && y >= y0 - step && y <= y1 + step;
        }
    }

    // --- Which side this is ---

    /** Forge asks this object on which side it runs. */
    private static Field delegate;

    /** Forge says that this is a client, or a server again. Returns what it had. */
    static Object side(Object back) {
        try {
            if (delegate == null) delegate = field(FMLCommonHandler.class, "sidedDelegate");
            Object now = delegate.get(FMLCommonHandler.instance());
            delegate.set(FMLCommonHandler.instance(), back != null ? back : Proxy.newProxyInstance(Launch.classLoader, new Class<?>[] {IFMLSidedHandler.class}, (self, method, args) -> {
                if (method.getName().equals("getSide")) return Side.CLIENT;
                if (method.getName().equals("showGuiScreen")) {
                    net.minecraft.client.Minecraft.func_71410_x().func_147108_a((net.minecraft.client.gui.GuiScreen) args[0]);
                    return null;
                }
                if (method.getName().equals("getWorldThread")) return net.minecraft.client.Minecraft.func_71410_x();
                try {
                    return method.invoke(now, args);
                } catch (InvocationTargetException e) {
                    throw e.getCause();
                }
            }));
            return now;
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }
}
