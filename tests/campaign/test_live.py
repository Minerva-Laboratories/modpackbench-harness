"""The addresses of the live page: python3 tests/campaign/test_live.py"""
import contextlib
import io
import pathlib
import sys
import tempfile
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "harness"))
import live  # noqa: E402
from gate import Gate  # noqa: E402


class Page:
    """Instead of films.Films."""
    def answer(self, name, asked=None, query=""):
        if name == "bad":
            raise ValueError("a file that is only half there")
        return (200, query.encode() or b"the page", "text/html", {}) if name == "" else None


def get(server, path):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{server.server_address[1]}{path}", timeout=5) as answer:
            return answer.status, answer.read()
    except urllib.error.HTTPError as e:
        with e:
            return e.code, e.read()


class Addresses(unittest.TestCase):
    def serve(self, *arguments, **more):
        server = live.serve("127.0.0.1", 0, live.handler(None, *arguments, **more))
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def test_the_link_is_enough(self):
        server = self.serve("guests", films=Page())
        self.assertEqual(get(server, "/guests/"), (200, b"the page"))

    def test_what_follows_the_path_and_a_part_that_fails(self):
        server = self.serve("guests", films=Page())
        self.assertEqual(get(server, "/guests/?me=abc"), (200, b"me=abc"))
        with contextlib.redirect_stdout(io.StringIO()) as told:
            self.assertEqual(get(server, "/guests/bad")[0], 503)
        self.assertNotIn("guests", told.getvalue())  # the path is a secret
        self.assertEqual(get(server, "/guests/3d/view-" + 5000 * "9" + ".html")[0], 404)

    def test_nothing_without_the_link(self):
        server = self.serve("guests", films=Page())
        for path in ("/", "/mine/", "/guest/", "/favicon.ico"):
            self.assertEqual(get(server, path)[0], 404, path)

    def test_the_password_is_an_option(self):
        server = self.serve("guests", Gate("word", "/guests/"), films=Page())
        code, page = get(server, "/guests/")
        self.assertEqual(code, 200)
        self.assertNotIn(b"the page", page)
        self.assertEqual(get(server, "/guests/now")[0], 403)

    def test_key(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "key"
            first = live.key_from(path)
            self.assertGreaterEqual(len(first), 24)
            self.assertEqual((live.key_from(path), path.stat().st_mode & 0o777), (first, 0o600))
            second = live.key_from(path, new=True)
            self.assertNotEqual(first, second)
            self.assertEqual(live.key_from(path), second)


if __name__ == "__main__":
    unittest.main()
