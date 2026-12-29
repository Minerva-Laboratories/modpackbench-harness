package net.minecraft.client.gui;

import com.google.gson.JsonParseException;
import java.io.IOException;
import net.minecraft.entity.player.EntityPlayer;
import net.minecraft.item.ItemStack;
import net.minecraft.nbt.NBTTagList;
import net.minecraft.util.text.ITextComponent;
import net.minecraft.util.text.ITextComponent$Serializer;

/** Stands for the book of the game itself: a page at a time, and a button for the next and the last one. Nobody writes in it here. */
public class GuiScreenBook extends GuiScreen {
    private static final int LEFT = (WIDTH - 192) / 2;
    private final NBTTagList pages;
    private int page;

    public GuiScreenBook(EntityPlayer player, ItemStack book, boolean unsigned) {
        pages = book.func_77942_o() ? book.func_77978_p().func_150295_c("pages", 8) : new NBTTagList();
    }

    @Override
    public void func_73866_w_() {
        field_146292_n.add(new GuiButton(1, LEFT + 120, 156, 23, 13, "next page"));
        field_146292_n.add(new GuiButton(2, LEFT + 38, 156, 23, 13, "page before"));
        turn(0);
    }

    private void turn(int by) {
        page = Math.max(0, Math.min(pages.func_74745_c() - 1, page + by));
        field_146292_n.get(0).field_146125_m = page < pages.func_74745_c() - 1;
        field_146292_n.get(1).field_146125_m = page > 0;
    }

    @Override
    protected void func_146284_a(GuiButton button) throws IOException {
        turn(button.field_146127_k == 1 ? 1 : -1);
    }

    @Override
    public void func_73863_a(int x, int y, float partial) {
        if (pages.func_74745_c() > 0) {
            String text = pages.func_150307_f(page);
            try {
                ITextComponent c = ITextComponent$Serializer.func_150699_a(text);
                if (c != null) text = c.func_150254_d();
            } catch (JsonParseException e) {
                // A page can also be a plain text.
            }
            field_146289_q.func_78276_b("Page " + (page + 1) + " of " + pages.func_74745_c(), LEFT + 40, 18, 0);
            field_146289_q.func_78279_b(text, LEFT + 36, 34, 116, 0);
        }
        super.func_73863_a(x, y, partial);
    }
}
