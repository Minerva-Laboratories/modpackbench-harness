"""The notes that the model keeps for itself, as they were at any moment of a run, and what each update deleted and added.

    python3 harness/notebook.py results/mirror/RUN FOLDER    # follows a run once, keeps the state in FOLDER and lists the updates

The file has no history of its own, so this comes from the transcript: write_file has the whole text, and a program that changes the notes is
read with ast. NEVER is anything of a program run. PROGRAM works out a few plain steps with texts; when a program does something else, the next
text that is known for certain tells what has changed: an answer in which the model read its notes, or the file itself. Such an update is not
"sure". The same texts check all the others.
"""
import ast
import collections
import difflib
import json
import os
import pathlib
import posixpath
import re
import subprocess
import sys
import time
import warnings

FORMAT = 2  # of the files in the folder; another number makes them again
EVERY = 3  # seconds between two looks at the run
LARGEST = 400_000  # letters of a text that is followed
SHOWN = 100_000  # letters of the notes that the page gets
LINES = 2000  # the same in lines
STEPS = 20_000  # of one program
WORKED = 60_000_000  # letters of all texts that one program is allowed to make here
PATTERNS = 30  # re.sub in one program
LONG = 3000  # letters of a line in which no words are marked
MANY = 400  # lines or words of which the most frequent are no landmarks, or it takes minutes when they are all alike
SETTLED = 60  # seconds after a change in which the file can still be from before it
LOST = 2400  # seconds after which a call without an answer has none: the limit is 1800
ALIKE = 0.5  # the part of the words that two lines share if one was made from the other
FAR = 0.7  # the same for lines in different places
WORK, NAME = "/work", "notes.md"


# ---- What a program does with the notes ----
class Unknown:
    def __bool__(self):
        raise TypeError("nobody knows")


UNKNOWN = Unknown()


class TooMuch(Exception):
    """This program is too much work to follow."""


FLAGS = {f"re.{n}": int(getattr(re, n)) for n in ("S", "DOTALL", "M", "MULTILINE", "I", "IGNORECASE", "X", "VERBOSE")}
OF_TEXT = {"replace", "strip", "lstrip", "rstrip", "split", "rsplit", "splitlines", "join", "index", "find", "rindex", "rfind", "partition", "rpartition", "startswith",
           "endswith", "lower", "upper", "count", "removeprefix", "removesuffix"}
OF_LIST = {"append", "insert", "extend", "pop", "remove", "index", "reverse", "count"}
FREE = {"len": len, "list": list, "enumerate": lambda v: list(enumerate(v)), "reversed": lambda v: list(reversed(v)), "sorted": sorted}
HARMLESS = {"os.path.getsize", "os.path.getmtime", "os.stat", "os.path.basename", "os.path.abspath"}
ENDS = {"exit", "quit", "sys.exit", "os._exit"}
COMPARE = {ast.In: lambda a, b: a in b, ast.NotIn: lambda a, b: a not in b, ast.Eq: lambda a, b: a == b, ast.NotEq: lambda a, b: a != b, ast.Lt: lambda a, b: a < b,
           ast.LtE: lambda a, b: a <= b, ast.Gt: lambda a, b: a > b, ast.GtE: lambda a, b: a >= b, ast.Is: lambda a, b: a is b, ast.IsNot: lambda a, b: a is not b}
# A pattern can take for ever, so it is tried in a process of its own with little time and memory.
SUB = "import json, re, resource, sys\nresource.setrlimit(resource.RLIMIT_AS, (200 << 20, 200 << 20))\n" \
      "p, r, s, n, f = json.load(sys.stdin)\njson.dump(re.sub(p, r, s, count=n, flags=f), sys.stdout)"


def is_notes(value):
    return isinstance(value, (str, pathlib.PurePosixPath)) and len(str(value)) < 200 and posixpath.normpath(posixpath.join(WORK, str(value))) == f"{WORK}/{NAME}"


def dotted(node):
    """os.path.join for the nodes of such a name, "" for anything else."""
    if isinstance(node, ast.Name):
        return node.id
    front = dotted(node.value) if isinstance(node, ast.Attribute) else ""
    return front and f"{front}.{node.attr}"


class Handle:
    """The notes, opened by the program."""
    def __init__(self, reads):
        self.reads = reads


