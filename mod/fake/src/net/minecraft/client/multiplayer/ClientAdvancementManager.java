package net.minecraft.client.multiplayer;

import java.util.HashMap;
import java.util.Map;
import net.minecraft.advancements.Advancement;
import net.minecraft.advancements.AdvancementList;
import net.minecraft.advancements.AdvancementManager;
import net.minecraft.advancements.AdvancementProgress;
import net.minecraft.client.Minecraft;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.util.ResourceLocation;
import net.minecraftforge.fml.common.FMLCommonHandler;

/** Stands for what a client knows of the advancements. Some books open their pages with them. */
public class ClientAdvancementManager {
    private final AdvancementManager all = FMLCommonHandler.instance().getMinecraftServerInstance().func_191949_aK();
    private final AdvancementList list = new AdvancementList() {
        @Override
        public Advancement func_192084_a(ResourceLocation id) {
            return all.func_192778_a(id);
        }
    };
    /** Mods find this one by its name. */
    private final Map<Advancement, AdvancementProgress> field_192803_d = new HashMap<>();

    /** As they are now for the player who looks. */
    public ClientAdvancementManager(Minecraft client) {
        EntityPlayerMP player = (EntityPlayerMP) client.field_71439_g;
        for (Advancement a : all.func_192780_b()) {
            AdvancementProgress p = player.func_192039_O().func_192747_a(a);
            if (p.func_192105_a()) field_192803_d.put(a, p);
        }
    }

    public AdvancementList func_194229_a() {
        return list;
    }
}
