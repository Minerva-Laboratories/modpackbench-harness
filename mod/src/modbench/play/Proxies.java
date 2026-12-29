package modbench.play;

import java.lang.reflect.Constructor;
import java.lang.reflect.Field;
import java.lang.reflect.Modifier;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.Supplier;
import modbench.ModBench;
import net.minecraft.launchwrapper.Launch;
import net.minecraftforge.common.MinecraftForge;
import net.minecraftforge.fml.common.Loader;
import net.minecraftforge.fml.common.ModContainer;
import net.minecraftforge.fml.common.SidedProxy;
import net.minecraftforge.fml.common.discovery.ASMDataTable;
import net.minecraftforge.fml.common.discovery.ModDiscoverer;
import net.minecraftforge.fml.common.eventhandler.EventBus;
import net.minecraftforge.fml.common.versioning.ArtifactVersion;

/**
 * Most mods have a field with a "proxy": an object of one class on a server and of another on a client. While the code of a mod works for the
 * client, this puts the client's one there.
 */
final class Proxies {
    private static final class Proxy {
        private final ASMDataTable.ASMData data;
        private Field field;
        private Object client;
        private Object server;
        private boolean broken;
        /** The code of a mod for the client can run inside that of another one. */
        private int inside;

        Proxy(ASMDataTable.ASMData data) {
            this.data = data;
        }

        private void find() {
            if (field != null || broken) return;
            try {
                Field f = Class.forName(data.getClassName(), true, Launch.classLoader).getDeclaredField(data.getObjectName());
                f.setAccessible(true);
                String name = (String) data.getAnnotationInfo().get("clientSide");
                if (name == null || name.isEmpty()) name = data.getClassName() + "$ClientProxy";
                client = make(Class.forName(name, true, Launch.classLoader));
                if (!Modifier.isStatic(f.getModifiers()) || !f.getType().isInstance(client)) throw new IllegalStateException("not a static field for " + name);
                field = f;
            } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
                broken = true;
                System.out.println("[modbench] no client's proxy for " + data.getClassName() + ": " + e);
            }
        }

        void swap(boolean toClient) {
            if (toClient) find();
            if (field == null) return;
            if (toClient ? inside++ > 0 : --inside > 0) return;
            try {
                if (toClient) server = field.get(null);
                field.set(null, toClient ? client : server);
            } catch (IllegalAccessException e) {
                broken = true;
                field = null;
            }
        }
    }

    /** By the jar of the mod. */
    private static final Map<Object, List<Proxy>> ALL = new HashMap<>();

    static {
        try {
            ModDiscoverer mods = (ModDiscoverer) ModBench.findField(Loader.class, "discoverer").get(Loader.instance());
            for (ASMDataTable.ASMData d : mods.getASMTable().getAll(SidedProxy.class.getName())) {
                ALL.computeIfAbsent(d.getCandidate().getModContainer(), k -> new ArrayList<>()).add(new Proxy(d));
            }
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }

    /** By the id of a mod. */
    private static final Map<String, List<Proxy>> OF = new HashMap<>();

    private Proxies() { }

    /** A proxy may listen to the game from its constructor on. This one must not. */
    @SuppressWarnings("unchecked")
    private static Object make(Class<?> type) throws ReflectiveOperationException {
        List<Map<Object, ?>> listeners = new ArrayList<>();
        List<Set<Object>> before = new ArrayList<>();
        EventBus[] buses = {MinecraftForge.EVENT_BUS, MinecraftForge.TERRAIN_GEN_BUS, MinecraftForge.ORE_GEN_BUS};
        for (EventBus bus : buses) {
            listeners.add((Map<Object, ?>) ModBench.findField(EventBus.class, "listeners").get(bus));
            before.add(new HashSet<>(listeners.get(listeners.size() - 1).keySet()));
        }
        try {
            Constructor<?> c = type.getDeclaredConstructor();
            c.setAccessible(true);
            return c.newInstance();
        } catch (ReflectiveOperationException | LinkageError e) {
            Field unsafe = sun.misc.Unsafe.class.getDeclaredField("theUnsafe");
            unsafe.setAccessible(true);
            return ((sun.misc.Unsafe) unsafe.get(null)).allocateInstance(type);
        } finally {
            for (int i = 0; i < buses.length; i++) {
                for (Object o : new ArrayList<>(listeners.get(i).keySet())) if (!before.get(i).contains(o)) buses[i].unregister(o);
            }
        }
    }

    static ModContainer mod(String id) {
        return Loader.instance().getIndexedModList().get(id);
    }

    /** Those of a mod and of the mods that it needs, such as its library. */
    private static List<Proxy> of(String id) {
        List<Proxy> all = new ArrayList<>();
        Set<String> seen = new HashSet<>();
        List<String> next = new ArrayList<>(Collections.singletonList(id));
        while (!next.isEmpty()) {
            ModContainer m = mod(next.remove(0));
            if (m == null || !seen.add(m.getModId())) continue;
            for (Proxy p : ALL.getOrDefault(m.getSource(), Collections.emptyList())) if (!all.contains(p)) all.add(p);
            for (ArtifactVersion v : m.getRequirements()) next.add(v.getLabel());
        }
        return all;
    }

    /** Do something with the client's proxies of a mod, which may be null. */
    static <T> T with(ModContainer mod, Supplier<T> work) {
        List<Proxy> all = OF.computeIfAbsent(mod == null ? "" : mod.getModId(), Proxies::of);
        int done = 0;
        try {
            for (Proxy p : all) {
                p.swap(true);
                done++;
            }
            return work.get();
        } finally {
            for (int i = done - 1; i >= 0; i--) all.get(i).swap(false);
        }
    }

    /** The client's object for a proxy of any mod that something has kept, or the same object. */
    static Object client(Object server) {
        for (List<Proxy> jar : ALL.values()) {
            for (Proxy p : jar) {
                try {
                    Field f = Class.forName(p.data.getClassName(), true, Launch.classLoader).getDeclaredField(p.data.getObjectName());
                    f.setAccessible(true);
                    if (!Modifier.isStatic(f.getModifiers()) || f.get(null) != server && p.server != server) continue;
                    p.find();
                    if (p.field != null) return p.client;
                } catch (ReflectiveOperationException | LinkageError e) {
                    // Not that one.
                }
            }
        }
        return server;
    }

    /** The client's object for one of the server that is in use now, or the same object. */
    static Object client(ModContainer mod, Object server) {
        for (Proxy p : ALL.getOrDefault(mod.getSource(), Collections.emptyList())) if (p.field != null && p.server == server) return p.client;
        return server;
    }
}
