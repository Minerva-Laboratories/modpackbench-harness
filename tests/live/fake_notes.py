"""A small server for the notes of the live page (harness/site/notes.js) without the page: made-up notes, or those of a real run.

    python3 tests/live/fake_notes.py [--port 8792] [--seconds 600]                # open http://127.0.0.1:8792/ and move the line
    python3 tests/live/fake_notes.py --run results/mirror/RUN --store FOLDER      # the notes of this run, which is only read
    python3 tests/live/fake_notes.py --check [--shots FOLDER] [--run ... --store ...]   # tries it in a Chrome without a window and ends

The made-up run is a transcript in a folder of its own, so the whole way from there to the page is tested. The server ends by itself after
SECONDS.
"""
import argparse
import http.server
import json
import pathlib
import sys
import tempfile
import threading
import time

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
SITE = ROOT / "harness" / "site"
sys.path[:0] = [str(ROOT / "harness"), str(ROOT / "harness" / "viewer")]
from notebook import Notebook  # noqa: E402

FONTS = {"font": "Ubuntu[wdth,wght].ttf", "code-font": "UbuntuSansMono[wght].ttf"}
KINDS = {".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8"}
BEGIN = 1_800_000_000
PAGE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Notes</title>
<link rel="stylesheet" href="style.css"><link rel="stylesheet" href="notes.css"><style>
#picture { background: linear-gradient(#7fa9d8 55%, #6d8f4e 55%); } .low > * { grid-column: auto !important; }
.low { display: grid; gap: 22px 28px; min-width: 0; } @media (min-width: 1100px) { .low.beside { grid-template-columns: 1fr 1fr; } } @media (max-width: 759px) { .low { display: contents; } .low > * { margin-top: 20px; } }
</style></head><body><header><div id="name"><strong>ModpackBench</strong><span id="who">The notes, tried out</span></div></header>
<main data-part="notebook"><div id="stage"><div id="picture"><div id="pause" hidden><b>Paused, the model is thinking</b><span>for 20 seconds</span></div><div id="toast"></div></div><div id="controls"><input id="seek" type="range" step="1" aria-label="Place in the run"><span id="time"></span></div></div>
<div id="column"></div><div class="low"><section id="notebook"></section><section id="stats"><h2>Statistics</h2><ul></ul></section></div></main>
<script type="module">
import {createNotes, toast} from "./notes.js";
const el = id => document.getElementById(id), query = new URLSearchParams(location.search);
if (query.has("beside")) document.querySelector(".low").classList.add("beside");
for (let i = 1; i < 12; i++) { const li = document.createElement("li"); li.innerHTML = "<span>Number of things</span><b>" + i * 37 + "</b>"; el("stats").lastElementChild.append(li); }
window.at = Number(query.get("at")) || null; window.sought = []; window.settings = {notes: true, map: {on: true, corner: "tr"}};
const moment = () => window.at, fetchJson = async path => { const answer = await fetch(path, {cache: "no-store"}); if (!answer.ok) throw new Error(path + " " + answer.status); return answer.json(); };
const seek = clock => { window.sought.push(clock); window.at = clock; };
const all = [createNotes({root: el("notebook"), moment, seek, fetchJson, settings}), toast({element: el("toast"), moment, fetchJson, settings, avoid: el("pause")})];
window.state = {notebook: 1};
let begun = false;
setInterval(() => { for (const a of all) a.update(window.state); }, 500);
setInterval(() => { for (const a of all) a.draw(); if (window.at) { el("seek").value = window.at; el("time").textContent = new Date(window.at * 1000).toLocaleString("en"); } }, 100);
const told = await fetchJson("notebook"), last = told.updates[told.updates.length - 1];
Object.assign(el("seek"), {min: told.updates[0].at - 60, max: last.at + 60}); window.at ??= last.at + 30;
el("seek").oninput = () => { window.at = Number(el("seek").value); };
for (const a of all) a.update(window.state);
</script></body></html>"""

FIRST = """# Notes of the farm

## Rules
- Sleep at night, the hills are **not** safe.
- Carry torches: the caves are dark.
- Food below 6 is dangerous.

## Base
- House at 40, 64, 30. The door looks to the river.
- The chest by the door has the iron.
  A second one is behind the oven.
