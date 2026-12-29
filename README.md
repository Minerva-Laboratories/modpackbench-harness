# ModpackBench-Harness

This repository contains the code that runs the benchmarks of [ModpackBench](https://github.com/Minerva-Laboratories/ModpackBench). It connects a language model to a Minecraft server with a modpack, and it records the result.

| Repository | Contents |
|---|---|
| [ModpackBench](https://github.com/Minerva-Laboratories/ModpackBench) | The benches, the results and the data. Start there to read about the project. |
| **ModpackBench-Harness** (this repository) | The code: the game mod, the SDK, the sandbox and the runner. Use it to start a run. |

Both are part of [Play by Code](https://github.com/Minerva-Laboratories/Play-by-Code).

![The player in its workshop with a water wheel and machines](https://raw.githubusercontent.com/Minerva-Laboratories/ModpackBench/main/images/dj2-workshop.webp)

*Claude Sonnet 5.6 plays Divine Journey 2 with this harness. The model does not see this picture.*

## How it works

The model reads the state of the game as text and writes Python programs. The programs control a real player on a Forge server. The game stops while the model thinks.

<img src="docs/architecture.png" alt="The model has four tools and works in a sandbox without a network. A relay passes only player actions to the Minecraft server. A runner starts the model, reads the score and saves the results." width="620">

1. The **runner** starts the game server and the model. It stops at the limits that you set, and it can continue a run.
2. The **sandbox** runs the programs of the model. It has no network and no access to your files.
3. The **relay** passes only player actions to the game.
4. The **mod** does the actions, with the same limits as for a human player.
5. The **quest book** of the modpack decides the score. The model cannot write it.
6. The runner saves the score, the programs and a **recording** of the game.

A program looks like this:

```python
>>> game.inspect((3, 41, 2))
{"name": "Wooden Crucible", "tanks": ["750 mB Water of 4000 mB"], ...}
>>> game.move((1, 42, 2))
Refused: no way to walk there; the closest place you can stand is [1,41,2]. ...
```

## Supported modpacks

| Modpack | Minecraft | Status |
|---|---|---|
| Compact Claustrophobia 1.3.5.2 | 1.12.2 | One long run is complete. Do the game tests again before a new run. |
| Divine Journey 2, version 2.23.4 | 1.12.2 | One long run is in progress. A script does the setup. |

This repository contains no modpack files. You must download the modpack from its authors.

## Requirements

- Linux with `bubblewrap`
- Python 3
- Java 8, and Java 21 to build the mod
- The `claude` command with a login
- For Divine Journey 2: 6 GB of memory for the game server, and approximately 15 GB of disk space for the recording of a long run

## Start a run

This procedure is for Divine Journey 2.

1. Get the code:

   ```sh
   git clone https://github.com/Minerva-Laboratories/ModpackBench-Harness
   cd ModpackBench-Harness
   ```

2. Install the game. The mods need a free key from [CurseForge](https://console.curseforge.com), or a folder with the mods. The option `--accept-eula` accepts the license of the Minecraft server.

   ```sh
   CFAPIKEY=YOUR_KEY python3 harness/setup_dj2.py --accept-eula
   ```

3. Do the checks. They take approximately 25 minutes.

   ```sh
   python3 harness/start_dj2.py --checks-only
   ```

4. Start the run. It uses the plan of your `claude` login. The option `--weekly` sets the limit, in percent of your weekly plan.

   ```sh
   python3 harness/start_dj2.py --model claude-sonnet-5-6 --name my-run --weekly 50
   ```

5. Monitor the run:

   ```sh
   python3 harness/watch.py my-run
   ```

To stop the run, make a file with the name `stop` in `results/runs/my-run/`. The harness saves the game and then stops.

[Setup and runs](docs/setup.md) gives all the options.

## Folders

| Folder | Contents |
|---|---|
| [`harness/`](harness) | The runner, the server control, the live page and the videos |
| [`mod/`](mod) | The Forge mod that controls the player |
| [`sdk/`](sdk) | The Python SDK that the model uses |
| [`sandbox/`](sandbox) | The isolation and the prompt |
| [`packs/`](packs) | The settings of each modpack |
| [`client/`](client) | The game client that makes the videos |
| [`tests/`](tests) | The tests, with and without the game |
| [`docs/`](docs) | The documents |

## Documents

| Document | Contents |
|---|---|
| [Setup and runs](docs/setup.md) | The options, the files of a run and the tests |
| [Sandbox](docs/sandbox.md) | The isolation and its known limits |
| [Recording](docs/recording.md) | The films and the live page |
| [The mod](docs/mod.md) | How the mod operates, and how to add support for a block |
| [Recipe index](docs/recipe_index.md) | What the model can look up |

The rules of the benchmark are in [the method](https://github.com/Minerva-Laboratories/ModpackBench/blob/main/docs/method.md) of ModpackBench.

## Known limits

- The sandbox does not protect against an error in the Linux kernel or in `bubblewrap`.
- The `claude` command shows the email address of your account to the model. Thus, look for your address in a transcript before you publish it.
- The recordings contain textures of the mods. Do not publish them without permission from the authors.

## License

The code and the documents have the [Apache License 2.0](LICENSE). Minecraft belongs to Mojang. The modpacks and the mods belong to their authors. This project has no connection to Mojang or to these authors.
