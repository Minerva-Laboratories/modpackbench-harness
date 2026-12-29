package modbench.play;

import com.google.gson.JsonArray;
import com.google.gson.JsonNull;
import com.google.gson.JsonObject;
import io.netty.buffer.ByteBuf;
import io.netty.buffer.Unpooled;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.WeakHashMap;
import micdoodle8.mods.galacticraft.api.prefab.entity.EntityAutoRocket;
import micdoodle8.mods.galacticraft.api.prefab.entity.EntitySpaceshipBase;
import micdoodle8.mods.galacticraft.api.vector.Vector2;
import micdoodle8.mods.galacticraft.api.vector.Vector3;
import micdoodle8.mods.galacticraft.api.world.IGalacticraftWorldProvider;
import micdoodle8.mods.galacticraft.core.entities.EntityLander;
import micdoodle8.mods.galacticraft.core.entities.EntityLanderBase;
import micdoodle8.mods.galacticraft.core.entities.player.GCPlayerStats;
import micdoodle8.mods.galacticraft.core.network.PacketDynamic;
import micdoodle8.mods.galacticraft.core.network.PacketEntityUpdate;
import micdoodle8.mods.galacticraft.core.network.PacketSimple;
import micdoodle8.mods.galacticraft.core.tile.TileEntityDungeonSpawner;
import micdoodle8.mods.galacticraft.core.util.WorldUtil;
import micdoodle8.mods.galacticraft.planets.asteroids.entities.EntityEntryPod;
import micdoodle8.mods.galacticraft.planets.mars.entities.EntityLandingBalloons;
import micdoodle8.mods.galacticraft.planets.venus.entities.EntityEntryPodVenus;
import modbench.ModBench;
import net.minecraft.entity.Entity;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.nbt.NBTTagCompound;
import net.minecraft.server.management.PlayerList;
import net.minecraft.tileentity.TileEntity;
import net.minecraft.util.math.AxisAlignedBB;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.RayTraceResult;
import net.minecraft.util.math.Vec3d;
import net.minecraft.world.WorldServer;

/**
 * Galacticraft from the seat: rocket, planet map, landers, space gear, and the view over open land.
 *
 * The rocket flies on the server. The landers do not: the client of the rider computes their motion and sends the
 * result every tick, so Lander does the same sums and calls the handlers of the same packets.
 */
final class Space implements Part {
    private static final double DEGREE = 57.29577951308232;

    /** The lander that a player sits in, as his client sees it. */
    private static final Map<Bot, Lander> LANDERS = new WeakHashMap<>();

    @Override
    public void register(Map<String, Verb> verbs) {
        verbs.put("space", (bot, a) -> Plan.now(hud(bot)));
        verbs.put("space_gear", Space::gear);
        verbs.put("vehicle_window", Space::vehicleWindow);
        verbs.put("launch", Space::launch);
        verbs.put("travel", Space::travel);
        verbs.put("land", Space::land);
        verbs.put("survey", Space::survey);
    }

    /** Hand the server a button packet of Galacticraft. */
    static void press(Bot bot, PacketSimple.EnumSimplePacket button, Object... data) {
        EntityPlayerMP p = bot.player();
        new PacketSimple(button, p.field_71093_bK, data).handleServerSide(p);
    }

    // --- What the screen shows ---------------------------------------------------------------------------

