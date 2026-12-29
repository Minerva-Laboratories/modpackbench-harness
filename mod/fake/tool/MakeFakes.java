import java.io.BufferedReader;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.TreeSet;
import java.util.stream.Collectors;
import java.util.stream.Stream;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;
import net.minecraftforge.fml.common.asm.transformers.deobf.LZMAInputSupplier;
import net.minecraftforge.fml.common.patcher.ClassPatchManager;
import net.minecraftforge.fml.relauncher.Side;
import org.objectweb.asm.ClassReader;
import org.objectweb.asm.ClassVisitor;
import org.objectweb.asm.ClassWriter;
import org.objectweb.asm.Handle;
import org.objectweb.asm.Label;
import org.objectweb.asm.MethodVisitor;
import org.objectweb.asm.Opcodes;
import org.objectweb.asm.Type;
import org.objectweb.asm.commons.ClassRemapper;
import org.objectweb.asm.commons.Remapper;
import org.objectweb.asm.commons.SimpleRemapper;
import org.objectweb.asm.tree.AbstractInsnNode;
import org.objectweb.asm.tree.ClassNode;
import org.objectweb.asm.tree.FieldNode;
import org.objectweb.asm.tree.MethodInsnNode;
import org.objectweb.asm.tree.MethodNode;
import org.objectweb.asm.tree.VarInsnNode;

/**
 * MakeFakes FORGE_JAR SERVER_JAR GAME: write the classes of the game with readable names and with what Forge would take out on a server.
 * MakeFakes FORGE_JAR SERVER_JAR MODS_FOLDER HAND OUT: stand-ins for what the mods of a pack use of the client. mod/build.sh runs both.
 *
 * It reads every class of the mods and follows each use of a class of the game. HAND has the classes of mod/fake/src, which do something. What
 * they lack, and all other classes of the client, get members that do nothing. OUT/fakeclient gets the classes, names.txt with their names,
 * missing.txt with what the server lacks in its own classes, unnamed.txt with names that Forge does not translate, and dropped.txt with what a server
 * must not get from the mods. core/ClientTransformer.java reads them.
 *
 * The jar of Forge has the client's methods of the classes that it changes, so a server only lacks those of the others.
 */
public final class MakeFakes {
    private static final String SIDE = "Lnet/minecraftforge/fml/relauncher/SideOnly;";
    private static final String NOTHING = "modbench/core/Nothing";
    /** What a player sees of an item: the variants in the list, the tab, the name, the tooltip. The server itself does not ask for them. */
    private static final Set<String> SHOWN = new HashSet<>(Arrays.asList("func_149666_a", "func_150895_a", "func_77640_w", "func_194125_a", "func_77653_i", "func_77667_c", "func_77624_a",
            "func_190948_a", "getWailaBody", "getWailaHead", "getWailaTail", "addInformation", "getToolTip", "getTooltip", "getPickBlock", "func_185473_a"));
    /** The player and the world of the client are those of the server (core/ClientTransformer.java). */
    private static final Map<String, String> SAME = new HashMap<>();
    /** Parents of classes that Forge does not change, where a mod could notice. */
    private static final Map<String, String> PARENTS = new HashMap<>();

    static {
        for (String player : new String[] {"EntityPlayerSP", "AbstractClientPlayer", "EntityOtherPlayerMP"}) SAME.put("net/minecraft/client/entity/" + player, "net/minecraft/entity/player/EntityPlayer");
        SAME.put("net/minecraft/client/multiplayer/WorldClient", "net/minecraft/world/World");
        parents("net/minecraft/client/gui/", "GuiButtonImage GuiButton, GuiButtonLanguage GuiButton, GuiOptionButton GuiButton, GuiOptionSlider GuiButton, GuiLockIconButton GuiButton,"
                + "GuiButtonToggle GuiButton, GuiSlider GuiButton, recipebook/GuiButtonRecipeTab GuiButtonToggle, inventory/GuiBeacon$Button GuiButton, inventory/GuiBeacon$PowerButton inventory/GuiBeacon$Button,"
                + "GuiListExtended GuiSlot, GuiNewChat Gui, GuiPlayerTabOverlay Gui, GuiSubtitleOverlay Gui, toasts/GuiToast Gui, GuiConfirmOpenLink GuiYesNo, ScreenChatOptions GuiScreen,"
                + "GuiRepair inventory/GuiContainer, GuiHopper inventory/GuiContainer, GuiMerchant inventory/GuiContainer, inventory/GuiChest inventory/GuiContainer, inventory/GuiFurnace inventory/GuiContainer,"
                + "inventory/GuiCrafting inventory/GuiContainer, inventory/GuiBrewingStand inventory/GuiContainer, inventory/GuiDispenser inventory/GuiContainer, inventory/GuiBeacon inventory/GuiContainer,"
                + "inventory/GuiShulkerBox inventory/GuiContainer, inventory/InventoryEffectRenderer inventory/GuiContainer, inventory/GuiInventory inventory/InventoryEffectRenderer,"
                + "inventory/GuiContainerCreative inventory/InventoryEffectRenderer");
        parents("net/minecraft/client/model/", "ModelPlayer ModelBiped, ModelZombie ModelBiped, ModelSkeleton ModelBiped, ModelVex ModelBiped, ModelArmorStandArmor ModelBiped, ModelArmorStand ModelArmorStandArmor,"
                + "ModelEnderman ModelBiped, ModelZombieVillager ModelBiped, ModelPig ModelQuadruped, ModelCow ModelQuadruped, ModelSheep1 ModelQuadruped, ModelSheep2 ModelQuadruped, ModelLargeChest ModelChest,"
                + "ModelHumanoidHead ModelSkeletonHead, ModelWitch ModelVillager");
        parents("net/minecraft/client/renderer/", "texture/SimpleTexture texture/AbstractTexture, texture/DynamicTexture texture/AbstractTexture, texture/TextureMap texture/AbstractTexture,"
                + "texture/LayeredTexture texture/AbstractTexture, ThreadDownloadImageData texture/SimpleTexture, block/statemap/StateMap block/statemap/StateMapperBase,"
                + "block/statemap/DefaultStateMapper block/statemap/StateMapperBase, entity/RenderLivingBase entity/Render, entity/RenderLiving entity/RenderLivingBase, entity/RenderPlayer entity/RenderLivingBase,"
                + "entity/RenderArmorStand entity/RenderLivingBase, entity/RenderBiped entity/RenderLiving, entity/RenderZombie entity/RenderBiped, entity/RenderHusk entity/RenderZombie,"
                + "entity/RenderSkeleton entity/RenderBiped, entity/RenderTippedArrow entity/RenderArrow");
        for (String mob : "Chicken Cow Creeper Ghast Horse MagmaCube Parrot Pig Sheep Silverfish Slime Spider Wither Wolf".split(" ")) {
            PARENTS.put("net/minecraft/client/renderer/entity/Render" + mob, "net/minecraft/client/renderer/entity/RenderLiving");
        }
        parents("net/minecraft/client/audio/", "PositionedSoundRecord PositionedSound, MovingSound PositionedSound, GuardianSound MovingSound");
        parents("net/minecraft/client/resources/", "FileResourcePack AbstractResourcePack, FolderResourcePack AbstractResourcePack");
        parents("net/minecraft/util/", "MovementInputFromOptions MovementInput");
        parents("net/minecraft/world/", "chunk/EmptyChunk chunk/Chunk");
        parents("org/lwjgl/util/vector/", "Vector2f Vector, Vector3f Vector, Vector4f Vector, Quaternion Vector, Matrix2f Matrix, Matrix3f Matrix, Matrix4f Matrix");
    }

