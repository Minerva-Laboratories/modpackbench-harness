"""A password in front of the live page, and the cleaning of what guests may see. Used by the live page with --public.

The password is made here and kept in a file outside the repository. The cookie is derived from it, so a new password shuts out
everybody who came in with the old one, and a restart of the page shuts out nobody.
"""
import hashlib
import hmac
import http.cookies
import json
import re
import secrets
import threading
import time
import urllib.parse

LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"  # without the ones that look alike
FAILURES = 20  # wrong passwords in a minute, from everybody together, before the page stops looking at them
EMAIL = re.compile(r"[\w.+-]+@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}")
HOME = re.compile(r"/home/[^/\s\"']+")
UUID = re.compile(r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}")  # of a player: some items carry it in their tags
LIKE_UUID = re.compile(rb"[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-")
LOGIN = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex"><title>ModpackBench live</title><style>
:root { color-scheme: dark; }
body { margin: 0; min-height: 100dvh; display: grid; place-items: center; background: #1b1d21; color: #e9e7e2; font: 17px/1.5 system-ui, sans-serif; }
form { width: min(380px, 100vw - 40px); }
h1 { font-size: 26px; margin: 0 0 6px; }
p { margin: 0 0 20px; color: #a5abb4; }
label { display: block; margin-bottom: 6px; }
input, button { box-sizing: border-box; width: 100%; font: inherit; padding: 12px; border-radius: 6px; border: 1px solid #4a4f57; background: #25282d; color: inherit; }
button { margin-top: 12px; border: 0; background: #6fce94; color: #14241a; font-weight: 600; }
.wrong { color: #f0a08c; }
</style></head><body><form method="post"><h1>ModpackBench live</h1>
<p>A language model plays a modded Minecraft pack by writing programs.</p><!--WRONG-->
<label for="password">Password</label><input id="password" name="password" type="password" autocomplete="current-password" autofocus required>
<button>Watch</button></form></body></html>"""


def password_from(path):
    """The password in the file; a new one if there is no file."""
    if not path.exists():
        path.touch(mode=0o600)
        path.write_text("-".join("".join(secrets.choice(LETTERS) for _ in range(5)) for _ in range(4)))
    return path.read_text().strip()


def clean(value):
    """The same JSON value without email addresses, the name of the user's home folder and the number of the player's account."""
    if isinstance(value, str):
        return UUID.sub("[id]", HOME.sub("/home/user", EMAIL.sub("[email]", value)))
    if isinstance(value, list):
        return [clean(x) for x in value]
    if isinstance(value, dict):
        return {clean(k): clean(v) for k, v in value.items()}
    return value


def clean_line(line):
    """One JSON line (bytes). Most lines have nothing to clean and are not read. An "@" or "/" can also be written as \\u...."""
    if b"@" in line or b"home" in line or b"\\u00" in line or LIKE_UUID.search(line):
        return json.dumps(clean(json.loads(line)), separators=(",", ":")).encode()
    return line


class Gate:
    def __init__(self, password, path):
        self.password, self.path = password, path
        self.cookie = hmac.new(password.encode(), b"live page", hashlib.sha256).hexdigest()
        self.failures, self.lock = [], threading.Lock()

    def open_for(self, headers):
        try:
            given = http.cookies.SimpleCookie(headers.get("Cookie") or "").get("live")
        except http.cookies.CookieError:
            return False
        return bool(given) and hmac.compare_digest(given.value.encode(), self.cookie.encode())

    def login(self, body):
        """The answer to a posted form: status, page, other headers."""
        with self.lock:
            self.failures = [t for t in self.failures if t > time.time() - 60]
            if len(self.failures) >= FAILURES:
                return 429, self.page("Too many wrong passwords. Wait a minute."), {}
            given = urllib.parse.parse_qs(body.decode("utf-8", "replace")).get("password", [""])[0].strip()
            if not hmac.compare_digest(given.encode(), self.password.encode()):
                self.failures.append(time.time())
                return 403, self.page("That is not the password."), {}
        return 303, b"", {"Location": self.path, "Set-Cookie":
                          f"live={self.cookie}; Path={self.path}; Max-Age=2592000; HttpOnly; Secure; SameSite=Lax"}

    @staticmethod
    def page(wrong=""):
        return LOGIN.replace("<!--WRONG-->", f'<p class="wrong" role="alert">{wrong}</p>' if wrong else "").encode()
