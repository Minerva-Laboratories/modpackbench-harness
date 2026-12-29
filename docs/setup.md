# Setup and runs

This page gives the options for Divine Journey 2. The [README](../README.md) gives the short procedure.

## Install the game

`harness/setup_dj2.py` downloads Forge, the Minecraft server, the open files of the modpack and the 205 mods of the server. Then it builds the mod of this repository, makes the base world and exports the recipe index.

| Source of the mods | Command |
|---|---|
| A free key from [CurseForge](https://console.curseforge.com) | `CFAPIKEY=YOUR_KEY python3 harness/setup_dj2.py --accept-eula` |
| The folder `mods/` of the server pack, which you download with a browser | `python3 harness/setup_dj2.py --accept-eula --mods FOLDER` |

If the script stops, start it again. It keeps the files that are already there. Git ignores all downloaded files. Do not publish them.

## Start, stop and continue

Use a terminal of your own. Connect the charger and close other programs.

```sh
python3 harness/start_dj2.py --model claude-sonnet-5-6 --name my-run --weekly 50   # checks, then a new run
python3 harness/watch.py my-run                                                    # the score and the last notes
touch results/runs/my-run/stop                                                     # save the game and stop
python3 harness/start_dj2.py --resume my-run --weekly 50                           # continue
```

A resumed run does not remember `--weekly`. Give it again each time.

| Option of `start_dj2.py` | Function |
|---|---|
| `--weekly PERCENT` | Stops the run when the weekly usage of your account gets to this value |
| `--context TOKENS` | The size at which the conversation is summarized. The default is in `packs/divine-journey-2/pack.json` |
| `--effort LEVEL` | The effort of the model |
| `--new-library` | Gives a resumed run the newest recipe index and SDK. `results.json` records the moment |
| `--checks-only` | Does the checks and starts no run |

`start_dj2.py` starts `harness/campaign.py`, which has more options: limits for tokens, game ticks and hours, the interval of the snapshots, and the free disk space at which a run stops. `python3 harness/campaign.py new --help` lists them.

## Resources

| Resource | Quantity |
|---|---|
| Memory | 6 GB for the game server. The camera of the live page needs 7 GB more, on the same computer or on a different one |
| Disk | Approximately 60 MB of recording for each hour of game time, and the snapshots of the world |
| Start of the server | 2 to 4 minutes |

## What happens when something fails

- **Usage limit:** the harness saves the game, stops the server and waits for the reset.
- **Network failure:** the harness tries again for a maximum of 12 hours.
- **Failure of the game server:** the harness starts it again from the last save.
- **Computer off:** nothing starts automatically. Resume the run.

## Files of a run

The folder `results/runs/RUN/` contains these files:

| File | Contents |
|---|---|
| `report.md`, `results.json` | The result: quests, tokens, cost, times and deaths |
| `transcript.jsonl` | The messages of the model, with their times |
| `game.jsonl` | Each request to the game, with a short form of the reply |
| `workspace/` | The notes and the programs of the model |
| `recording/` | The [recording](recording.md) |
| `snapshots/` | Copies of the world. Do not write into them: files that did not change are hard links |

## Tests

```sh
python3 tests/campaign/test_sandbox.py       # the isolation
python3 tests/campaign/test_runner.py        # the runner, with a replacement for the model
python3 tests/campaign/test_pack.py          # the settings of the modpacks
python3 tests/campaign/test_run_dj2.py       # a complete run in the game, with a replacement for the model
python3 tests/campaign/test_dj2.py --help    # the mechanics of the mods, in the game
```

`start_dj2.py --checks-only` does the first four.