    private static JsonObject hud(Bot bot) {
        EntityPlayerMP p = bot.player();
        GCPlayerStats stats = GCPlayerStats.get(p);
        JsonObject o = new JsonObject();
        JsonArray air = new JsonArray();
        air.add(stats.getAirRemaining());
        air.add(stats.getAirRemaining2());
        o.add("oxygen_tanks", air);
        o.addProperty("oxygen_setup_valid", stats.isOxygenSetupValid());
        o.addProperty("thermal_level", stats.getThermalLevel());
        o.addProperty("parachute_open", stats.isUsingParachute());
        Entity e = p.func_184187_bx();
        if (e instanceof EntitySpaceshipBase) {
            EntitySpaceshipBase r = (EntitySpaceshipBase) e;
            JsonObject v = new JsonObject();
            v.addProperty("entity", r.func_145782_y());
            v.addProperty("name", r.func_70005_c_());
            v.addProperty("phase", new String[] {"on the ground", "countdown", "flying", "landing"}[Math.min(3, r.launchPhase)]);
            v.addProperty("countdown", r.timeUntilLaunch);
            v.addProperty("fuel", r.fuelTank.getFluidAmount());
            v.addProperty("fuel_capacity", r.fuelTank.getCapacity());
            v.addProperty("height", Bot.round(r.field_70163_u));
            v.addProperty("speed_up", Bot.round(r.field_70181_x));
            o.add("vehicle", v);
        } else if (e instanceof EntityLanderBase) {
            JsonObject v = new JsonObject();
            v.addProperty("entity", e.func_145782_y());
            v.addProperty("name", e.func_70005_c_());
            v.add("position", Bot.vec(e.func_174791_d()));
            v.addProperty("speed_up", Bot.round(LANDERS.containsKey(bot) ? LANDERS.get(bot).my : e.field_70181_x));
            v.addProperty("on_ground", e.field_70122_E);
            o.add("vehicle", v);
        }
        if (stats.isUsingPlanetSelectionGui()) o.add("destinations", names(destinations(p, stats)));
        return o;
    }

    private static Plan gear(Bot bot, Args a) {
        bot.closeWindow();
        return new Plan().run(() -> press(bot, PacketSimple.EnumSimplePacket.S_OPEN_EXTENDED_INVENTORY)).ticks(2)
                .end(o -> o.addProperty("window", Windows.title(bot)));
    }

    private static Plan vehicleWindow(Bot bot, Args a) {
        if (!(bot.player().func_184187_bx() instanceof EntitySpaceshipBase)) throw new Refused("you are not in a rocket");
        bot.closeWindow();
        return new Plan().run(() -> press(bot, PacketSimple.EnumSimplePacket.S_OPEN_FUEL_GUI)).ticks(2)
                .end(o -> o.addProperty("window", Windows.title(bot)));
    }

    // --- Rocket and planet map ---------------------------------------------------------------------------

    /** One press of the space bar in a rocket. */
    private static Plan launch(Bot bot, Args a) {
        if (!(bot.player().func_184187_bx() instanceof EntityAutoRocket)) throw new Refused("you are not in a rocket");
        bot.closeWindow();
        return new Plan().run(() -> press(bot, PacketSimple.EnumSimplePacket.S_IGNITE_ROCKET)).ticks(2)
                .end(o -> hud(bot).entrySet().forEach(e -> o.add(e.getKey(), e.getValue())));
    }

    /** Who left the map open could go to a planet from the ground later. */
    @Override
    public void checkFree(Bot bot) {
        if (GCPlayerStats.get(bot.player()).isUsingPlanetSelectionGui()) throw new Refused("the planet map is open; choose one of its destinations with travel first");
    }

    /** The places that the server sent for the map, by name. */
    private static Map<String, Integer> destinations(EntityPlayerMP p, GCPlayerStats stats) {
        Map<String, Integer> all = WorldUtil.getArrayOfPossibleDimensions(stats.getSpaceshipTier(), p);
        Map<String, Integer> out = new TreeMap<>();
        for (String name : String.valueOf(stats.getSavedPlanetList()).split("\\?")) {
            // The map shows places marked with a star, but without a way to choose them.
            if (all.containsKey(name) && !name.endsWith("*") && Parts.ALL.stream().allMatch(part -> part.mayTravel(p, all.get(name)))) out.put(name, all.get(name));
        }
        return out;
    }

    private static JsonArray names(Map<String, Integer> places) {
        JsonArray out = new JsonArray();
        places.keySet().forEach(out::add);
        return out;
    }

