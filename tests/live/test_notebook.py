"""The history of the notes (harness/notebook.py): python3 tests/live/test_notebook.py

The runs, the programs and the notes are made up here. "Printed" programs have the answer that the sandbox would give.
"""
import json
import os
import pathlib
import sys
import tempfile
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "harness")]
from notebook import Notebook, Program, compare  # noqa: E402

FIRST = "# Notes\n\n## Rules\n- Sleep at night.\n- Carry torches, the caves are dark.\n\n## Base\n- The chest by the door has the iron.\n"
GOOD = "[exit code 0, 0.1 s]"


class Run:
    """A run in a folder: calls and answers go into its transcript, and disk() is the file that the mirror brings."""
    def __init__(self, folder):
        self.folder, self.clock, self.calls = pathlib.Path(folder), 1_800_000_000.0, 0
        (self.folder / "workspace").mkdir()
        self.log = self.folder / "transcript.jsonl"
        self.log.touch()
        self.book = Notebook(self.folder, self.folder / "store")

    def event(self, **event):
        with open(self.log, "a", encoding="utf-8") as f:
            f.write(json.dumps({"received": self.clock, **event}) + "\n")

    def begin(self, tool, given):
        self.calls += 1
        self.clock += 10
        self.event(type="assistant", message={"content": [{"type": "tool_use", "id": f"c{self.calls}", "name": f"mcp__game__{tool}", "input": given}]})

    def end(self, answer, after=2.0):
        self.clock += after
        self.event(type="user", message={"content": [{"type": "tool_result", "tool_use_id": f"c{self.calls}", "content": [{"type": "text", "text": answer}]}]})

    def write(self, text, path="notes.md", answer=None):
        self.begin("write_file", {"path": path, "content": text})
        self.end(answer or f"wrote {len(text.encode())} bytes")

    def python(self, code, answer=GOOD, after=2.0):
        self.begin("python", {"code": code})
        self.end(answer, after)

    def reads(self, text):
        self.begin("read_file", {"path": "/work/notes.md"})
        self.end(f"{text.rstrip()}\n[lines 0 to {len(text.splitlines())} of {len(text.splitlines())}]")

    def disk(self, text, at=None):
        path = self.folder / "workspace" / "notes.md"
        path.write_text(text, encoding="utf-8")
        os.utime(path, (at or self.clock,) * 2)

    def step(self):
        self.book.step()
        return self.book.updates

    def text(self, number=-1):
        """The notes after an update, as the page puts them together."""
        one = json.loads(self.book.answer(f"notebook-{self.book.updates[number]['id']}"))
        return "\n".join("".join(p[0] for p in r[3]) for r in one["rows"] if r[0] != "gone")


def after(code, text=FIRST, **more):
    return Program(code, text, **more)


