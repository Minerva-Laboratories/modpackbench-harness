package modbench.play;

import fi.dy.masa.justenoughdimensions.config.DimensionConfig;
import fi.dy.masa.justenoughdimensions.config.DimensionConfigEntry;
import java.util.ArrayList;
import java.util.List;

/** Just Enough Dimensions. */
final class Dimensions implements Part {
    @Override
    public List<Integer> dimensions() {
        List<Integer> out = new ArrayList<>();
        for (DimensionConfigEntry e : DimensionConfig.instance().getRegisteredDimensions()) out.add(e.getDimension());
        return out;
    }
}
