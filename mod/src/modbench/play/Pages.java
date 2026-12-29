package modbench.play;

import net.minecraft.item.ItemStack;
import net.minecraft.item.crafting.Ingredient;

/** Takes recipes that a mod shows only in its own book, in the form of the recipe viewer (JeiIndex.java). */
interface Pages {
    /** The machine can be null. */
    void category(String uid, String title, String mod, String machine);

    Page page(String uid);

    /** One recipe. The places are pixels, as in the viewer: 18 from one slot to the next. */
    interface Page {
        Page in(int x, int y, Ingredient what);

        Page in(ItemStack what);

        Page needs(String what);

        Page out(ItemStack what);

        /** A result that is no item. */
        Page gives(String what);

        Page text(String line);

        Page shapeless();
    }
}
