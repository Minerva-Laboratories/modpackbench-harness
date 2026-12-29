package modbench.core;

import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.net.URLClassLoader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;
import java.util.stream.Stream;
import org.objectweb.asm.ClassReader;
import org.objectweb.asm.Handle;
import org.objectweb.asm.tree.AbstractInsnNode;
import org.objectweb.asm.tree.AnnotationNode;
import org.objectweb.asm.tree.ClassNode;
import org.objectweb.asm.tree.FieldInsnNode;
import org.objectweb.asm.tree.FieldNode;
import org.objectweb.asm.tree.InvokeDynamicInsnNode;
import org.objectweb.asm.tree.MethodInsnNode;
import org.objectweb.asm.tree.MethodNode;

/**
 * Finds what our own classes call and a server does not have: the compiler sees the methods that Forge removes there.
 * mod/check_sides.sh runs it.
 */
public final class Sides {
    private static final Map<String, ClassNode> SEEN = new HashMap<>();
    private static URLClassLoader from;
    /** The server of the pack has the client's code too (mod/fake). */
    private static boolean whole;

    private Sides() { }

    private static ClassNode node(String name) {
        return SEEN.computeIfAbsent(name, n -> {
            URL at = from.findResource(n + ".class");
            if (at == null) at = ClassLoader.getSystemResource(n + ".class");
            if (at == null) return new ClassNode();
            try (InputStream in = at.openStream()) {
                ClassNode c = new ClassNode();
                new ClassReader(in).accept(c, ClassReader.SKIP_DEBUG);
                return c;
            } catch (IOException e) {
                throw new IllegalStateException(e);
            }
        });
    }

    private static boolean client(List<AnnotationNode> all) {
        if (whole) return false;
        for (AnnotationNode a : all == null ? Collections.<AnnotationNode>emptyList() : all) {
            if (!a.desc.equals("Lnet/minecraftforge/fml/relauncher/SideOnly;")) continue;
            for (Object v : a.values) if (v instanceof String[] && ((String[]) v)[1].equals("CLIENT")) return true;
        }
        return false;
    }

    /** Null when a server has the member, or else why not. */
    private static String missing(String owner, String name, String desc) {
        if (owner.startsWith("[") || owner.startsWith("java/") || owner.startsWith("javax/") || owner.startsWith("com/sun/")) return null;
        ClassNode c = node(owner);
        if (c.name == null) return "no class " + owner;
        if (client(c.visibleAnnotations)) return owner + " is for the client";
        for (MethodNode m : c.methods) if (m.name.equals(name) && m.desc.equals(desc)) return client(m.visibleAnnotations) ? "for the client" : null;
        for (FieldNode f : c.fields) if (f.name.equals(name) && f.desc.equals(desc)) return client(f.visibleAnnotations) ? "for the client" : null;
        List<String> parents = new ArrayList<>(c.interfaces);
        if (c.superName != null) parents.add(0, c.superName);
        String why = "no such member";
        for (String parent : parents) {
            if (parent.startsWith("java/")) {
                if (!parent.equals("java/lang/Object") || Stream.of(Object.class.getDeclaredMethods()).anyMatch(m -> m.getName().equals(name))) return null;
                continue;
            }
            String w = missing(parent, name, desc);
            if (w == null) return null;
            why = w;
        }
        return why;
    }

    /** Arguments: the folder with our classes, the class path of the game, the jars of the mods, and "client" for a pack with the client's code. */
    public static void main(String[] args) throws IOException {
        whole = args.length > 3;
        List<URL> all = new ArrayList<>();
        for (String s : (args[0] + "/:" + args[1] + ":" + args[2]).split(":")) all.add(Paths.get(s).toUri().toURL());
        from = new URLClassLoader(all.toArray(new URL[0]), null);
        List<Path> ours;
        try (Stream<Path> files = Files.walk(Paths.get(args[0]))) {
            ours = files.filter(f -> f.toString().endsWith(".class")).collect(Collectors.toList());
        }
        int calls = 0;
        int bad = 0;
        for (Path file : ours) {
            ClassNode c = new ClassNode();
            new ClassReader(Files.readAllBytes(file)).accept(c, ClassReader.SKIP_DEBUG);
            for (MethodNode m : c.methods) {
                for (AbstractInsnNode i = m.instructions.getFirst(); i != null; i = i.getNext()) {
                    List<String[]> used = new ArrayList<>();
                    if (i instanceof MethodInsnNode) used.add(new String[] {((MethodInsnNode) i).owner, ((MethodInsnNode) i).name, ((MethodInsnNode) i).desc});
                    if (i instanceof FieldInsnNode) used.add(new String[] {((FieldInsnNode) i).owner, ((FieldInsnNode) i).name, ((FieldInsnNode) i).desc});
                    if (i instanceof InvokeDynamicInsnNode) {
                        for (Object a : ((InvokeDynamicInsnNode) i).bsmArgs) {
                            if (a instanceof Handle) used.add(new String[] {((Handle) a).getOwner(), ((Handle) a).getName(), ((Handle) a).getDesc()});
                        }
                    }
                    for (String[] u : used) {
                        calls++;
                        String why = missing(u[0], u[1], u[2]);
                        if (why == null) continue;
                        bad++;
                        System.out.println(c.name + "." + m.name + " uses " + u[0] + "." + u[1] + u[2] + ": " + why);
                    }
                }
            }
        }
        System.out.println(calls + " uses in " + ours.size() + " classes of ours, " + bad + " that a server does not have");
    }
}
