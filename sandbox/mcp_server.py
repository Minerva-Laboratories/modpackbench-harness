"""MCP server (stdio, JSON-RPC by hand) with the only four tools of the isolated model.

    mcp_server.py RUN_FOLDER [PACKAGE ...]

RUN_FOLDER is made by harness/campaign.py: workspace/, public/, sock/ and private/game.json (port and token). PACKAGE is a name in packages.json.
Calls run one at a time, in the main thread.
"""
import json
import os
import pathlib
import sys
import time

import relay
from box import MAX_SECONDS, Box, Refused

TEXT, NUMBER = {"type": "string"}, {"type": "integer", "minimum": 0}


def tool(name, description, required, **properties):
    return {"name": name, "description": description, "inputSchema": {
        "type": "object", "properties": properties, "required": required, "additionalProperties": False}}


TOOLS = [
    tool("python", "Run a Python 3 program in the sandbox, in the folder /work, and return what it prints. Every call "
         "is a new process: variables and imports are gone, only files in /work stay. Modules in /work and the game "
         "SDK can be imported without changing sys.path. "
         f"timeout_s is the time limit in real seconds (default 120, at most {MAX_SECONDS}).",
         ["code"], code=TEXT, timeout_s=NUMBER),
    tool("read_file", "Read a text file of /work or /game. offset is the first line, from 0; limit is the number of lines "
         "(default 500).", ["path"], path=TEXT, offset=NUMBER, limit=NUMBER),
    tool("write_file", "Write a text file in /work. Replaces the file if it exists.", ["path", "content"],
         path=TEXT, content=TEXT),
    tool("list_files", "List the files in /work.", []),
]
TYPES = {"string": str, "integer": int}


def check(name, args):
    """Arguments of a call, or Refused with the reason."""
    schema = next((t["inputSchema"] for t in TOOLS if t["name"] == name), None)
    if schema is None:
        raise Refused("unknown tool")
    if not isinstance(args, dict):
        raise Refused("arguments must be an object")
    for key in schema["required"]:
        if key not in args:
            raise Refused(f"missing argument: {key}")
    for key, value in args.items():
        kind = schema["properties"].get(key, {}).get("type")
        if kind is None:
            raise Refused(f"unknown argument: {key}")
        if type(value) is not TYPES[kind] or kind == "integer" and value < 0:
            raise Refused(f"{key} must be a {kind}" + (" of at least 0" if kind == "integer" else ""))
    return args


def call(box, name, args):
    """(text, ok) of one tool call."""
    try:
        args = check(name, args)
        if name == "python":
            seconds = args.get("timeout_s", 120)
            if not 1 <= seconds <= MAX_SECONDS:
                raise Refused(f"timeout_s must be from 1 to {MAX_SECONDS}")
            return box.run(args["code"], seconds)
        if name == "read_file":
            return box.read(args["path"], args.get("offset", 0), args.get("limit", 500)), True
        if name == "write_file":
            return box.write(args["path"], args["content"]), True
        return box.list(), True
    except Refused as e:
        return f"refused: {e}", False
    except (OSError, UnicodeError) as e:
        return f"failed: {type(e).__name__}", False  # the full text could show host paths


def answer(box, request):
    """The result for one request, or None if the method is unknown."""
    method, params = request.get("method"), request.get("params") or {}
    if method == "initialize":
        return {"protocolVersion": params.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                "serverInfo": {"name": "game", "version": "1"}}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        text, ok = call(box, params.get("name"), params.get("arguments") or {})
        return {"content": [{"type": "text", "text": text}], "isError": not ok}
    return {} if method == "ping" else None


def open_box(run, packages=()):
    run = pathlib.Path(run).resolve(strict=True)
    socket_path = run / "sock" / f"{os.getpid()}-{int(time.time() * 1000)}.sock"
    relay.start(str(socket_path), run / "private" / "game.json", run / "game.jsonl")
    box = Box(run / "workspace", run / "public", socket_path, run / "private" / "code.py", packages)
    text, ok = box.run("print('ready')", 20)
    if not ok:
        raise SystemExit(f"the sandbox does not work here: {text}")
    return box


def main():
    box = open_box(sys.argv[1], sys.argv[2:])
    for line in sys.stdin:
        try:
            request = json.loads(line)
        except ValueError:
            continue
        if not isinstance(request, dict) or "id" not in request:
            continue  # notifications need no answer
        result = answer(box, request)
        reply = {"jsonrpc": "2.0", "id": request["id"]}
        reply.update({"result": result} if result is not None
                     else {"error": {"code": -32601, "message": "method not found"}})
        print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    main()
