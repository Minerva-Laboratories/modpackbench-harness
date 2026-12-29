"""The installed Chrome without a window, driven through a pipe. It ends when the pipe closes, also if this program dies."""
import base64
import json
import os
import pathlib
import select
import shutil
import subprocess
import tempfile
import time


class Chrome:
    def __init__(self, page, width=1280, height=720, phone=False, folder=None):
        browser = next((p for n in ("google-chrome", "chromium", "chromium-browser") if (p := shutil.which(n))), None)
        if not browser:
            raise SystemExit("needs an installed Chrome or Chromium")
        profile = tempfile.mkdtemp(prefix="viewer-chrome-", dir=folder)
        there, self.out = os.pipe()
        self.into, back = os.pipe()

        def ends():  # the browser reads commands from 3 and answers on 4
            a, b = os.dup(there), os.dup(back)
            os.dup2(a, 3)
            os.dup2(b, 4)

        self.process = subprocess.Popen(
            [browser, "--headless=new", "--remote-debugging-pipe", f"--user-data-dir={profile}", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
             "--hide-scrollbars", "--no-first-run", "--disable-background-networking", f"--window-size={width},{height}", "about:blank"],
            preexec_fn=ends, close_fds=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.close(there)
        os.close(back)
        self.number, self.rest, self.session, self.events = 0, b"", None, []
        target = next(t for t in self.call("Target.getTargets")["targetInfos"] if t["type"] == "page")
        self.session = self.call("Target.attachToTarget", targetId=target["targetId"], flatten=True)["sessionId"]
        self.call("Runtime.enable")
        self.call("Page.enable")
        self.call("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=2 if phone else 1, mobile=phone)
        self.call("Page.navigate", url=pathlib.Path(page).resolve().as_uri())

    def call(self, method, timeout=120, **params):
        self.number += 1
        message = {"id": self.number, "method": method, "params": params}
        if self.session:
            message["sessionId"] = self.session
        os.write(self.out, json.dumps(message).encode() + b"\0")
        end = time.time() + timeout
        while True:
            while b"\0" in self.rest:
                one, _, self.rest = self.rest.partition(b"\0")
                answer = json.loads(one)
                if answer.get("id") == self.number:
                    if "error" in answer:
                        raise RuntimeError(f"{method}: {answer['error']}")
                    return answer["result"]
                if answer.get("method") in ("Runtime.exceptionThrown", "Runtime.consoleAPICalled"):
                    self.events.append(answer["params"])
            if not select.select([self.into], [], [], max(0, end - time.time()))[0]:
                raise TimeoutError(method)
            data = os.read(self.into, 1 << 20)
            if not data:
                raise RuntimeError("the browser ended")
            self.rest += data

    def run(self, script, timeout=120):
        """The value of a JavaScript expression in the page; waits for promises."""
        answer = self.call("Runtime.evaluate", timeout, expression=script, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in answer:
            d = answer["exceptionDetails"]
            raise RuntimeError(d.get("exception", {}).get("description") or d["text"])
        return answer["result"].get("value")

    def wait(self, seconds=60):
        """Until the page shows the game."""
        end = time.time() + seconds
        while not self.run("window.viewer && document.getElementById('notice').textContent === '' && viewer.total > 0"):
            if time.time() > end:
                raise TimeoutError(self.run("document.getElementById('notice').textContent"))
            time.sleep(0.1)

    def picture(self, kind="png"):
        return base64.b64decode(self.call("Page.captureScreenshot", format=kind, **({"quality": 90} if kind == "jpeg" else {}))["data"])

    def close(self):
        try:
            self.session = None
            self.call("Browser.close", 10)
        except (OSError, RuntimeError, TimeoutError):
            pass
        os.close(self.out)
        os.close(self.into)
        self.process.wait(20)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
