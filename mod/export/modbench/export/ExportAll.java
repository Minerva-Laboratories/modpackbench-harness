package modbench.export;

import java.io.File;
import java.util.ArrayList;
import java.util.Enumeration;
import java.util.List;
import java.util.jar.JarEntry;
import java.util.jar.JarFile;
import net.minecraft.launchwrapper.IClassNameTransformer;
import net.minecraft.launchwrapper.IClassTransformer;
import net.minecraft.launchwrapper.Launch;

/**
 * Loads every class of the game once, so that Forge writes it to CLASSLOADER_TEMP as a running server would see it
 * (legacy.debugClassLoadingSave). No class is initialised, and no server starts.
 */
public final class ExportAll {
    private ExportAll() { }

    public static void main(String[] args) throws Exception {
        IClassNameTransformer names = null;
        for (IClassTransformer t : Launch.classLoader.getTransformers()) if (t instanceof IClassNameTransformer) names = (IClassNameTransformer) t;
        List<String> failed = new ArrayList<>();
        int done = 0;
        int forge = 0;
        for (String file : System.getProperty("modbench.jars").split(File.pathSeparator)) {
            try (JarFile jar = new JarFile(file)) {
                for (Enumeration<JarEntry> all = jar.entries(); all.hasMoreElements();) {
                    String name = all.nextElement().getName();
                    // The game's own classes, which have short names without a package or are in net/minecraft, and Forge.
                    boolean ofForge = name.startsWith("net/minecraftforge/");
                    if (!name.endsWith(".class") || name.contains("/") && !name.startsWith("net/minecraft/") && !ofForge) continue;
                    String real = names.remapClassName(name.substring(0, name.length() - 6).replace('/', '.'));
                    try {
                        Class.forName(real, false, Launch.classLoader);
                        if (ofForge) forge++; else done++;
                    } catch (ClassNotFoundException | LinkageError | RuntimeException e) {
                        // Forge's jar also has classes for the client.
                        if (!ofForge) failed.add(real + ": " + e);
                    }
                }
            }
        }
        System.out.println("[modbench] exported " + done + " classes, " + failed.size() + " failed " + failed + ", " + forge + " of Forge");
    }
}
