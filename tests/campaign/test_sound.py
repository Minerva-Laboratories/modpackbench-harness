"""The mix of a film's sounds: python3 tests/campaign/test_sound.py"""
import array
import pathlib
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "harness"))
import sound  # noqa: E402


def ffmpeg(*args):
    return subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *args], check=True, capture_output=True, timeout=20).stdout


class Sound(unittest.TestCase):
    def test_choice(self):
        self.assertEqual(sound.chosen([(1, "a", 0.2, 1), (1.01, "a", 0.5, 1), (1.01, "b", 0.1, 1), (2, "a", 0.3, 1)]),
                         [(1, "a", 0.5, 1), (1.01, "b", 0.1, 1), (2, "a", 0.3, 1)])
        many = [(i, "a", i / 1000, 1) for i in range(500)]
        self.assertEqual(sound.chosen(many), many[-sound.MOST:])

    def mixed(self, events, folder):
        """The loudness of every tenth of a second of a silent film of 3 s with these sounds."""
        film, out = folder / "film.mp4", folder / "out.new"
        ffmpeg("-f", "lavfi", "-i", "color=s=64x64:r=10:d=3", str(film))
        sound.add(events, folder, 3, [(film, out)])
        data = array.array("h", ffmpeg("-i", str(out), "-f", "s16le", "-ac", "1", "-ar", "8000", "-"))
        self.assertAlmostEqual(len(data) / 8000, 3, delta=0.1)
        return [max(map(abs, data[i:i + 800])) for i in range(0, 24000 - 800, 800)]

    def test_mix(self):
        with tempfile.TemporaryDirectory() as name:
            folder = pathlib.Path(name)
            ffmpeg("-f", "lavfi", "-i", "sine=f=440:d=0.3", "-c:a", "libvorbis", str(folder / "beep.ogg"))
            loud = self.mixed([(1.0, "beep.ogg", 1, 1), (2.0, "beep.ogg", 0.5, 2), (0.1, "missing.ogg", 1, 1)], folder)
            self.assertLess(max(loud[:9]), 100)
            self.assertGreater(loud[11], 1000)
            self.assertLess(max(loud[15:19]), 100)
            self.assertAlmostEqual(loud[20] / loud[11], 0.5, delta=0.15)
            self.assertLess(max(loud[23:]), 100)  # twice as high is half as long
            self.assertEqual(max(self.mixed([], folder)), 0)


if __name__ == "__main__":
    unittest.main()
