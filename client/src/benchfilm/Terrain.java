package benchfilm;

import com.replaymod.core.versions.MCVer;
import com.replaymod.render.hooks.ForceChunkLoadingHook;
import com.replaymod.render.hooks.IForceChunkLoading;
import com.replaymod.render.mixin.ChunkRenderDispatcherAccessor;
import com.replaymod.render.mixin.WorldRendererAccessor;
import java.lang.reflect.Field;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.Iterator;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.locks.LockSupport;
import net.minecraft.client.Minecraft;
import net.minecraft.client.renderer.RenderGlobal;
import net.minecraft.client.renderer.chunk.ChunkCompileTaskGenerator;
import net.minecraft.client.renderer.chunk.ChunkRenderDispatcher;
import net.minecraft.client.renderer.chunk.ChunkRenderWorker;
import net.minecraft.client.renderer.chunk.CompiledChunk;
import net.minecraft.client.renderer.chunk.RenderChunk;
import net.minecraft.entity.Entity;
import sun.misc.Unsafe;

/**
 * Builds the terrain of a film on several threads.
 *
 * For a film the Replay Mod stops the game's own threads for this and builds all that is in view on the main thread, so that no picture
 * has holes. That took most of the time of a film. Here several threads build it, and the main thread only takes what they made to the
 * graphics card, as in the normal game.
 *
 * Each chunk that arrives changes the pieces next to it too, and where the game went on ten times faster than the film, grass and leaves
 * change in most pieces between two pictures. A piece of a forest takes 16 ms, so all of them are too many. Every picture waits for what is
 * around the player. The rest gets a fixed time in each picture, the oldest first, and until then it is shown as it was a moment before.
 */
public class Terrain extends ForceChunkLoadingHook {
    private static final int THREADS = Math.max(2, Math.min(6, Runtime.getRuntime().availableProcessors() / 2));
    private static final double NEAR = 13;  // blocks from the player to the middle of a piece; nearer ones are always as they are in this moment
    private static final double CLOSE = 30;  // the next ones to be made
    private static final double SEEN = 80;  // nearer pieces are never missing
    private static final long TIME = 12_000_000;  // ns in each picture for all others
    private static final int WHOLE = 2;  // pictures at the beginning of a film that wait for everything
    private static final AtomicInteger COUNT = new AtomicInteger();
    private static final ExecutorService POOL = Executors.newFixedThreadPool(THREADS, work -> {
        Thread thread = new Thread(work, "Chunk Batcher film " + COUNT.incrementAndGet());
        thread.setDaemon(true);
        return thread;
    });

    private ForceChunkLoadingHook own;
    private RenderGlobal world;
    private Set<RenderChunk> close;
    private Set<RenderChunk> changed;
    private Set<RenderChunk> missing;
    private int pictures;
    private int pieces;
    private int urgent;
    private long spent;  // ns in this picture
    private long made;  // ns of the pieces on all threads
    private long nanos;

    /** Never runs: it would stop the game's threads a second time and wait for them for ever. */
    private Terrain() {
        super(null);
    }

    /** Take the place of the Replay Mod's hook until the film ends. The Replay Mod takes any hook out itself then. */
    static Terrain install(RenderGlobal world) throws ReflectiveOperationException {
        Field hook = RenderGlobal.class.getDeclaredField("replayModRender_hook");
        hook.setAccessible(true);
        ForceChunkLoadingHook own = (ForceChunkLoadingHook) hook.get(world);
        if (own == null) {
            throw new IllegalStateException("the Replay Mod has no hook");
        }
        Field unsafe = Unsafe.class.getDeclaredField("theUnsafe");
        unsafe.setAccessible(true);
        Terrain terrain = (Terrain) ((Unsafe) unsafe.get(null)).allocateInstance(Terrain.class);
        terrain.own = own;
        terrain.world = world;
        terrain.close = new LinkedHashSet<>();
        terrain.changed = new LinkedHashSet<>();
        terrain.missing = new LinkedHashSet<>();
        IForceChunkLoading.from(world).replayModRender_setHook(terrain);
        return terrain;
    }

    /** A new picture begins. */
    void picture() {
        pictures++;
        spent = 0;
        if (!missing.isEmpty()) {
            missing.forEach(each -> each.func_178575_a(false));
            missing.clear();
            ((WorldRendererAccessor) world).setDisplayListEntitiesDirty(true);
        }
    }

    /** The film is over: the game builds what is still to do itself. */
    void end() {
        missing.addAll(close);
        missing.addAll(changed);
        close.clear();
        changed.clear();
        picture();
    }

    @Override
    public void updateRenderDispatcher(ChunkRenderDispatcher dispatcher) {
        own.updateRenderDispatcher(dispatcher);
    }

