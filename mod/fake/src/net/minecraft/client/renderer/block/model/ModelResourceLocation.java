package net.minecraft.client.renderer.block.model;

import java.util.Locale;
import net.minecraft.util.ResourceLocation;

/** Stands for the name of a model: a place and a variant. */
public class ModelResourceLocation extends ResourceLocation {
    private final String variant;

    public ModelResourceLocation() {
        this("modbench:nothing#normal");
    }

    public ModelResourceLocation(String all) {
        this(all.split("#")[0], all.contains("#") ? all.substring(all.indexOf('#') + 1) : "normal");
    }

    public ModelResourceLocation(ResourceLocation place, String variant) {
        this(place.toString(), variant);
    }

    public ModelResourceLocation(String place, String variant) {
        super(place);
        this.variant = variant == null || variant.isEmpty() ? "normal" : variant.toLowerCase(Locale.ROOT);
    }

    public String func_177518_c() {
        return variant;
    }

    @Override
    public boolean equals(Object other) {
        return other instanceof ModelResourceLocation && super.equals(other) && variant.equals(((ModelResourceLocation) other).variant);
    }

    @Override
    public int hashCode() {
        return 31 * super.hashCode() + variant.hashCode();
    }

    @Override
    public String toString() {
        return super.toString() + '#' + variant;
    }
}
