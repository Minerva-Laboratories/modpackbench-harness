"""fetch_mods.py MANIFEST MODS_FOLDER: download the server mods of a CurseForge modpack through the API of CurseForge.

MANIFEST is the manifest.json of the pack. Mods that it marks as clientOnly are left out. Every file is checked against the SHA-1 of CurseForge.
The authors of some mods do not allow downloads through the API. Those are listed with their page and have to be fetched by hand in a browser.
The API key comes from CFAPIKEY. Never commit the downloaded files.
"""
from __future__ import annotations

import concurrent.futures
import hashlib
import json
import os
import pathlib
import sys
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.curseforge.com/v1"
SHA1 = 1  # in the API's list of hash algorithms
CHUNK = 50


def post(path: str, body: dict) -> list[dict]:
    headers = {"Content-Type": "application/json", "Accept": "application/json", "x-api-key": os.environ.get("CFAPIKEY", "from-the-network")}
    request = urllib.request.Request(API + path, json.dumps(body).encode(), headers)
    with urllib.request.urlopen(request, timeout=60) as reply:
        return json.load(reply)["data"]


def details(path: str, key: str, ids: list[int]) -> dict[int, dict]:
    return {x["id"]: x for i in range(0, len(ids), CHUNK) for x in post(path, {key: ids[i:i + CHUNK]})}


def fetch(file: dict, folder: pathlib.Path) -> str | None:
    """Download one file unless it is there. Returns what went wrong."""
    target = folder / file["fileName"]
    wanted = next((h["value"] for h in file["hashes"] if h["algo"] == SHA1), None)
    if target.exists() and hashlib.sha1(target.read_bytes()).hexdigest() == wanted:
        return None
    url = urllib.parse.quote(file["downloadUrl"], safe=":/%")
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=120) as reply:
                data = reply.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            wrong = str(e)
            continue
        if wanted and hashlib.sha1(data).hexdigest() != wanted:
            wrong = "wrong checksum"
            continue
        target.write_bytes(data)
        return None
    return wrong


def main(manifest: pathlib.Path, folder: pathlib.Path) -> None:
    wanted = [f for f in json.loads(manifest.read_text(encoding="utf-8"))["files"] if not f.get("clientOnly")]
    files = details("/mods/files", "fileIds", [f["fileID"] for f in wanted])
    folder.mkdir(parents=True, exist_ok=True)
    by_hand = [f for f in wanted if not files.get(f["fileID"], {}).get("downloadUrl")]
    free = [files[f["fileID"]] for f in wanted if f not in by_hand]
    print(f"{len(wanted)} server mods, {sum(f['fileLength'] for f in free) / 1e6:.0f} MB, {len(by_hand)} by hand", flush=True)
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        wrong = {f["fileName"]: w for f, w in zip(free, pool.map(lambda f: fetch(f, folder), free)) if w}
    print(f"{len(free) - len(wrong)} downloaded")
    for name, why in wrong.items():
        print(f"FAILED {name}: {why}")
    if by_hand:
        mods = details("/mods", "modIds", [f["projectID"] for f in by_hand])
        for f in by_hand:
            mod, name = mods.get(f["projectID"], {}), files.get(f["fileID"], {}).get("fileName", "?")
            print(f"by hand: {name}  {mod.get('links', {}).get('websiteUrl', f['projectID'])}/files/{f['fileID']}")


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]))