    private static void parents(String folder, String all) {
        for (String one : all.split(",\\s*")) {
            String[] n = one.trim().split(" ");
            PARENTS.put(folder + n[0], folder + n[1]);
        }
    }

    /** Families of classes that have their base in the name. */
    private static String parent(String type) {
        String named = PARENTS.get(type);
        if (named != null || type.contains("$") && !type.endsWith("$Spark")) return named;
        String name = type.substring(type.lastIndexOf('/') + 1);
        String folder = type.substring(0, type.length() - name.length());
        String base = null;
        if (name.endsWith("Exception")) return name.equals("OpenGLException") ? "java/lang/RuntimeException" : name.equals("JsonException") ? "java/io/IOException" : "java/lang/Exception";
        if (folder.equals("net/minecraft/client/gui/") && name.startsWith("Gui") || name.equals("GuiStats") || name.equals("GuiEditSign")) base = "net/minecraft/client/gui/GuiScreen";
        if (folder.equals("net/minecraft/client/model/") && !name.equals("ModelRenderer") && !name.equals("ModelBox")) base = folder + "ModelBase";
        if (folder.equals("net/minecraft/client/particle/") && name.startsWith("Particle") && !name.equals("ParticleManager")) base = folder + "Particle";
        if (folder.equals("net/minecraft/client/renderer/entity/") && !name.equals("RenderManager")) base = folder + "Render";
        if (folder.equals("net/minecraft/client/renderer/tileentity/") && name.endsWith("Renderer")) base = folder + "TileEntitySpecialRenderer";
        return type.equals(base) ? null : base;
    }

    /** What is known of a class. Members are "NAME DESC". */
    private static final class Info {
        String parent;
        String[] interfaces;
        int access;
        boolean client;
        boolean mod;
        final Map<String, Integer> members = new HashMap<>();
        final Set<String> ofClient = new HashSet<>();
        final Set<String> listeners = new HashSet<>();
    }

    private static final class Use {
        final String owner;
        final String name;
        final String desc;
        final boolean fixed;
        final boolean onInterface;
        final boolean handle;

        Use(String owner, String name, String desc, boolean fixed, boolean onInterface, boolean handle) {
            this.owner = owner;
            this.name = name;
            this.desc = desc;
            this.fixed = fixed;
            this.onInterface = onInterface;
            this.handle = handle;
        }

        boolean field() {
            return desc.charAt(0) != '(';
        }
    }

    private final Map<String, Info> known = new HashMap<>();
    private final Map<String, Use> uses = new LinkedHashMap<>();
    private final Set<String> types = new TreeSet<>();
    /** Classes that a mod implements, or makes with a lambda. */
    private final Set<String> interfaces = new HashSet<>(Arrays.asList("net/minecraft/client/renderer/texture/ITextureObject"));
    private final Map<String, String> ofGame = new HashMap<>();
    private final Map<String, String> ofMembers = new HashMap<>();
    private final Map<String, String> parentOfRaw = new HashMap<>();
    private final Map<String, String[]> interfacesOfRaw = new HashMap<>();
    private final Set<String> enums = new HashSet<>();
    /** The names that the game gives to the members of a class, to find mistakes in the classes of mod/fake/src. */
    private final Map<String, Set<String>> named = new HashMap<>();
    private final Map<String, ClassNode> hand = new TreeMap<>();
    private final Map<String, ClassNode> made = new TreeMap<>();
    /** The classes in the jar of Minecraft's server. */
    private final Set<String> onServer = new HashSet<>();
    private final Set<String> missing = new TreeSet<>();
    private final Set<String> dropped = new TreeSet<>();
    private final Set<String> notes = new TreeSet<>();
    private final Set<String> asked = new TreeSet<>();
    /** "OWNER SHORT DESC NAME" of members of the client that the game's own classes use. Forge cannot translate them without the class. */
    private final Set<String> unnamed = new TreeSet<>();

