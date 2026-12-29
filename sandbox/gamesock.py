"""The connection from the sandbox to the game: one JSON request per call over the unix socket."""
import http.client
import json
import os
import socket


class _Connection(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.connect(os.environ["MODBENCH_SOCKET"])


def call(verb, **args):
    """Send one verb and return the reply as a dict. A refused action has the key "error"."""
    conn = _Connection("game")
    try:
        conn.request("POST", "/agent", json.dumps({"verb": verb, **args}), {"Content-Type": "application/json"})
        return json.loads(conn.getresponse().read())
    finally:
        conn.close()
