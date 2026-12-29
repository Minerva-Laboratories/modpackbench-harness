# Sandbox

The model has four tools: `python`, `read_file`, `write_file` and `list_files`. Its programs run in `bubblewrap`.

```
claude (no tools of its own)
  -> sandbox/mcp_server.py: the four tools
       -> bubblewrap: the Python program of the model
            -> unix socket -> relay -> the game server, player actions only
```

| File | Function |
|---|---|
| `sandbox/box.py` | The `bubblewrap` command, the limits and the file tools |
| `sandbox/relay.py` | Sends player actions to the game and writes the log |
| `sandbox/mcp_server.py` | The four tools |
| `sandbox/prompt.md` | The system prompt |

## What a program can use

- **Read:** the SDK, the recipe index and the quest book in `/game`, and `/usr` for Python.
- **Write:** `/work`, which the run keeps. `/tmp` is new for each program.
- **No access:** the network, your home folder, `/etc`, `/proc`, and other processes.

| Limit for each program | Value |
|---|---|
| Memory | 1.5 GB |
| Processes | 32 |
| Processors | 2 |
| Time | 30 minutes |
| Output | 20,000 characters |
| Size of `/work` | 1 GB and 20,000 files |

The limits need a systemd user session. Without it, the harness does not start.

The model does not get the token or the port of the game server. The relay adds them. An error in the server goes to the log, and the model gets only "internal error".

## What the model knows about you

The `claude` command gives the model the email address of your account, the operating system and the date. No option removes the address. A program cannot send it, because it has no network, but the model can write it in its texts. **Look for your address in a transcript before you publish it.**

## Known limits

- The sandbox does not protect against an error in the Linux kernel or in `bubblewrap`. It has no seccomp filter.
- `/usr` shows which packages your computer has.
- `/work` can become larger than its limit for approximately two seconds.
