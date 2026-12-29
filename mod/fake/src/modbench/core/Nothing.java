package modbench.core;

import com.google.common.collect.ImmutableList;
import com.google.common.collect.ImmutableMap;
import java.lang.reflect.Array;
import java.lang.reflect.Constructor;
import java.lang.reflect.Method;
import java.lang.reflect.Proxy;
import java.util.ArrayList;
import java.util.Collection;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Optional;
import java.util.Random;
import java.util.Set;
import net.minecraft.item.ItemStack;
import net.minecraft.util.ResourceLocation;

/** What a stand-in of the client answers when nobody has written what it should do: something of the right type that has no effect. */
public final class Nothing {
    private static final Map<Class<?>, Object> ONLY = new HashMap<>();
    /** In the way of being made: its fields may want one of the same class. */
    private static final Set<Class<?>> NOW = new HashSet<>();

    private Nothing() { }

    public static synchronized Object of(Class<?> type) {
        if (type == String.class) return "";
        if (type == ItemStack.class) return ItemStack.field_190927_a;
        if (type == ResourceLocation.class) return new ResourceLocation("modbench", "nothing");
        if (type == Optional.class) return Optional.empty();
        if (type == Locale.class) return Locale.US;
        if (type == Random.class) return new Random();
        if (type == ImmutableList.class) return ImmutableList.of();
        if (type == ImmutableMap.class) return ImmutableMap.of();
        if (type.isArray()) return array(type.getComponentType());
        if (type == List.class || type == Collection.class || type == Iterable.class) return new ArrayList<>();
        if (type == Set.class) return new HashSet<>();
        if (type == Map.class) return new HashMap<>();
        if (type == boolean.class) return false;
        if (type == char.class) return '\0';
        if (type.isPrimitive()) return type == void.class ? null : number(type);
        if (type == java.nio.FloatBuffer.class) return java.nio.FloatBuffer.allocate(64);
        if (type == java.nio.IntBuffer.class) return java.nio.IntBuffer.allocate(64);
        if (type == java.nio.ByteBuffer.class) return java.nio.ByteBuffer.allocate(256);
        if (type.isEnum()) return type.getEnumConstants().length == 0 ? null : type.getEnumConstants()[0];
        if (!type.getName().startsWith("net.minecraft") && !type.getName().startsWith("org.lwjgl.")) return null;
        if (ONLY.containsKey(type) || !NOW.add(type)) return ONLY.get(type);
        try {
            Object made = type.isInterface() ? proxy(type) : made(type);
            ONLY.put(type, made);
            return made;
        } finally {
            NOW.remove(type);
        }
    }

    /** Arrays of the client's own objects are often states of the graphics, which code reads by number. */
    private static Object array(Class<?> of) {
        if (of.isInterface() || of.isEnum() || !of.getName().startsWith("net.minecraft.client.")) return Array.newInstance(of, 0);
        Object all = Array.newInstance(of, 8);
        for (int i = 0; i < 8; i++) Array.set(all, i, made(of));
        return all;
    }

    private static Object number(Class<?> type) {
        Object zeros = Array.newInstance(type, 1);
        return Array.get(zeros, 0);
    }

    private static Object made(Class<?> type) {
        try {
            Constructor<?> c = type.getDeclaredConstructor();
            c.setAccessible(true);
            return c.newInstance();
        } catch (ReflectiveOperationException | LinkageError e) {
            return null;
        }
    }

    private static Object proxy(Class<?> type) {
        return Proxy.newProxyInstance(type.getClassLoader(), new Class<?>[] {type}, (self, method, args) -> answer(type, self, method, args));
    }

    private static Object answer(Class<?> type, Object self, Method method, Object[] args) {
        switch (method.getName()) {
            case "equals": return args.length == 1 && args[0] == self;
            case "hashCode": return System.identityHashCode(self);
            case "toString": return "nothing of " + type.getName();
            default: return of(method.getReturnType());
        }
    }
}
