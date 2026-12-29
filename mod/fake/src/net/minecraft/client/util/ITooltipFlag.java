package net.minecraft.client.util;

/** Whether a tooltip shows the lines for people who make mods. */
public interface ITooltipFlag {
    boolean func_194127_a();

    enum TooltipFlags implements ITooltipFlag {
        NORMAL(false),
        ADVANCED(true);

        final boolean advanced;

        TooltipFlags(boolean advanced) {
            this.advanced = advanced;
        }

        @Override
        public boolean func_194127_a() {
            return advanced;
        }
    }
}
