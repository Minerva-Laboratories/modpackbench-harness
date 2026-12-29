# The mod

The mod runs in a Forge 1.12.2 server without graphics. It adds one real player to the server, and it makes the world stop between the actions. The programs of the model use the Python SDK in `sdk/campaign.py`, and the SDK sends each action to the mod.

- The player is a normal server player. The code of the game calculates movement, hunger, damage and collisions.
- The mod presses the movement keys. Blocks, items and windows go through the packet handlers of the server.
- The world moves only during an action. Each reply gives the quantity of ticks, what the player got and lost, and new messages.
- An action that a human player cannot do gets a refusal with the reason.

## Files

| File in `mod/src/modbench/` | Function |
|---|---|
| `ModBench.java` | The HTTP server and the control of the ticks |
| `play/Campaign.java` | The table of the actions, and the administrator actions for the harness |
| `play/Bot.java` | Login, death, messages and status |
| `play/Move.java`, `Ground.java`, `Jump.java`, `Hands.java`, `Fight.java`, `Look.java`, `Craft.java`, `Quests.java`, `Windows.java` | One subject each |
| `play/Parts.java` | What a mod adds to the core. The mod loads a part only if that mod is there |
| `play/adapters/` | What the blocks of one mod show, and what a player can set |
| `play/Screens.java`, `core/` | The windows of the mods, see below |
| `play/Recorder.java` | The [recording](recording.md) |

The settings of a modpack are in `packs/NAME/`: the commands that a player can use, the goal, and the quests that do not count.

## The windows of the mods

Many parts of a modpack exist only in the client: tooltips, buttons, manuals and the recipe viewer. With `"client": true` in `pack.json`, this client code runs on the server for the simulated player. `mod/build_client.sh` makes replacements for the classes that a server does not have. Then `Screens.java` opens the real window of a mod and gives its texts, buttons and slots by name. A new window needs no new code.

Text that a client draws only as a picture needs a part that puts it into words, for example the aspects of Thaumcraft.

## Build

```sh
python3 harness/lane.py NAME divine-journey-2    # a server folder of its own, a "lane"
sh mod/build.sh NAME                             # build the mod into that lane
sh mod/check_sides.sh NAME                       # check without the game that all classes link
```

Do not build into a lane while its server is on. The code in `play/` can change without a restart:

```sh
python3 harness/serve_lane.py NAME world-base 60    # start a server for 60 minutes
sh mod/build_play.sh NAME                           # prints a folder
# POST /admin {"verb": "campaign_reload", "classes": "THAT FOLDER"}
```

## Add support for a block

1. Write `play/adapters/XAdapter.java` with the interface `Adapter`: `handles`, `describe` and `set`.
2. Do in `set` only what the server does for that button. For all other requests, throw `Refused` with the reason.
3. Add one line to the table in `Adapters.java`.

## Speed

Measured on a laptop with Divine Journey 2, in a world after 151 hours of play:

| Quantity | Value |
|---|---|
| Speed of the game during an action | 184 to 187 ticks per second, 9 times the normal speed |
| Search for a path that does not exist | 0.16 s, then 0.08 s for more searches from the same position |
