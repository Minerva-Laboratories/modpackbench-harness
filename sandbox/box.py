"""Run model-written Python in bubblewrap, and read and write files of its workspace from outside.

The sandbox sees: /usr (read-only), /game (read-only: SDK and public docs), /work (its workspace, writable),
/run/game.sock (the relay to the game), a small private /tmp, and /opt/NAME (read-only) for each Python package of the pack. Nothing else of the host is mounted.
"""
import errno
import json
import os
import pathlib
import select
import shlex
import signal
import stat
import subprocess
import time

MEMORY = 1536 * 1024 * 1024  # all processes of a call together, /tmp included
PROCESSES = 32
THREADS = 2  # of numpy for one calculation; a call has two processors
FILE_SIZE = 256 * 1024 * 1024
WORKSPACE_SIZE = 1024 * 1024 * 1024
WORKSPACE_FILES = 20000
TMP_SIZE = 128 * 1024 * 1024
OUTPUT = 20000  # characters returned to the model per call
READ_SIZE = 20 * 1024 * 1024
MAX_SECONDS = 1800


class Refused(Exception):
    """A request the model can correct. The text goes back to the model."""


class Systemd:
    """The limits for all processes of a call together, by a scope of the systemd user session. The normal case."""

    @staticmethod
    def works() -> bool:
        try:
            return subprocess.run(["systemd-run", "--user", "--scope", "--quiet", "--collect", "true"], timeout=20,
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False

    def wrap(self, command: list[str]) -> list[str]:
        return ["systemd-run", "--user", "--scope", "--quiet", "--collect",
                "-p", f"MemoryMax={MEMORY}", "-p", "MemorySwapMax=0", "-p", f"TasksMax={PROCESSES + 16}",
                "-p", "CPUQuota=200%", *command]

    def clean(self) -> None:
        pass


class Cgroups:
    """The same limits without systemd, for root in a container with cgroup v1, such as a cloud session.

    The limit per user does not count for root, so here pids.max also holds PROCESSES. A call has a group of its own,
    which is removed after it.
    """
    LIMITS = {
        # The second limit is memory and swap together, and may not be lower than the first at any moment.
        "memory": (("memory.limit_in_bytes", MEMORY), ("memory.memsw.limit_in_bytes", MEMORY)),
        # Two more than PROCESSES: `timeout` and the outer bwrap are in the group too.
        "pids": (("pids.max", PROCESSES + 2),),
        "cpu": (("cpu.cfs_period_us", 100_000), ("cpu.cfs_quota_us", 200_000)),
    }

    def __init__(self):
        self.groups: list[pathlib.Path] = []

    @classmethod
    def parents(cls) -> dict[str, pathlib.Path]:
        """The groups that this process is in, for the controllers that are needed and can be written."""
        out = {}
        for row in pathlib.Path("/proc/self/cgroup").read_text().splitlines():
            _, controllers, path = row.split(":", 2)
            for name in controllers.split(","):
                folder = pathlib.Path("/sys/fs/cgroup") / name / path.lstrip("/")
                if name in cls.LIMITS and all((folder / file).exists() for file in ("cgroup.procs", "tasks")) \
                        and os.access(folder, os.W_OK):
                    out[name] = folder
        return out

    @classmethod
    def works(cls) -> bool:
        return os.geteuid() == 0 and set(cls.parents()) == set(cls.LIMITS)

    def wrap(self, command: list[str]) -> list[str]:
        name = f"modbench-{os.getpid()}-{time.time_ns()}"
        for controller, parent in self.parents().items():
            self.sweep(parent)
            group = parent / name
            group.mkdir()
            self.groups.append(group)
            for file, value in self.LIMITS[controller]:
                try:
                    (group / file).write_text(str(value))
                except OSError as e:
                    # The kernel refuses a quota above that of the parent, which then holds for this group too.
                    if (file, e.errno) != ("cpu.cfs_quota_us", errno.EINVAL):
                        raise
        # The shell joins the groups and then becomes the command, so everything that it starts is inside.
        join = " && ".join(f"echo $$ > {shlex.quote(str(group / 'cgroup.procs'))}" for group in self.groups)
        return ["sh", "-c", f'{join} && exec "$@"', "sh", *command]

    @staticmethod
    def sweep(parent: pathlib.Path) -> None:
        """Remove the groups of MCP servers that were killed during a call. Only empty ones can be removed."""
        for group in parent.glob("modbench-*-*"):
            if not pathlib.Path("/proc", group.name.split("-")[1]).exists():
                try:
                    group.rmdir()
                except OSError:
                    pass

    def clean(self) -> None:
        """End what is left and remove the groups. A group can only be removed when its last process is gone."""
        deadline = time.time() + 10
        while self.groups:
            group = self.groups[-1]
            for pid in (group / "cgroup.procs").read_text().split():
                try:
                    os.kill(int(pid), signal.SIGKILL)
                except ProcessLookupError:
                    pass
            try:
                group.rmdir()
                self.groups.pop()
            except OSError:
                if time.time() > deadline:
                    raise
                time.sleep(0.02)


def limiter() -> type:
    """What can hold the limits here. Without any the sandbox does not run."""
    for kind in (Systemd, Cgroups):
        if kind.works():
            return kind
    raise SystemExit("the sandbox cannot limit memory here: no systemd user session, and no writable cgroups for root")


def system_python() -> str:
    """The real file of the system's Python. /usr/bin/python3 can be a link through /etc, which the sandbox does not have."""
    path = os.path.realpath("/usr/bin/python3")
    if not path.startswith("/usr/"):
        raise SystemExit(f"the sandbox needs a Python in /usr, not {path}")
    return path


def package_folder(name: str) -> pathlib.Path:
    """Where harness/fetch_packages.py unpacks a package of packages.json for this Python."""
    here = pathlib.Path(__file__).resolve().parent
    version = json.loads((here / "packages.json").read_text(encoding="utf-8"))[name]["version"]
    return here / "packages" / f"{name}-{version}-{pathlib.Path(system_python()).name}"


class Box:
    def __init__(self, workspace, public, socket, code_file, packages=()):
        self.limiter, self.python = limiter(), system_python()
        self.packages = {name: package_folder(name) for name in packages}
        if missing := [name for name, folder in self.packages.items() if not folder.exists()]:
            raise SystemExit(f"missing for the sandbox: {', '.join(missing)}; python3 harness/fetch_packages.py {' '.join(missing)}")
        self.workspace = pathlib.Path(workspace).resolve(strict=True)
        self.public = pathlib.Path(public).resolve(strict=True)
        self.socket = pathlib.Path(socket)
        self.code_file = pathlib.Path(code_file)

    def command(self, seconds):
        # From the outside in, after the limits for all processes together: death together with the caller, the time limit,
        # the sandbox, and the limits per process. The process limit counts only this sandbox's user namespace.
        return [
            "setpriv", "--pdeathsig", "KILL",
            "timeout", "--signal=KILL", str(seconds),
            "bwrap", "--unshare-all", "--unshare-user", "--disable-userns", "--die-with-parent", "--new-session",
            "--cap-drop", "ALL",  # started by root, bwrap would keep them
            "--hostname", "sandbox", "--clearenv",
            "--setenv", "PATH", "/usr/bin", "--setenv", "HOME", "/work", "--setenv", "LANG", "C.UTF-8",
            "--setenv", "PYTHONUNBUFFERED", "1", "--setenv", "PYTHONPATH", ":".join(["/work", "/game/sdk", *(f"/opt/{name}" for name in self.packages)]),
            *(("--setenv", "OPENBLAS_NUM_THREADS", str(THREADS), "--setenv", "OMP_NUM_THREADS", str(THREADS)) if self.packages else ()),
            "--setenv", "MODBENCH_SOCKET", "/run/game.sock",
            "--ro-bind", "/usr", "/usr",
            "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
            # No /proc: its mount table would show host paths.
            "--dev", "/dev", "--size", str(TMP_SIZE), "--tmpfs", "/dev/shm", "--remount-ro", "/dev",
            "--size", str(TMP_SIZE), "--tmpfs", "/tmp",
            "--ro-bind", str(self.public), "/game",
            "--ro-bind", str(self.code_file), "/run/code.py",
            "--ro-bind", str(self.socket), "/run/game.sock",
            *(part for name, folder in self.packages.items() for part in ("--ro-bind", str(folder), f"/opt/{name}")),
            "--bind", str(self.workspace), "/work",
            "--remount-ro", "/", "--chdir", "/work",
            "prlimit", f"--nproc={PROCESSES}", f"--as={MEMORY}", f"--fsize={FILE_SIZE}", "--nofile=256", "--core=0",
            self.python, "/run/code.py",
        ]

    def run(self, code, seconds):
        """Run code and return its output with a last line that says how it ended."""
        self.code_file.write_text(code, encoding="utf-8")
        size_limit = max(WORKSPACE_SIZE, self.usage()[0] + 1024 * 1024)
        file_limit = max(WORKSPACE_FILES, self.usage()[1] + 10)
        limits = self.limiter()
        try:
            return self._run(limits.wrap(self.command(seconds)), seconds, size_limit, file_limit)
        finally:
            limits.clean()

    def _run(self, command, seconds, size_limit, file_limit):
        t0 = time.time()
        proc = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, start_new_session=True)
        head, tail, total, too_big, next_check = b"", b"", 0, False, t0 + 2
        half = OUTPUT // 2
        with proc.stdout as pipe:
            while True:
                if select.select([pipe], [], [], 1)[0]:
                    chunk = os.read(pipe.fileno(), 65536)
                    if not chunk:
                        break
                    total += len(chunk)
                    take = max(0, half - len(head))
                    head, tail = head + chunk[:take], (tail + chunk[take:])[-half:]
                if time.time() > next_check and not too_big:
                    size, files = self.usage()
                    too_big = size > size_limit or files > file_limit
                    if too_big:
                        proc.kill()  # the sandbox dies with its parent
                    next_check = time.time() + 2
        code = proc.wait()
        text = head.decode("utf-8", "replace")
        if total > len(head) + len(tail):
            text += f"\n[... {total - len(head) - len(tail)} bytes of output left out ...]\n"
        text += tail.decode("utf-8", "replace")
        took = time.time() - t0
        if too_big:
            end = f"stopped: /work is over its limit of {WORKSPACE_SIZE >> 20} MB or {WORKSPACE_FILES} files"
        elif code in (-9, 124, 137) and took >= seconds - 0.5:  # 124 from the `timeout` of Ubuntu 26.04
            end = f"stopped: time limit of {seconds} s"
        elif code in (-9, 137):
            end = "stopped: killed, probably the memory limit"
        else:
            end = f"exit code {code}"
        return f"{text.rstrip()}\n[{end}, {took:.1f} s]".lstrip("\n"), code == 0

    def usage(self):
        """(bytes on disk, number of entries) of the workspace. Does not follow links."""
        size = files = 0
        for folder, dirs, names in os.walk(self.workspace):
            for name in dirs + names:
                files += 1
                try:
                    size += os.lstat(os.path.join(folder, name)).st_blocks * 512
                except OSError:
                    pass
        return size, files

    # --- File tools. No sandbox process is alive while they run, so nothing can swap a path under them. ------

    def resolve(self, path, reading=False):
        """The host path of a workspace path. Links are followed first, then the result must be inside."""
        if "\0" in path:
            raise Refused("bad path")
        if reading and path.startswith("/game/"):
            full = (self.public / path[len("/game/"):].lstrip("/")).resolve()
            if self.public not in full.parents:
                raise Refused("the path is outside /game")
            return full
        relative = path[len("/work"):] if path == "/work" or path.startswith("/work/") else path
        try:
            # A leading slash would replace the workspace here, and then fails the check below.
            full = (self.workspace / relative.lstrip("/") if relative != path else self.workspace / path).resolve()
        except (OSError, RuntimeError):
            raise Refused("bad path") from None
        if full != self.workspace and self.workspace not in full.parents:
            raise Refused("the path is outside /work")
        return full

    def read(self, path, offset=0, limit=500):
        full = self.resolve(path, reading=True)
        try:
            fd = os.open(full, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except OSError as e:
            raise Refused(f"cannot read: {e.strerror}") from None
        with os.fdopen(fd, "rb") as f:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode):
                raise Refused("not a regular file")
            if info.st_size > READ_SIZE:
                raise Refused(f"the file has {info.st_size} bytes, read it in parts with python()")
            lines = f.read(READ_SIZE).decode("utf-8", "replace").splitlines(keepends=True)
        text = "".join(lines[offset:offset + limit])
        note = f"[lines {offset} to {min(offset + limit, len(lines))} of {len(lines)}]"
        if len(text) > OUTPUT:
            text, note = text[:OUTPUT], note[:-1] + f", cut after {OUTPUT} characters]"
        return f"{text.rstrip()}\n{note}"

    def write(self, path, content):
        full = self.resolve(path)
        data = content.encode("utf-8", "replace")
        size, files = self.usage()
        if size + len(data) > WORKSPACE_SIZE or files >= WORKSPACE_FILES:
            raise Refused("/work is full")
        try:
            full.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(full, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o644)
        except OSError as e:
            raise Refused(f"cannot write: {e.strerror}") from None
        with os.fdopen(fd, "wb") as f:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise Refused("not a regular file")
            f.truncate(0)
            f.write(data)
        return f"wrote {len(data)} bytes"

    def list(self):
        rows = []
        for folder, dirs, names in os.walk(self.workspace):
            dirs[:] = sorted(d for d in dirs if d != "__pycache__")
            for name in sorted(names):
                full = os.path.join(folder, name)
                info = os.lstat(full)
                kind = "" if stat.S_ISREG(info.st_mode) else "  (not a regular file)"
                rows.append(f"{os.path.relpath(full, self.workspace)}  {info.st_size} bytes{kind}")
                if len(rows) >= 500:
                    return "\n".join(rows + ["[more files left out]"])
        return "\n".join(rows) or "(empty)"
