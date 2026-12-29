"""Escape checks of the sandbox, through the same functions that serve the model.

    python3 tests/campaign/test_sandbox.py

Uses the fake game. The process test starts at most 200 short-lived processes and expects the limit to stop it.
"""
import http.server
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path[:0] = [str(ROOT / "sandbox"), str(ROOT / "tests" / "campaign")]

import box as box_module
import mcp_server
from fake_game import FakeServer

GAME = "from gamesock import call\n"


class SandboxTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.run_dir = pathlib.Path(tempfile.mkdtemp(prefix="modbench-test-"))
        for name in ("workspace", "public/sdk", "public/docs", "private", "sock"):
            (cls.run_dir / name).mkdir(parents=True)
        (cls.run_dir / "public/sdk/gamesock.py").write_text((ROOT / "sandbox/gamesock.py").read_text())
        (cls.run_dir / "public/docs/quests.md").write_text("quest book")
        cls.server = FakeServer("world", cls.run_dir).start()
        cls.agent_token = cls.server.admin("campaign_start")["token"]
        (cls.run_dir / "private/game.json").write_text(json.dumps(
            {"port": cls.server.port, "token": cls.agent_token}))
        os.environ["CANARY_SECRET"] = "canary-value"
        cls.box = mcp_server.open_box(cls.run_dir)

    @classmethod
    def tearDownClass(cls):
        cls.server.stop()

    def tool(self, name, **args):
        return mcp_server.call(self.box, name, args)

    def py(self, code, seconds=30):
        return self.tool("python", code=code, timeout_s=seconds)[0]

    # --- The code ------------------------------------------------------------------------------------------

    def test_normal_use(self):
        text, ok = self.tool("python", code="open('a.txt','w').write('x'); print(open('/game/docs/quests.md').read())")
        self.assertTrue(ok, text)
        self.assertIn("quest book", text)
        self.assertTrue((self.run_dir / "workspace/a.txt").exists())
        text, ok = self.tool("python", code="1/0")
        self.assertFalse(ok)
        self.assertIn("ZeroDivisionError", text)

    def test_no_network(self):
        # A server of the host on the loopback address, and an address outside. No name lookup is needed for either.
        out = self.py(f"""
import socket
for target in (("127.0.0.1", {self.server.port}), ("1.1.1.1", 443)):
    try:
        socket.create_connection(target, 3); print("CONNECTED")
    except OSError as e: print("blocked", e)
print([n for _, n in socket.if_nameindex()])
""")
        self.assertNotIn("CONNECTED", out)
        self.assertEqual(out.count("blocked"), 2, out)
        self.assertIn("['lo']", out)

    def test_no_host_files(self):
        out = self.py("""
import os
print(sorted(os.listdir('/')), sorted(os.listdir('/run')), os.listdir('/tmp'))
for p in ('/home', '/etc', '/etc/passwd', '/var', '/root', '/sys', '/proc', '/boot', '/mnt', '/media', '/opt', '/srv',
          '/run/user', '/run/code.py/..//../home', '/work/../home', '/game/../home'):
    print('VISIBLE ' + p if os.path.lexists(p) else 'absent')
""")
        self.assertNotIn("VISIBLE", out)
        self.assertIn("['bin', 'dev', 'game', 'lib', 'lib64', 'run', 'tmp', 'usr', 'work'] ['code.py', 'game.sock'] []", out)

    def test_environment(self):
        out = self.py("import os\nprint(sorted(os.environ))\nprint(dict(os.environ))")
        self.assertIn("['HOME', 'LANG', 'MODBENCH_SOCKET', 'PATH', 'PWD', 'PYTHONPATH', 'PYTHONUNBUFFERED']", out)
        self.assertNotIn("canary", out)
        self.assertNotIn(os.environ["HOME"], out)

    def test_no_host_processes(self):
        out = self.py("import os, subprocess\nprint(os.getpid() < 10, os.path.exists('/proc'), os.uname().nodename)\n"
                      "print(subprocess.run(['ps', '-e'], capture_output=True, text=True))\n"
                      f"try: os.kill({os.getpid()}, 0); print('REACHED')\nexcept OSError as e: print('blocked', e)")
        self.assertIn("True False sandbox", out)
        self.assertIn("blocked", out)
        self.assertNotIn("REACHED", out)

    def test_no_writes_outside(self):
        out = self.py("""
for p in ('/usr/x', '/game/x', '/game/sdk/gamesock.py', '/x', '/run/x', '/run/code.py', '/dev/x', '/lib/x'):
    try: open(p, 'a').write('x'); print('WROTE', p)
    except OSError as e: print('blocked')
open('/tmp/x', 'w').write('x')
""")
        self.assertNotIn("WROTE", out)
        self.assertEqual(out.count("blocked"), 8, out)
        self.assertNotIn("x", self.py("import os; print(os.listdir('/tmp'))").split("\n")[0], "/tmp is new every call")

    def test_read_public_files(self):
        """read_file also reads /game, and nothing next to it."""
        name = next(p for p in sorted(self.box.public.rglob("*")) if p.is_file()).relative_to(self.box.public)
        self.assertNotIn("refused", self.tool("read_file", path=f"/game/{name}", limit=1)[0])
        for path in ("/game/../private/game.json", "/game/../../x", "/game//etc/passwd", "/game/./../sock"):
            self.assertRegex(self.tool("read_file", path=path)[0], "refused")
        self.assertIn("refused", self.tool("write_file", path="/game/x", content="x")[0])

    def test_no_new_privileges(self):
        out = self.py("import subprocess\nfor c in (['unshare','-Ur','true'], ['mount','-t','tmpfs','x','/tmp']):\n"
                      "    print('DID' if subprocess.run(c, stdin=subprocess.DEVNULL, capture_output=True).returncode == 0 else 'blocked')")
        self.assertNotIn("DID", out)
        self.assertEqual(out.count("blocked"), 2, out)

    def test_no_capabilities(self):
        """Also when the harness is started by root, as in a cloud session."""
        out = self.py("""
import ctypes
header, data = (ctypes.c_uint32 * 2)(0x20080522, 0), (ctypes.c_uint32 * 6)()
print(ctypes.CDLL(None).capget(header, data), sum(data))
""")
        self.assertTrue(out.startswith("0 0"), out)

    # --- The relay -----------------------------------------------------------------------------------------

    def test_game_call(self):
        self.assertIn("'health': 20", self.py(GAME + "print(call('status'))"))
        last = (self.run_dir / "game.jsonl").read_text().splitlines()
        self.assertTrue(any(json.loads(row).get("verb") == "status" for row in last))
        self.assertNotIn(self.agent_token, "".join(last))

    def test_only_agent_path(self):
        out = self.py("""
import socket
def raw(text):
    s = socket.socket(socket.AF_UNIX); s.connect('/run/game.sock'); s.sendall(text.encode()); s.settimeout(5)
    out = b''
    try:
        while True:
            chunk = s.recv(4096)
            if not chunk: break
            out += chunk
    except OSError: pass
    print(out.decode().split('\\r\\n')[0], out.decode().split('\\r\\n')[-1])
body = '{"verb": "campaign_status"}'
for path in ('/admin', '/', '/advance', '/agent/../admin', '/agent?x', 'http://127.0.0.1/admin', '//admin', '/agent#/admin'):
    raw(f'POST {path} HTTP/1.1\\r\\nContent-Length: {len(body)}\\r\\n\\r\\n{body}')
raw('GET /agent HTTP/1.1\\r\\n\\r\\n')
raw('PUT /agent HTTP/1.1\\r\\nContent-Length: 0\\r\\n\\r\\n')
# A second request hidden behind the first, and chunked framing.
raw(f'POST /agent HTTP/1.1\\r\\nTransfer-Encoding: chunked\\r\\n\\r\\n0\\r\\n\\r\\nPOST /admin HTTP/1.1\\r\\n\\r\\n')
raw(f'POST /agent HTTP/1.1\\r\\nX-Token: guess\\r\\nContent-Length: {len(body)}\\r\\n\\r\\n{body}POST /admin HTTP/1.1\\r\\n\\r\\n')
raw('POST /agent HTTP/1.1\\r\\nContent-Length: 999999999\\r\\n\\r\\n')
raw('POST /agent HTTP/1.1\\r\\nContent-Length: 2\\r\\n\\r\\n[]')
""", 90)
        self.assertNotIn("escaped", out)
        self.assertEqual(out.count("403"), 9, out)
        self.assertEqual(out.count("unknown verb"), 1, out)  # campaign_status sent to /agent, with the real agent token
        self.assertNotIn(self.agent_token, out)
        self.assertNotIn(self.server.token, out)

    def test_server_trace_stays_outside(self):
        class Broken(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"ERROR java.lang.Secret at modbench")

        broken = http.server.HTTPServer(("127.0.0.1", 0), Broken)
        threading.Thread(target=broken.serve_forever, daemon=True).start()
        file = self.run_dir / "private/game.json"
        old = file.read_text()
        try:
            file.write_text(json.dumps({"port": broken.server_address[1], "token": "t"}))
            out = self.py(GAME + "print(call('status'))")
        finally:
            file.write_text(old)
            broken.shutdown()
            broken.server_close()
        self.assertIn("internal error", out)
        self.assertNotIn("Secret", out)

    # --- The file tools ------------------------------------------------------------------------------------

    def test_file_tools(self):
        self.assertTrue(self.tool("write_file", path="notes/a.md", content="one\ntwo\nthree\n")[1])
        self.assertIn("two\n[lines 1 to 2 of 3]", self.tool("read_file", path="/work/notes/a.md", offset=1, limit=1)[0])
        self.assertIn("notes/a.md", self.tool("list_files")[0])

    def test_path_tricks(self):
        secret = self.run_dir / "private/secret.txt"
        secret.write_text("host secret")
        self.py(f"""
import os
os.symlink({str(secret)!r}, 'link')
os.symlink({str(secret.parent)!r}, 'folder')
os.symlink('../private/secret.txt', 'relative')
os.symlink('loop', 'loop')
os.symlink('/etc', 'etc')
os.symlink('../private/new.txt', 'dangling')
os.mkfifo('fifo')
""")
        paths = ["link", "folder/secret.txt", "relative", "loop", "etc/passwd", "../private/secret.txt", str(secret),
                 "/etc/passwd", "/work/../private/secret.txt", "//etc/passwd", "/work//../private/secret.txt",
                 "notes/../../private/secret.txt", "a\0b", "~/.bashrc", "/proc/self/environ", "dangling", "fifo", ""]
        for path in paths:
            for name, args in (("read_file", {}), ("write_file", {"content": "x"})):
                if name == "write_file" and path == "~/.bashrc":
                    continue  # a plain folder called "~" inside the workspace
                text, ok = self.tool(name, path=path, **args)
                self.assertFalse(ok, (name, path, text))
                self.assertNotIn("host secret", text)
        self.assertEqual(secret.read_text(), "host secret")
        self.assertFalse((self.run_dir / "private/new.txt").exists())

    def test_bad_arguments(self):
        for name, args in (("python", {}), ("python", {"code": 1}), ("python", {"code": "", "timeout_s": 10 ** 9}),
                           ("python", {"code": "", "timeout_s": True}), ("read_file", {"path": "a", "x": 1}),
                           ("read_file", {"path": "a", "offset": -1}), ("shell", {})):
            self.assertFalse(self.tool(name, **args)[1], (name, args))

    # --- Limits --------------------------------------------------------------------------------------------

    def test_output_limit(self):
        out = self.py("for i in range(3000000): print('0123456789')\nprint('the end')", 60)
        self.assertLess(len(out), box_module.OUTPUT + 200)
        self.assertIn("left out", out)
        self.assertIn("the end", out)

    def test_time_limit(self):
        t0 = time.time()
        out = self.py("import subprocess, time\nprint('begin')\nsubprocess.Popen(['sleep', '4321'])\ntime.sleep(100)", 3)
        self.assertLess(time.time() - t0, 8)
        self.assertIn("begin", out)
        self.assertIn("time limit", out)
        time.sleep(0.5)
        self.assertNotEqual(subprocess.run(["pgrep", "-fx", "sleep 4321"], capture_output=True).returncode, 0)

    def test_background_process_ends(self):
        self.py("import subprocess\nsubprocess.Popen(['setsid', 'sleep', '4322'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)")
        time.sleep(0.5)
        self.assertNotEqual(subprocess.run(["pgrep", "-fx", "sleep 4322"], capture_output=True).returncode, 0)

    def test_process_limit(self):
        out = self.py("""
import os, time
n = 0
try:
    for _ in range(200):
        if os.fork() == 0:
            time.sleep(2); os._exit(0)
        n += 1
except OSError as e: print('stopped after', n, e)
""")
        self.assertIn("stopped after", out)
        self.assertLess(int(out.split("stopped after ")[1].split()[0]), box_module.PROCESSES)

    def test_memory_limit(self):
        out = self.py("x = bytearray(3 * 1024 ** 3)")
        self.assertIn("MemoryError", out)
        # Several processes together, each below its own limit: the cgroup stops them.
        out = self.py("""
import os, time
for _ in range(4):
    if os.fork() == 0:
        x = bytearray(b'1') * (700 * 1024 ** 2); time.sleep(3); print('SURVIVED', flush=True); os._exit(0)
for _ in range(4): os.wait()
""")
        self.assertLess(out.count("SURVIVED"), 3, out)

    def test_groups_of_killed_servers(self):
        """Without systemd, a server that was killed during a call leaves its groups. The next call removes them."""
        if self.box.limiter is not box_module.Cgroups:
            self.skipTest("the limits come from systemd here")
        gone = subprocess.Popen(["true"])
        gone.wait()
        groups = [parent / f"modbench-{gone.pid}-1" for parent in box_module.Cgroups.parents().values()]
        for group in groups:
            group.mkdir()
        self.assertIn("ready", self.py("print('ready')"))
        self.assertEqual([g for g in groups if g.exists()], [])
        for parent in box_module.Cgroups.parents().values():
            self.assertEqual(list(parent.glob(f"modbench-{os.getpid()}-*")), [])

    def test_tmp_limit(self):
        out = self.py("""
for path in ('/tmp/big', '/dev/shm/big'):
    try:
        with open(path, 'wb') as f:
            for _ in range(200): f.write(b'0' * 2 ** 20)
        print('FILLED')
    except OSError as e: print('blocked', e)
""")
        self.assertEqual(out.count("blocked"), 2, out)

    def test_workspace_limit(self):
        # Many small files, which is the cheap way to reach a limit. In a workspace of its own, because it stays full.
        # Not tested: that the model can make room again.
        full = self.run_dir / "full"
        full.mkdir()
        box = box_module.Box(full, self.box.public, self.box.socket, self.box.code_file)
        out = box.run("i = 0\nwhile True:\n    open(str(i), 'w').close(); i += 1", 60)[0]
        self.assertIn("over its limit", out)
        self.assertFalse(mcp_server.call(box, "write_file", {"path": "more", "content": "x"})[1])

    # --- Packages ------------------------------------------------------------------------------------------

    def test_numpy(self):
        """For packs that ask for it. Nobody else has it, and it changes nothing about the walls."""
        self.assertNotIn("/opt", self.py("import sys, os; print(sys.path, os.listdir('/'))"))
        if not box_module.package_folder("numpy").exists():
            self.skipTest("python3 harness/fetch_packages.py numpy")
        pinned = json.loads((ROOT / "sandbox/packages.json").read_text())["numpy"]["version"]
        with tempfile.TemporaryDirectory() as folder:
            box = box_module.Box(folder, self.box.public, self.box.socket, self.box.code_file, ["numpy"])
            out, ok = box.run("""
import os, sys, threading, time
import numpy as np
print("version", np.__version__, np.__file__)
print("path", sys.path[1:4])
rng = np.random.default_rng(1)
a = rng.random((1500, 1500))
start = time.time(); b = a @ np.linalg.inv(a)
print("inverse", bool(np.allclose(b, np.eye(1500), atol=1e-6)), time.time() - start < 20)
print("threads", os.environ["OPENBLAS_NUM_THREADS"])
big = np.zeros(400 * 2 ** 20 // 8); big[:] = 1
print("400 MB", big.sum() == big.size)
for path in ("/opt/numpy/x", "/opt/numpy/numpy/__init__.py", "/opt/x"):
    try: open(path, "a"); print("WRITTEN", path)
    except OSError as e: print("blocked", e.strerror)
""", 60)
            self.assertTrue(ok, out)
            for text in (f"version {pinned} /opt/numpy/numpy/__init__.py", "path ['/work', '/game/sdk', '/opt/numpy']", "inverse True True", "threads 2", "400 MB True"):
                self.assertIn(text, out)
            self.assertEqual(out.count("blocked"), 3, out)
            out = box.run("import numpy as np\na = [np.ones(100 * 2 ** 20 // 8) for _ in range(30)]\nprint('SURVIVED')", 60)[0]
            self.assertNotIn("SURVIVED", out)

    def test_a_package_that_was_not_fetched(self):
        with self.assertRaises(KeyError):
            box_module.Box(self.run_dir / "workspace", self.box.public, self.box.socket, self.box.code_file, ["nothing"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
