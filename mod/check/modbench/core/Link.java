package modbench.core;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.net.URLClassLoader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;
import org.objectweb.asm.ClassReader;
import org.objectweb.asm.ClassWriter;
import org.objectweb.asm.tree.AnnotationNode;
import org.objectweb.asm.tree.ClassNode;

/**
 * Links every class of the mods as a server sees it, once as it is and once with ClientTransformer, and lists what only fails with it.
 * mod/check_sides.sh runs it: the game itself would need minutes to find one such class at a time.
 */
public final class Link {
    private static final class Loader extends URLClassLoader {
        private final Path whole;
        private final List<ZipFile> mods;
        int changed;

        /** With the folder of the whole game, the client's code is there as well. */
        Loader(Path whole, List<ZipFile> mods, URL[] game) {
            super(game, null);
            this.whole = whole;
            this.mods = mods;
        }

        @Override
        protected Class<?> findClass(String name) throws ClassNotFoundException {
            String type = name.replace('.', '/');
            if (whole != null) {
                byte[] b = ClientTransformer.fake(type);
                Path file = whole.resolve(type + ".class");
                try {
                    if (b == null && Files.exists(file)) b = ClientTransformer.change(type, Files.readAllBytes(file));
                } catch (IOException x) {
                    throw new ClassNotFoundException(name, x);
                }
                if (b != null) return defineClass(name, b, 0, b.length);
            }
            for (ZipFile z : mods) {
                ZipEntry e = z.getEntry(type + ".class");
                if (e == null) continue;
                try {
                    byte[] original = read(z, e);
                    byte[] b = whole == null ? strip(original) : ClientTransformer.change(type, original);
                    if (b == null) throw new ClassNotFoundException(name + " is for the client");
                    if (b != original) changed++;
                    return defineClass(name, b, 0, b.length);
                } catch (IOException x) {
                    throw new ClassNotFoundException(name, x);
                }
            }
            return super.findClass(name);
        }
    }

    private static final Pattern WHY = Pattern.compile("Type .* is not assignable to .*");

    private Link() { }

    private static byte[] read(ZipFile z, ZipEntry e) throws IOException {
        try (InputStream in = z.getInputStream(e)) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] b = new byte[65536];
            for (int n; (n = in.read(b)) > 0;) out.write(b, 0, n);
            return out.toByteArray();
        }
    }

    private static boolean client(List<AnnotationNode> all) {
        for (AnnotationNode a : all == null ? Collections.<AnnotationNode>emptyList() : all) {
            if (!a.desc.equals("Lnet/minecraftforge/fml/relauncher/SideOnly;")) continue;
            for (Object v : a.values) if (v instanceof String[] && ((String[]) v)[1].equals("CLIENT")) return true;
        }
        return false;
    }

    /** What Forge does on a server. */
    private static byte[] strip(byte[] b) {
        ClassNode c = new ClassNode();
        new ClassReader(b).accept(c, 0);
        if (client(c.visibleAnnotations)) return null;
        boolean fields = c.fields.removeIf(f -> client(f.visibleAnnotations));
        if (!c.methods.removeIf(m -> client(m.visibleAnnotations)) && !fields) return b;
        ClassWriter w = new ClassWriter(0);
        c.accept(w);
        return w.toByteArray();
    }

    /** getDeclaredMethods links a class without running its code. */
    private static Throwable link(ClassLoader l, String name) {
        try {
            Class.forName(name, false, l).getDeclaredMethods();
            return null;
        } catch (Throwable e) {  // signed jars throw a SecurityException
            return e;
        }
    }

    /** Arguments: the class path of the game, the jars of the mods, and the folder of the whole game (mod/build_client.sh). */
    public static void main(String[] args) throws IOException {
        List<URL> game = new ArrayList<>();
        List<ZipFile> mods = new ArrayList<>();
        for (String s : args[0].split(":")) game.add(Paths.get(s).toUri().toURL());
        for (String s : args[1].split(":")) mods.add(new ZipFile(s));
        Loader with = new Loader(Paths.get(args[2]), mods, game.toArray(new URL[0]));
        Loader without = new Loader(null, mods, game.toArray(new URL[0]));
        int all = 0;
        int worse = 0;
        int better = 0;
        for (ZipFile z : mods) {
            for (ZipEntry e : Collections.list(z.entries())) {
                String name = e.getName();
                if (!name.endsWith(".class") || name.startsWith("META-INF") || name.contains("module-info")) continue;
                name = name.substring(0, name.length() - 6).replace('/', '.');
                all++;
                Throwable now = link(with, name);
                Throwable before = link(without, name);
                if (now == null && before != null) better++;
                if (now == null || before != null) continue;
                worse++;
                Matcher why = WHY.matcher(now.toString());
                System.out.println(z.getName().replaceAll(".*/", "") + " " + name + ": " + now.toString().split("\n")[0] + (why.find() ? ": " + why.group() : ""));
            }
        }
        System.out.println(all + " classes, " + with.changed + " changed, " + worse + " worse, " + better + " better");
    }
}
