package modbench.play;

import com.google.gson.JsonObject;
import java.io.BufferedOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.util.Map;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.Semaphore;
import java.util.zip.Deflater;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

/**
 * The thread that compresses and writes the recording. Everything is done in the order it was handed over. When too much
 * waits, the game waits too: nothing is dropped.
 */
final class RecordWriter extends Thread {
    private static final int ROOM = 64 << 20;
    /** So much of the recording is lost at most when the server dies. */
    private static final int SYNC_MS = 2000;

    /** A zip file that can write out what the compressor holds back. */
    private static final class Zip extends ZipOutputStream {
        Zip(OutputStream out) {
            super(out);
        }

        void sync() throws IOException {
            int n;
            while ((n = def.deflate(buf, 0, buf.length, Deflater.SYNC_FLUSH)) > 0) {
                out.write(buf, 0, n);
                if (n < buf.length) break;
            }
            out.flush();
        }
    }

    private interface Work {
        void run() throws IOException;
    }

    private static final class Job {
        final int size;
        final Work work;

        Job(int size, Work work) {
            this.size = size;
            this.work = work;
        }
    }

    private final LinkedBlockingQueue<Job> queue = new LinkedBlockingQueue<>();
    private final Semaphore room = new Semaphore(ROOM);
    private final OutputStream index;
    private Path part;
    private Zip zip;
    private long synced;
    private volatile String error;
    private volatile long waited;

    RecordWriter(Path index) throws IOException {
        super("modbench-recorder");
        this.index = Files.newOutputStream(index, StandardOpenOption.CREATE, StandardOpenOption.APPEND);
        setDaemon(true);
        start();
    }

    private void add(int size, Work work) {
        int n = Math.min(size, ROOM);
        if (!room.tryAcquire(n)) {
            long t = System.nanoTime();
            room.acquireUninterruptibly(n);
            waited += System.nanoTime() - t;
        }
        queue.add(new Job(n, work));
    }

    void open(Path file) {
        add(0, () -> {
            part = file;
            zip = new Zip(new BufferedOutputStream(Files.newOutputStream(file, StandardOpenOption.CREATE_NEW)));
            zip.putNextEntry(new ZipEntry("recording.tmcpr"));
        });
    }

    void bytes(byte[] data) {
        add(data.length, () -> {
            if (zip != null) zip.write(data);
        });
    }

    /** Finish the open file with these further entries and give it its final name. */
    void close(Path name, Map<String, String> entries) {
        add(0, () -> {
            if (zip == null) return;
            for (Map.Entry<String, String> e : entries.entrySet()) {
                zip.putNextEntry(new ZipEntry(e.getKey()));
                zip.write(e.getValue().getBytes(StandardCharsets.UTF_8));
            }
            zip.close();
            zip = null;
            Files.move(part, name, StandardCopyOption.ATOMIC_MOVE);
        });
    }

    void line(JsonObject o) {
        byte[] data = (o + "\n").getBytes(StandardCharsets.UTF_8);
        add(data.length, () -> index.write(data));
    }

    long waitedMs() {
        return waited / 1000000;
    }

    String error() {
        return error;
    }

    @Override
    public void run() {
        while (true) {
            try {
                Job job = queue.take();
                try {
                    if (job.work == null) return;
                    job.work.run();
                    if (zip != null && queue.isEmpty() && System.currentTimeMillis() - synced > SYNC_MS) {
                        zip.sync();
                        synced = System.currentTimeMillis();
                    }
                } catch (IOException | RuntimeException e) {
                    // A full disk must not stop the game. campaign_record reports it.
                    if (error == null) {
                        error = e.toString();
                        e.printStackTrace();
                    }
                } finally {
                    room.release(job.size);
                }
            } catch (InterruptedException e) {
                // Nobody interrupts this thread; it ends with finish().
            }
        }
    }

    /** Write what is left and end. */
    void finish() {
        queue.add(new Job(0, null));
        try {
            join(120000);
            index.close();
        } catch (InterruptedException | IOException e) {
            e.printStackTrace();
        }
    }
}
