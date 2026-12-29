"""fetch_packages.py NAME ...: download Python packages for the sandbox of the model, such as numpy.

sandbox/packages.json has the version, the address on PyPI and the SHA-256 of each wheel, for the Python versions that we use. A wheel is only
unpacked when its checksum is right. It goes to sandbox/packages/, which git ignores. What is there already is kept.
"""
import hashlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import urllib.request
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sandbox"))
from box import package_folder, system_python  # noqa: E402


def fetch(name: str) -> pathlib.Path:
    folder = package_folder(name)
    if folder.exists():
        return folder
    package = json.loads((ROOT / "sandbox" / "packages.json").read_text(encoding="utf-8"))[name]
    python = subprocess.run([system_python(), "-I", "-c", "import sys; print('%d.%d' % sys.version_info[:2])"], check=True, capture_output=True, text=True).stdout.strip()
    if python not in package["wheels"]:
        raise SystemExit(f"sandbox/packages.json has no wheel of {name} for Python {python}, only for {', '.join(package['wheels'])}")
    wheel = package["wheels"][python]
    print(f"{name} {package['version']} for Python {python} from {wheel['url']}", flush=True)
    with urllib.request.urlopen(urllib.request.Request(wheel["url"], headers={"User-Agent": "modbench-setup"}), timeout=120) as reply:
        data = reply.read()
    if (got := hashlib.sha256(data).hexdigest()) != wheel["sha256"]:
        raise SystemExit(f"{name}: the checksum is {got} and not {wheel['sha256']}; nothing was unpacked")
    new = folder.with_name(f"{folder.name}.new")
    shutil.rmtree(new, ignore_errors=True)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        archive.extractall(new)  # never writes outside of the folder
    os.replace(new, folder)
    return folder


if __name__ == "__main__":
    for wanted in sys.argv[1:]:
        print(fetch(wanted))
