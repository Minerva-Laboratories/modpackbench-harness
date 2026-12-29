# Recording, films and the live page

The harness records each run. The recording contains the packets of the game and not a video, so it is small, and you can film each moment again from a different camera. The model does not know that the recording exists.

**Do not publish recordings, films or the 3D page without permission.** They contain textures of the mods, and texts of the model that can contain your email address.

## The camera

A second Minecraft client with the [Replay Mod](https://www.replaymod.com) makes the pictures. It needs Prism Launcher as a Flatpak, an account that is signed in, and an instance with the same mods as the server:

```sh
sh client/build.sh
python3 client/instance.py --pack divine-journey-2 --from "NAME OF AN INSTANCE WITH THE MODPACK"
```

A window opens while the client films. Do not touch it.

## Films

```sh
python3 harness/make_video.py RUN 12                             # segment 12
python3 harness/make_video.py RUN 12 --from 30 --to 80 --speed 2 # a part of it
python3 client/stills.py FILE.mcpr NAME 60000 65000:eyes         # single pictures
python3 harness/make_viewer.py RUN                               # a page with a simple 3D view, without the client
```

## The live page

```sh
python3 harness/live.py RUN --public                             # the page, for you and for guests
python3 harness/live.py RUN --public --always                    # the camera also films when nobody watches
python3 harness/live.py RUN --public --from USER@HOST            # the run is on a different computer
touch results/live.stop                                          # stop the page
```

The page shows the film, the thoughts, the programs, the inventory, the quests and the map. The command prints two links:

- **Your link** operates in your Tailscale network. It does not change.
- **The guest link** goes through a Cloudflare tunnel and changes at each start. It needs `cloudflared`. A person with this link can see the page. `--new-link` makes the old link invalid, and `--password` adds a password.

With `--from`, `harness/mirror.py` copies the necessary files each three seconds. It writes nothing on the other computer. SSH must operate without a password, and the repository must be in the same location below the home folder on the two computers.

## Format

`recording/segment-NNNNNN.mcpr` is a file of the Replay Mod, for a maximum of 10 minutes of game time. Each segment is complete without the others. The times contain only game time: pauses of the model do not exist in a segment.

`recording/index.jsonl` has one JSON object for each line. All lines have `type`, `tick`, `segment`, `ms`, `time`, `dimension` and `position`.

| `type` | More fields |
|---|---|
| `segment`, `segment_end` | `file`, `reason` |
| `verb` | `verb`, `args`, `end_tick`, `error` |
| `quest` | `quest`, `name` |
| `death` | `cause` |

During a long wait, the recorder writes the movements less frequently. It records all changes of blocks, inventory, health and chat. The recorder only reads: it makes no entities and uses no random numbers of the game.
