"""The password and the cleaning of the public live page: python3 tests/campaign/test_gate.py"""
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "harness"))
import gate  # noqa: E402


class Password(unittest.TestCase):
    def setUp(self):
        self.gate = gate.Gate("right-one", "/key/")

    def test_right_password_opens(self):
        code, _, headers = self.gate.login(b"password=right-one")
        self.assertEqual((code, headers["Location"]), (303, "/key/"))
        for word in ("HttpOnly", "Secure", "SameSite=Lax", "Path=/key/"):
            self.assertIn(word, headers["Set-Cookie"])
        self.assertTrue(self.gate.open_for({"Cookie": "other=1; " + headers["Set-Cookie"].split(";")[0]}))

    def test_wrong_ones_do_not(self):
        for body in (b"", b"password=", b"password=wrong", b"\xff\xfe", b"password=%F0%9F%98%80"):
            code, page, headers = self.gate.login(body)
            self.assertEqual((code, headers), (403, {}))
            self.assertIn(b"not the password", page)
        for cookie in ({}, {"Cookie": "live="}, {"Cookie": "live=abc"}, {"Cookie": 'live="\\351"'}, {"Cookie": ";;="}):
            self.assertFalse(self.gate.open_for(cookie))

    def test_old_cookie_ends_with_the_password(self):
        self.assertFalse(gate.Gate("new-one", "/key/").open_for({"Cookie": f"live={self.gate.cookie}"}))

    def test_guessing_is_stopped(self):
        for _ in range(gate.FAILURES):
            self.gate.login(b"password=wrong")
        self.assertEqual(self.gate.login(b"password=right-one")[0], 429)

    def test_password_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "password"
            made = gate.password_from(path)
            self.assertRegex(made, r"^([a-z2-9]{5}-){3}[a-z2-9]{5}$")
            self.assertEqual((gate.password_from(path), path.stat().st_mode & 0o777), (made, 0o600))


class Clean(unittest.TestCase):
    def test_line(self):
        said = {"text": "mail\nsome.body+x@mail.example.com, /home/somebody/a.txt", "list": [1, None, "/home/somebody"], "n": 1.5}
        line = json.loads(gate.clean_line(json.dumps(said).encode()))
        self.assertEqual(line, {"text": "mail\n[email], /home/user/a.txt", "list": [1, None, "/home/user"], "n": 1.5})

    def test_hidden_at_sign(self):
        self.assertNotIn(b"mail.example", gate.clean_line(b'{"a":"x\\u0040mail.example.com"}'))

    def test_other_lines_stay(self):
        line = b'{"verb":"move","to":[1,2,3]}'
        self.assertIs(gate.clean_line(line), line)


if __name__ == "__main__":
    unittest.main()
