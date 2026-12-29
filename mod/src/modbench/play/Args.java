package modbench.play;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.minecraft.util.EnumFacing;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.Vec3d;

/** The arguments of a verb, with errors that name the argument. */
final class Args {
    final JsonObject json;

    Args(JsonObject json) {
        this.json = json;
    }

    boolean has(String key) {
        return json.has(key) && !json.get(key).isJsonNull();
    }

    private JsonElement need(String key) {
        if (!has(key)) throw new Refused("missing argument " + key);
        return json.get(key);
    }

    double number(String key) {
        try {
            double d = need(key).getAsDouble();
            if (Double.isNaN(d) || Double.isInfinite(d)) throw new NumberFormatException();
            return d;
        } catch (NumberFormatException | IllegalStateException | UnsupportedOperationException e) {
            throw new Refused(key + " must be a number");
        }
    }

    /** Degrees. The game's own arithmetic breaks on a head that is turned by billions of them. */
    float angle(String key) {
        double d = number(key);
        if (Math.abs(d) > 36000) throw new Refused(key + " must be between -36000 and 36000 degrees");
        return (float) d;
    }

    int integer(String key) {
        double d = number(key);
        if (d != Math.rint(d) || Math.abs(d) > Integer.MAX_VALUE) throw new Refused(key + " must be a whole number");
        return (int) d;
    }

    int integer(String key, int fallback, int min, int max) {
        return has(key) ? integer(key, min, max) : fallback;
    }

    int integer(String key, int min, int max) {
        int n = integer(key);
        if (n < min || n > max) throw new Refused(key + " must be between " + min + " and " + max);
        return n;
    }

    boolean flag(String key, boolean fallback) {
        if (!has(key)) return fallback;
        String s = need(key).toString();
        if (!s.equals("true") && !s.equals("false")) throw new Refused(key + " must be true or false");
        return s.equals("true");
    }

    String text(String key) {
        JsonElement e = need(key);
        if (!e.isJsonPrimitive()) throw new Refused(key + " must be text");
        return e.getAsString();
    }

    String text(String key, String fallback) {
        return has(key) ? text(key) : fallback;
    }

    BlockPos pos() {
        return new BlockPos(integer("x"), integer("y"), integer("z"));
    }

    EnumFacing face() {
        if (!has("face")) return null;
        EnumFacing f = EnumFacing.func_176739_a(text("face"));
        if (f == null) throw new Refused("face must be down, up, north, south, west or east");
        return f;
    }

    /** The point on the block as [x, y, z] from 0 to 1, or null. */
    Vec3d hit() {
        if (!has("hit")) return null;
        try {
            JsonArray h = json.getAsJsonArray("hit");
            double[] v = new double[3];
            for (int i = 0; i < 3; i++) {
                v[i] = h.get(i).getAsDouble();
                if (!(v[i] >= 0 && v[i] <= 1)) throw new IllegalArgumentException();
            }
            return new Vec3d(v[0], v[1], v[2]);
        } catch (RuntimeException e) {
            throw new Refused("hit must be [x, y, z] with values from 0 to 1");
        }
    }
}