"""
SECOND = FIRST.replace("The chest by the door has the iron.", "The chest by the window has the iron and the coal.").replace("- Food below 6 is dangerous.\n", "- Food below 8 is dangerous.\n- Wolves come from the north.\n")
THIRD = "# Notes of the farm\n\n## Base\n" + SECOND.split("## Base\n")[1] + "\n## Rules\n" + SECOND.split("## Rules\n")[1].split("\n## Base")[0] + "\n## Plan\n" + "".join(f"{i}. Build part {i} of the bridge with `bridge.py`, then look at the river again and count the planks that are left.\n" for i in range(1, 13))


def made_up(folder):
    """A transcript with five updates: the start, a new text, another order, a program that adds to it, and one that can only be found later."""
    calls = [("write_file", {"path": "notes.md", "content": FIRST}), ("write_file", {"path": "notes.md", "content": SECOND}), ("write_file", {"path": "/work/notes.md", "content": THIRD}),
             ("python", {"code": "s = open('notes.md').read()\ns += '- The last line of all: mail someone@example.org.\\n'\nopen('notes.md', 'w').write(s)"}),
             ("python", {"code": "import tools\ntools.note('notes.md', 'x')"}), ("read_file", {"path": "notes.md"})]
    last = THIRD + "- The last line of all: mail someone@example.org.\n- Found later.\n"
    with open(folder / "transcript.jsonl", "w", encoding="utf-8") as f:
        for i, (tool, given) in enumerate(calls):
            at = BEGIN + 1200 * i
            answer = f"wrote {len(given['content'].encode())} bytes" if tool == "write_file" else f"{last}[lines 0 to 1 of 1]" if tool == "read_file" else "[exit code 0, 0.1 s]"
            for when, kind, part in ((at - 1, "assistant", {"type": "tool_use", "id": f"c{i}", "name": f"mcp__game__{tool}", "input": given}),
                                     (at, "user", {"type": "tool_result", "tool_use_id": f"c{i}", "content": [{"type": "text", "text": answer}]})):
                f.write(json.dumps({"type": kind, "received": when, "message": {"content": [part]}}) + "\n")
    return folder


def handler(book):
    class Handler(http.server.BaseHTTPRequestHandler):
        timeout = 30

        def do_GET(self):
            name = self.path.partition("?")[0].lstrip("/")
            kind, data = "application/json", None
            if name == "":
                kind, data = "text/html; charset=utf-8", PAGE.encode()
            elif name in ("style.css", "notes.css", "notes.js"):
                kind, data = KINDS[pathlib.Path(name).suffix], (SITE / name).read_bytes()
            elif name in FONTS:
                kind, data = "font/ttf", pathlib.Path("/usr/share/fonts/truetype/ubuntu", FONTS[name]).read_bytes()
            elif not book.broken:
                data = book.answer(name)
            self.send_response(200 if data is not None else 404)
            data = data or b""
            for key, value in (("Content-Type", kind), ("Content-Length", str(len(data))), ("Cache-Control", "no-store")):
                self.send_header(key, value)
            self.end_headers()
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, *_):
            pass
    return Handler


def serve(book, port=0, seconds=600):
    """The server, already running in threads that end with this program or after SECONDS."""
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler(book))
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    timer = threading.Timer(seconds, server.shutdown)
    timer.daemon = True
    timer.start()
    server.address = f"http://127.0.0.1:{server.server_address[1]}/"
    return server


class Trial:
    """The page in a browser that ends with this object."""
    def __init__(self, server, size, shots, query=""):
        from chrome import Chrome
        self.shots, self.name = shots, f"notes-{size[0]}"
        self.chrome = Chrome("/dev/null", *size, phone=size[0] < 800, folder=shots)
        self.chrome.call("Page.navigate", url=server.address + query)
        self.until("document.querySelector('.paper')?.children.length")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.chrome.close()

    def run(self, script):
        return self.chrome.run(script)

    def until(self, script, seconds=15):
        end = time.time() + seconds
        while not self.run(f"Boolean({script})"):
            if time.time() > end:
                raise AssertionError(f"not in {seconds} s: {script}\n{self.run('document.body?.innerText')[:500]}\n{self.errors()}")
            time.sleep(0.1)

    def move(self, at):
        self.run(f"window.at = {at}")
        time.sleep(0.5)

    def picture(self, name):
        if self.shots:
            (self.shots / f"{self.name}-{name}.png").write_bytes(self.chrome.picture())

    def errors(self):
        self.run("1")
        return [json.dumps(e)[:400] for e in self.chrome.events if "exceptionDetails" in e or e.get("type") == "error"]


LIST = "[...document.querySelectorAll('.times .what')].map(e => e.textContent)"
TOAST = "document.querySelector('#toast button').hidden ? '' : document.getElementById('toast').innerText"
TITLE = "document.querySelector('.about b').textContent"


def check(book, shots):
    """The made-up notes: what is seen at each moment."""
    updates, server = book.updates, serve(book, seconds=100)
    assert [(u["added"], u["removed"]) for u in updates] == [(9, 0), (3, 2), (13, 0), (1, 0), (1, 0)] and [u["sure"] for u in updates] == [True] * 4 + [False], updates
    with Trial(server, (1440, 900), shots) as page:
        assert "found afterwards" in page.run("document.querySelector('.about').textContent")
        assert page.run("document.querySelector('.notes .choice [aria-selected=true]').textContent") == "Whole notes"  # what a visitor finds
        page.picture("not-sure")
        assert page.run(LIST) == ["1 line added", "1 line added", "13 lines added", "3 lines added, 2 deleted", "The first notes, 9 lines"], page.run(LIST)
        assert "[email]" in page.run("document.querySelector('.paper').innerText") and "example.org" not in page.run("document.documentElement.outerHTML")
        page.run("document.querySelectorAll('.notes .choice button')[0].click()")
        page.move(updates[1]["at"] - 3)
        assert page.run(LIST) == ["The first notes, 9 lines"] and "Wolves" not in page.run("document.body.textContent") and not page.run(TOAST)
        page.move(updates[1]["at"] + 1)  # the picture plays through the second one
        assert page.run(TOAST) == "Notes updated: 3 lines added, 2 deleted", page.run(TOAST)
        assert page.run(TITLE) == "3 lines added, 2 deleted."
        assert page.run("[...document.querySelectorAll('.line.new mark')].map(e => e.textContent)") == ["8", "window", " and the coal"]
        assert page.run("document.querySelector('.line.gone').textContent").startswith("−Deleted: ")
        page.run("document.getElementById('pause').hidden = false; document.getElementById('pause').style.width = '900px'")
        time.sleep(0.3)
        assert page.run("document.querySelector('#toast').getBoundingClientRect().top >= document.getElementById('pause').getBoundingClientRect().bottom")
        page.run("document.getElementById('pause').hidden = true")
        time.sleep(6.2)
        assert not page.run(TOAST)
        # Whoever reads an older one stays there.
        page.run("document.querySelectorAll('.times .what')[1].click()")
        page.move(updates[2]["at"] - 5)
        page.move(updates[2]["at"] + 5)
        assert page.run(TITLE) == "The first notes, 9 lines." and len(page.run(LIST)) == 3
        page.run("document.querySelector('#toast button').click()")
        time.sleep(1)
        assert page.run(TITLE) == "13 lines added." and not page.run(TOAST) and page.run("document.getElementById('notebook').getBoundingClientRect().top") < 700
        assert "only moved" in page.run("document.querySelector('.about').textContent")
        page.run("document.querySelectorAll('.notes .choice button')[1].click()")
        time.sleep(0.4)
        assert page.run("document.querySelectorAll('.paper .line:not(.empty)').length") == sum(bool(x.strip()) for x in THIRD.split("\n")) and not page.run("document.querySelector('.paper .new, .paper mark')")
        page.run("document.querySelectorAll('.times .time')[1].click()")
        time.sleep(0.4)
        assert page.run("sought") == [updates[1]["at"]] and len(page.run(LIST)) == 2
        page.move(updates[3]["at"] + 100)  # moved, not played
        assert not page.run(TOAST) and len(page.run(LIST)) == 4
        page.run("document.querySelectorAll('.notes .choice button')[0].click()")
        time.sleep(0.4)
        page.run("document.querySelector('.paper summary').click()")
        assert page.run("document.querySelector('.paper details').open && /^\\d+ lines without change$/.test(document.querySelector('.paper summary').textContent)")
        page.move(updates[0]["at"] - 100)
        assert not page.run(LIST) and "no notes before" in page.run("document.querySelector('.about').textContent")
        page.run("settings.notes = false")
        time.sleep(0.3)
        assert page.run("document.getElementById('notebook').hidden")
        assert not page.errors(), page.errors()
        # An update that is known when the picture is past it, and one whose time is corrected
        page.run("settings.notes = true")
        page.move(updates[3]["at"] - 30)
        full, book.told = book.told, json.dumps({"version": 9, "updates": updates[:3]}).encode()
        page.run("state = {notebook: 9}")
        time.sleep(1.2)
        page.move(updates[3]["at"] + 20)
        assert not page.run(TOAST) and len(page.run(LIST)) == 3
        book.told = full
        page.run("state = {notebook: 10}; window.playing = setInterval(() => { window.at += 0.1; }, 100)")
        time.sleep(1.5)
        assert page.run(TOAST) == "Notes updated: 1 line added" and len(page.run(LIST)) == 4, page.run(TOAST)
        page.run("clearInterval(window.playing); settings.notes = false")
        # The open one is after the picture, and the other one takes long to load: nothing of it stays
        page.run("settings.notes = true")
        page.move(updates[2]["at"] + 5)
        assert "bridge" in page.run("document.querySelector('.paper').textContent")
        page.run("window.realFetch = window.fetch; window.fetch = async (...a) => { await new Promise(ok => setTimeout(ok, 1500)); return window.realFetch(...a); }; window.at = " + str(updates[0]["at"] + 5))
        time.sleep(0.4)
        assert "bridge" not in page.run("document.getElementById('notebook').textContent"), "from the future"
        time.sleep(1.8)
        assert page.run(TITLE) == "The first notes, 9 lines."
        page.run("window.fetch = window.realFetch; settings.notes = false")
        # A server that does not answer
        book.broken = True
        page.run("settings.notes = true; window.at = " + str(updates[3]["at"] + 1))
        time.sleep(0.5)
        page.run("document.querySelectorAll('.times .what')[2].click()")
        time.sleep(0.5)
        book.broken = False
        time.sleep(6)
        assert page.run(TITLE) in ("3 lines added, 2 deleted.", "13 lines added."), page.run(TITLE)
    server.shutdown()
    print("the made-up notes: good", flush=True)


def look(book, shots):
    """Pictures of these notes on a large and on a small screen."""
    updates, server = book.updates, serve(book, seconds=100)
    for size in ((1440, 900), (390, 844)):
        for query in ("", "?beside")[:1 if size[0] < 800 else 2]:
            with Trial(server, size, shots, query) as page:
                page.name += query.replace("?", "-")
                page.run("document.getElementById('notebook').scrollIntoView()")
                time.sleep(0.4)
                page.picture("newest")
                n = next((i for i, u in enumerate(updates) if u["removed"] > 5), 1)
                n = max(n, len(updates) - 4)
                page.run(f"document.querySelectorAll('.times .what')[{len(updates) - 1 - n}].click()")
                page.run("document.querySelectorAll('.notes .choice button')[0].click()")
                time.sleep(0.5)
                page.picture("changes")
                page.run("document.querySelectorAll('.notes .choice button')[1].click()")
                time.sleep(0.5)
                page.picture("whole")
                page.run("scrollTo(0, 0); document.querySelectorAll('.notes .choice button')[0].click()")
                page.move(updates[-1]["at"] - 3)
                page.move(updates[-1]["at"] + 1)
                time.sleep(0.5)
                page.run("document.getElementById('pause').hidden = false")
                time.sleep(0.3)
                page.picture("toast")
                wide = page.run("document.documentElement.scrollWidth - innerWidth")
                small = page.run("[...document.querySelectorAll('.notes *, .notes-toast *')].filter(e => e.textContent && parseFloat(getComputedStyle(e).fontSize) < 14).length")
                assert wide <= 0 and not small and not page.errors(), (wide, small, page.errors())
                print(size, query, "pictures", flush=True)
    server.shutdown()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run", type=pathlib.Path)
    parser.add_argument("--store", type=pathlib.Path)
    parser.add_argument("--port", type=int, default=8792)
    parser.add_argument("--seconds", type=float, default=600)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--shots", type=pathlib.Path)
    args = parser.parse_args()
    if bool(args.run) != bool(args.store):
        parser.error("--run and --store belong together")
    from gate import clean
    with tempfile.TemporaryDirectory(prefix="notes-") as folder:
        run = args.run or made_up(pathlib.Path(folder))
        book = Notebook(run, args.store or pathlib.Path(folder) / "store", clean)
        book.broken = False
        book.step()
        if args.check:
            return look(book, args.shots) if args.run else check(book, args.shots)
        server = serve(book, args.port, args.seconds)
        print(server.address, flush=True)
        end = time.time() + args.seconds
        while time.time() < end:
            time.sleep(3)
            book.step()


if __name__ == "__main__":
    main()
