package org.lwjgl.util.vector;

import java.nio.FloatBuffer;

/** Stands for the base of the vectors of the graphics library. */
public abstract class Vector implements ReadableVector {
    abstract float[] all();

    abstract void all(float[] values);

    @Override
    public final float lengthSquared() {
        float sum = 0;
        for (float f : all()) sum += f * f;
        return sum;
    }

    @Override
    public final float length() {
        return (float) Math.sqrt(lengthSquared());
    }

    public Vector scale(float by) {
        float[] f = all();
        for (int i = 0; i < f.length; i++) f[i] *= by;
        all(f);
        return this;
    }

    public Vector negate() {
        return scale(-1);
    }

    public final Vector normalise() {
        float length = length();
        if (length == 0) throw new IllegalStateException("Zero length vector");
        return scale(1 / length);
    }

    public Vector load(FloatBuffer from) {
        float[] f = all();
        from.get(f);
        all(f);
        return this;
    }

    @Override
    public Vector store(FloatBuffer to) {
        to.put(all());
        return this;
    }
}
