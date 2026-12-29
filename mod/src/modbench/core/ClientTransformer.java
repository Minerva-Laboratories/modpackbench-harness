package modbench.core;

import java.io.BufferedReader;
import java.io.ByteArrayOutputStream;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.lang.reflect.Field;
import java.net.URL;
import java.net.URLConnection;
import java.net.URLStreamHandler;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import net.minecraft.launchwrapper.IClassTransformer;
import net.minecraft.launchwrapper.Launch;
import org.objectweb.asm.ClassReader;
import org.objectweb.asm.ClassWriter;
import org.objectweb.asm.MethodVisitor;
import org.objectweb.asm.Opcodes;
import org.objectweb.asm.Type;
import org.objectweb.asm.commons.ClassRemapper;
import org.objectweb.asm.commons.SimpleRemapper;
import org.objectweb.asm.tree.AbstractInsnNode;
import org.objectweb.asm.tree.AnnotationNode;
import org.objectweb.asm.tree.ClassNode;
import org.objectweb.asm.tree.FieldInsnNode;
import org.objectweb.asm.tree.FrameNode;
import org.objectweb.asm.tree.InsnList;
import org.objectweb.asm.tree.InsnNode;
import org.objectweb.asm.tree.JumpInsnNode;
import org.objectweb.asm.tree.LabelNode;
import org.objectweb.asm.tree.MethodInsnNode;
import org.objectweb.asm.tree.MethodNode;
import org.objectweb.asm.tree.VarInsnNode;

/**
 * Lets the code that mods have for the client load on a server, so that tooltips, the recipe viewer and the windows of the mods can be asked
 * what they would show. CorePlugin has switched off the part of Forge that cuts this code out of every class. mod/fake/tool/MakeFakes.java
 * has looked through all mods of the pack and made the files in fakeclient/ of our jar: a stand-in for every class of the client that they use,
 * what the server lacks of the other classes of the game, and the few methods that a server must not get. Nothing of the server calls this
 * code, so the game itself stays as it is.
 */
public final class ClientTransformer implements IClassTransformer {
    /** The player and the world of the client are those of the server. */
    static final Map<String, String> SAME = new HashMap<>();
    static final SimpleRemapper NAMES = new SimpleRemapper(SAME);
    private static final String HELPER = "modbench/core/Missing";
    private static final String KEY = "Lnet/minecraft/client/settings/KeyBinding;";
    /** "OWNER NAME DESC" of what mods use of the game's own classes and a server does not have. */
    private static final Set<String> MISSING = new HashSet<>();
    /** "OWNER NAME DESC" of client methods of mods that would replace a method of the server. */
    private static final Set<String> DROPPED = new HashSet<>();
    /** "OWNER SHORT DESC" of members of the client in the game's own classes, and their names. */
    private static final Map<String, String> UNNAMED = new HashMap<>();
    /** The methods of Missing.java, "NAME DESC". */
    private static final Set<String> HELPERS = new HashSet<>();
    /** The classes that have a stand-in. */
    private static final Set<String> FAKES = new HashSet<>();

    static {
        for (String player : new String[] {"EntityPlayerSP", "AbstractClientPlayer", "EntityOtherPlayerMP"}) SAME.put("net/minecraft/client/entity/" + player, "net/minecraft/entity/player/EntityPlayer");
        SAME.put("net/minecraft/client/multiplayer/WorldClient", "net/minecraft/world/World");
        lines("missing.txt", MISSING);
        lines("dropped.txt", DROPPED);
        lines("names.txt", FAKES);
        Set<String> all = new HashSet<>();
        lines("unnamed.txt", all);
        for (String l : all) UNNAMED.put(l.substring(0, l.lastIndexOf(' ')), l.substring(l.lastIndexOf(' ') + 1));
        byte[] helper = file("/" + HELPER + ".class");
        if (helper != null) for (MethodNode m : read(helper, ClassReader.SKIP_CODE).methods) HELPERS.add(m.name + " " + m.desc);
    }

    private static void lines(String name, Set<String> to) {
        byte[] b = file("/fakeclient/" + name);
        if (b == null) return;
        try (BufferedReader in = new BufferedReader(new InputStreamReader(new java.io.ByteArrayInputStream(b), StandardCharsets.UTF_8))) {
            in.lines().forEach(to::add);
        } catch (IOException e) {
            throw new IllegalStateException(e);
        }
    }