class Program:
    """Follows the text of a program from its first line and changes only TEXT, the notes in this object (None without a file, UNKNOWN when nobody
    can say). WROTE: it has written them. SURE: it did so in every case. TOUCHED: it did something with them that is not understood here. SHOWN are
    the notes as it printed them, whole. LAST is the line in which an error ended it. DOUBT: it is not certain how far it came. EARLY: nothing that
    takes time came before the last write, so it was written when the program began. BROKEN: it cannot be read here."""

    def __init__(self, code, text, last=None, doubt=False):
        self.text, self.last, self.doubt = text, last, doubt
        self.names, self.helpers, self.shown = {}, set(), []
        self.wrote = self.touched = self.knew = self.dark = False
        self.sure, self.plain, self.prints, self.steps, self.maybe, self.jump = True, True, 0, 0, 0, ""
        self.slow = self.early = self.thrown = self.broken = False
        self.worked = self.patterns = 0
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                body = ast.parse(code[:LARGEST]).body
        except (SyntaxError, ValueError):
            self.broken = True  # then it did not run in the sandbox either, if that has the same version of Python
            return
        except (RecursionError, MemoryError):
            self.touched = True
            return
        if "chdir" in code:
            self.touched = self.doubt = True
        try:
            self.run(body)
        except (RecursionError, OverflowError, MemoryError, TooMuch):
            self.lost()
        self.sure = self.sure and self.text is not UNKNOWN

    # The notes
    def put(self, text):
        self.wrote, self.early = True, not self.slow
        self.sure = self.sure and not self.doubt and not self.maybe
        self.text = text if isinstance(text, str) and len(text) <= LARGEST else UNKNOWN

    def lost(self):
        self.slow = True
        self.put(UNKNOWN)

    def touch(self):
        self.touched = self.doubt = True

    def names_them(self, node):
        """Something in this part of the program is the notes, or a text with their name such as a command."""
        for n in ast.walk(node):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and len(n.value) < 2000 and NAME in n.value:
                return True
            if isinstance(n, ast.Name) and (n.id in self.helpers or is_notes(v := self.names.get(n.id)) or isinstance(v, Handle)):
                return True
        return False

    # Statements
    def run(self, body):
        for s in body:
            if self.jump:
                return
            self.count()
            if self.last is not None:
                if s.lineno > self.last:
                    self.jump = "end"
                    return
                if self.last <= s.end_lineno and not isinstance(s, (ast.If, ast.With, ast.Try)):  # the error was in here
                    if self.names_them(s) and not isinstance(s, (ast.FunctionDef, ast.ClassDef)):
                        self.touch()
                    self.jump = "end"
                    return
            step = getattr(self, "do_" + type(s).__name__, None)
            step(s) if step else self.pass_over(s)

    def count(self, value=None):
        self.steps += 1
        self.worked += len(value) * (1 if isinstance(value, str) else 8) if isinstance(value, (str, list, tuple)) else 0
        if self.steps > STEPS or self.worked > WORKED:
            raise TooMuch

    def pass_over(self, *nodes):
        """A part of the program that is not followed: what it can have changed is not known any more."""
        for node in nodes:
            if self.names_them(node):
                self.touch()
            for n in ast.walk(node):
                if isinstance(n, ast.Name) and (isinstance(n.ctx, ast.Store) or isinstance(self.names.get(n.id), list)):
                    self.forget(n.id)
        self.dark, self.plain, self.slow = True, False, True

    def forget(self, name):
        old = self.names.get(name)
        for key, value in list(self.names.items()):
            if key == name or isinstance(old, list) and value is old:
                self.names[key] = UNKNOWN

    def bind(self, target, value):
        if isinstance(target, ast.Name):
            self.names[target.id] = value
            self.helpers.discard(target.id)
        elif isinstance(target, (ast.Tuple, ast.List)):
            whole = isinstance(value, (list, tuple)) and len(value) == len(target.elts) and not any(isinstance(t, ast.Starred) for t in target.elts)
            for i, t in enumerate(target.elts):
                self.bind(t.value if isinstance(t, ast.Starred) else t, value[i] if whole else UNKNOWN)
        elif isinstance(target, ast.Subscript) and isinstance(owner := self.value(target.value), list):
            at = self.value(target.slice)
            if UNKNOWN in (at, value) or self.attempt(lambda: owner.__setitem__(at, value)) is UNKNOWN:
                self.pass_over(target.value)

    def do_Assign(self, s):
        value = self.value(s.value)
        for target in s.targets:
            self.bind(target, value)

    def do_AnnAssign(self, s):
        if s.value:
            self.bind(s.target, self.value(s.value))

    def do_AugAssign(self, s):
        value = self.value(s.value)
        self.bind(s.target, self.add(self.value(s.target), value) if isinstance(s.op, ast.Add) else UNKNOWN)

    def do_Expr(self, s):
        self.value(s.value)

    def do_Pass(self, s):
        pass

    def do_If(self, s):
        test = self.value(s.test)
        if test is not UNKNOWN:
            return self.run(s.body if test else s.orelse)
        self.maybe += 1
        for body in s.body, s.orelse:
            self.run(body)
            if self.jump in ("break", "continue"):
                self.jump, self.doubt = "", True
        self.maybe -= 1
        for n in ast.walk(s):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                self.forget(n.id)

    def do_For(self, s):
        items = self.value(s.iter)
        if not isinstance(items, (list, tuple, str)) or len(items) > 2000:
            return self.pass_over(s)
        for item in list(items):
            self.bind(s.target, item)
            self.run(s.body)
            how, self.jump = self.jump, "" if self.jump in ("break", "continue") else self.jump
            if how in ("break", "end"):
                return
        self.run(s.orelse)

    def do_While(self, s):
        if self.value(s.test) is UNKNOWN or self.value(s.test):
            self.pass_over(s)

    def do_Break(self, s):
        self.jump = "break"

    def do_Continue(self, s):
        self.jump = "continue"

    def do_With(self, s):
        for item in s.items:
            value = self.value(item.context_expr)
            if item.optional_vars:
                self.bind(item.optional_vars, value)
        self.run(s.body)

    def do_Try(self, s):
        """Something in it that is not known can have failed, and then the rest of it was left out."""
        before, dark, failed = self.maybe, self.dark, False
        for part in s.body:
            self.dark = False
            self.run([part])
            if self.dark and not failed:
                failed = True
                self.maybe += 1
        if self.thrown and s.handlers:  # one of these can have caught it, and then the program went on
            self.jump, self.thrown, self.doubt, failed = "", False, True, True
        if failed:
            for handler in s.handlers:
                self.pass_over(handler)
        self.run(s.orelse)
        self.maybe, self.dark = before, dark or failed
        self.run(s.finalbody)

    def do_Raise(self, s):
        self.leave()
        self.thrown = self.last is None and self.jump == "end"

    def do_Assert(self, s):
        if self.value(s.test) is UNKNOWN:
            self.dark = True

    def do_Import(self, s):
        for a in s.names:
            if a.name != "*":
                self.names.pop((a.asname or a.name).split(".")[0], None)
            elif any(isinstance(v, (str, list)) for v in self.names.values()):
                self.doubt = True  # one of these names can have another meaning now

    do_ImportFrom = do_Import

    def do_FunctionDef(self, s):
        self.names[s.name] = UNKNOWN
        if self.names_them(s):
            self.helpers.add(s.name)

    do_ClassDef = do_FunctionDef

    def do_Delete(self, s):
        for t in s.targets:
            if isinstance(t, ast.Subscript) and isinstance(owner := self.value(t.value), list) and (at := self.value(t.slice)) is not UNKNOWN:
                self.attempt(lambda: owner.__delitem__(at))
            else:
                self.pass_over(t)

    def leave(self):
        if self.maybe:
            self.doubt = True
        else:
            self.jump = "end"

    # Values
    def value(self, node):
        work = getattr(self, "of_" + type(node).__name__, None)
        if not work:
            self.pass_over(node)
            return UNKNOWN
        out = work(node)
        self.count(out)
        return UNKNOWN if isinstance(out, str) and len(out) > LARGEST else out

    def attempt(self, work):
        """What does not work here did work in the program, so something else was wrong before."""
        try:
            return work()
        except (ValueError, IndexError, TypeError, AttributeError, KeyError):
            self.doubt = True
            return UNKNOWN

    def add(self, a, b):
        if isinstance(a, list) and isinstance(b, (list, tuple)) and len(a) + len(b) < LARGEST:
            return a + list(b)
        return a + b if type(a) is type(b) and isinstance(a, (str, int)) else UNKNOWN

    def of_Constant(self, node):
        return node.value if node.value is None or isinstance(node.value, (str, int)) else UNKNOWN

    def of_Name(self, node):
        return self.names.get(node.id, UNKNOWN)

    def of_Attribute(self, node):
        if not (name := dotted(node)):
            self.value(node.value)  # it can be a call that does something
        return FLAGS.get(name, UNKNOWN)

    def of_JoinedStr(self, node):
        out = [self.value(p.value) if isinstance(p, ast.FormattedValue) else p.value for p in node.values]
        bare = all(isinstance(p, ast.Constant) or p.conversion == -1 and not p.format_spec for p in node.values)
        return "".join(map(str, out)) if bare and all(isinstance(v, (str, int)) for v in out) else UNKNOWN

    def of_BinOp(self, node):
        a, b = self.value(node.left), self.value(node.right)
        if isinstance(node.op, ast.Add):
            return self.add(a, b)
        if isinstance(node.op, ast.Div) and isinstance(a, pathlib.PurePosixPath) and isinstance(b, (str, pathlib.PurePosixPath)):
            return a / b
        if isinstance(node.op, ast.Mult) and isinstance(a, str) and isinstance(b, int) and len(a) * b <= LARGEST:
            return a * b
        if type(a) is type(b) is int and isinstance(node.op, (ast.Sub, ast.BitOr)):
            return a - b if isinstance(node.op, ast.Sub) else a | b
        return UNKNOWN

    def of_UnaryOp(self, node):
        value = self.value(node.operand)
        if value is UNKNOWN:
            return value
        return not value if isinstance(node.op, ast.Not) else -value if isinstance(node.op, ast.USub) and isinstance(value, int) else UNKNOWN

    def of_BoolOp(self, node):
        value = UNKNOWN
        for part in node.values:
            value = self.value(part)
            if value is UNKNOWN or bool(value) == isinstance(node.op, ast.Or):
                return value
        return value

    def of_Compare(self, node):
        a, b = self.value(node.left), self.value(node.comparators[0])
        for more in node.comparators[1:]:
            self.value(more)
        if len(node.ops) > 1 or a is UNKNOWN or b is UNKNOWN:
            return UNKNOWN
        return self.attempt(lambda: COMPARE[type(node.ops[0])](a, b))

    def of_IfExp(self, node):
        test = self.value(node.test)
        if test is UNKNOWN:
            self.pass_over(node.body, node.orelse)
            return UNKNOWN
        return self.value(node.body if test else node.orelse)

    def of_List(self, node):
        out = [self.value(e) for e in node.elts]
        return UNKNOWN if UNKNOWN in out else tuple(out) if isinstance(node, ast.Tuple) else out

    of_Tuple = of_List

    def of_Slice(self, node):
        ends = [self.value(e) if e else None for e in (node.lower, node.upper, node.step)]
        return UNKNOWN if UNKNOWN in ends else slice(*ends)

    def of_Subscript(self, node):
        owner, at = self.value(node.value), self.value(node.slice)
        return self.attempt(lambda: owner[at]) if isinstance(owner, (str, list, tuple)) and at is not UNKNOWN else UNKNOWN

    def of_ListComp(self, node):
        one = node.generators[0]
        items = self.value(one.iter)
        if len(node.generators) > 1 or not isinstance(items, (list, tuple, str)) or len(items) > 5000:
            self.pass_over(node)
            return UNKNOWN
        out, before = [], dict(self.names)
        for item in items:
            self.bind(one.target, item)
            tests = [self.value(t) for t in one.ifs]
            if UNKNOWN in tests:
                out = [UNKNOWN]
                break
            if all(tests):
                out.append(self.value(node.elt))
        self.names = before
        return UNKNOWN if UNKNOWN in out else out

    of_GeneratorExp = of_ListComp

    # Calls
    def of_Call(self, node):
        name = dotted(node.func)
        given = [self.value(a.value if isinstance(a, ast.Starred) else a) for a in node.args]
        named = {k.arg: self.value(k.value) for k in node.keywords}
        if name in ("open", "io.open"):
            return self.open(*given[:2], **{k: v for k, v in named.items() if k == "mode"})
        if name == "print":
            return self.show(given, named)
        if name in ENDS:
            self.leave()
            self.thrown = self.last is None and self.jump == "end" and name != "os._exit"
            return UNKNOWN
        if name in ("Path", "pathlib.Path", "os.path.join"):
            good = given and all(isinstance(v, (str, pathlib.PurePosixPath)) for v in given)
            return UNKNOWN if not good else posixpath.join(*map(str, given)) if name == "os.path.join" else pathlib.PurePosixPath(*given)
        if name in ("os.path.exists", "os.path.isfile") and given and is_notes(given[0]):
            return self.text is not None
        if name == "re.sub" and len(given) >= 3:
            rest = dict(zip(("count", "flags"), given[3:])) | named
            return self.sub(*given[:3], rest.get("count", 0), rest.get("flags", 0))
        if name in FREE and len(given) == 1 and not named and isinstance(given[0], (str, list, tuple)):
            return self.attempt(lambda: FREE[name](given[0]))
        if isinstance(node.func, ast.Attribute):
            owner, method = self.value(node.func.value), node.func.attr
            if isinstance(owner, Handle):
                return self.handle(owner, method, given)
            if is_notes(owner) and isinstance(owner, pathlib.PurePosixPath):
                return self.path(method, given, named)
            if type(owner) in (str, list) and method in (OF_TEXT if isinstance(owner, str) else OF_LIST) and UNKNOWN not in given and not named:
                return self.method(owner, method, given)
            if isinstance(owner, list):
                self.pass_over(node.func.value)
        # A function that nobody knows here.
        self.dark, self.plain, self.slow = True, False, True
        everything = [*given, *named.values()]
        if name not in HARMLESS and (name in self.helpers or any(isinstance(v, Handle) or is_notes(v) or isinstance(v, str) and len(v) < 2000 and NAME in v
                                                                 or isinstance(v, (list, tuple)) and any(is_notes(x) for x in v) for v in everything)):
            self.touch()
        for value in everything:
            for key in [k for k, v in self.names.items() if v is value and isinstance(v, list)]:
                self.names[key] = UNKNOWN
        return UNKNOWN

    def open(self, path=UNKNOWN, mode="r"):
        if not is_notes(path):
            self.dark = True
            return UNKNOWN
        how = mode.replace("t", "") if isinstance(mode, str) else ""
        if how == "r":
            self.knew = True
            if self.text is None:
                self.doubt = True
        elif how == "w":
            self.put("")
        elif how in ("a", "x"):
            self.put(self.text or "" if self.text is not UNKNOWN else UNKNOWN)
            self.knew = self.knew or how == "a"
        else:
            self.touch()
            return UNKNOWN
        return Handle(how == "r")

    def whole(self):
        self.knew = True
        return self.text if isinstance(self.text, str) else UNKNOWN

    def handle(self, owner, method, given):
        if method == "read" and owner.reads and not given:
            return self.whole()
        if method == "readlines" and owner.reads and not given:
            return self.text.splitlines(True) if isinstance(self.text, str) else UNKNOWN
        if method == "write" and not owner.reads and len(given) == 1:
            return self.write_more(given[0])
        if method == "writelines" and not owner.reads and given and isinstance(given[0], list) and all(isinstance(v, str) for v in given[0]):
            return self.write_more("".join(given[0]))
        if method not in ("close", "flush"):
            self.touch()
        return UNKNOWN

    def write_more(self, text):
        self.put(self.text + text if isinstance(self.text, str) and isinstance(text, str) else UNKNOWN)
        return UNKNOWN

    def path(self, method, given, named):
        if method == "read_text":
            return self.whole()
        if method == "write_text":
            return self.put(given[0] if given else UNKNOWN)
        if method == "open":
            return self.open(NAME, *given[:1], **{k: v for k, v in named.items() if k == "mode"})
        if method in ("exists", "is_file"):
            return self.text is not None
        self.touch()
        return UNKNOWN

    def method(self, owner, method, given):
        if method == "replace" and len(given) >= 2 and all(isinstance(v, str) for v in given[:2]) and len(owner) + owner.count(given[0]) * len(given[1]) > LARGEST:
            return UNKNOWN
        if method == "join" and given and isinstance(given[0], (list, tuple)) and sum(len(owner) + len(v) for v in given[0] if isinstance(v, str)) > LARGEST:
            return UNKNOWN
        return self.attempt(lambda: getattr(owner, method)(*given))

    def show(self, given, named):
        self.prints += 1
        if isinstance(named.get("file"), Handle):
            ends = named.get("sep", " "), named.get("end", "\n")
            good = all(isinstance(v, (str, int)) for v in given) and all(isinstance(v, str) for v in ends)
            return self.write_more(ends[0].join(map(str, given)) + ends[1] if good else UNKNOWN)
        if isinstance(self.text, str) and self.text.strip() and any(isinstance(v, str) and v.strip() == self.text.strip() for v in given):
            self.shown.append(self.text)
        return None

    def sub(self, *given):
        if not all(isinstance(v, k) for v, k in zip(given, (str, str, str, int, int))):
            return UNKNOWN
        self.patterns += 1
        if self.patterns > PATTERNS:
            raise TooMuch
        try:
            done = subprocess.run([sys.executable, "-I", "-c", SUB], input=json.dumps(given), capture_output=True, text=True, timeout=3)
            return json.loads(done.stdout)
        except subprocess.TimeoutExpired:
            raise TooMuch from None
        except (subprocess.SubprocessError, OSError, ValueError):
            self.doubt = True
            return UNKNOWN


