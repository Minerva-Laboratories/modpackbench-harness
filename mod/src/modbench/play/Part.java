package modbench.play;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import io.netty.buffer.ByteBuf;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import modbench.ModBench;
import net.minecraft.command.ICommandSender;
import net.minecraft.entity.Entity;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.inventory.Container;
import net.minecraft.inventory.Slot;
import net.minecraft.item.ItemStack;
import net.minecraft.item.crafting.IRecipe;
import net.minecraft.util.math.BlockPos;

/** What one mod adds to the campaign. Parts lists them and loads those whose mod is there. */
interface Part {
    /** The verbs that exist only with this mod. */
    default void register(Map<String, Verb> verbs) { }

    /** A test helper of the harness that exists only with this mod: the result, or null if this part does not know the verb. */
    default JsonObject admin(String verb, Bot bot, JsonObject args) {
        return null;
    }

    /** The structures of many blocks that the mod shows in its book. */
    default void structures(Structures out) { }

    /** Recipes that only the book of the mod shows, for the recipe index. */
    default void recipes(Pages out) { }

    /** The recipe viewer has started: tell it what the mod tells it only in a client. */
    default void viewer() { }

    /** Put into words what the recipe viewer draws only as a picture. */
    default void viewerText(Object recipe, java.util.Collection<String> lines) { }

    /** Before a player joins. */
    default void start() throws Exception { }

    /** After the login of a player. */
    default void join(Bot bot) { }

    /** The start of every game tick while somebody plays. */
    default void tick(ModBench bench) { }

    /** The same for each player: clocks of the mod that would run on while the game stands still. */
    default void gameTime(Bot bot) { }

    /** A message of a mod to the player's client. The data can be read once. */
    default void fromServer(Bot bot, String channel, ByteBuf data) { }

    /** All keys go up at the end of an action. */
    default void letGo(Bot bot) { }

    /** Somebody is about to look at the slots of the open window. */
    default void window(Bot bot, Container window) { }

    /** The player is about to close the open window. */
    default void closing(Bot bot) { }

    /** What the mod does in the player's client, before the player ticks. */
    default void clientTick(Bot bot) { }

    /** The player has just pressed the sneak or the jump key. */
    default void keys(Bot bot, boolean sneak, boolean jump) { }

    /** The player stands on the ground after a tick that began with this vertical speed. */
    default void onGround(Bot bot, double speed) { }

    /** Add what the mod draws on the screen. */
    default void status(EntityPlayerMP p, JsonObject status) { }

    /** Add what the harness wants to know and the player does not see. */
    default void report(Bot bot, JsonObject status) { }

    /** Wait until everything that the mod writes in the background is on the disk. */
    default void save() throws Exception { }

    /** The quests that the player has completed, by number, with their names. */
    default Map<Integer, String> completeQuests(Bot bot) {
        return Collections.emptyMap();
    }

    /** Who runs a command that this mod has shown the player as a link and that the game refuses to a player, or null. */
    default ICommandSender linked(Bot bot, String command) {
        return null;
    }

    /** Throws Refused with the reason when the mod lets nothing happen with this item in hand. */
    default void checkHeld(Bot bot, ItemStack held) { }

    /** What the window marks a slot with, or null. */
    default String accepts(Slot slot) {
        return null;
    }

    /** The overlay for a block, one text for each row, or null. */
    default JsonArray overlay(Bot bot, Hands.Aim aim, ItemStack pick) {
        return null;
    }

    /** Add what the mod draws in the air at a block that the player looks at. */
    default void seen(Bot bot, BlockPos pos, JsonArray probe) { }

    /** The same for an entity. */
    default JsonArray overlay(Bot bot, Entity entity) {
        return null;
    }

    /** Change the lines of an item's tooltip. */
    default void tooltip(EntityPlayerMP p, ItemStack stack, List<String> lines) { }

    /** The recipe inside a wrapper of the mod, or null. */
    default IRecipe unwrap(IRecipe recipe) {
        return null;
    }

    /** Width and height of a shaped recipe that only the mod's wrapper knows, or null. */
    default int[] size(IRecipe recipe) {
        return null;
    }

    /** Throws Refused with the reason while the mod has a screen open that lets the player do nothing else. */
    default void checkFree(Bot bot) { }

    /** Whether the mod shows this dimension on the map of the planets. */
    default boolean mayTravel(EntityPlayerMP p, int dimension) {
        return true;
    }

    /** Dimensions that the mod itself tells the client about. */
    default List<Integer> dimensions() {
        return Collections.emptyList();
    }
}
