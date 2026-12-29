"""A tiny stand-in for the game server, to test the sandbox and the runner without Minecraft.

It speaks the protocol of docs/mod.md for a few verbs and has the parts of harness/server.py that the runner uses.
The "world" is one JSON file, written on save and stop.
"""
import http.server
import json
import pathlib
import secrets
import threading

QUESTS = {
    "1": ("Lumber", "Have 4 minecraft:log in your inventory."),
    "92": ("Planks", "Craft 8 minecraft:planks."),
    "3": ("Patience", "Reach game tick 500."),
}
LOGS = [[x, 1, 3] for x in range(6)]


class FakeServer:
    def __init__(self, world, folder):
        self.world, self.world_dir = world, pathlib.Path(folder) / world
        self.token, self.agent_token = secrets.token_hex(8), None
        self.state = None

    # --- What harness/server.py offers --------------------------------------------------------------------

    def start(self):
        file = self.world_dir / "state.json"
        self.state = json.loads(file.read_text()) if file.exists() else {
            "tick": 0, "pos": [0, 1, 0], "items": {}, "logs": list(LOGS), "done": {}}
        game, self.lock = self, threading.Lock()

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                expected = {"/agent": game.agent_token, "/admin": game.token}.get(self.path)
                code, reply = 403, "bad token"
                if expected and self.headers.get("X-Token") == expected:
                    with game.lock:
                        code, reply = 200, json.dumps((game.act if self.path == "/agent" else game.referee)(body))
                data = reply.encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.http = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.http.daemon_threads = True
        self.port = self.http.server_address[1]
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        return self

    def stop(self):
        self.save()
        self.http.shutdown()
        self.http.server_close()

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()

    def save(self):
        self.world_dir.mkdir(parents=True, exist_ok=True)
        (self.world_dir / "state.json").write_text(json.dumps(self.state))

    def admin(self, verb, timeout=120, **args):
        """Raises RuntimeError for a fault of the game, like the real one."""
        with self.lock:
            return self.referee({"verb": verb, **args})

    # --- Verbs --------------------------------------------------------------------------------------------

    def referee(self, a):
        if a["verb"] == "campaign_start":
            self.agent_token = secrets.token_hex(8)
            return {"token": self.agent_token}
        if a["verb"] == "campaign_status":
            return {"tick": self.state["tick"], "quests": {
                q: "completed" if q in self.state["done"] else "open" for q in QUESTS}}
        if a["verb"] == "campaign_save":
            self.save()
            return {}
        return {"error": "unknown verb"}

    def act(self, a):
        s, verb = self.state, a.get("verb")
        reply = getattr(self, "verb_" + str(verb), lambda a: {"error": "unknown verb"})(a)
        for quest, reached in (("1", s["items"].get("minecraft:log", 0) >= 4),
                               ("92", s["items"].get("minecraft:planks", 0) >= 8), ("3", s["tick"] >= 500)):
            if reached:
                s["done"].setdefault(quest, s["tick"])
        return reply

    def verb_status(self, a):
        return {"position": self.state["pos"], "health": 20, "food": 20, "tick": self.state["tick"]}

    def verb_look(self, a):
        return {"blocks": [{"pos": p, "id": "minecraft:log", "meta": 0, "name": "Oak Wood"} for p in self.state["logs"]]}

    def verb_inventory(self, a):
        return {"slots": [{"slot": i, "item": k, "count": n} for i, (k, n) in enumerate(self.state["items"].items())]}

    def verb_quests(self, a):
        return {"quests": [{"id": k, "name": n, "done": k in self.state["done"]} for k, (n, _) in QUESTS.items()]}

    def verb_quest(self, a):
        name, text = QUESTS.get(str(a.get("id")), (None, None))
        return {"name": name, "text": text} if name else {"error": "no such quest"}

    def verb_move(self, a):
        self.state["pos"] = [a["x"], a["y"], a["z"]]
        self.state["tick"] += 20
        return {"position": self.state["pos"]}

    def verb_mine(self, a):
        pos = [a.get("x"), a.get("y"), a.get("z")]
        self.state["tick"] += 60
        if pos not in self.state["logs"]:
            return {"error": "there is no block there"}
        if abs(pos[0] - self.state["pos"][0]) > 2:
            return {"error": "too far away"}
        self.state["logs"].remove(pos)
        self.state["items"]["minecraft:log"] = self.state["items"].get("minecraft:log", 0) + 1
        return {"broken": pos}

    def verb_craft(self, a):
        items, n = self.state["items"], (a.get("count") or 4) // 4
        self.state["tick"] += 1
        if a.get("item") != "minecraft:planks" or items.get("minecraft:log", 0) < n:
            return {"error": "no recipe or not enough items"}
        items["minecraft:log"] -= n
        items["minecraft:planks"] = items.get("minecraft:planks", 0) + 4 * n
        return {"crafted": 4 * n}

    def verb_advance(self, a):
        self.state["tick"] += int(a["ticks"])
        return {"tick": self.state["tick"]}
