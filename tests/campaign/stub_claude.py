#!/usr/bin/python3 -I
"""Stands in for the claude command in test_runner.py. Uses no model and no network.

It takes the next step from private/scenario.json of the run and prints the events that the real command would print.
The events copy those seen with Claude Code 2.1.357, except the ones for a limit that is reached, which are written from
the documentation (a real limit was never hit in a test).
"""
import fcntl
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.request

args = sys.argv[1:]
private = pathlib.Path(args[args.index("--mcp-config") + 1]).parent
calls = private / "stub_calls.jsonl"
number = len(calls.read_text().splitlines()) if calls.exists() else 0
step = json.loads((private / "scenario.json").read_text())[number]
with open(calls, "a") as f:
    f.write(json.dumps({"args": args, "message": sys.stdin.read(),
                        "context": os.environ.get("CLAUDE_CODE_AUTO_COMPACT_WINDOW")}) + "\n")


def emit(**event):
    print(json.dumps(event), flush=True)


def play(**request):
    """A game action as the relay does and logs it."""
    with open(private / "game.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        game = json.loads((private / "game.json").read_text())
        urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{game['port']}/agent", json.dumps(request).encode(),
                                                      {"X-Token": game["token"]})).read()
    with open(private.parent / "game.jsonl", "a") as log:
        log.write(json.dumps({"verb": request["verb"], "played": True}) + "\n")
    emit(type="user", message={"content": "done"})
    time.sleep(0.3)  # a model also needs time before its next action


def python(programs):
    """Run programs through the real MCP server, sandbox and relay, and keep what the model would see."""
    server = json.loads((private / "mcp.json").read_text())["mcpServers"]["game"]
    with subprocess.Popen([server["command"], *server["args"]], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True) as mcp:
        for code in programs:
            request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                       "params": {"name": "python", "arguments": {"code": code, "timeout_s": 300}}}
            print(json.dumps(request), file=mcp.stdin, flush=True)
            text = json.loads(mcp.stdout.readline())["result"]["content"][0]["text"]
            with open(private / "stub_output.jsonl", "a") as f:
                f.write(json.dumps(text) + "\n")
            emit(type="user", message={"content": text})
            time.sleep(0.5)


tools = [f"mcp__game__{t}" for t in ("python", "read_file", "write_file", "list_files")]
emit(type="system", subtype="init", session_id="stub-session", tools=tools + step.get("extra_tools", []))
time.sleep(0.3)  # the runner checks the tools before a model can use one
emit(type="stream_event", event={"type": "message_start", "message": {
    "id": f"m{number}", "usage": {"input_tokens": 1, "cache_creation_input_tokens": 100, "output_tokens": 1}}})
emit(type="stream_event", event={"type": "message_delta", "usage": {"output_tokens": 50}})
def usage(week, week_ends=2_000_000_000, five_hours=0.3, **more):
    emit(type="rate_limit_event", rate_limit_info={
        "status": "allowed", "resetsAt": 1_900_000_000, "rateLimitType": "five_hour", "overageStatus": "rejected",
        "isUsingOverage": False, "unifiedWindows": {
            "five_hour": {"utilization": five_hours, "resetsAt": 1_900_000_000, "status": "allowed"},
            "seven_day": {"utilization": week, "resetsAt": week_ends, "status": "allowed"}}, **more})
    time.sleep(0.3)  # as in play(): the runner reads the event before the next action


for request in step.get("play", []):
    if "usage" in request:
        usage(**request["usage"])
    else:
        play(**request)
python(step.get("python", []))
time.sleep(step.get("sleep", 0))
if "limit" in step:
    emit(type="rate_limit_event", rate_limit_info={"status": "rejected", "resetsAt": step["limit"],
                                                  "rateLimitType": step.get("limit_type", "five_hour")})
    emit(type="assistant", error="rate_limit", message={"id": "x", "content": []})
    emit(type="result", subtype="success", is_error=True, api_error_status=429, result="You've hit your session limit", usage={})
    sys.exit(1)
if "error" in step:
    emit(type="assistant", error=step["error"], message={"id": "x", "content": []})
    emit(type="result", subtype="success", is_error=True, result=step.get("text", "stub error"), usage={})
    sys.exit(1)
emit(type="result", subtype="success", is_error=False, usage={
    "input_tokens": 1, "cache_creation_input_tokens": 100, "cache_read_input_tokens": 0, "output_tokens": 50})
