package modbench.play;

import java.io.IOException;
import java.io.InputStream;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.Collections;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.stream.Collectors;
import java.util.stream.Stream;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;
import net.minecraft.item.ItemStack;
import net.minecraft.util.text.translation.I18n;
import net.minecraft.util.text.translation.LanguageMap;
import net.minecraftforge.fml.common.Loader;

/** Item names as the tooltip shows them. */
public final class Names {
    private static final Pattern LANG = Pattern.compile("assets/([^/]+)/lang/en_(?:us|US)\\.lang");

    private Names() { }

    /**
     * Give the server the texts that only a client loads. A server reads a mod's texts only from the folder with the name of the mod,
     * and some mods keep them in another one. The property modbench.lang names the folder with the files of the pack itself,
     * MOD/lang/en_us.lang: names of its own items, quests. Without it such names stay keys. ModBench calls this before the scripts of the pack run, because
     * they write texts into tooltips and recipes, and Campaign when a player joins.
     */
    public static void load() throws IOException {
        List<Path> jars;
        try (Stream<Path> files = Files.walk(Paths.get("mods"))) {
            jars = files.filter(f -> f.toString().endsWith(".jar")).sorted().collect(Collectors.toList());
        }
        for (Path jar : jars) {
            try (ZipFile z = new ZipFile(jar.toFile())) {
                for (ZipEntry e : Collections.list(z.entries())) {
                    Matcher m = LANG.matcher(e.getName());
                    if (!m.matches() || Loader.isModLoaded(m.group(1))) continue;
                    try (InputStream in = z.getInputStream(e)) {
                        LanguageMap.inject(in);
                    }
                }
            }
        }
        String folder = System.getProperty("modbench.lang");
        if (folder == null) return;
        try (DirectoryStream<Path> files = Files.newDirectoryStream(Paths.get(folder))) {
            for (Path mod : files) {
                Path file = mod.resolve("lang/en_us.lang");
                if (!Files.exists(file)) continue;
                try (InputStream in = Files.newInputStream(file)) {
                    LanguageMap.inject(in);
                }
            }
        }
    }

    /** The names of the pack's own items are in the client's resource files, so without those they fall back to the id. */
    public static String of(ItemStack s) {
        return known(plain(s.func_82833_r()), String.valueOf(s.func_77973_b().getRegistryName()));
    }

    static String known(String name, String id) {
        return name.matches("(item|tile|fluid)\\..*") ? id.substring(id.indexOf(':') + 1) : name;
    }

    /** A text of the quest book, which can be a key of the resource files. */
    @SuppressWarnings("deprecation")
    static String quest(String text) {
        return I18n.func_94522_b(text) ? I18n.func_74838_a(text).replace("%n", "\n").replace("%%", "%") : text;
    }

    /** Without colour codes, also those that Tinkers' Construct makes from private characters. */
    public static String plain(String text) {
        return text == null ? "" : text.replaceAll("\u00a7.|[\ue000-\uf8ff]", "").replace("\\n", " ").trim();
    }

    /** The text for a translation key, without colour codes. */
    @SuppressWarnings("deprecation")
    public static String translated(String key) {
        return key == null ? "" : plain(I18n.func_74838_a(key));
    }
}