    private static Plan travel(Bot bot, Args a) {
        EntityPlayerMP p = bot.player();
        GCPlayerStats stats = GCPlayerStats.get(p);
        if (!stats.isUsingPlanetSelectionGui()) {
            throw new Refused("the planet map is not open; it opens when a rocket leaves the atmosphere");
        }
        Map<String, Integer> places = destinations(p, stats);
        String to = a.text("to");
        String name = places.keySet().stream().filter(n -> n.equalsIgnoreCase(to)).findFirst()
                .orElseThrow(() -> new Refused("this rocket can go to " + places.keySet()));
        int from = p.field_71093_bK;
        // What a client's "stopped digging" does. A dig that the server still remembers crashes it when Galacticraft
        // changes the world: the block of the old world is checked with the state of the new one.
        p.field_71134_c.func_180238_e();
        return new Plan()
                .run(() -> press(bot, PacketSimple.EnumSimplePacket.S_TELEPORT_ENTITY, places.get(name)))
                .until(() -> bot.player().field_71093_bK != from || !GCPlayerStats.get(bot.player()).isUsingPlanetSelectionGui(), 200)
                .ticks(5)
                .end(o -> {
                    o.addProperty("dimension", bot.player().field_71093_bK);
                    hud(bot).entrySet().forEach(e -> o.add(e.getKey(), e.getValue()));
                });
    }

    // --- The client's share of the flight ----------------------------------------------------------------

    /** The game's default view distance. This server runs with less, which is too little to find anything on a planet. */
    private static final int PLANET_VIEW = 10;
    private static int normalView;

    private static void view(Bot bot, EntityPlayerMP p) {
        PlayerList list = bot.bench.server.func_184103_al();
        boolean planet = p.field_70170_p.field_73011_w instanceof IGalacticraftWorldProvider;
        if (planet && list.func_72395_o() < PLANET_VIEW) {
            normalView = list.func_72395_o();
            list.func_152611_a(PLANET_VIEW);
        } else if (!planet && normalView > 0) {
            list.func_152611_a(normalView);
            normalView = 0;
        }
    }

    private static final String KILL_TICK = "modbench_tick";
    private static final String STAMP = "modbench_stamp";

    /**
     * A dungeon gets a new boss and treasure 15 minutes after the last fight, by the clock of the machine. As for the
     * repeatable quests, the time stamp is moved so that every tick counts as 50 ms.
     */
    @Override
    public void gameTime(Bot bot) {
        WorldServer w = bot.world();
        if (!(w.field_73011_w instanceof IGalacticraftWorldProvider)) return;
        for (TileEntity t : w.field_147482_g) if (t instanceof TileEntityDungeonSpawner) gameTime(t, w.func_82737_E());
    }

