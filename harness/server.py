"""Start, drive and stop a paused modded server through the ModBench mod."""
import json
import pathlib
import shutil
import subprocess
import time
import urllib.request

from lane import ROOT, Slot, lane_dir, pack_of, ports

JAVA = "/usr/lib/jvm/java-8-openjdk-amd64/bin/java"


class Server:
    def __init__(self, world, port=None, game_port=None, heap=None, max_seconds=900,
                 idle_seconds=180, jvm=(), mutation="", lane=None):
        self.world, self.mutation, self.dir, self.pack = world, mutation, lane_dir(lane), pack_of(lane)
        port, game_port = port or ports(lane)[0], game_port or ports(lane)[1]
        self.port = port
        self.slot = None  # a place that is already held can be put here
        self.logs = ROOT / "logs" / (lane or "")
        self.logs.mkdir(parents=True, exist_ok=True)
        # A fresh name per start, so an old token is never mistaken for a ready server.
        self.token_file = self.logs / f"{world}-{int(time.time() * 1000)}.token"
        self.log_path = self.token_file.with_suffix(".log")
        # `timeout` is a last resort; normally stop() or the mod's idle limit ends the process.
        # Large pages of memory: 4 to 8 percent more ticks with 200 mods, whose data is spread over gigabytes. A system without them only gets a warning.
        self.cmd = [
            "timeout", str(max_seconds), JAVA, "-Xms1G", f"-Xmx{heap or self.pack.heap}", "-XX:+UseTransparentHugePages",
            *jvm, "-Djava.awt.headless=true", "-Dfml.queryResult=confirm",
            f"-Dmodbench.port={port}", f"-Dmodbench.idleSeconds={idle_seconds}", f"-Dmodbench.tokenFile={self.token_file}",
            f"-Dmodbench.rules={self.pack.game.resolve()}",
            *([f"-Dmodbench.lang={self.pack.lang.resolve()}"] if self.pack.lang else []),
            "-jar", self.pack.forge, "nogui", "--world", world, "--port", str(game_port),
        ]

    def start(self, wait=600):
        self.slot = self.slot or Slot()
        t0 = time.time()
        # Recipe changes of this run. Always written, so that those of an earlier run never stay behind.
        (self.dir / "scripts" / "modbench.zs").write_text("// Written by harness/server.py.\n" + self.mutation)
        for target, source in self.pack.files.items():
            (self.dir / target).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(self.pack.folder / source, self.dir / target)
        self.log = open(self.log_path, "wb")
        self.proc = subprocess.Popen(self.cmd, cwd=self.dir, stdin=subprocess.DEVNULL,
                                     stdout=self.log, stderr=subprocess.STDOUT)
        while not self.token_file.exists():
            if self.proc.poll() is not None:
                raise RuntimeError(f"server exited with {self.proc.returncode}, see {self.log_path}")
            if time.time() - t0 > wait:
                raise TimeoutError(f"server not ready, see {self.log_path}")
            time.sleep(0.5)
        time.sleep(0.2)
        self.token = self.token_file.read_text()
        self.boot_seconds = time.time() - t0
        return self

    @classmethod
    def attach(cls, world, lane=None):
        """Talk to a server that another process started."""
        s = cls(world, lane=lane)
        s.token = max(s.logs.glob(f"{world}-*.token")).read_text()
        return s

    def _post(self, path, body, timeout):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", body.encode(),
                                     {"X-Token": self.token})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            out = r.read().decode()
        if out.startswith("ERROR"):
            raise RuntimeError(out[:3000])
        return out

    def eval(self, script, timeout=120):
        return self._post("/eval", script, timeout)

    def advance(self, ticks, timeout=600):
        return json.loads(self._post("/advance", str(ticks), timeout))

    def admin(self, verb, timeout=120, **args):
        """A referee verb, see Referee.java."""
        return json.loads(self._post("/admin", json.dumps({"verb": verb, **args}), timeout))

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}"

    def stop(self, wait=120):
        if self.proc.poll() is None:
            try:
                self.admin("stop")
            except OSError:
                pass  # the reply can be lost while the server goes down
            self.proc.wait(wait)
        self.log.close()
        self.slot.release()
        return self.proc.returncode

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()


def copy_world(src, dst, lane=None):
    """Copy a world folder to a new name. Never overwrites."""
    shutil.copytree(lane_dir(lane) / src, lane_dir(lane) / dst)
