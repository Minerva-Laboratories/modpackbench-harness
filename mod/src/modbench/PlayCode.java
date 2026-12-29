package modbench;

import com.google.gson.JsonObject;

/** The entry point of the campaign code (modbench.play.Campaign). PlayHost loads it and can replace it. */
public interface PlayCode {
    /** Join, or join again, with the player of this name. */
    JsonObject start(String name) throws Exception;

    /** Referee verbs that start with "campaign_", and export_recipes. */
    ModBench.Outcome admin(JsonObject a) throws Exception;

    /** One verb of the agent that plays as this player. */
    ModBench.Outcome act(String name, JsonObject a) throws Exception;

    /** The start of every game tick, before the worlds tick. */
    void tick();

    /** A player breaks a block; no other mod has cancelled it. */
    default void onBreak(net.minecraftforge.event.world.BlockEvent.BreakEvent event) { }

    /** A player placed a block. */
    default void onPlace(net.minecraftforge.event.world.BlockEvent.PlaceEvent event) { }

    /** All players log out, which saves them. */
    void unload();
}