    // --- The names of the game ---

    private void names(ZipFile forge) throws IOException {
        InputStream in = new LZMAInputSupplier(forge.getInputStream(forge.getEntry("deobfuscation_data-1.12.2.lzma"))).openStream();
        try (BufferedReader lines = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {
            for (String l; (l = lines.readLine()) != null;) {
                String[] p = l.split(" ");
                if (p[0].equals("CL:")) {
                    ofGame.put(p[1], p[2]);
                } else if (p[0].equals("FD:")) {
                    ofMembers.put(p[1], after(p[2]));
                    if (after(p[2]).equals("$VALUES")) enums.add(before(p[2]));
                    named.computeIfAbsent(before(p[2]), k -> new HashSet<>()).add(after(p[2]));
                } else if (p[0].equals("MD:")) {
                    ofMembers.put(p[1] + " " + p[2], after(p[3]));
                    named.computeIfAbsent(before(p[3]), k -> new HashSet<>()).add(after(p[3]) + " " + p[4]);
                }
            }
        }
    }

    private static String after(String path) {
        return path.substring(path.lastIndexOf('/') + 1);
    }

    private static String before(String path) {
        return path.substring(0, path.lastIndexOf('/'));
    }

    private final Remapper readable = new Remapper() {
        @Override
        public String map(String type) {
            String whole = ofGame.get(type);
            if (whole != null) return whole;
            int inner = type.lastIndexOf('$');
            return inner < 0 || ofGame.get(type.substring(0, inner)) == null ? type : ofGame.get(type.substring(0, inner)) + type.substring(inner);
        }

        private String find(String owner, String member) {
            for (String c = owner; c != null; c = parentOfRaw.get(c)) {
                String n = ofMembers.get(c + "/" + member);
                if (n != null) return n;
                for (String i : interfacesOfRaw.getOrDefault(c, new String[0])) {
                    n = find(i, member);
                    if (n != null) return n;
                }
            }
            return null;
        }

        @Override
        public String mapMethodName(String owner, String name, String desc) {
            String n = find(owner, name + " " + desc);
            if (n != null && !parentOfRaw.containsKey(owner)) unnamed.add(map(owner) + " " + name + " " + mapMethodDesc(desc) + " " + n);
            return n == null ? name : n;
        }

        @Override
        public String mapFieldName(String owner, String name, String desc) {
            String n = find(owner, name);
            if (n != null && !parentOfRaw.containsKey(owner)) unnamed.add(map(owner) + " " + name + " " + mapDesc(desc) + " " + n);
            return n == null ? name : n;
        }
    };

    // --- What there is on a server ---

    private void game(ZipFile forge, ZipFile server, Path to) throws IOException {
        ClassPatchManager.INSTANCE.setup(Side.SERVER);
        Map<String, byte[]> raw = new LinkedHashMap<>();
        for (ZipFile z : new ZipFile[] {server, forge}) {
            for (ZipEntry e : Collections.list(z.entries())) {
                if (!e.getName().endsWith(".class")) continue;
                String name = e.getName().substring(0, e.getName().length() - 6);
                raw.put(name, read(z, e));
                if (z == server) onServer.add(readable.map(name));
            }
        }
        for (String name : ofGame.keySet()) {
            byte[] b = raw.getOrDefault(name, new byte[0]);
            byte[] patched = ClassPatchManager.INSTANCE.applyPatch(name.replace('/', '.'), ofGame.get(name).replace('/', '.'), b);
            if (patched != null && patched.length > 0) raw.put(name, patched);
        }
        raw.keySet().removeIf(n -> !ofGame.containsKey(n) && !n.startsWith("net/minecraft") && n.contains("/"));
        raw.forEach((name, b) -> {
            ClassReader r = new ClassReader(b);
            parentOfRaw.put(name, r.getSuperName());
            interfacesOfRaw.put(name, r.getInterfaces());
        });
        if (to != null) {
            for (byte[] b : raw.values()) {
                ClassWriter w = new ClassWriter(0);
                new ClassReader(b).accept(new ClassRemapper(w, readable), ClassReader.EXPAND_FRAMES);
                Path file = to.resolve(new ClassReader(w.toByteArray()).getClassName() + ".class");
                Files.createDirectories(file.getParent());
                Files.write(file, w.toByteArray());
            }
            return;
        }
        raw.forEach((name, b) -> {
            // The real classes of the client are not used, only their parents and names.
            new ClassReader(b).accept(new ClassRemapper(new Scan(false, !readable.map(name).startsWith("net/minecraft/client/")), readable), ClassReader.SKIP_FRAMES);
        });
    }

    private static byte[] read(ZipFile z, ZipEntry e) throws IOException {
        try (InputStream in = z.getInputStream(e)) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] b = new byte[65536];
            for (int n; (n = in.read(b)) > 0;) out.write(b, 0, n);
            return out.toByteArray();
        }
    }

    /** Whether a server does not have the class. */
    private boolean ofClient(String type) {
        if (onServer.contains(type)) return false;  // RecipeItemHelper has a name of the client, but every shapeless recipe needs it
        if (type.startsWith("net/minecraft/client/") || type.startsWith("org/lwjgl/") || type.startsWith("net/minecraft/realms/")) return true;
        if (hand.containsKey(type)) return true;
        return type.startsWith("net/minecraft/") && !known.containsKey(type) && named.containsKey(type);
    }

    // --- What the mods use ---

    private void mods(Path folder) throws IOException {
        List<Path> jars;
        try (Stream<Path> all = Files.walk(folder)) {
            jars = all.filter(p -> p.toString().endsWith(".jar") && !p.getFileName().toString().startsWith("modbench")).sorted().collect(Collectors.toList());
        }
        for (Path jar : jars) {
            try (ZipFile z = new ZipFile(jar.toFile())) {
                for (ZipEntry e : Collections.list(z.entries())) {
                    if (!e.getName().endsWith(".class") || e.getName().startsWith("META-INF")) continue;
                    byte[] b = read(z, e);
                    if (b[7] > 52) continue;  // for a newer Java
                    try {
                        new ClassReader(b).accept(new Scan(true, true), ClassReader.SKIP_FRAMES);
                    } catch (RuntimeException x) {
                        notes.add("unreadable: " + jar.getFileName() + " " + e.getName() + " " + x);
                    }
                }
            }
        }
    }

    private final class Scan extends ClassVisitor {
        private final boolean mod;
        private final boolean follow;
        private Info info;
        private String own;

        Scan(boolean mod, boolean follow) {
            super(Opcodes.ASM5);
            this.mod = mod;
            this.follow = follow;
        }

        private void type(String desc) {
            Type t = Type.getObjectType(desc);
            if (desc.startsWith("[")) t = Type.getType(desc).getElementType();
            if (t.getSort() == Type.OBJECT) types.add(t.getInternalName());
        }

        private void desc(String desc) {
            if (desc.startsWith("(")) {
                for (Type t : Type.getArgumentTypes(desc)) desc(t.getDescriptor());
                desc(Type.getReturnType(desc).getDescriptor());
                return;
            }
            Type t = Type.getType(desc);
            if (t.getSort() == Type.ARRAY) t = t.getElementType();
            if (t.getSort() == Type.OBJECT) types.add(t.getInternalName());
        }

        private void use(String owner, String name, String desc, boolean fixed, boolean onInterface, boolean handle) {
            if (owner.startsWith("[")) return;
            types.add(owner);
            desc(desc);
            uses.putIfAbsent(owner + " " + name + " " + desc + (fixed ? " static" : ""), new Use(owner, name, desc, fixed, onInterface, handle));
        }

        @Override
        public void visit(int version, int access, String name, String signature, String parent, String[] of) {
            info = new Info();
            own = name;
            info.parent = parent;
            info.interfaces = of;
            info.access = access;
            info.mod = mod;
            known.putIfAbsent(name, info);
            interfaces.addAll(Arrays.asList(of));
            if (!follow) return;
            if (parent != null) types.add(parent);
            types.addAll(Arrays.asList(of));
        }

        private org.objectweb.asm.AnnotationVisitor side(String desc, Runnable then) {
            if (!desc.equals(SIDE)) return null;
            return new org.objectweb.asm.AnnotationVisitor(Opcodes.ASM5) {
                @Override
                public void visitEnum(String name, String type, String value) {
                    if (value.equals("CLIENT")) then.run();
                }
            };
        }

        @Override
        public org.objectweb.asm.AnnotationVisitor visitAnnotation(String desc, boolean visible) {
            return side(desc, () -> info.client = true);
        }

        @Override
        public org.objectweb.asm.FieldVisitor visitField(int access, String name, String desc, String signature, Object value) {
            info.members.put(name + " " + desc, access);
            if (follow) desc(desc);
            return null;
        }

        @Override
        public MethodVisitor visitMethod(int access, String name, String desc, String signature, String[] exceptions) {
            String member = name + " " + desc;
            info.members.put(member, access);
            if (follow) desc(desc);
            return new MethodVisitor(Opcodes.ASM5) {
                @Override
                public org.objectweb.asm.AnnotationVisitor visitAnnotation(String desc, boolean visible) {
                    if (desc.endsWith("/SubscribeEvent;") || desc.endsWith("/Mod$EventHandler;")) info.listeners.add(member);
                    return side(desc, () -> info.ofClient.add(member));
                }

                @Override
                public void visitMethodInsn(int op, String owner, String name, String desc, boolean onInterface) {
                    if (follow) use(owner, name, desc, op == Opcodes.INVOKESTATIC, onInterface, false);
                }

                @Override
                public void visitFieldInsn(int op, String owner, String name, String desc) {
                    if (follow) use(owner, name, desc, op == Opcodes.GETSTATIC || op == Opcodes.PUTSTATIC, false, false);
                }

                @Override
                public void visitTypeInsn(int op, String type) {
                    if (follow) type(type);
                }

                @Override
                public void visitTryCatchBlock(Label a, Label b, Label c, String type) {
                    if (follow && type != null) types.add(type);
                }

                @Override
                public void visitLdcInsn(Object value) {
                    if (!follow) return;
                    if (value instanceof Type) {
                        if (((Type) value).getSort() != Type.METHOD) desc(((Type) value).getDescriptor());
                    } else if (mod && value instanceof String && ((String) value).matches("(net[./]minecraft[./]client|org[./]lwjgl|net[./]minecraftforge[./]fml[./]client)[./][A-Za-z./$]+")) {
                        asked.add(own + " " + value);
                    }
                }

                @Override
                public void visitInvokeDynamicInsn(String name, String desc, Handle how, Object... args) {
                    if (!follow) return;
                    desc(desc);
                    Type made = Type.getReturnType(desc);
                    if (made.getSort() == Type.OBJECT) interfaces.add(made.getInternalName());
                    for (Object a : args) {
                        if (!(a instanceof Handle)) continue;
                        Handle h = (Handle) a;
                        use(h.getOwner(), h.getName(), h.getDesc(), h.getTag() == Opcodes.H_INVOKESTATIC || h.getTag() == Opcodes.H_GETSTATIC || h.getTag() == Opcodes.H_PUTSTATIC,
                                h.getTag() == Opcodes.H_INVOKEINTERFACE, true);
                    }
                }
            };
        }
    }

    // --- The stand-ins ---

    private void hand(Path folder) throws IOException {
        List<Path> files;
        try (Stream<Path> all = Files.walk(folder)) {
            files = all.filter(p -> p.toString().endsWith(".class")).collect(Collectors.toList());
        }
        for (Path p : files) {
            ClassNode c = new ClassNode();
            new ClassReader(Files.readAllBytes(p)).accept(c, 0);
            if (!c.name.startsWith("modbench/")) hand.put(c.name, c);
        }
    }

    /** Names in mod/fake/src that the game does not have. */
    private void check(ClassNode c) {
        List<String> wrong = new ArrayList<>();
        for (MethodNode m : c.methods) if (m.name.startsWith("func_") && !named(c.name, m.name + " " + m.desc)) wrong.add(m.name + " " + m.desc);
        for (FieldNode f : c.fields) if (f.name.startsWith("field_") && !named(c.name, f.name)) wrong.add(f.name);
        for (String w : wrong) notes.add("mod/fake/src has " + c.name + " " + w + ", the game does not");
    }

    private boolean named(String type, String member) {
        String as = member;
        for (String c = type; c != null; c = hand.containsKey(c) ? hand.get(c).superName : null) {
            Set<String> all = named.getOrDefault(c, Collections.emptySet());
            if (all.contains(as)) return true;
            for (String s : all) if (s.contains(" ") && new SimpleRemapper(SAME).mapMethodDesc(s.substring(s.indexOf(' ') + 1)).equals(as.substring(as.indexOf(' ') + 1))
                    && s.startsWith(as.substring(0, as.indexOf(' ') + 1))) return true;
            if (hand.containsKey(c)) for (String i : hand.get(c).interfaces) if (known.containsKey(i) && known.get(i).members.containsKey(member)) return true;
        }
        return false;
    }

    private ClassNode fake(String type) {
        ClassNode c = made.get(type);
        if (c != null) return c;
        c = hand.get(type);
        if (c == null) {
            c = new ClassNode();
            Info real = known.get(type);
            boolean asInterface = real == null ? interfaces.contains(type) : (real.access & Opcodes.ACC_INTERFACE) != 0;
            String parent = real == null ? parent(type) : real.parent;
            if (parent == null) parent = "java/lang/Object";
            if (enums.contains(type)) parent = "java/lang/Enum";
            c.version = Opcodes.V1_8;
            c.name = type;
            c.superName = asInterface ? "java/lang/Object" : SAME.getOrDefault(parent, parent);
            c.access = Opcodes.ACC_PUBLIC | (asInterface ? Opcodes.ACC_INTERFACE | Opcodes.ACC_ABSTRACT : Opcodes.ACC_SUPER) | (enums.contains(type) ? Opcodes.ACC_ENUM : 0);
            c.interfaces = new ArrayList<>(real == null ? Collections.emptyList() : Arrays.asList(real.interfaces));
            if (type.equals("net/minecraft/client/renderer/texture/AbstractTexture")) c.interfaces.add("net/minecraft/client/renderer/texture/ITextureObject");
        } else {
            // Some mods open these with an access transformer.
            c.access = open(c.access);
            for (MethodNode m : c.methods) m.access = open(m.access);
            for (FieldNode f : c.fields) f.access = open(f.access);
        }
        made.put(type, c);
        if (c.superName != null && ofClient(c.superName)) fake(c.superName);
        for (String i : c.interfaces) if (ofClient(i)) fake(i);
        return c;
    }

    private static int open(int access) {
        return access & ~(Opcodes.ACC_PRIVATE | Opcodes.ACC_PROTECTED | Opcodes.ACC_FINAL) | Opcodes.ACC_PUBLIC;
    }

    private static boolean has(ClassNode c, String name, String desc) {
        for (MethodNode m : c.methods) if (m.name.equals(name) && m.desc.equals(desc)) return true;
        for (FieldNode f : c.fields) if (f.name.equals(name) && f.desc.equals(desc)) return true;
        return false;
    }

    /** The class that has the member: a name, "?" if that is not known, or null if no class has it. Classes of the client on the way are in clients. */
    private String find(String type, String name, String desc, List<String> clients) {
        type = SAME.getOrDefault(type, type);
        if (ofClient(type)) {
            ClassNode c = fake(type);
            if (has(c, name, desc)) return type;
            clients.add(type);
            if (name.equals("<init>")) return null;
            String at = c.superName == null ? null : find(c.superName, name, desc, clients);
            for (String i : c.interfaces) if (at == null) at = find(i, name, desc, clients);
            return at;
        }
        Info info = known.get(type);
        if (info == null) return type.startsWith("java/") ? ofJava(type, name, desc) : "?";
        if (info.members.containsKey(name + " " + desc)) return type;
        if (name.equals("<init>")) return null;
        String at = info.parent == null ? null : find(info.parent, name, desc, clients);
        for (String i : info.interfaces) if (at == null || at.equals("?")) {
            String there = find(i, name, desc, clients);
            if (there != null) at = there;
        }
        return at;
    }

    private static String ofJava(String type, String name, String desc) {
        try {
            Class<?> all = Class.forName(type.replace('/', '.'), false, MakeFakes.class.getClassLoader());
            for (java.lang.reflect.Method m : all.getMethods()) if (m.getName().equals(name) && Type.getMethodDescriptor(m).equals(desc)) return type;
            for (Class<?> c = all; c != null; c = c.getSuperclass()) {
                for (java.lang.reflect.Method m : c.getDeclaredMethods()) if (m.getName().equals(name) && Type.getMethodDescriptor(m).equals(desc)) return type;
            }
            return null;
        } catch (ClassNotFoundException e) {
            return "?";
        }
    }

    private void make() {
        for (ClassNode c : hand.values()) if (!c.name.matches(".*\\$[0-9]+")) check(c);
        for (String t : hand.keySet()) fake(t);
        for (String t : types) if (ofClient(t) && !SAME.containsKey(t)) fake(t);
        SimpleRemapper same = new SimpleRemapper(SAME);
        for (Use u : new ArrayList<>(uses.values())) {
            String desc = u.field() ? same.mapDesc(u.desc) : same.mapMethodDesc(u.desc);
            List<String> clients = new ArrayList<>();
            String at = find(u.owner, u.name, desc, clients);
            if (at == null && !desc.equals(u.desc)) at = find(u.owner, u.name, u.desc, new ArrayList<>());
            if (at != null) continue;
            if (u.name.equals("<init>") && clients.isEmpty() && known.containsKey(u.owner) && u.owner.startsWith("net/minecraft")) notes.add("the server lacks a constructor: " + u.owner + " " + u.desc);
            if (!clients.isEmpty()) {
                add(fake(clients.get(0)), u, desc);
            } else if (ofGame(u.owner, u.name + (u.field() ? "" : " " + u.desc))) {
                missing.add(u.owner + " " + u.name + " " + u.desc);
                if (u.handle) notes.add("a lambda uses what the server lacks: " + u.owner + " " + u.name + " " + u.desc);
            }
        }
        for (ClassNode c : made.values()) if ((c.access & Opcodes.ACC_INTERFACE) == 0) construct(c);
        drop();
    }

    /** Whether the member is one of the game. Others can be of a mod that changes the game, or of a mod that is not there. */
    private boolean ofGame(String type, String member) {
        if (named.getOrDefault(type, Collections.emptySet()).contains(member)) return true;
        Info info = known.get(SAME.getOrDefault(type, type));
        if (info == null) return false;
        if (info.parent != null && ofGame(info.parent, member)) return true;
        for (String i : info.interfaces) if (ofGame(i, member)) return true;
        return false;
    }

    private void add(ClassNode c, Use u, String desc) {
        boolean asInterface = (c.access & Opcodes.ACC_INTERFACE) != 0;
        boolean byHand = hand.containsKey(c.name);
        if (u.field()) {
            fresh.add(c.name + " " + u.name);
            c.fields.add(new FieldNode(Opcodes.ACC_PUBLIC | (u.fixed ? Opcodes.ACC_STATIC : 0) | (asInterface ? Opcodes.ACC_FINAL : 0), u.name, desc, null, null));
            return;
        }
        if (u.name.equals("<init>")) {
            if (byHand) notes.add("mod/fake/src lacks a constructor: " + c.name + " " + desc);
            constructor(c, desc);
            return;
        }
        MethodNode m = new MethodNode(Opcodes.ACC_PUBLIC | (u.fixed ? Opcodes.ACC_STATIC : 0), u.name, desc, null, null);
        Type out = Type.getReturnType(desc);
        if (!u.fixed && out.getSort() == Type.OBJECT && out.getInternalName().equals(c.name)) m.visitVarInsn(Opcodes.ALOAD, 0);
        else value(m, out);
        m.visitInsn(out.getOpcode(Opcodes.IRETURN));
        m.visitMaxs(2, (Type.getArgumentsAndReturnSizes(desc) >> 2) + 1);
        c.methods.add(m);
    }

    /** Something of this type without any effect. */
    private void value(MethodVisitor m, Type type) {
        switch (type.getSort()) {
            case Type.VOID: break;
            case Type.LONG: m.visitInsn(Opcodes.LCONST_0); break;
            case Type.DOUBLE: m.visitInsn(Opcodes.DCONST_0); break;
            case Type.FLOAT: m.visitInsn(Opcodes.FCONST_0); break;
            case Type.OBJECT: case Type.ARRAY:
                m.visitLdcInsn(type);
                m.visitMethodInsn(Opcodes.INVOKESTATIC, NOTHING, "of", "(Ljava/lang/Class;)Ljava/lang/Object;", false);
                m.visitTypeInsn(Opcodes.CHECKCAST, type.getInternalName());
                break;
            default: m.visitInsn(Opcodes.ICONST_0);
        }
    }

    private void constructor(ClassNode c, String desc) {
        MethodNode m = new MethodNode(Opcodes.ACC_PUBLIC, "<init>", desc, null, null);
        m.visitVarInsn(Opcodes.ALOAD, 0);
        String to = parentConstructor(c, desc);
        int at = 1;
        for (Type t : Type.getArgumentTypes(to)) {
            m.visitVarInsn(t.getOpcode(Opcodes.ILOAD), at);
            at += t.getSize();
        }
        m.visitMethodInsn(Opcodes.INVOKESPECIAL, c.superName, "<init>", to, false);
        m.visitVarInsn(Opcodes.ALOAD, 0);
        m.visitMethodInsn(Opcodes.INVOKESPECIAL, c.name, "modbench$fields", "()V", false);
        m.visitInsn(Opcodes.RETURN);
        m.visitMaxs(at + 1, (Type.getArgumentsAndReturnSizes(desc) >> 2) + 1);
        c.methods.add(m);
    }

    /** The parent's constructor with the same arguments, or as many of the first ones as it takes. */
    private String parentConstructor(ClassNode c, String desc) {
        Set<String> there = new HashSet<>();
        if (made.containsKey(c.superName)) for (MethodNode m : made.get(c.superName).methods) if (m.name.equals("<init>")) there.add(m.desc);
        Info info = known.get(c.superName);
        if (info != null && !made.containsKey(c.superName)) for (String m : info.members.keySet()) if (m.startsWith("<init> ")) there.add(m.substring(7));
        Type[] all = Type.getArgumentTypes(desc);
        for (int n = all.length; n >= 0; n--) {
            String d = Type.getMethodDescriptor(Type.VOID_TYPE, Arrays.copyOf(all, n));
            if (there.contains(d)) return d;
        }
        if (!there.isEmpty() && !made.containsKey(c.superName)) notes.add("no constructor of " + c.superName + " for " + c.name + " " + desc);
        return "()V";
    }

    /** A constructor without arguments for everything, and values for the fields that mods read. */
    private void construct(ClassNode c) {
        boolean byHand = hand.containsKey(c.name);
        boolean isEnum = c.superName.equals("java/lang/Enum");
        if (!isEnum && !has(c, "<init>", "()V")) constructor(c, "()V");
        List<FieldNode> own = new ArrayList<>();
        List<FieldNode> fixed = new ArrayList<>();
        for (FieldNode f : c.fields) {
            if (!fresh.contains(c.name + " " + f.name)) continue;
            if (f.desc.startsWith("L") || f.desc.startsWith("[")) ((f.access & Opcodes.ACC_STATIC) == 0 ? own : fixed).add(f);
        }
        if (byHand) {
            if (own.isEmpty() && fixed.isEmpty() && c.methods.stream().noneMatch(m -> calls(m))) return;
            for (MethodNode m : c.methods) if (m.name.equals("<init>") && !calls(m)) atEnd(m, c.name);
        }
        // Private: a class below has one of its own.
        MethodNode m = new MethodNode(Opcodes.ACC_PRIVATE, "modbench$fields", "()V", null, null);
        for (FieldNode f : own) {
            m.visitVarInsn(Opcodes.ALOAD, 0);
            value(m, Type.getType(f.desc));
            m.visitFieldInsn(Opcodes.PUTFIELD, c.name, f.name, f.desc);
        }
        m.visitInsn(Opcodes.RETURN);
        m.visitMaxs(3, 1);
        c.methods.add(m);
        if (isEnum && !byHand) {
            constants(c, fixed);
        } else if (!fixed.isEmpty()) {
            if (has(c, "<clinit>", "()V")) {
                notes.add("fields without a value: " + c.name + " " + fixed.stream().map(f -> f.name).collect(Collectors.joining(" ")));
                return;
            }
            MethodNode s = new MethodNode(Opcodes.ACC_STATIC, "<clinit>", "()V", null, null);
            for (FieldNode f : fixed) {
                if (f.desc.equals("L" + c.name + ";")) {  // Nothing may be making this very class now
                    s.visitTypeInsn(Opcodes.NEW, c.name);
                    s.visitInsn(Opcodes.DUP);
                    s.visitMethodInsn(Opcodes.INVOKESPECIAL, c.name, "<init>", "()V", false);
                } else {
                    value(s, Type.getType(f.desc));
                }
                s.visitFieldInsn(Opcodes.PUTSTATIC, c.name, f.name, f.desc);
            }
            s.visitInsn(Opcodes.RETURN);
            s.visitMaxs(2, 0);
            c.methods.add(s);
        }
    }

    private static boolean calls(MethodNode m) {
        for (AbstractInsnNode i = m.instructions.getFirst(); i != null; i = i.getNext()) if (i instanceof MethodInsnNode && ((MethodInsnNode) i).name.equals("modbench$fields")) return true;
        return false;
    }

    private static void atEnd(MethodNode m, String type) {
        for (AbstractInsnNode i = m.instructions.getFirst(); i != null; i = i.getNext()) {
            if (i.getOpcode() != Opcodes.RETURN) continue;
            m.instructions.insertBefore(i, new VarInsnNode(Opcodes.ALOAD, 0));
            m.instructions.insertBefore(i, new MethodInsnNode(Opcodes.INVOKESPECIAL, type, "modbench$fields", "()V", false));
        }
    }

    /** The fields that this program has added. */
    private final Set<String> fresh = new HashSet<>();

    /** An enum with the constants that mods use. */
    private void constants(ClassNode c, List<FieldNode> fixed) {
        String own = "L" + c.name + ";";
        c.methods.removeIf(m -> m.name.equals("<init>") || m.name.equals("values") || m.name.equals("valueOf"));
        c.fields.removeIf(f -> f.name.equals("$VALUES"));
        MethodNode m = new MethodNode(Opcodes.ACC_PRIVATE, "<init>", "(Ljava/lang/String;I)V", null, null);
        m.visitVarInsn(Opcodes.ALOAD, 0);
        m.visitVarInsn(Opcodes.ALOAD, 1);
        m.visitVarInsn(Opcodes.ILOAD, 2);
        m.visitMethodInsn(Opcodes.INVOKESPECIAL, "java/lang/Enum", "<init>", "(Ljava/lang/String;I)V", false);
        m.visitVarInsn(Opcodes.ALOAD, 0);
        m.visitMethodInsn(Opcodes.INVOKESPECIAL, c.name, "modbench$fields", "()V", false);
        m.visitInsn(Opcodes.RETURN);
        m.visitMaxs(3, 3);
        c.methods.add(m);
        List<FieldNode> all = new ArrayList<>();
        for (FieldNode f : fixed) if (f.desc.equals(own)) all.add(f);
        c.fields.add(new FieldNode(Opcodes.ACC_PRIVATE | Opcodes.ACC_STATIC, "$VALUES", "[" + own, null, null));
        MethodNode s = new MethodNode(Opcodes.ACC_STATIC, "<clinit>", "()V", null, null);
        s.visitIntInsn(Opcodes.SIPUSH, all.size());
        s.visitTypeInsn(Opcodes.ANEWARRAY, c.name);
        s.visitFieldInsn(Opcodes.PUTSTATIC, c.name, "$VALUES", "[" + own);
        for (int i = 0; i < all.size(); i++) {
            FieldNode f = all.get(i);
            f.access |= Opcodes.ACC_ENUM | Opcodes.ACC_FINAL;
            s.visitTypeInsn(Opcodes.NEW, c.name);
            s.visitInsn(Opcodes.DUP);
            s.visitLdcInsn(f.name);
            s.visitIntInsn(Opcodes.SIPUSH, i);
            s.visitMethodInsn(Opcodes.INVOKESPECIAL, c.name, "<init>", "(Ljava/lang/String;I)V", false);
            s.visitFieldInsn(Opcodes.PUTSTATIC, c.name, f.name, own);
            s.visitFieldInsn(Opcodes.GETSTATIC, c.name, "$VALUES", "[" + own);
            s.visitIntInsn(Opcodes.SIPUSH, i);
            s.visitFieldInsn(Opcodes.GETSTATIC, c.name, f.name, own);
            s.visitInsn(Opcodes.AASTORE);
        }
        s.visitInsn(Opcodes.RETURN);
        s.visitMaxs(4, 0);
        c.methods.add(s);
        MethodNode v = new MethodNode(Opcodes.ACC_PUBLIC | Opcodes.ACC_STATIC, "values", "()[" + own, null, null);
        v.visitFieldInsn(Opcodes.GETSTATIC, c.name, "$VALUES", "[" + own);
        v.visitMethodInsn(Opcodes.INVOKEVIRTUAL, "[" + own, "clone", "()Ljava/lang/Object;", false);
        v.visitTypeInsn(Opcodes.CHECKCAST, "[" + own);
        v.visitInsn(Opcodes.ARETURN);
        v.visitMaxs(1, 0);
        c.methods.add(v);
        MethodNode of = new MethodNode(Opcodes.ACC_PUBLIC | Opcodes.ACC_STATIC, "valueOf", "(Ljava/lang/String;)" + own, null, null);
        of.visitLdcInsn(Type.getObjectType(c.name));
        of.visitVarInsn(Opcodes.ALOAD, 0);
        of.visitMethodInsn(Opcodes.INVOKESTATIC, "java/lang/Enum", "valueOf", "(Ljava/lang/Class;Ljava/lang/String;)Ljava/lang/Enum;", false);
        of.visitTypeInsn(Opcodes.CHECKCAST, c.name);
        of.visitInsn(Opcodes.ARETURN);
        of.visitMaxs(2, 1);
        c.methods.add(of);
    }

    // --- What a server must not get ---

    /** Client methods of a class that would replace a method that the server calls. */
    private void drop() {
        known.forEach((name, info) -> {
            if (info.client) return;
            for (String m : info.ofClient) {
                if (SHOWN.contains(m.substring(0, m.indexOf(' ')))) continue;
                if (m.startsWith("<") || (info.access & Opcodes.ACC_INTERFACE) != 0) continue;
                if (replaces(info, m, new HashSet<>())) dropped.add(name + " " + m);
            }
        });
    }

    private boolean replaces(Info info, String member, Set<Info> seen) {
        List<String> above = new ArrayList<>(Arrays.asList(info.interfaces));
        if (info.parent != null) above.add(info.parent);
        for (String a : above) {
            Info up = known.get(a);
            if (up == null || !seen.add(up)) continue;
            Integer access = up.members.get(member);
            if (access != null && !up.client && !up.ofClient.contains(member) && (access & (Opcodes.ACC_ABSTRACT | Opcodes.ACC_STATIC | Opcodes.ACC_PRIVATE)) == 0) return true;
            if (replaces(up, member, seen)) return true;
        }
        return false;
    }

    // --- Files ---

    private void write(Path out) throws IOException {
        Path folder = out.resolve("fakeclient");
        Files.createDirectories(folder);
        for (ClassNode c : made.values()) {
            ClassWriter w = new ClassWriter(0);
            c.accept(w);
            Path file = folder.resolve(c.name + ".class");
            Files.createDirectories(file.getParent());
            Files.write(file, w.toByteArray());
        }
        Files.write(folder.resolve("names.txt"), made.keySet(), StandardCharsets.UTF_8);
        Files.write(folder.resolve("missing.txt"), missing, StandardCharsets.UTF_8);
        Files.write(folder.resolve("dropped.txt"), dropped, StandardCharsets.UTF_8);
        Files.write(folder.resolve("unnamed.txt"), unnamed, StandardCharsets.UTF_8);
        Files.write(out.resolve("notes.txt"), notes, StandardCharsets.UTF_8);
        Files.write(out.resolve("asked.txt"), asked, StandardCharsets.UTF_8);
        List<String> roots = new ArrayList<>();
        for (ClassNode c : made.values()) {
            if (hand.containsKey(c.name) || known.containsKey(c.name) || !c.superName.equals("java/lang/Object") || (c.access & (Opcodes.ACC_INTERFACE | Opcodes.ACC_ENUM)) != 0) continue;
            roots.add(c.name);
        }
        Files.write(out.resolve("unsure.txt"), roots, StandardCharsets.UTF_8);
        System.out.println(made.size() + " classes of the client, " + hand.size() + " of them written by hand; the server lacks " + missing.size() + " members and must not get " + dropped.size());
    }

    public static void main(String[] a) throws IOException {
        MakeFakes m = new MakeFakes();
        try (ZipFile forge = new ZipFile(a[0]); ZipFile server = new ZipFile(a[1])) {
            m.names(forge);
            if (a.length == 3) {
                m.game(forge, server, Paths.get(a[2]));
                return;
            }
            m.hand(Paths.get(a[3]));
            m.game(forge, server, null);
        }
        m.mods(Paths.get(a[2]));
        m.make();
        m.write(Paths.get(a[4]));
    }
}
