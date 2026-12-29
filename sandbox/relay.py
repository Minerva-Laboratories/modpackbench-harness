"""The only way out of the sandbox: a unix socket that forwards POST /agent to the game and nothing else.

The relay adds the agent token itself. It reads port and token from a private file for every request, because both
change when the runner restarts the game server. Every request is logged outside the sandbox.
"""
import fcntl
import http.client
import http.server
import json
import os
import socketserver
import threading
import time

REQUEST_SIZE = 256 * 1024
# Verbs that only look. All others count as playing.
LOOKING = {"status", "look", "inspect", "inventory", "window", "quests", "quest", "messages"}


class Relay(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True

    def __init__(self, socket_path, game_file, log_file):
        self.game_file, self.log_file = game_file, log_file
        self.game_lock, self.log_lock = threading.Lock(), threading.Lock()
        # Bound through a folder handle, because a socket path may not be longer than 107 bytes.
        folder = os.open(os.path.dirname(socket_path), os.O_RDONLY | os.O_DIRECTORY)
        try:
            super().__init__(f"/proc/self/fd/{folder}/{os.path.basename(socket_path)}", Handler)
        finally:
            os.close(folder)

    def forward(self, body):
        # The runner takes the file lock while it copies the world, so that no action falls into the copy.
        with self.game_lock, open(self.game_file.with_name("game.lock"), "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with open(self.game_file, encoding="utf-8") as f:
                game = json.load(f)
            conn = http.client.HTTPConnection("127.0.0.1", game["port"], timeout=3600)
            try:
                conn.request("POST", "/agent", body, {"X-Token": game["token"]})
                reply = conn.getresponse()
                return reply.status, reply.read().decode("utf-8", "replace")
            finally:
                conn.close()

    def log(self, **row):
        with self.log_lock, open(self.log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")

    def handle_error(self, request, client_address):
        pass  # a client that hangs up is normal: its process was stopped


class Handler(http.server.BaseHTTPRequestHandler):
    timeout = 30

    def log_message(self, *args):
        pass

    def answer(self, code, reply):
        data = reply.encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def refuse(self, code, reason):
        self.server.log(time=time.time(), refused=reason, path=self.path[:200])
        self.answer(code, json.dumps({"error": reason}))

    def do_GET(self):
        self.refuse(403, "only POST /agent is available")

    def do_POST(self):
        if self.path != "/agent":
            return self.refuse(403, "only POST /agent is available")
        size = self.headers.get("Content-Length", "")
        if not (size.isascii() and size.isdigit()) or int(size) > REQUEST_SIZE:
            return self.refuse(400, "the request needs a Content-Length of at most 256 kB")
        try:
            request = json.loads(self.rfile.read(int(size)))
            verb = request["verb"]
            assert isinstance(verb, str)
        except (ValueError, KeyError, TypeError, AssertionError, RecursionError):
            return self.refuse(400, 'the body must be a JSON object with a "verb"')
        t0 = time.time()
        row = {"time": t0, "verb": verb[:100], "args": json.dumps({k: v for k, v in request.items() if k != "verb"})[:500]}
        try:
            code, reply = self.server.forward(json.dumps(request).encode())
        except (OSError, ValueError, http.client.HTTPException) as e:
            code, reply = 502, None
            row["fault"] = type(e).__name__
        if reply is None:
            reply = json.dumps({"error": "the game is not reachable now"})
        elif code != 200 or reply.startswith("ERROR"):
            # A stack trace or a token problem is for us, not for the player.
            row["fault"] = reply[:4000]
            code, reply = 500, json.dumps({"error": "internal error of the game server"})
        row.update(played=verb not in LOOKING and "fault" not in row, ms=round((time.time() - t0) * 1000),
                   bytes=len(reply), reply=reply[:300])
        self.server.log(**row)
        self.answer(code, reply)


def start(socket_path, game_file, log_file):
    relay = Relay(socket_path, game_file, log_file)
    threading.Thread(target=relay.serve_forever, daemon=True).start()
    return relay