# ---- What is different between two texts ----
def words_of(line):
    return re.findall(r"\s+|\w+|[^\w\s]", line)


def marked(old, new):
    """The two lines in parts [text, changed]."""
    if max(len(old), len(new)) > LONG:
        return [[old, False]], [[new, False]]
    a, b = words_of(old), words_of(new)
    out = [], []
    for how, i, k, j, m in difflib.SequenceMatcher(None, a, b, len(b) > MANY).get_opcodes():
        for parts, piece in (out[0], a[i:k]), (out[1], b[j:m]):
            if piece:
                parts.append(["".join(piece), how != "equal"])
    for parts in out:  # a space or a point between two changed words belongs to them
        for before, one, after in zip(parts, parts[1:], parts[2:]):
            if not one[1] and before[1] and after[1] and not re.search(r"\w", one[0]):
                one[1] = True
        for i in range(len(parts) - 1, 0, -1):
            if parts[i][1] == parts[i - 1][1]:
                parts[i - 1][0] += parts.pop(i)[0]
    return out


def weigh(line):
    """(its words and how often each is there, their letters together)"""
    words = collections.Counter(re.findall(r"\w+", line.lower()))
    return words, sum(len(w) * n for w, n in words.items())


def alike(old, new):
    """How much of the words two weighed lines share, 0 to 1. Long words count more, so that two lines are not alike by their "the" and "at"."""
    (a, size), (b, other) = old, new
    if 2 * min(size, other) < ALIKE * (size + other):
        return 0  # not even with all words of the shorter one
    return 2 * sum(len(w) * min(n, b[w]) for w, n in a.items() if w in b) / max(1, size + other)