class Programs(unittest.TestCase):
    def good(self, code, wanted, text=FIRST):
        p = after(code, text)
        self.assertEqual((p.text, p.wrote, p.sure), (wanted, True, True), code)

    def test_ways_to_write(self):
        more = FIRST + "- More.\n"
        for code in ("s=open('/work/notes.md').read()\ns+='''- More.\n'''\nopen('/work/notes.md','w').write(s)",
                     "open('notes.md','a').write('- More.\\n')",
                     "with open('./notes.md', 'a', encoding='utf-8') as f:\n    f.write('- More.')\n    f.write('\\n')",
                     "with open('notes.md', mode='a') as f:\n    print('- More.', file=f)",
                     "import pathlib\np=pathlib.Path('/work')/'notes.md'\np.write_text(p.read_text()+'- More.\\n')",
                     "from bot import *\nP='/work/notes.md'\nf=open(P)\ns=f.read()\nf.close()\nn='More'\nf=open(P,'w'); f.write(s+f'- {n}.\\n'); f.close()\ng.move(1)",
                     "s=open('notes.md').read()\nif 'More' not in s:\n    s=s+'- More.\\n'\n    open('notes.md','w').write(s)",
                     "s=open('notes.md').read().splitlines()\ns.append('- More.')\nopen('notes.md','w').write('\\n'.join(s)+'\\n')"):
            self.good(code, more)
        self.good("s=open('notes.md').read()\nfor a,b in [('night','dusk'),('iron','gold')]:\n    s=s.replace(a,b)\nopen('notes.md','w').write(s)", FIRST.replace("night", "dusk").replace("iron", "gold"))
        self.good("import re\ns=open('notes.md').read()\ns=re.sub(r'- Carry.*\\n', '', s, flags=re.M)\nopen('notes.md','w').write(s)", FIRST.replace("- Carry torches, the caves are dark.\n", ""))
        self.good("L=open('notes.md').readlines()\nopen('notes.md','w').writelines([l for l in L if not l.startswith('- Sleep')])", FIRST.replace("- Sleep at night.\n", ""))
        self.good("s=open('notes.md').read()\ni=s.index('## Base')\nopen('notes.md','w').write(s[:i]+'## Base\\nnone\\n')", FIRST[:FIRST.index("## Base")] + "## Base\nnone\n")
        self.good("open('notes.md','w').write('new')", "new", None)

    def test_no_write(self):
        for code in ("print(open('notes.md').read())", "open('other.md','w').write('x')", "s='notes.md'\nprint(s)", "s=open('notes.md').read()\nfor l in s.split('\\n'):\n    if 'iron' in l: print(l)",
                     "import os\nprint(os.path.getsize('notes.md'))", "this is no program: open('notes.md','w').write('')"):
            p = after(code)
            self.assertFalse(p.wrote or p.touched, code)

    def test_not_certain(self):
        for code in ("if g.night():\n    open('notes.md','a').write('x')", "open('notes.md','w').write(make())", "from tools import note\nnote('notes.md', 'x')", "import os\nos.system('echo x >> notes.md')",
                     "import subprocess\nprint(subprocess.run('echo x >> notes.md', shell=True).returncode)",
                     "def note(t):\n    open('notes.md','a').write(t)\nnote('x')", "while g.busy():\n    open('notes.md','a').write('x')", "try:\n    g.move(1)\n    open('notes.md','a').write('x')\nexcept Refused:\n    pass",
                     "s=open('notes.md').read()\nfrom bot import *\nopen('notes.md','w').write(s+'x')", "if g.dead(): exit()\nopen('notes.md','a').write('x')"):
            p = after(code)
            self.assertTrue(p.wrote and not p.sure or p.touched, code)

    def test_nothing_runs(self):
        with tempfile.TemporaryDirectory() as folder:
            for code in (f"open('{folder}/a','w').write('x')", f"import os\nos.mkdir('{folder}/b')", f"__import__('os').mkdir('{folder}/c')", f"s=f\"{{__import__('os').mkdir('{folder}/d')}}\"",
                         f"import pathlib\npathlib.Path('{folder}/e').write_text('notes.md')"):
                after(code)
            self.assertEqual(os.listdir(folder), [])

    def test_hard_work_ends(self):
        for code in ("s='a'*60\nimport re\ns=re.sub('(a+)+b','x',s)\nopen('notes.md','w').write(s)", "s='ab'\nfor i in [1]*3:\n    s=s*1000\nopen('notes.md','w').write(s)",
                     "s='a'\nfor a in 'x'*1500:\n    for b in 'x'*1500:\n        s+='a'\nopen('notes.md','w').write(s)", "open('notes.md','w').write(" + "+".join(["'a'"] * 5000) + ")",
                     "L=['a']\nfor i in 'x'*60:\n    L.extend(L)\nopen('notes.md','w').write(''.join(L))", "s='x'*4000\nL=[[[1 for a in s] for b in s] for c in s]\nopen('notes.md','w').write(s)",
                     "import re\ns='a'\nfor i in 'x'*2000:\n    s=re.sub('a','b',s)\nopen('notes.md','w').write(s)"):
            began = time.time()
            p = after(code)
            self.assertFalse(p.wrote and p.sure, code[:60])
            self.assertLess(time.time() - began, 8, code[:60])

    def test_raise_and_go_on(self):
        for code in ("try:\n    raise ValueError\nexcept ValueError:\n    pass\nopen('notes.md','a').write('x')", "try:\n    exit()\nexcept SystemExit:\n    open('notes.md','a').write('x')"):
            p = after(code)
            self.assertTrue(p.wrote and not p.sure or p.touched, code)

    def test_when(self):
        self.assertTrue(after("s=open('notes.md').read()\nopen('notes.md','w').write(s+'x')\ng.move(1)").early)
        self.assertFalse(after("g.move(1)\nopen('notes.md','a').write('x')").early)
        self.assertFalse(after("open('notes.md','a').write('x')\nfor i in range(9): g.move(i)\nopen('notes.md','a').write('y')").early)

    def test_error(self):
        code = "open('notes.md','a').write('one')\ng.move(1)\nopen('notes.md','a').write('two')"
        self.assertEqual(after(code, last=2).text, FIRST + "one")
        self.assertTrue(after(code, last=2).sure)
        self.assertFalse(after(code, last=1).wrote)


