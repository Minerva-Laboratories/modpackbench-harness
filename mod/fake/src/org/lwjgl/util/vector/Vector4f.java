package org.lwjgl.util.vector;

/** Stands for a vector of the graphics library. */
public class Vector4f extends Vector implements ReadableVector4f {
    public float x;
    public float y;
    public float z;
    public float w;

    public Vector4f() { }

    public Vector4f(float x, float y, float z, float w) {
        set(x, y, z, w);
    }

    public Vector4f(ReadableVector4f from) {
        set(from.getX(), from.getY(), from.getZ(), from.getW());
    }

    public void set(float x, float y, float z, float w) {
        this.x = x;
        this.y = y;
        this.z = z;
        this.w = w;
    }

    @Override
    float[] all() {
        return new float[] {x, y, z, w};
    }

    @Override
    void all(float[] f) {
        set(f[0], f[1], f[2], f[3]);
    }

    @Override
    public float getX() {
        return x;
    }

    public void setX(float value) {
        x = value;
    }

    @Override
    public float getY() {
        return y;
    }

    public void setY(float value) {
        y = value;
    }

    @Override
    public float getZ() {
        return z;
    }

    public void setZ(float value) {
        z = value;
    }

    @Override
    public float getW() {
        return w;
    }

    public void setW(float value) {
        w = value;
    }

    public static Vector4f add(Vector4f a, Vector4f b, Vector4f to) {
        Vector4f r = to == null ? new Vector4f() : to;
        r.set(a.x + b.x, a.y + b.y, a.z + b.z, a.w + b.w);
        return r;
    }

    public static Vector4f sub(Vector4f a, Vector4f b, Vector4f to) {
        Vector4f r = to == null ? new Vector4f() : to;
        r.set(a.x - b.x, a.y - b.y, a.z - b.z, a.w - b.w);
        return r;
    }

    public static float dot(Vector4f a, Vector4f b) {
        return a.x * b.x + a.y * b.y + a.z * b.z + a.w * b.w;
    }

    @Override
    public String toString() {
        return "(" + x + ", " + y + ", " + z + ", " + w + ")";
    }
}