    private static void gameTime(TileEntity spawner, long tick) {
        try {
            java.lang.reflect.Field f = ModBench.findField(spawner.getClass(), "lastKillTime");
            long killed = f.getLong(spawner);
            if (killed <= 0) return;
            NBTTagCompound data = spawner.getTileData();
            if (!data.func_74764_b(STAMP) || data.func_74763_f(STAMP) != killed) data.func_74772_a(KILL_TICK, tick);
            long stamp = System.currentTimeMillis() - (tick - data.func_74763_f(KILL_TICK)) * 50;
            data.func_74772_a(STAMP, stamp);
            f.setLong(spawner, stamp);
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }

    @Override
    public void clientTick(Bot bot) {
        EntityPlayerMP p = bot.player();
        view(bot, p);
        Entity e = p.func_184187_bx();
        if (e instanceof EntityLander || e instanceof EntityLandingBalloons || e instanceof EntityEntryPodVenus || e instanceof EntityEntryPod) {
            if (!LANDERS.containsKey(bot) || LANDERS.get(bot).entity != e) LANDERS.put(bot, new Lander((EntityLanderBase) e));
            LANDERS.get(bot).tick(p);
        } else {
            LANDERS.remove(bot);
        }
        // PlayerClient.onUpdate: an open parachute sets the speed.
        if (GCPlayerStats.get(p).isUsingParachute() && !p.field_71075_bZ.field_75100_b && !p.func_70072_I()) {
            p.field_70181_x = -0.5;
            p.field_70159_w *= 0.5;
            p.field_70179_y *= 0.5;
        }
    }

    /** A lander as its rider's client sees it. The numbers are those of the four entity classes. */
    static final class Lander {
        /** Ticks before a lander starts to move, and until its first speed is fixed. */
        private static final int WAIT = 40;
        private static final int FIXED = 45;
        private static final int BOUNCES = 14;

        final EntityLanderBase entity;
        private final boolean balloons;
        private final boolean pod;
        /** The pod of the asteroids falls slowly, as there is hardly anything that pulls it. */
        private final boolean drifts;
        private final double first;
        private long ticks;
        double x;
        double y;
        double z;
        double my;
        private double mx;
        private double mz;
        float yaw;
        float pitch;
        boolean onGround;
        private boolean moved;
        private int bounces;
        private Integer ground;
        private String sent = "";

        // Keys: W -1, S 1; A -1, D 1; space; shift.
        int tilt;
        int turn;
        boolean up;
        boolean down;

        Lander(EntityLanderBase e) {
            entity = e;
            balloons = e instanceof EntityLandingBalloons;
            pod = e instanceof EntityEntryPodVenus;
            drifts = e instanceof EntityEntryPod;
            first = drifts ? -0.5 : -2.5;
            x = e.field_70165_t;
            y = e.field_70163_u;
            z = e.field_70161_v;
            yaw = e.field_70177_z;
            pitch = e.field_70125_A;
            onGround = e.field_70122_E;
        }

        boolean steerable() {
            return !balloons && !pod && !drifts;
        }

        boolean settled() {
            return onGround && (!balloons || bounces >= BOUNCES);
        }

        private boolean shouldMove() {
            if (ticks < WAIT) return false;
            return balloons && bounces < BOUNCES || !onGround;
        }

        private void keys() {
            if (!steerable() || onGround) return;
            if (tilt != 0) pitch = Math.max(-45, Math.min(45, pitch + tilt));
            yaw += turn;
            if (up) my = Math.min(my + 0.03, y < 90 ? -0.15 : -1);
            if (down) my = Math.min(my - 0.022, -1);
        }

        private void air(EntityPlayerMP p) {
            if (balloons) {
                if (bounces == 0) {
                    my = -y / 50;
                } else if (shouldMove()) {
                    my = my * 0.95 - 0.08;
                } else {
                    mx = my = mz = 0;
                }
                return;
            }
            boolean move = shouldMove();
            if (!move) mx = my = mz = 0;
            if (move && !moved) my = first;
            moved = move;
            if (pod) {
                my -= 0.002;
                if (my < -0.7) my *= 0.994;
                if (y <= 242) {
                    if (ground == null) {
                        ground = p.func_71121_q().func_175672_r(new BlockPos(x, y, z)).func_177956_o();
                    }
                    my *= y - ground > 5 ? 0.995 : 0.9995;
                }
                return;
            }
            if (drifts) {
                my -= 0.002;
                return;
            }
            my -= 0.008;
            double lean = -Math.sin(pitch / DEGREE) / 2;
            mx = Math.cos(yaw / DEGREE) * lean;
            mz = Math.sin(yaw / DEGREE) * lean;
        }

        /** The speed of this tick, as in getMotionVec. */
        private void speed(java.util.Random random) {
            if (balloons && onGround && bounces < BOUNCES) {
                bounces++;
                double d = 4.0 / bounces;
                mx = (random.nextDouble() - 0.5) * d / 3;
                my = d;
                mz = (random.nextDouble() - 0.5) * d / 3;
                return;
            }
            if (!balloons && onGround || !shouldMove()) {
                mx = my = mz = 0;
            } else if (ticks < FIXED) {
                my = balloons ? 0 : first;
            }
        }

        private void move(EntityPlayerMP p) {
            double w = entity.field_70130_N / 2;
            AxisAlignedBB b = new AxisAlignedBB(x - w, y, z - w, x + w, y + entity.field_70131_O, z + w);
            List<AxisAlignedBB> walls = p.func_71121_q().func_184144_a(entity, b.func_72321_a(mx, my, mz));
            double dy = my;
            for (AxisAlignedBB wall : walls) dy = wall.func_72323_b(b, dy);
            b = b.func_72317_d(0, dy, 0);
            double dx = mx;
            for (AxisAlignedBB wall : walls) dx = wall.func_72316_a(b, dx);
            b = b.func_72317_d(dx, 0, 0);
            double dz = mz;
            for (AxisAlignedBB wall : walls) dz = wall.func_72322_c(b, dz);
            x += dx;
            y += dy;
            z += dz;
            onGround = my < 0 && dy != my;
            if (dy != my) my = 0;
            if (dx != mx) mx = 0;
            if (dz != mz) mz = 0;
        }

        void tick(EntityPlayerMP p) {
            keys();
            ticks++;
            tell(p);
            if (!onGround) {
                air(p);
            } else if (steerable()) {
                pitch = 1e-7f;
            }
            speed(p.func_70681_au());
            if (shouldMove()) move(p);
            new PacketEntityUpdate(entity.func_145782_y(), new Vector3(x, y, z), new Vector2(yaw, pitch),
                    new Vector3(mx, my, mz), onGround, p.field_71093_bK).handleServerSide(p);
        }

        /** The entity's own data packet: whether the client moves it, and the bounces of the balloons. */
        private void tell(EntityPlayerMP p) {
            boolean count = balloons && bounces <= BOUNCES;
            String now = shouldMove() + " " + (count ? bounces : 0);
            if (now.equals(sent)) return;
            sent = now;
            ByteBuf data = Unpooled.buffer();
            data.writeInt(p.field_71093_bK);
            data.writeInt(0);
            data.writeInt(entity.func_145782_y());
            data.writeInt(count ? 5 : 1);
            data.writeBoolean(shouldMove());
            if (count) data.writeInt(bounces);
            PacketDynamic packet = new PacketDynamic();
            packet.decodeInto(data);
            packet.handleServerSide(p);
        }

        /** Hold the keys that bring the lander over a point. Turning and tilting go one degree per tick. */
        void steer(double toX, double toZ) {
            double dx = toX - x;
            double dz = toZ - z;
            double left = Math.sqrt(dx * dx + dz * dz);
            // From a tilt of p degrees, levelling out covers 28.65 * (1 - cos p) blocks.
            double lean = left < 0.3 ? 0 : Math.min(45, Math.acos(Math.max(0, 1 - left / (DEGREE / 2))) * DEGREE);
            double off = left < 0.3 ? 0 : wrap(Math.atan2(dz, dx) * DEGREE - yaw);
            // Tilting backwards flies the other way, which saves half a turn.
            double sign = 1;
            if (Math.abs(off) > 90) {
                sign = -1;
                off = wrap(off + 180);
            }
            if (Math.abs(off) > 30) lean = 0;
            turn = Math.abs(off) < 0.5 ? 0 : off > 0 ? 1 : -1;
            double want = -sign * lean;
            tilt = Math.abs(want - pitch) < 0.5 ? 0 : want > pitch ? 1 : -1;
        }

        private static double wrap(double a) {
            return a - 360 * Math.floor((a + 180) / 360);
        }

        void letGo() {
            tilt = turn = 0;
            up = down = false;
        }
    }

    /** Hold the keys of a lander until it stands on the ground or the ticks are over. */
    private static Plan land(Bot bot, Args a) {
        Lander lander = LANDERS.get(bot);
        if (lander == null) throw new Refused("you are not in a lander");
        if (a.has("x") != a.has("z")) throw new Refused("give both x and z, or none");
        boolean aim = a.has("x");
        double x = aim ? a.number("x") : 0;
        double z = aim ? a.number("z") : 0;
        boolean up = a.flag("thrust", true);
        int[] left = {a.integer("ticks", 6000, 1, 24000)};
        bot.closeWindow();
        if (aim && !lander.steerable()) throw new Refused("this lander cannot be steered; leave out x and z");
        return new Plan().step(() -> {
            if (LANDERS.get(bot) != lander || lander.settled() || left[0]-- <= 0) {
                lander.letGo();
                return true;
            }
            lander.up = up;
            if (aim) lander.steer(x + 0.5, z + 0.5);
            return false;
        }).ticks(1).end(o -> {
            lander.letGo();
            hud(bot).entrySet().forEach(e -> o.add(e.getKey(), e.getValue()));
        });
    }

    // --- The land around ---------------------------------------------------------------------------------

    /**
     * Heights of the ground in view, as a grid. A cell has the lowest and the highest spot whose top can be seen from
     * the eyes; a cell without such a spot is null.
     */
    private static Plan survey(Bot bot, Args a) {
        EntityPlayerMP p = bot.player();
        WorldServer w = bot.world();
        int far = bot.bench.server.func_184103_al().func_72395_o() * 16;
        int radius = a.integer("radius", Math.min(96, far), 8, far);
        int step = a.integer("step", 8, 1, 32);
        if (2 * radius / step > 80) throw new Refused("that is more than 80 cells in a row; use a larger step");
        int skip = step < 4 ? 1 : 2;
        Vec3d eyes = p.func_174824_e(1);
        int x0 = (int) Math.floor(eyes.field_72450_a) - radius;
        int z0 = (int) Math.floor(eyes.field_72449_c) - radius;
        Map<String, Integer> tops = new TreeMap<>();
        JsonArray high = new JsonArray();
        JsonArray low = new JsonArray();
        for (int z = z0; z < z0 + 2 * radius; z += step) {
            JsonArray highRow = new JsonArray();
            JsonArray lowRow = new JsonArray();
            for (int x = x0; x < x0 + 2 * radius; x += step) {
                int max = Integer.MIN_VALUE;
                int min = Integer.MAX_VALUE;
                for (int dx = 0; dx < step; dx += skip) for (int dz = 0; dz < step; dz += skip) {
                    BlockPos top = top(w, x + dx, z + dz);
                    if (top == null || !sees(w, eyes, top)) continue;
                    max = Math.max(max, top.func_177956_o());
                    min = Math.min(min, top.func_177956_o());
                    if (dx == 0 && dz == 0) tops.merge(String.valueOf(w.func_180495_p(top).func_177230_c().getRegistryName()), 1, Integer::sum);
                }
                if (max == Integer.MIN_VALUE) {
                    highRow.add(JsonNull.INSTANCE);
                    lowRow.add(JsonNull.INSTANCE);
                } else {
                    highRow.add(max);
                    lowRow.add(min);
                }
            }
            high.add(highRow);
            low.add(lowRow);
        }
        JsonObject o = new JsonObject();
        o.addProperty("x0", x0);
        o.addProperty("z0", z0);
        o.addProperty("step", step);
        o.add("highest", high);
        o.add("lowest", low);
        JsonObject blocks = new JsonObject();
        tops.forEach(blocks::addProperty);
        o.add("top_blocks", blocks);
        return Plan.now(o);
    }

    private static BlockPos top(WorldServer w, int x, int z) {
        BlockPos c = new BlockPos(x, 0, z);
        if (!w.func_175667_e(c)) return null;
        // The first air above everything that stops movement or is liquid.
        BlockPos top = w.func_175725_q(c).func_177977_b();
        return top.func_177956_o() < 0 ? null : top;
    }

    private static boolean sees(WorldServer w, Vec3d eyes, BlockPos top) {
        Vec3d spot = new Vec3d(top.func_177958_n() + 0.5, top.func_177956_o() + 1.05, top.func_177952_p() + 0.5);
        if (spot.field_72448_b > eyes.field_72448_b + 60) return false;
        RayTraceResult hit = w.func_147447_a(eyes, spot, false, true, false);
        return hit == null || hit.func_178782_a() != null && hit.func_178782_a().func_177951_i(top) <= 2;
    }
}