class Differences(unittest.TestCase):
    def kinds(self, old, new):
        rows, moved = compare(old, new)
        line = lambda r: "".join(p[0] for p in r[3])
        self.assertEqual("\n".join(line(r) for r in rows if r[0] != "gone"), new)
        self.assertEqual([r[2] for r in rows if r[2]], list(range(1, len(new.split("\n")) + 1)) if new else [])
        self.assertEqual([t for _, t in sorted((r[1], line(r)) for r in rows if r[1])], old.split("\n") if old else [])
        return [(r[0], line(r)) for r in rows if r[0] != "same"], moved, rows

    def test_start(self):
        found, _, _ = self.kinds("", "a\nb")
        self.assertEqual(found, [("new", "a"), ("new", "b")])

    def test_changed_words(self):
        found, _, rows = self.kinds("# N\nThe base is at 40, 64 by the river.\nend", "# N\nThe base is at 52, 64 by the river.\nend")
        self.assertEqual([k for k, _ in found], ["gone", "new"])
        self.assertEqual([p[0] for p in rows[2][3] if p[1]], ["52"])
        self.assertEqual([p[0] for p in rows[1][3] if p[1]], ["40"])

    def test_other_order(self):
        old = "# A\n- one is here\n- two is there\n\n# B\n- three is far\n- four is near"
        new = "# B\n- three is far\n- four is near\n\n# A\n- one is here\n- two is there"
        found, moved, _ = self.kinds(old, new)
        self.assertEqual(found, [])
        self.assertTrue(moved)

    def test_changed_and_moved(self):
        found, _, _ = self.kinds("top\nThe farm by the water has wheat and carrots\nmiddle one\nmiddle two\nbottom", "top\nmiddle one\nmiddle two\nbottom\nThe farm by the water has wheat and potatoes")
        self.assertEqual(found, [("gone", "The farm by the water has wheat and carrots"), ("new", "The farm by the water has wheat and potatoes")])

    def test_gone_before_new(self):
        found, _, _ = self.kinds("# Old title\n\n## Rules\n- a b c", "Another name\n\n## What I know\n- a b c")
        self.assertEqual([k for k, t in found if t], ["gone", "gone", "new", "new"])

    def test_long_texts_end(self):
        words = [f"word{i % 97} and {i * 7919 % 1000}" for i in range(3000)]
        for old, new in ((" ".join(words * 3), " ".join(reversed(words * 3))), ("\n".join(words[:480]), "\n".join(w + " x y" for w in reversed(words[:480]))), ("same\n" * 1500, "same\nother\n" * 900)):
            began = time.time()
            self.kinds(old, new)
            self.assertLess(time.time() - began, 6)

    def test_other_line(self):
        found, _, rows = self.kinds("a\nSleep in the house at night\nb", "a\nIron is below the hill\nb")
        self.assertEqual(len(found), 2)
        self.assertFalse(any(p[1] for r in rows for p in r[3]))


