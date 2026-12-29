"""Watch a run while it is played, in a browser, also on a phone.

    python3 harness/live.py RUN                      # prints the address in the Tailscale network
    python3 harness/live.py RUN --address 127.0.0.1  # only on this computer
    python3 harness/live.py RUN --public             # two addresses: yours in the Tailscale network, and one for guests with the link
    python3 harness/live.py RUN --public --from USER@HOST  # the same for a run that plays on another computer (mirror.py)
    python3 harness/live.py RUN --public --always    # the camera never closes, so real time is ready at any moment, day and night

It reads the files of the run and changes nothing in it. The picture is the 3D viewer (docs/recording.md) with the newest
segments. It is some seconds behind the game. The game often runs faster than normal, then the picture does too, and it stands
still while the model thinks. New data is only prepared while somebody looks.

Private: the page has textures of the mods and texts of the model. The server listens on one address of the private network, never
on all, and answers only below a secret path, which it keeps in results/live-key. It ends when results/live.stop appears.

--public prints two addresses of the same page. Yours is in the Tailscale network and stays the same. The one for guests goes through
cloudflared (from the PATH or results/bin/), which gets a new trycloudflare.com address at each start. Whoever has the link sees the
page: its secret path is in results/live-guest-key, and --new-link makes another one, which shuts out everybody who has the old link.
With --password guests also need the password in results/live-password (made at the first start, see gate.py). Email addresses and the
name of the home folder are taken out of what everybody sees. Give the link only to people you know. The public page shows the run in real
time with going back, filmed with the real client, which opens a window on this computer while somebody looks (films.py, stream.py). Beside the
film it has what the game showed over the picture (extras.py), the map (worldmap.py), statistics and bags (belongings.py) and the quest book
(questbook.py). The 3D viewer is behind a link.
"""
import argparse
import http.server
import json
import os
import pathlib
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time

from films import Films
from gate import Gate, clean, clean_line, password_from
from mirror import Mirror
from lane import ROOT
from watch import RUNS