    @Override
    public int nextFrameId() {
        return own.nextFrameId();
    }

    @Override
    public void uninstall() {
        own.uninstall();
    }

    @Override
    public void updateChunks() {
        long began = System.nanoTime();
        WorldRendererAccessor view = (WorldRendererAccessor) world;
        ChunkRenderDispatcher dispatcher = view.getRenderDispatcher();
        while (dispatcher.func_178516_a(0)) {
            view.setDisplayListEntitiesDirty(true);
        }
        List<ChunkCompileTaskGenerator> tasks = new ArrayList<>();
        ((ChunkRenderDispatcherAccessor) dispatcher).getQueueChunkUpdates().drainTo(tasks);
        build(dispatcher, tasks);
        tasks.clear();
        Set<RenderChunk> chunks = view.getChunksToUpdate();
        Entity eye = Minecraft.func_71410_x().func_175606_aa();
        Deque<RenderChunk> fresh = new ArrayDeque<>();
        for (RenderChunk each : chunks) {
            double far = eye == null || pictures <= WHOLE ? 0 : Math.sqrt(eye.func_174831_c(each.func_178568_j().func_177982_a(8, 8, 8)));
            if (far <= NEAR || !there(each) && far <= SEEN) {
                close.remove(each);
                changed.remove(each);
                tasks.add(each.func_178574_d());
            } else if (!there(each)) {
                fresh.add(each);
            } else if (far <= CLOSE) {
                changed.remove(each);
                close.add(each);
            } else if (!close.contains(each)) {
                changed.add(each);
            }
            each.func_188282_m();
        }
        chunks.clear();
        urgent += tasks.size();
        build(dispatcher, tasks);
        while (spent + System.nanoTime() - began < TIME) {
            tasks.clear();
            take(close, tasks, THREADS / 2);
            while (tasks.size() < THREADS && !fresh.isEmpty()) {
                tasks.add(fresh.poll().func_178574_d());
            }
            take(changed, tasks, THREADS);
            take(close, tasks, THREADS);
            if (tasks.isEmpty()) {
                break;
            }
            build(dispatcher, tasks);
        }
        missing.addAll(fresh);  // they are found again for the next picture
        spent += System.nanoTime() - began;
        nanos += System.nanoTime() - began;
    }

    private static boolean there(RenderChunk piece) {
        return piece.func_178571_g() != CompiledChunk.field_178502_a;
    }

    /** Tasks for the oldest pieces, up to MOST tasks in all. */
    private static void take(Set<RenderChunk> from, List<ChunkCompileTaskGenerator> tasks, int most) {
        for (Iterator<RenderChunk> old = from.iterator(); tasks.size() < most && old.hasNext();) {
            RenderChunk each = old.next();
            old.remove();
            if (there(each)) {  // or else its place was given to a piece somewhere else, which comes on its own
                tasks.add(each.func_178574_d());
            }
        }
    }

    private void build(ChunkRenderDispatcher dispatcher, List<ChunkCompileTaskGenerator> tasks) {
        if (tasks.isEmpty()) {
            return;
        }
        MCVer.ChunkRenderWorkerAccessor worker = worker(dispatcher);
        List<Future<Long>> all = new ArrayList<>();
        for (ChunkCompileTaskGenerator each : tasks) {
            all.add(POOL.submit(() -> {
                long began = System.nanoTime();
                worker.doRunTask(each);
                return System.nanoTime() - began;
            }));
        }
        Throwable failure = null;
        for (Future<Long> each : all) {
            // A thread keeps its buffers until this one has taken them to the graphics card.
            while (!each.isDone()) {
                if (!dispatcher.func_178516_a(0)) {
                    LockSupport.parkNanos(20_000);
                }
            }
            try {
                made += each.get();
            } catch (ExecutionException e) {
                failure = failure == null ? e.getCause() : failure;
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            }
        }
        while (dispatcher.func_178516_a(0)) {
            // the last ones
        }
        pieces += tasks.size();
        if (failure != null) {
            throw new IllegalStateException("terrain", failure);
        }
    }

    /** A worker without buffers of its own takes free ones of the game for each task, so all threads can share it. */
    private static MCVer.ChunkRenderWorkerAccessor worker(ChunkRenderDispatcher dispatcher) {
        return (MCVer.ChunkRenderWorkerAccessor) (Object) new ChunkRenderWorker(dispatcher);
    }

    String told() {
        return "terrain: " + pieces + " pieces for " + pictures + " pictures in " + nanos / 1_000_000 + " ms on " + THREADS + " threads, "
            + urgent + " at once, " + made / 1000 / Math.max(1, pieces) + " us each, " + (close.size() + changed.size()) + " left";
    }
}
