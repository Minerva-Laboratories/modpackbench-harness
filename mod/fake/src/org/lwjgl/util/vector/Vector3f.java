package org.lwjgl.util.vector;

/** Stands for a vector of the graphics library. */
public class Vector3f extends Vector implements ReadableVector3f {
    public float x;
    public float y;
    public float z;

    public Vector3f() { }

    public Vector3f(float x, float y, float z) {
        set(x, y, z);
    }

    public Vector3f(ReadableVector3f from) {
        set(from.getX(), from.getY(), from.getZ());
    }

    public void set(float x, float y, float z) {
        this.x = x;
        this.y = y;
        this.z = z;
    }

    @Override
    float[] all() {
        return new float[] {x, y, z};
    }

    @Override
    void all(float[] f) {
        set(f[0], f[1], f[2]);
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

    public static Vector3f add(Vector3f a, Vector3f b, Vector3f to) {
        Vector3f r = to == null ? new Vector3f() : to;
        r.set(a.x + b.x, a.y + b.y, a.z + b.z);
        return r;
    }

    public static Vector3f sub(Vector3f a, Vector3f b, Vector3f to) {
        Vector3f r = to == null ? new Vector3f() : to;
        r.set(a.x - b.x, a.y - b.y, a.z - b.z);
        return r;
    }

    public static float dot(Vector3f a, Vector3f b) {
        return a.x * b.x + a.y * b.y + a.z * b.z;
    }

    public static Vector3f cross(Vector3f a, Vector3f b, Vector3f to) {
        Vector3f r = to == null ? new Vector3f() : to;
        r.set(a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x);
        return r;
    }

    @Override
    public String toString() {
        return "(" + x + ", " + y + ", " + z + ")";
    }
}
