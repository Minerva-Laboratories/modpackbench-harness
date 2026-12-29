"""log.py PATTERN [LAST] [PACK]: search the latest.log of the camera of a pack, by default that of the first one.

Lines that can hold the login are never shown, long ones are cut.
"""
import re
import sys

import client as camera

SECRET = re.compile(r"session|token|--uuid|eyJ|authorization", re.I)


def lines(pattern, last=60):
    found = [line[:400] for line in (camera.GAME / "logs/latest.log").read_text(errors="replace").splitlines()
             if re.search(pattern, line) and not SECRET.search(line)]
    return found[-last:]


if __name__ == "__main__":
    if len(sys.argv) > 3:
        camera.use(sys.argv[3])
    print("\n".join(lines(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 60)))
