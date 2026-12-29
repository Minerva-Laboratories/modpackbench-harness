package modbench.play;

import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import modbench.ModBench;
import net.minecraft.launchwrapper.Launch;

/**
 * Fields and methods of mods by their names. The export of the recipe viewer looks into classes of many mods, some of which the server does not even
 * have. By name, one that is missing or different costs one page and not the whole export.
 */
final class Inside {
    private Inside() { }

    static Class<?> type(String name) throws ClassNotFoundException {
        return Class.forName(name, true, Launch.classLoader);
    }

    /** A field of an object, or a static one of a class. */
    static Object get(Object target, String field) throws ReflectiveOperationException {
        boolean fixed = target instanceof Class;
        return ModBench.findField(fixed ? (Class<?>) target : target.getClass(), field).get(fixed ? null : target);
    }

    /** A method of an object, or a static one of a class. */
    static Object call(Object target, String name, Object... args) throws ReflectiveOperationException {
        boolean fixed = target instanceof Class;
        Method m = method(fixed ? (Class<?>) target : target.getClass(), name, args);
        try {
            return m.invoke(fixed ? null : target, args);
        } catch (InvocationTargetException e) {
            if (e.getCause() instanceof RuntimeException) throw (RuntimeException) e.getCause();
            if (e.getCause() instanceof LinkageError) throw (LinkageError) e.getCause();
            throw e;
        }
    }

    private static Method method(Class<?> type, String name, Object[] args) throws NoSuchMethodException {
        for (Class<?> c = type; c != null; c = c.getSuperclass()) {
            for (Method m : c.getDeclaredMethods()) if (fits(m, name, args)) return m;
        }
        for (Method m : type.getMethods()) if (fits(m, name, args)) return m;  // those that an interface brings along
        throw new NoSuchMethodException(type.getName() + "." + name + " with " + args.length + " arguments");
    }

    private static boolean fits(Method m, String name, Object[] args) {
        if (!m.getName().equals(name) || m.getParameterCount() != args.length || m.isBridge()) return false;
        for (int i = 0; i < args.length; i++) {
            Class<?> wanted = m.getParameterTypes()[i];
            if (args[i] != null && !wanted.isPrimitive() && !wanted.isInstance(args[i])) return false;
        }
        m.setAccessible(true);
        return true;
    }
}
