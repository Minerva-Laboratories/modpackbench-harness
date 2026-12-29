package net.minecraft.client.resources;

import java.util.SortedSet;
import java.util.TreeSet;

public class LanguageManager {
    private final Language english = new Language();

    public Language func_135041_c() {
        return english;
    }

    public SortedSet<Language> func_135040_d() {
        SortedSet<Language> all = new TreeSet<>();
        all.add(english);
        return all;
    }

    public Language func_191960_a(String code) {
        return english;
    }
}
