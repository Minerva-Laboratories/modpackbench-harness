package modbench.play;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.io.IOException;
import java.io.Reader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.regex.Pattern;

/** What is particular to the pack: packs/NAME/game.json of the harness, which the property modbench.rules names. */
final class Rules {
    static final Rules PACK = new Rules(read());

    /** Make a team at the first login, as the pack does in single player. */
    final boolean makeTeam;
    /** Commands that the client of the pack sends at every login. */
    final List<String> joinCommands;
    /** The commands that the pack offers to a player, and the same as a text for him. */
    final Pattern commands;
    final String commandsText;
    /** Commands behind a link that a quest gives: {"quest", "command"}. */
    final JsonArray linkedCommands;
    /** Blocks that make up walls. look counts them and does not list them. */
    final Set<String> plainBlocks;
    /** look lists the blocks of a kind one by one up to this number, and more of them as a group. 0 lists every block. */
    final int listUpTo;
    /** Only what a straight line from the eyes reaches is in sight, else everything in the space that is connected to the player. */
    final boolean lineOfSight;
    /** The pack has a map mod. */
    final boolean map;
    /** The player may claim chunks and keep them loaded (Claims.java). */
    final boolean chunks;
    /** The verbs for programs that react within ticks (Controls.java). */
    final boolean controls;

    private Rules(JsonObject o) {
        makeTeam = o.get("make_team").getAsBoolean();
        joinCommands = texts(o, "join_commands");
        commands = Pattern.compile(o.get("commands").getAsString());
        commandsText = o.get("commands_text").getAsString();
        linkedCommands = o.getAsJsonArray("linked_commands");
        plainBlocks = new HashSet<>(texts(o, "plain_blocks"));
        listUpTo = o.get("list_up_to").getAsInt();
        map = o.get("map").getAsBoolean();
        chunks = o.get("chunks").getAsBoolean();
        controls = o.get("controls").getAsBoolean();
        lineOfSight = o.get("line_of_sight").getAsBoolean();
    }

    private static List<String> texts(JsonObject o, String name) {
        List<String> out = new ArrayList<>();
        for (JsonElement e : o.getAsJsonArray(name)) out.add(e.getAsString());
        return out;
    }

    private static JsonObject read() {
        String file = System.getProperty("modbench.rules");
        if (file == null) throw new IllegalStateException("start the server with -Dmodbench.rules=packs/NAME/game.json");
        try (Reader in = Files.newBufferedReader(Paths.get(file), StandardCharsets.UTF_8)) {
            return new JsonParser().parse(in).getAsJsonObject();
        } catch (IOException e) {
            throw new IllegalStateException(e);
        }
    }
}