    private static byte[] file(String path) {
        try (InputStream in = ClientTransformer.class.getResourceAsStream(path)) {
            if (in == null) return null;
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] b = new byte[65536];
            for (int n; (n = in.read(b)) > 0;) out.write(b, 0, n);
            return out.toByteArray();
        } catch (IOException e) {
            throw new IllegalStateException(e);
        }
    }

    /** The jar of Forge has the real ones, so their stand-ins come from transform. */
    private static boolean ofForge(String type) {
        return type.startsWith("net/minecraftforge/");
    }

    /** The stand-in for a class of the client, or null. */
    static byte[] fake(String type) {
        return FAKES.contains(type) ? file("/fakeclient/" + type + ".class") : null;
    }

    /**
     * From now on the class loader finds the stand-ins, and does not show them to the transformers of the mods, which look for the real ones. This
     * waits for the start of the game, because some mods look for the client before that to see on which side they are.
     */
    private static void start() {
        try {
            Launch.classLoader.addURL(new URL("modbench", "", -1, "/", new URLStreamHandler() {
                @Override
                protected URLConnection openConnection(URL url) throws IOException {
                    // The class loader asks here for everything, also for what it is asked in the next line.
                    if (!FAKES.contains(url.getPath().replaceAll("^/|\\.class$", ""))) throw new FileNotFoundException(url.getPath());
                    return ClientTransformer.class.getResource("/fakeclient" + url.getPath()).openConnection();
                }
            }));
            for (String type : FAKES) if (!ofForge(type)) Launch.classLoader.addTransformerExclusion(type.replace('/', '.'));
            // Classes that somebody has looked for before get another chance.
            Field f = Launch.classLoader.getClass().getDeclaredField("invalidClasses");
            f.setAccessible(true);
            ((Set<?>) f.get(Launch.classLoader)).clear();
        } catch (IOException | ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }

    @Override
    public byte[] transform(String name, String transformedName, byte[] bytes) {
        String type = transformedName.replace('.', '/');
        if (type.equals("net/minecraft/server/MinecraftServer")) start();
        if (bytes == null || type.startsWith("modbench/")) return bytes;
        if (ofForge(type) && FAKES.contains(type)) return fake(type);
        try {
            return change(type, bytes);
        } catch (RuntimeException e) {
            System.err.println("[modbench] " + transformedName + " stays as it is: " + e);
            return bytes;
        }
    }

    static byte[] change(String type, byte[] bytes) {
        ClassNode c = read(bytes, 0);
        boolean changed = c.name.startsWith("net/minecraft/network/") && constructors(c);
        // Forge would also refuse whole classes of the client. Here they may load.
        changed |= !client(c.visibleAnnotations) && c.methods.removeIf(m -> client(m.visibleAnnotations) && DROPPED.contains(type + " " + m.name + " " + m.desc));
        for (MethodNode m : c.methods) changed |= client(m.visibleAnnotations) && m.visibleAnnotations.removeIf(ClientTransformer::listens);
        for (MethodNode m : c.methods) changed |= replace(m);
        if (c.name.equals("net/minecraft/entity/player/EntityPlayer")) changed |= hook(c, "openGui", "opens");
        if (c.name.equals("net/minecraft/entity/player/EntityPlayerMP")) changed |= hook(c, "func_71053_j", "closes");
        if (c.name.equals("net/minecraft/server/MinecraftServer")) changed |= hook(c, "func_152345_ab", "works");
        if (c.name.equals("hellfirepvp/astralsorcery/client/util/RenderConstellation")) changed |= stars(c);
        String text = new String(bytes, StandardCharsets.ISO_8859_1);
        boolean other = false;
        for (String x : SAME.keySet()) other |= text.contains(x);
        if (other) {
            ClassNode made = new ClassNode();
            read(changed ? write(c) : bytes, ClassReader.EXPAND_FRAMES).accept(new ClassRemapper(made, NAMES));
            return write(made);
        }
        return changed ? write(c) : bytes;
    }

    static boolean client(List<AnnotationNode> all) {
        if (all == null) return false;
        for (AnnotationNode a : all) {
            if (!a.desc.equals("Lnet/minecraftforge/fml/relauncher/SideOnly;") || a.values == null) continue;
            for (Object v : a.values) if (v instanceof String[] && ((String[]) v)[1].equals("CLIENT")) return true;
        }
        return false;
    }

    /** Without this, Forge does not call the method. */
    private static boolean listens(AnnotationNode a) {
        return a.desc.endsWith("/SubscribeEvent;") || a.desc.endsWith("/Mod$EventHandler;");
    }

    /** Messages that only the client makes have no constructor with their content. Missing.java fills them. */
    private static boolean constructors(ClassNode c) {
        String filler = c.name.substring(c.name.lastIndexOf('/') + 1) + "_init (L" + c.name + ";";
        boolean changed = false;
        for (String h : HELPERS) {
            if (!h.startsWith(filler)) continue;
            String desc = "(" + h.substring(filler.length());
            if (c.methods.stream().anyMatch(m -> m.name.equals("<init>") && m.desc.equals(desc))) continue;
            MethodVisitor m = c.visitMethod(Opcodes.ACC_PUBLIC, "<init>", desc, null, null);
            m.visitCode();
            m.visitVarInsn(Opcodes.ALOAD, 0);
            m.visitMethodInsn(Opcodes.INVOKESPECIAL, c.name, "<init>", "()V", false);
            m.visitVarInsn(Opcodes.ALOAD, 0);
            int at = 1;
            for (Type t : Type.getArgumentTypes(desc)) {
                m.visitVarInsn(t.getOpcode(Opcodes.ILOAD), at);
                at += t.getSize();
            }
            m.visitMethodInsn(Opcodes.INVOKESTATIC, HELPER, filler.substring(0, filler.indexOf(' ')), h.substring(h.indexOf(' ') + 1), false);
            m.visitInsn(Opcodes.RETURN);
            m.visitMaxs(at, at);
            m.visitEnd();
            changed = true;
        }
        return changed;
    }

    /** The method asks ClientSide first, and ends when that has done the work. One with an answer then answers yes. */
    private static boolean hook(ClassNode c, String name, String to) {
        for (MethodNode m : c.methods) {
            if (!m.name.equals(name)) continue;
            InsnList first = new InsnList();
            first.add(new VarInsnNode(Opcodes.ALOAD, 0));
            int at = 1;
            for (Type t : Type.getArgumentTypes(m.desc)) {
                first.add(new VarInsnNode(t.getOpcode(Opcodes.ILOAD), at));
                at += t.getSize();
            }
            LabelNode go = new LabelNode();
            String self = c.name.endsWith("MinecraftServer") ? "Lnet/minecraft/server/MinecraftServer;" : "Lnet/minecraft/entity/player/EntityPlayer;";
            first.add(new MethodInsnNode(Opcodes.INVOKESTATIC, "modbench/core/ClientSide", to, "(" + self + m.desc.substring(1).replace(")V", ")Z"), false));
            first.add(new JumpInsnNode(Opcodes.IFEQ, go));
            if (m.desc.endsWith(")Z")) first.add(new InsnNode(Opcodes.ICONST_1));
            first.add(new InsnNode(m.desc.endsWith(")Z") ? Opcodes.IRETURN : Opcodes.RETURN));
            first.add(go);
            first.add(new FrameNode(Opcodes.F_SAME, 0, null, 0, null));
            m.instructions.insert(first);
            m.maxStack = Math.max(m.maxStack, at);
        }
        return true;
    }

    /** Drawn.java hears which stars a screen of Astral Sorcery shows. */
    private static boolean stars(ClassNode c) {
        boolean changed = false;
        for (MethodNode m : c.methods) {
            if (!m.name.equals("renderConstellationIntoGUI") || !m.desc.startsWith("(Ljava/awt/Color;L")) continue;
            for (AbstractInsnNode i : m.instructions.toArray()) {
                if (i.getOpcode() != Opcodes.ARETURN) continue;
                InsnList tell = new InsnList();
                tell.add(new InsnNode(Opcodes.DUP));
                tell.add(new VarInsnNode(Opcodes.ALOAD, 1));
                tell.add(new VarInsnNode(Opcodes.ILOAD, 10));  // after the color, the constellation, x, y, z, width, height, the breadth (two places) and the brightness
                tell.add(new MethodInsnNode(Opcodes.INVOKESTATIC, "net/minecraft/client/gui/Drawn", "constellation", "(Ljava/util/Map;Ljava/lang/Object;Z)V", false));
                m.instructions.insertBefore(i, tell);
                m.maxStack += 3;
                changed = true;
            }
        }
        return changed;
    }

    /** What the server lacks goes to a method of Missing.java, or gives nothing. */
    private static boolean replace(MethodNode m) {
        boolean changed = false;
        for (AbstractInsnNode i = m.instructions.getFirst(); i != null; i = i.getNext()) {
            InsnList with = null;
            if (i instanceof MethodInsnNode) {
                MethodInsnNode call = (MethodInsnNode) i;
                String whole = call.name.length() > 3 ? null : UNNAMED.get(call.owner + " " + call.name + " " + call.desc);
                if (whole != null) {
                    call.name = whole;
                    changed = true;
                }
                if (!MISSING.contains(call.owner + " " + call.name + " " + call.desc)) continue;
                boolean fixed = call.getOpcode() == Opcodes.INVOKESTATIC;
                with = helper(call.owner, call.name, fixed ? call.desc : "(L" + call.owner + ";" + call.desc.substring(1));
                if (with == null) {
                    with = new InsnList();
                    Type[] arguments = Type.getArgumentTypes(call.desc);
                    for (int n = arguments.length - 1; n >= 0; n--) with.add(new InsnNode(arguments[n].getSize() == 2 ? Opcodes.POP2 : Opcodes.POP));
                    if (!fixed) with.add(new InsnNode(Opcodes.POP));
                    with.add(nothing(Type.getReturnType(call.desc)));
                }
            } else if (i instanceof FieldInsnNode) {
                FieldInsnNode f = (FieldInsnNode) i;
                String whole = f.name.length() > 3 ? null : UNNAMED.get(f.owner + " " + f.name + " " + f.desc);
                if (whole != null) {
                    f.name = whole;
                    changed = true;
                }
                if (f.getOpcode() == Opcodes.GETSTATIC && f.desc.equals(KEY)) {  // only the client makes the keys of the mods
                    m.instructions.insert(f, new MethodInsnNode(Opcodes.INVOKESTATIC, HELPER, "key", "(" + KEY + ")" + KEY, false));
                    i = i.getNext();
                    changed = true;
                    continue;
                }
                if (!MISSING.contains(f.owner + " " + f.name + " " + f.desc)) continue;
                boolean put = f.getOpcode() == Opcodes.PUTFIELD || f.getOpcode() == Opcodes.PUTSTATIC;
                boolean fixed = f.getOpcode() == Opcodes.GETSTATIC || f.getOpcode() == Opcodes.PUTSTATIC;
                with = put ? null : helper(f.owner, f.name, (fixed ? "()" : "(L" + f.owner + ";)") + f.desc);
                if (with == null) {
                    with = new InsnList();
                    if (put) with.add(new InsnNode(Type.getType(f.desc).getSize() == 2 ? Opcodes.POP2 : Opcodes.POP));
                    if (!fixed) with.add(new InsnNode(Opcodes.POP));
                    with.add(nothing(put ? Type.VOID_TYPE : Type.getType(f.desc)));
                }
            }
            if (with == null) continue;
            AbstractInsnNode last = with.getLast();
            m.instructions.insert(i, with);
            m.instructions.remove(i);
            i = last;
            changed = true;
        }
        return changed;
    }

    /** A call of the method of Missing.java that stands for this one, or null. Its name has the class, as in ItemStack_func_82840_a. */
    private static InsnList helper(String owner, String name, String desc) {
        String mapped = NAMES.mapMethodDesc(desc);
        String ours = NAMES.map(owner) == null ? owner : NAMES.map(owner);
        String wanted = ours.substring(ours.lastIndexOf('/') + 1) + "_" + name;
        if (!HELPERS.contains(wanted + " " + mapped)) return null;
        InsnList l = new InsnList();
        l.add(new MethodInsnNode(Opcodes.INVOKESTATIC, HELPER, wanted, mapped, false));
        return l;
    }

    /** Null, zero or false. */
    private static AbstractInsnNode nothing(Type type) {
        switch (type.getSort()) {
            case Type.VOID: return new InsnNode(Opcodes.NOP);  // two frames may not fall together
            case Type.LONG: return new InsnNode(Opcodes.LCONST_0);
            case Type.DOUBLE: return new InsnNode(Opcodes.DCONST_0);
            case Type.FLOAT: return new InsnNode(Opcodes.FCONST_0);
            case Type.OBJECT: case Type.ARRAY: return new InsnNode(Opcodes.ACONST_NULL);
            default: return new InsnNode(Opcodes.ICONST_0);
        }
    }

    static ClassNode read(byte[] bytes, int how) {
        ClassNode c = new ClassNode();
        new ClassReader(bytes).accept(c, how);
        return c;
    }

    static byte[] write(ClassNode c) {
        ClassWriter w = new ClassWriter(0);
        c.accept(w);
        return w.toByteArray();
    }
}
