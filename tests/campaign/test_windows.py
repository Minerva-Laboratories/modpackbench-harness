"""Windows in films: when they are open and how long they are shown. No game needed."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "harness"))
from windows import cut, hold, spans  # noqa: E402


def verb(name, ms, ticks=1):
    return {"verb": name, "ms": ms, "tick": 0, "end_tick": ticks}


class Spans(unittest.TestCase):
    def test_a_window_ends_when_he_closes_it(self):
        verbs = [verb("right_click", 800, 4), verb("transfer", 1000), verb("close", 1050), verb("move", 3000, 20)]
        self.assertEqual(spans([1000], verbs), [[1000, 1050, "block", 1]])

    def test_the_click_that_opens_a_window_does_not_end_it(self):
        verbs = [verb("right_click", 7400, 4), verb("transfer", 7600), verb("transfer", 7650), verb("close", 8050), verb("transfer", 8050)]
        self.assertEqual(spans([7400], verbs), [[7400, 8050, "block", 2], [8050, 8100, "own", 1]])

    def test_a_window_ends_when_the_next_one_opens(self):
        self.assertEqual([s[:2] for s in spans([1000, 2000], [verb("inventory", 5000)])], [[1000, 2000], [2000, 5050]])

    def test_things_moved_without_a_window_show_his_inventory(self):
        verbs = [verb("click_slot", 1000), verb("click_slot", 1100), verb("click_slot", 9000)]
        self.assertEqual(spans([], verbs), [[1000, 1150, "own", 2], [9000, 9050, "own", 1]])


class Hold(unittest.TestCase):
    def test_a_short_window_gets_time_and_the_rest_keeps_its_speed(self):
        self.assertEqual(hold([[0, 0], [10000, 10000]], [[1000, 1050, "block", 1]]), [[0, 0], [1000, 1000], [2200, 1050], [11150, 10000]])

    def test_a_long_window_is_not_changed(self):
        self.assertEqual(hold([[0, 0], [10000, 10000]], [[1000, 9000, "block", 1]])[-1], [10000, 10000])

    def test_a_window_open_at_the_start(self):
        self.assertEqual(hold([[0, 1000], [1000, 2000]], [[500, 1500, "block", 0]])[-1], [1000, 2000])

    def test_cut(self):
        self.assertEqual(cut([[0, 0], [1000, 1000], [3000, 41000]], 2000), [[0, 0], [1000, 1000], [2000, 21000]])
        self.assertEqual(cut([[0, 0], [1000, 1000]], 2000), [[0, 0], [1000, 1000]])


if __name__ == "__main__":
    unittest.main()
