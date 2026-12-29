package net.minecraft.client.resources;

/** English, the language that the texts of the screens are read in. */
public class Language implements Comparable<Language> {
    /** The code, by which a mod looks for its book. */
    public String func_135034_a() {
        return "en_us";
    }

    @Override
    public String toString() {
        return "English (US)";
    }

    @Override
    public int compareTo(Language other) {
        return 0;
    }
}
