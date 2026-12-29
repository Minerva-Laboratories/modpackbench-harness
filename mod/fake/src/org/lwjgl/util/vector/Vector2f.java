package org.lwjgl.util.vector;

/** Stands for a vector of the graphics library. */
public class Vector2f extends Vector implements ReadableVector2f {
    public float x;
    public float y;

    public Vector2f() { }

    public Vector2f(float x, float y) {
        set(x, y);
    }

    public Vector2f(ReadableVector2f from) {
        set(from.getX(), from.getY());
    }

    public void set(float x, float y) {
        this.x = x;
        this.y = y;
    }

    @Override
    float[] all() {
        return new float[] {x, y};
    }

    @Override
    void all(float[] f) {
        set(f[0], f[1]);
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

    public static Vector2f add(Vector2f a, Vector2f b, Vector2f to) {
        Vector2f r = to == null ? new Vector2f() : to;
        r.set(a.x + b.x, a.y + b.y);
        return r;
    }

    public static Vector2f sub(Vector2f a, Vector2f b, Vector2f to) {
        Vector2f r = to == null ? new Vector2f() : to;
        r.set(a.x - b.x, a.y - b.y);
        return r;
    }

    public static float dot(Vector2f a, Vector2f b) {
        return a.x * b.x + a.y * b.y;
    }

    @Override
    public String toString() {
        return "(" + x + ", " + y + ")";
    }
}