EVERY = 12  # seconds between two versions
KEEP = 3  # segments in a version
TAIL = 12_000_000  # bytes read from the end of the long files
PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="robots" content="noindex"><title>ModpackBench live</title><style>
:root { color-scheme: dark; }
* { box-sizing: border-box; }
body { margin: 0; height: 100dvh; display: flex; flex-direction: column; background: #1b1d21; color: #e9e7e2; font: 15px/1.4 system-ui, sans-serif; overflow: hidden; }
header { padding: max(8px, env(safe-area-inset-top)) 12px 8px; display: flex; gap: 12px; align-items: center; background: #25282d; }
header div { flex: 1; min-width: 0; }
header strong { display: block; font-size: 17px; }
#now { color: #a5abb4; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
button { font: inherit; font-weight: 600; border: 0; border-radius: 6px; padding: 9px 14px; background: #3a3e45; color: #e9e7e2; white-space: nowrap; }
button.on { background: #6fce94; color: #14241a; }
#frames { flex: 1; position: relative; }
iframe { position: absolute; inset: 0; width: 100%; height: 100%; border: 0; }
iframe.wait { visibility: hidden; }
</style></head><body>
<header><div><strong id="score">Connecting</strong><span id="now"></span></div><button id="live" class="on">Live</button></header>
<div id="frames"></div>
<script>
const el = id => document.getElementById(id), EVERY = /*EVERY*/;
let live = true, shown = 0, frame = null, loading = false;
function follow(on) {
  live = on; el("live").className = on ? "on" : ""; el("live").textContent = on ? "Live" : "Go live";
  if (on) shown = 0;
}
el("live").onclick = () => follow(!live);
async function show(version) {
  loading = true;
  const next = document.createElement("iframe");
  next.className = "wait"; next.title = "The game in 3D";
  try {
    await new Promise((ok, fail) => {
      next.onload = ok; setTimeout(() => fail(new Error("slow")), 60000);
      next.src = "view-" + version + ".html"; el("frames").append(next);
    });
    const page = next.contentDocument, v = next.contentWindow.viewer;
    await v.ready;
    if (!live) { next.remove(); return; }
    await v.resume(frame && frame.contentWindow.viewer.state, EVERY + 2, 30000);
    // Whoever moves in time or stops the picture leaves the live picture.
    for (const id of ["seek", "play", "previous", "next", "speed"]) page.getElementById(id).addEventListener("pointerdown", () => follow(false));
    for (const id of ["log", "quests"]) page.getElementById(id).addEventListener("click", e => { if (e.target.tagName === "BUTTON") follow(false); });
    next.className = ""; if (frame) frame.remove(); frame = next; shown = version;
  } catch (e) { console.error(e); next.remove(); } finally { loading = false; }
}
async function poll() {
  try {
    const s = await (await fetch("state", {cache: "no-store"})).json();
    el("score").textContent = s.score;
    el("now").textContent = s.now || "Preparing the picture";
    if (live && !document.hidden && !loading && s.version && s.version !== shown) show(s.version);
  } catch (e) { el("now").textContent = "No connection to the laptop. Trying again."; }
  setTimeout(poll, 3000);
}
poll();
</script></body></html>"""


def tail(path):
    """The complete JSON lines in the last part of a long file."""
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        start = max(0, f.tell() - TAIL)
        f.seek(start)
        lines = f.read().split(b"\n")
    for line in lines[1 if start else 0:-1]:
        try:
            yield json.loads(line), line
        except ValueError:
            pass


class Live:
    def __init__(self, run, public=False):
        self.run, self.version, self.pages, self.asked, self.words = run, 0, {}, 0, ""
        self.line = clean_line if public else lambda line: line
        self.text = clean if public else lambda text: text

    def build(self):
        """A small copy of the run with its last segments, and the viewer page of it."""
        with tempfile.TemporaryDirectory(prefix="live-") as name:
            small = pathlib.Path(name)
            folder = small / self.run.name / "recording"
            folder.mkdir(parents=True)
            source = self.run / "recording"
            config = json.loads((self.run / "state.json").read_text(encoding="utf-8"))["config"]
            pack = {"pack": config["pack"]} if "pack" in config else {}  # whose blocks to draw
            (folder.parent / "state.json").write_text(json.dumps({"config": pack}), encoding="utf-8")
            for path in sorted(p for p in source.glob("segment-*") if p.suffix in (".mcpr", ".part"))[-KEEP:]:
                try:
                    shutil.copy(path, folder / path.name)
                except FileNotFoundError:  # it was finished and renamed in this moment
                    shutil.copy(path.with_suffix(""), folder / path.with_suffix("").name)
            first = min(int(p.name.split("-")[1].split(".")[0]) for p in folder.iterdir())
            begin = None
            with open(folder / "index.jsonl", "wb") as out:
                for o, line in tail(source / "index.jsonl"):
                    if (o.get("segment") or 0) >= first:
                        begin = begin or o.get("time")
                        out.write(self.line(line) + b"\n")
            with open(folder.parent / "transcript.jsonl", "wb") as out:
                for o, line in tail(self.run / "transcript.jsonl"):
                    if o.get("type") == "assistant":
                        for part in o["message"].get("content") or []:
                            if part.get("type") == "text" and part["text"].strip():
                                self.words = self.text(" ".join(part["text"].split()))
                    if begin and 1000 * (o.get("received") or o.get("time") or 0) >= begin:
                        out.write(self.line(line) + b"\n")
            page = small / "page.html"
            done = subprocess.run(["nice", "-n", "10", sys.executable, str(ROOT / "harness" / "make_viewer.py"), str(folder.parent),
                                   "--one-file", "--out", str(page)], capture_output=True, text=True)
            if done.returncode:
                raise RuntimeError(done.stderr[-800:])
            self.pages[self.version + 1] = page.read_bytes()
            self.version += 1
            for old in sorted(self.pages)[:-3]:
                del self.pages[old]

    def work(self):
        size = None
        while True:
            began = time.time()
            watched = began - self.asked < 20
            now = (self.run / "transcript.jsonl").stat().st_size, (self.run / "recording" / "index.jsonl").stat().st_size
            if watched and now != size:
                try:
                    self.build()
                    size = now
                except Exception as e:  # the next round tries again
                    print("no new version:", type(e).__name__, str(e)[:800], flush=True)
            time.sleep(max(1, EVERY - (time.time() - began)) if watched else 0.5)

    def state(self):
        self.asked = time.time()
        r = json.loads((self.run / "results.json").read_text())
        score = f"{r['quests_done']} of {r['quests_total']} quests" + (", escaped" if r.get("escaped") else ", finished" if r.get("finished") else "")
        return {"score": score, "now": self.words if r["status"] == "running" else f"The run is not going on: {r['status']}",
                "version": self.version}


def handler(live, key, gate=None, films=None):
    class Handler(http.server.BaseHTTPRequestHandler):
        timeout = 60

        def do_GET(self):
            path, _, query = self.path.partition("?")
            _, given, name = (path.split("/", 2) + ["", ""])[:3]
            if not secrets.compare_digest(given.encode(), key.encode()):
                return self.reply(404, b"Not found", "text/plain")
            if gate and not gate.open_for(self.headers):
                if name == "":
                    return self.reply(200, gate.page(), "text/html; charset=utf-8")
                return self.reply(403, b"Password needed", "text/plain")
            if films:
                try:
                    answer = films.answer(name, self.headers.get("Range"), query)
                except Exception as e:  # for example a file that is replaced at this moment; the page asks again
                    print("no answer:", type(e).__name__, str(e)[:300], flush=True)
                    answer = 503, b"Try again", "text/plain", {"Retry-After": "2"}
                if answer:
                    return self.reply(*answer)
                if not name.startswith("3d/"):
                    return self.reply(404, b"Not found", "text/plain")
                name = name.removeprefix("3d/")
            if name == "":
                return self.reply(200, PAGE.replace("/*EVERY*/", str(EVERY)).encode(), "text/html; charset=utf-8")
            if name == "state":
                return self.reply(200, json.dumps(live.state()).encode(), "application/json")
            number = name.removeprefix("view-").removesuffix(".html")
            page = live.pages.get(int(number)) if re.fullmatch(r"[0-9]{1,9}", number) else None
            if page:
                return self.reply(200, page, "text/html; charset=utf-8")
            return self.reply(404, b"Not found", "text/plain")

        def do_POST(self):
            length = self.headers.get("Content-Length") or ""
            ours = secrets.compare_digest(self.path.encode(), f"/{key}/".encode())
            if not gate or not ours or not length.isdecimal() or int(length) > 1000:
                self.close_connection = True
                return self.reply(404, b"Not found", "text/plain")
            code, page, more = gate.login(self.rfile.read(int(length)))
            self.reply(code, page, "text/html; charset=utf-8", more)

        def reply(self, code, body, kind, more=None):
            self.send_response(code)
            for name, value in {"Content-Type": kind, "Content-Length": str(len(body)), "Cache-Control": "no-store",
                                "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff",
                                "X-Frame-Options": "SAMEORIGIN", **(more or {})}.items():
                self.send_header(name, value)
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, *_):  # the path is a secret
            pass
    return Handler


def key_from(path, new=False):
    """The secret part of an address, kept in this file. A NEW one ends the old address."""
    if new or not path.exists():
        path.touch(mode=0o600)
        path.write_text(secrets.token_urlsafe(18))
    return path.read_text().strip()


def private_address():
    """The address of this computer in the Tailscale network, None when it is in none."""
    try:
        return subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True, check=True).stdout.split()[0]
    except (OSError, subprocess.CalledProcessError, IndexError):
        return None


def serve(address, port, handler):
    server = http.server.ThreadingHTTPServer((address, port), handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def tunnel(port):
    """Start cloudflared and wait for the address that it gets: the process and the address."""
    program = shutil.which("cloudflared") or str(ROOT / "results" / "bin" / "cloudflared")
    path = ROOT / "results" / "tunnel.log"
    with open(path, "w", encoding="utf-8") as log:
        process = subprocess.Popen([program, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"], stdout=log, stderr=log)
    for _ in range(60):
        time.sleep(1)
        if found := re.search(r"https://[a-z0-9]+-[a-z0-9-]+\.trycloudflare\.com", path.read_text(encoding="utf-8")):
            return process, found[0]
        if process.poll() is not None:
            break
    process.terminate()
    sys.exit(f"no tunnel, see {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run")
    parser.add_argument("--address", help="default: the Tailscale address of this computer")
    parser.add_argument("--port", type=int, default=8765, help="default: 8765; the tunnel of --public takes the next one")
    parser.add_argument("--public", action="store_true", help="the filmed page, also for guests with the link, through a Cloudflare tunnel")
    parser.add_argument("--password", action="store_true", help="guests also need the password")
    parser.add_argument("--new-link", action="store_true", help="the old link of the guests does not work any more")
    parser.add_argument("--from", dest="host", metavar="USER@HOST", help="the run plays on this other computer (mirror.py)")
    parser.add_argument("--always", action="store_true", help="film real time also while nobody looks, so that it is ready at any moment")
    args = parser.parse_args()
    address = args.address or private_address()
    if not address and not args.public:
        sys.exit("this computer is in no Tailscale network: give an --address")
    results = ROOT / "results"
    stop = results / "live.stop"
    if stop.exists():
        sys.exit(f"{stop} exists: rename it first")
    key, guests = key_from(results / "live-key"), key_from(results / "live-guest-key", args.new_link) if args.public else None
    gate = Gate(password_from(results / "live-password"), f"/{guests}/") if args.public and args.password else None
    run = RUNS / args.run
    if args.host:
        mirror = Mirror(args.run, args.host)
        print("The first copy of the run", flush=True)
        mirror.copy()
        threading.Thread(target=mirror.work, daemon=True).start()
        run = mirror.place
    live = Live(run, args.public)
    threading.Thread(target=live.work, daemon=True).start()
    films = Films(run, clean, args.always) if args.public else None
    if films:
        films.start()
    process, servers = None, []
    if address:
        servers.append(serve(address, args.port, handler(live, key, films=films)))
        print(f"For you, with Tailscale: http://{address}:{args.port}/{key}/", flush=True)
    if args.public:
        servers.append(serve("127.0.0.1", args.port + 1, handler(live, guests, gate, films)))
        process, site = tunnel(args.port + 1)
        print(f"For guests{' with the password' if gate else ''}: {site}/{guests}/", flush=True)
    try:
        while not stop.exists() and (process is None or process.poll() is None):
            time.sleep(1)
    finally:
        if process:
            process.terminate()
        if films:
            films.end()
    for server in servers:
        server.shutdown()


if __name__ == "__main__":
    main()