def compare(old, new):
    """(rows [kind, old line number, new line number, parts], new line numbers of the lines that only moved) for two texts."""
    a, b = old.split("\n") if old else [], new.split("\n") if new else []
    blocks = []
    for how, i, k, j, m in difflib.SequenceMatcher(None, a, b, len(b) > MANY).get_opcodes():
        if how == "equal" and any(line.strip() for line in a[i:k]):
            blocks.append((how, i, k, j, m))
        elif blocks and blocks[-1][0] != "equal":  # two parts are not in the same place because an empty line is
            blocks[-1] = ("replace", blocks[-1][1], k, blocks[-1][3], m)
        else:
            blocks.append(("replace", i, k, j, m))
    gone = [i for how, i, k, _, _ in blocks if how != "equal" for i in range(i, k)]
    fresh = [j for how, _, _, j, m in blocks if how != "equal" for j in range(j, m)]
    place = {("old", i): n for n, (_, i, k, _, _) in enumerate(blocks) for i in range(i, k)} | {("new", j): n for n, (_, _, _, j, m) in enumerate(blocks) for j in range(j, m)}
    # The same line in another place has only moved.
    where, moved = {}, {}
    for i in gone:
        where.setdefault(a[i].strip(), []).append(i)
    for j in fresh:
        if where.get(b[j].strip()):
            moved[j] = where[b[j].strip()].pop(0)
    # And a line that is mostly the same was changed. The best pairs first, those in one place before those far away.
    left, right = [i for i in gone if i not in set(moved.values()) and a[i].strip()], [j for j in fresh if j not in moved and b[j].strip()]
    pairs, taken = {}, set()
    if len(left) * len(right) <= 250_000:
        scores, was, now = [], {i: weigh(a[i]) for i in left}, {j: weigh(b[j]) for j in right}
        for i in left:
            for j in right:
                near = place["old", i] == place["new", j]
                if (value := alike(was[i], now[j])) >= (ALIKE if near else FAR):
                    scores.append((value + 0.2 * near, -abs(i - j), i, j))
        for _, _, i, j in sorted(scores, reverse=True):
            if i not in taken and j not in pairs:
                pairs[j] = i
                taken.add(i)
    hidden, rows = taken | set(moved.values()), []
    for how, i, k, j, m in blocks:
        if how == "equal":
            rows += [["same", i + n + 1, j + n + 1, [[b[j + n], False]]] for n in range(k - i)]
            continue
        alone, later = [n for n in range(i, k) if n not in hidden], []

        def before(end):
            """The lines that are gone up to there, and then the new ones in their place."""
            while alone and alone[0] < end:
                n = alone.pop(0)
                rows.append(["gone", n + 1, None, [[a[n], False]]])
            rows.extend(later)
            later.clear()
        for n in range(j, m):
            twin = moved.get(n, pairs.get(n))
            if twin is None or not b[n].strip():
                later.append(["new", None, n + 1, [[b[n], False]]] if twin is None else ["same", twin + 1, n + 1, [[b[n], False]]])
                continue
            before(twin if i <= twin < k else i)
            if n in moved:
                rows.append(["same", twin + 1, n + 1, [[b[n], False]]])
            else:
                parts = marked(a[twin], b[n])
                rows += [["gone", twin + 1, None, parts[0]], ["new", None, n + 1, parts[1]]]
        before(k)
    return rows, sorted(n + 1 for n in moved if b[n].strip())