class History(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="notebook-")
        self.addCleanup(folder.cleanup)
        self.run_ = Run(folder.name)

    def test_updates(self):
        r = self.run_
        r.write(FIRST)
        r.write(FIRST)  # the same again is nothing new
        r.write("bad", answer="/work is full")
        r.write("other", path="todo.md")
        r.python("open('notes.md','a').write('- More.\\n')", after=30)
        r.reads(FIRST + "- More.\n")
        r.disk(FIRST + "- More.\n", r.clock - 25)
        found = r.step()
        self.assertEqual([(u["added"], u["removed"], u["how"], u["sure"]) for u in found], [(6, 0, "written again", True), (1, 0, "changed", True)])
        self.assertEqual(found[1]["at"], 1_800_000_000 + 4 * 12 + 10)  # nothing came before the write, so it was at the beginning of the program
        self.assertEqual((r.book.agree, r.book.differ), (2, 0))
        self.assertEqual(r.text(), FIRST + "- More.")

    def test_time_of_the_file(self):
        r = self.run_
        r.write(FIRST)
        r.python("g.move(1)\nopen('notes.md','a').write('x')\ng.move(2)", after=900)
        (_, two) = r.step()
        self.assertEqual((two["at"], two["sure"]), (r.clock, True))
        version, wrote = r.book.version, r.clock - 600
        r.disk(FIRST + "x", wrote)
        (_, now) = r.step()
        self.assertEqual((now["id"], now["at"], now["sure"], r.book.version), (two["id"], wrote, True, version + 1))
        self.assertEqual(json.loads(r.book.answer(f"notebook-{now['id']}"))["at"], wrote)
        r.step()
        self.assertEqual(r.book.version, version + 1)

    def test_old_file_stays_old(self):
        """The file did not come for a long time, and the transcript did."""
        r = self.run_
        r.write(FIRST)
        r.disk(FIRST)
        r.write("other\n")
        r.clock += 500
        r.python("g.move(1)")
        self.assertEqual(len(r.step()), 2)
        self.assertEqual((r.book.differ, r.book.text), (0, "other\n"))

    def test_no_news(self):
        r = self.run_
        r.write(FIRST)
        r.python("s=open('notes.md').read()\nopen('notes.md','w').write(s.rstrip())")
        self.assertEqual(len(r.step()), 1)
        r.write(FIRST.replace("\n\n", "\n"))
        r.write(FIRST[FIRST.index("## Base"):] + FIRST[:FIRST.index("## Base")])
        self.assertEqual([(u["added"], u["removed"], u.get("order")) for u in r.step()[1:]], [(0, 0, False), (0, 0, True)])

    def test_ends_of_lines(self):
        r = self.run_
        r.write("one\r\ntwo\r\n")
        with open(r.folder / "workspace" / "notes.md", "wb") as f:
            f.write(b"one\r\ntwo\r\n")
        os.utime(r.folder / "workspace" / "notes.md", (r.clock,) * 2)
        self.assertEqual([(u["added"], u["sure"]) for u in r.step()], [(2, True)])
        self.assertEqual((r.book.agree, r.book.differ), (1, 0))

    def test_other_python(self):
        """A program that this Python cannot read, and that ran."""
        r = self.run_
        r.write(FIRST)
        r.python("newer syntax here: open('notes.md','a').write('x')")
        r.step()
        self.assertEqual(len(r.book.waiting), 1)

    def test_error_before_the_write(self):
        r = self.run_
        r.write(FIRST)
        trace = 'Traceback (most recent call last):\n  File "/run/code.py", line {}, in <module>\n    g.move(1)\ncampaign.Refused: no\n[exit code 1, 0.1 s]'
        r.python("g.move(1)\nopen('notes.md','a').write('x')", trace.format(1))
        self.assertEqual(len(r.step()), 1)
        r.python("open('notes.md','a').write('x')\ng.move(1)", trace.format(2))
        self.assertEqual(len(r.step()), 2)

    def test_found_by_a_read(self):
        r = self.run_
        r.write(FIRST)
        r.python("import tools\ntools.note('x', 'notes.md')")
        when = r.clock
        self.assertEqual(len(r.step()), 1)  # it waits for something certain
        r.reads(FIRST + "x\n")
        found = r.step()
        self.assertEqual((len(found), found[1]["sure"], found[1]["at"]), (2, False, when))

    def test_guess_is_confirmed(self):
        r = self.run_
        r.write(FIRST)
        r.python("g.move(1)\nopen('notes.md','a').write('x')", "\n[stopped: time limit of 900 s, 900.0 s]", 900)
        self.assertEqual(len(r.step()), 1)
        r.reads(FIRST + "x")
        self.assertEqual([u["sure"] for u in r.step()], [True, True])

    def test_guess_was_wrong(self):
        r = self.run_
        r.write(FIRST)
        r.python("if g.night():\n    open('notes.md','a').write('x')")
        r.reads(FIRST)
        self.assertEqual(len(r.step()), 1)

    def test_found_by_the_file(self):
        r = self.run_
        r.write(FIRST)
        r.disk(FIRST)
        r.step()
        r.begin("python", {"code": "import tools\ntools.save()"})
        r.disk(FIRST + "x\n", r.clock + 1)
        self.assertEqual(len(r.step()), 1)  # the program still runs
        r.end(GOOD)
        found = r.step()
        self.assertEqual((len(found), found[1]["sure"], r.book.text), (2, False, FIRST + "x\n"))
        self.assertEqual(len(r.step()), 2)

    def test_old_file_is_no_news(self):
        r = self.run_
        r.write(FIRST)
        r.disk(FIRST)
        r.write("other\n")  # the transcript came before the file
        self.assertEqual(len(r.step()), 2)
        r.disk("other\n")
        self.assertEqual(len(r.step()), 2)
        self.assertEqual(r.book.agree, 1)

    def test_only_looked_at(self):
        r = self.run_
        r.write(FIRST)
        r.disk(FIRST)
        r.python("import subprocess\nprint(subprocess.run('grep -c iron notes.md', shell=True))")
        r.step()
        self.assertEqual((len(r.book.waiting), r.book.agree), (1, 0))
        r.clock += 100
        r.python("g.move(1)")  # the file is still the old one, so nothing was changed
        self.assertEqual(len(r.step()), 1)
        self.assertEqual((len(r.book.waiting), r.book.agree), (0, 1))

    def test_goes_on_after_a_restart(self):
        r = self.run_
        r.write(FIRST)
        r.python("s=open('notes.md').read()\nopen('notes.md','w').write(s.replace('iron','gold'))")
        ids = [u["id"] for u in r.step()]
        fresh = Notebook(r.folder, r.folder / "store")
        self.assertEqual((fresh.told, fresh.read), (r.book.told, r.log.stat().st_size))
        r.book = fresh
        with open(r.log, "ab") as f:  # a line that is not complete yet
            f.write(b'{"received": 1, "type": "tool_use"')
        r.step()
        self.assertEqual(fresh.read, r.log.stat().st_size - 34)
        other = Notebook(r.folder, r.folder / "other")
        other.step()
        self.assertEqual([u["id"] for u in other.updates], ids)

    def test_answers(self):
        r = self.run_
        r.book.clean = lambda v: v.replace("someone@example.org", "[email]")
        r.write(FIRST + "- Ask someone@example.org for help.\n")
        (one,) = r.step()
        self.assertEqual(json.loads(r.book.answer("notebook"))["version"], 1)
        self.assertNotIn(b"example.org", r.book.answer(f"notebook-{one['id']}"))
        for name in ("notebook-", "notebook-1", "notebook--1", "notebook-../state", "notebook-9999999999999", "notebook-١", "notebooks", f"notebook-{one['id']}\n"):
            self.assertIsNone(r.book.answer(name), name)

    def test_large(self):
        r = self.run_
        r.write("\n".join(f"- line {i} of many" for i in range(9000)))
        (one,) = r.step()
        self.assertEqual(one["lines"], 9000)
        self.assertTrue(json.loads(r.book.answer(f"notebook-{one['id']}"))["cut"])
        self.assertLess(len(r.book.answer(f"notebook-{one['id']}")), 200_000)

    def test_lost_call(self):
        r = self.run_
        r.write(FIRST)
        r.begin("python", {"code": "open('notes.md','a').write('x')"})
        r.clock += 500
        r.event(type="system", subtype="init")
        r.write("new\n")
        found = r.step()
        self.assertEqual([u["sure"] for u in found], [True, False, True])
        self.assertEqual(found[1]["at"], found[0]["at"] + 10)


if __name__ == "__main__":
    unittest.main()
