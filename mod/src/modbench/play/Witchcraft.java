package modbench.play;

import com.bewitchment.api.registry.Ritual;
import com.bewitchment.client.integration.jei.category.RitualCategory;
import java.lang.reflect.Field;
import java.util.Collection;
import modbench.ModBench;

/** Bewitchment: the chalk circles of the rituals. The recipe viewer draws them as rings in colours, and the Book of Shadows shows how large they are. */
final class Witchcraft implements Part {
    private static final String[] CHALK = {"focal chalk", "ritual chalk", "fiery chalk", "phasing chalk", "any chalk but focal"};
    private static final String[] RINGS = {"small", "medium", "large"};
    private final Field circles;

    Witchcraft() throws NoSuchFieldException {
        circles = ModBench.findField(RitualCategory.Wrapper.class, "circles");
    }

    @Override
    public void viewerText(Object recipe, Collection<String> lines) {
        if (!(recipe instanceof RitualCategory.Wrapper)) return;
        int[] kinds;
        try {
            kinds = (int[]) circles.get(recipe);
        } catch (IllegalAccessException e) {
            throw new IllegalStateException(e);
        }
        StringBuilder text = new StringBuilder("Circles: focal chalk in the middle");
        for (int i = 0; i < RINGS.length; i++) if (kinds[i] > 0) text.append(", ").append(RINGS[i]).append(" ring of ").append(CHALK[Math.min(kinds[i], 4)]);
        lines.add(text.toString());
    }

    @Override
    public void structures(Structures out) {
        Structures.Layout l = out.layout("bewitchment:ritual_circles").note("Bewitchment. Draw the glyphs on the ground with chalk. A ritual says which rings it wants and of which chalk; leave the "
                + "others away. Put its items on the glyph in the middle one by one, then click it with an empty hand. It takes its power from a witches' altar nearby.");
        l.put(0, 0, 0, "glyph in the middle, focal chalk");
        int[][][] rings = {Ritual.small, Ritual.medium, Ritual.large};
        for (int i = 0; i < rings.length; i++) {
            int half = rings[i].length / 2;
            for (int x = 0; x < rings[i].length; x++) {
                for (int z = 0; z < rings[i].length; z++) if (rings[i][x][z] == 1) l.put(x - half, 0, z - half, "glyph of the " + RINGS[i] + " ring");
            }
        }
        l.done();
    }
}