# ---- The history ----
def plain(text):
    """As open().read() gives it to a program."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


class Notebook:
    """All updates of the notes of a run. RUN is its folder with transcript.jsonl and workspace/notes.md, FOLDER keeps what was found, and CLEAN
    takes out what no guest should see. step() reads what is new, answer() only gives what is there."""

    def __init__(self, run, folder, clean=lambda value: value):
        self.run, self.folder, self.clean, self.ended = pathlib.Path(run), pathlib.Path(folder), clean, False
        self.start()
        try:
            state = json.loads((self.folder / "state.json").read_text(encoding="utf-8"))
            if state.pop("format") == FORMAT:
                vars(self).update(state)
        except (OSError, ValueError, KeyError):
            pass
        self.saved = self.read
        self.tell()

    def start(self):
        """READ is how far the transcript was read, TEXT the notes after the last update, OPEN the calls without an answer, WAITING the changes that
        nobody has seen for certain yet: [clock, text or None, how]. LAST is when the last call that can have changed the notes began and
        ended, NEWEST the last event. VERSION goes up with each change of the list."""
        self.read, self.text, self.open, self.waiting, self.updates = 0, None, {}, [], []
        self.last, self.newest = [0, 0], 0
        self.mark, self.agree, self.differ, self.version = None, 0, 0, 0

    def save(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        keys = "read", "text", "open", "waiting", "updates", "last", "newest", "mark", "agree", "differ", "version"
        self.write("state.json", {"format": FORMAT, **{k: getattr(self, k) for k in keys}})
        self.saved = self.read

    def write(self, name, value):
        half = self.folder / "half"
        half.write_text(json.dumps(value), encoding="utf-8")
        half.replace(self.folder / name)

    def tell(self):
        self.told, self.known = json.dumps({"version": self.version, "updates": self.updates}).encode(), {u["id"] for u in self.updates}

    def work(self):
        """Runs in a thread of its own."""
        while not self.ended:
            try:
                self.step()
            except Exception as e:  # the next round tries again
                print("no notes:", type(e).__name__, str(e)[:300], flush=True)
                time.sleep(20)
            time.sleep(EVERY)

    def step(self):
        """Read what is new. True when there is another update."""
        path, before = self.run / "transcript.jsonl", (len(self.updates), len(self.waiting), self.mark, self.version)
        try:
            size = path.stat().st_size
        except OSError:
            return False
        if size < self.read:  # another transcript
            self.start()
        if size > self.read:
            with open(path, "rb") as f:
                f.seek(self.read)
                for line in f:
                    if not line.endswith(b"\n"):
                        break  # it is still being written
                    self.read += len(line)
                    if b"tool_use" in line or b'"init"' in line:
                        try:
                            self.event(json.loads(line))
                        except ValueError:
                            pass
        self.look()
        if before != (len(self.updates), len(self.waiting), self.mark, self.version) or self.read - self.saved > 4_000_000 or self.read > self.saved == 0:
            self.save()
            self.tell()
        return before[0] != len(self.updates)

    def event(self, event):
        at, message = event.get("received"), event.get("message")
        if not at:
            return
        self.newest = max(self.newest, at)
        if event.get("subtype") == "init":  # the model was started again, so nobody waits for these answers
            for call in self.open.values():
                self.done(call, call[0], None)
            self.open = {}
        content = message.get("content") if isinstance(message, dict) else None
        for part in content if isinstance(content, list) else []:
            if part.get("type") == "tool_use":
                given = part.get("input") or {}
                self.open[part.get("id")] = [at, part.get("name", "").split("__")[-1], given if "notes" in json.dumps(given) else None]
            elif part.get("type") == "tool_result" and part.get("tool_use_id") in self.open:
                told = part.get("content") or ""
                self.done(self.open.pop(part["tool_use_id"]), at, told if isinstance(told, str) else "\n".join(x.get("text") or "" for x in told))

    def done(self, call, at, answer):
        """A call that names the notes has ended. ANSWER is None when nobody knows how."""
        begun, tool, given = call
        if not given:
            return
        if tool == "python":
            self.follow(str(given.get("code") or ""), begun, at, answer)
        elif not is_notes(given.get("path")):
            return
        elif tool == "write_file" and isinstance(text := given.get("content"), str):
            size, text = len(text.encode("utf-8", "replace")), plain(text)
            if answer is None:
                self.last = [begun, at]
                self.waiting.append([at, text, "written again"])
            elif found := re.match(r"wrote (\d+) bytes", answer):
                self.last = [begun, at]
                if int(found[1]) == size:
                    self.update(at, text, "written again")
                else:
                    self.waiting.append([at, None, ""])
        elif tool == "read_file" and answer and (found := re.search(r"\n\[lines 0 to (\d+) of (\d+)\]$", answer)) and found[1] == found[2]:
            self.seen(at, answer[:found.start()] + "\n")

    def follow(self, code, begun, at, answer):
        end = (answer or "").rpartition("\n")[2]
        failed, last = not end.startswith("[exit code 0"), None
        if failed and (lines := re.findall(r'File "/run/code\.py", line (\d+), in <module>', answer or "")):
            last = int(lines[-1])
        for _ in range(2):
            guess = next((w[1] for w in reversed(self.waiting) if w[1] is not None), self.text)
            p = Program(code, guess, last, bool(self.waiting) or failed and last is None)
            if not p.shown or not answer or "bytes of output left out" in answer:
                break
            if p.shown[0].strip() in answer:
                if p.shown[0] == guess:
                    self.seen(begun, guess)
                break
            if p.shown[0] != guess or p.prints > 1 or not p.plain or failed:
                self.differ += 1
                break
            self.seen(begun, answer.rpartition("\n")[0] + "\n")  # it only printed them, and they are not what they should be
        p.touched = p.touched or p.broken and not failed and NAME in code
        when = begun if p.early and not p.touched else at
        if p.wrote and isinstance(p.text, str) and p.sure and not self.waiting:
            self.last = [begun, at]
            self.update(when, p.text, "changed" if p.knew else "written again")
        elif p.wrote or p.touched:
            self.last = [begun, at]
            self.waiting.append([when, p.text if p.wrote and isinstance(p.text, str) else None, "changed" if p.knew else "written again"])

    def update(self, at, text, how):
        """The model has written this, that is certain."""
        for when, guess, way in self.waiting:
            if guess is not None:
                self.add(when, guess, way, False)
        self.waiting = []
        self.add(at, text, how, True)

    def seen(self, at, text, exact=False):
        """The notes were this at that time: the test of what was worked out, and the way to find what could not be. Answers lack empty lines at the end."""
        same = lambda other: other is not None and (other == text or not exact and other.strip() == text.strip())
        guesses = [w for w in self.waiting if w[1] is not None]
        right = max((i for i, w in enumerate(guesses) if same(w[1])), default=-1)
        when, waited, self.waiting = self.waiting[-1][0] if self.waiting else at, bool(self.waiting), []
        if exact and self.last[0] - 1 <= at < when:
            when = at  # the file knows it better than the end of the program
        if right >= 0:
            self.agree += 1
            for w in guesses[:right + 1]:
                self.add(*w, True)
        elif same(self.text):
            self.agree += 1
        else:
            self.differ += not waited
            if not waited:
                self.last = [at, at]
            self.add(when, text, "changed", False)

    def look(self):
        """The file itself. It can be newer than what is known of the transcript, or older, so it waits until both belong together."""
        try:
            with open(self.run / "workspace" / NAME, "rb") as f:  # another file can take its place at any time, so all is asked of this one
                state = os.fstat(f.fileno())
                at, mark = state.st_mtime, [state.st_mtime_ns, state.st_size]
                if mark == self.mark and not self.waiting or state.st_size > 4 * LARGEST:
                    return
                if at < self.last[0] - 1 and (not self.waiting or self.newest < self.last[1] + SETTLED):
                    return  # from before the last change
                if any(begun <= at + 0.05 and time.time() - begun < LOST for begun, *_ in self.open.values()):
                    return
                if self.newest < at:
                    return  # the answer of the call that wrote it is not in the transcript yet
                text = plain(f.read(4 * LARGEST).decode("utf-8", "replace"))
        except OSError:
            return
        self.mark = mark
        if self.text is not None or text:
            self.seen(at, text, True)
            self.correct(at, text)

    def correct(self, at, text):
        """A program can write its notes long before it ends. The time of the file is the exact one, also for the page. The number stays."""
        if not self.updates or text != self.text or at >= self.updates[-1]["at"] - 1 or len(self.updates) > 1 and at <= self.updates[-2]["at"]:
            return
        one = {**self.updates[-1], "at": round(at, 1)}
        try:
            rows = json.loads((self.folder / f"update-{one['id']}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        self.write(f"update-{one['id']}.json", {**rows, "at": one["at"]})
        self.updates, self.version = [*self.updates[:-1], one], self.version + 1

    def add(self, at, text, how, sure):
        if text == self.text:
            return
        whole = [self.clean(t or "").rstrip("\n") for t in (self.text, text)]
        if whole[0] == whole[1]:  # an empty line at the end is no news
            self.text = text
            return
        old, new = ("\n".join(t[:SHOWN].split("\n")[:LINES]) for t in whole)
        rows, moved = compare(old, new)
        count = lambda kind: sum(r[0] == kind and bool("".join(p[0] for p in r[3]).strip()) for r in rows)
        at = max(at, self.updates[-1]["at"] if self.updates else 0)
        # The clock is in the number, so an update keeps it when all is read again.
        number = max(round(at), self.updates[-1]["id"] + 1 if self.updates else 0)
        one = {"id": number, "at": round(at, 1), "added": count("new"), "removed": count("gone"), "lines": len(text.rstrip("\n").split("\n")) if text.strip() else 0,
               "letters": len(text), "how": how, "sure": sure}
        if not one["added"] and not one["removed"]:
            one["order"] = bool(moved)  # or else only empty lines are others
        self.folder.mkdir(parents=True, exist_ok=True)
        self.write(f"update-{number}.json", {**one, "moved": moved, "cut": new != whole[1], "rows": rows})
        self.text, self.updates, self.version = text, [*self.updates, one], self.version + 1

    def answer(self, name):
        """The JSON for a path below the page, None if there is no such thing."""
        if name == "notebook":
            return self.told
        if (found := re.fullmatch(r"notebook-(\d{1,12})", name, re.A)) and int(found[1]) in self.known:
            try:
                return (self.folder / f"update-{int(found[1])}.json").read_bytes()
            except OSError:
                pass
        return None


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    from gate import clean
    began, book = time.time(), Notebook(sys.argv[1], sys.argv[2], clean)
    book.step()
    for u in book.updates:
        size = f"{u['added']:3} new {u['removed']:3} gone {u['lines']:4} lines {u['letters']:6} letters "
        print(time.strftime("%d %H:%M:%S", time.localtime(u["at"])), size, u["how"], "" if u["sure"] else "(not sure)")
    print(f"{len(book.updates)} updates, {book.agree} later readings agree, {book.differ} do not, {len(book.waiting)} wait. {time.time() - began:.1f} s")


if __name__ == "__main__":
    main()
