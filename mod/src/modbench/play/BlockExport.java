package modbench.play;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.Map;
import modbench.ModBench;
import net.minecraft.block.Block;
import net.minecraft.block.state.IBlockState;
import net.minecraft.entity.Entity;
import net.minecraft.util.math.AxisAlignedBB;
import net.minecraft.util.math.BlockPos;
import net.minecraft.world.World;
import net.minecraftforge.fml.common.registry.EntityEntry;
import net.minecraftforge.fml.common.registry.EntityRegistry;
import net.minecraftforge.fml.common.registry.ForgeRegistries;

/**
 * What the viewer of recordings (harness/make_viewer.py) must know about the pack and cannot read from files: the name, shape
 * and map colour of every block number, and the names and sizes of the entities. Creates entities, so only for a throwaway world.
 */
public final class BlockExport {
    public static JsonObject export(World world, String file) throws Exception {
        JsonObject blocks = new JsonObject();
        BlockPos air = new BlockPos(world.func_175694_M().func_177958_n(), 250, world.func_175694_M().func_177952_p());
        int faults = 0;
        for (Block block : ForgeRegistries.BLOCKS) {
            JsonObject metas = new JsonObject();
            for (int meta = 0; meta < 16; meta++) {
                JsonObject o = new JsonObject();
                try {
                    IBlockState state = block.func_176203_a(meta);
                    if (block.func_176201_c(state) != meta) continue;
                    String text = state.toString();
                    int at = text.indexOf('[');
                    if (at >= 0) o.addProperty("state", text.substring(at + 1, text.length() - 1));
                    o.addProperty("render", state.func_185901_i().toString());
                    if (state.func_185914_p()) o.addProperty("opaque", true);
                    if (state.func_185904_a().func_76224_d()) o.addProperty("liquid", true);
                    try {
                        o.addProperty("color", state.func_185909_g(world, air).field_76291_p);
                    } catch (Throwable e) {
                        faults++;
                    }
                    try {
                        AxisAlignedBB b = state.func_185900_c(world, air);
                        JsonArray box = new JsonArray();
                        for (double v : new double[] {b.field_72340_a, b.field_72338_b, b.field_72339_c, b.field_72336_d,
                                b.field_72337_e, b.field_72334_f}) box.add(Math.round(v * 1000) / 1000.0);
                        if (!box.toString().equals("[0.0,0.0,0.0,1.0,1.0,1.0]")) o.add("box", box);
                    } catch (Throwable e) {
                        faults++;
                    }
                } catch (Throwable e) {
                    faults++;
                    continue;
                }
                metas.add(Integer.toString(meta), o);
            }
            blocks.add(block.getRegistryName().toString(), metas);
        }
        JsonObject entities = new JsonObject();
        Map<?, ?> mod = (Map<?, ?>) ModBench.findField(EntityRegistry.class, "entityClassRegistrations").get(EntityRegistry.instance());
        for (EntityEntry entry : ForgeRegistries.ENTITIES) {
            JsonObject o = new JsonObject();
            o.addProperty("name", entry.getName());
            EntityRegistry.EntityRegistration r = (EntityRegistry.EntityRegistration) mod.get(entry.getEntityClass());
            if (r != null) o.addProperty("spawn", r.getContainer().getModId() + " " + r.getModEntityId());
            try {
                Entity e = entry.newInstance(world);
                o.addProperty("width", e.field_70130_N);
                o.addProperty("height", e.field_70131_O);
            } catch (Throwable e) {
                faults++;
            }
            entities.add(entry.getRegistryName().toString(), o);
        }
        JsonObject all = new JsonObject();
        all.add("blocks", blocks);
        all.add("entities", entities);
        Path path = Paths.get(file);
        Files.write(path, all.toString().getBytes(StandardCharsets.UTF_8));
        JsonObject out = new JsonObject();
        out.addProperty("blocks", blocks.size());
        out.addProperty("entities", entities.size());
        out.addProperty("faults", faults);
        return out;
    }
}
