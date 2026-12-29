"""The API cost of a run: python3 tests/campaign/test_cost.py"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "harness"))
from cost import cost, cost_at, cost_parts, hour_share  # noqa: E402

MILLION = {"input": 10**6, "cache_write": 10**6, "cache_read": 10**6, "output": 10**6}


def said(short, long):
    return {"type": "assistant", "message": {"usage": {"cache_creation": {
        "ephemeral_5m_input_tokens": short, "ephemeral_1h_input_tokens": long}}}}


class Cost(unittest.TestCase):
    def test_a_million_of_each(self):
        self.assertAlmostEqual(cost("claude-opus-5-6", MILLION, 1), 4 + 8 + 0.2 + 20)
        self.assertAlmostEqual(cost("claude-opus-5-6", MILLION, 0), 4 + 5 + 0.2 + 20)
        self.assertAlmostEqual(cost_parts("claude-opus-5-6", MILLION, 0.25)["cache_write_1h"], 2)

    def test_unknown_is_not_zero(self):
        self.assertIsNone(cost("some-model", MILLION, 1))
        self.assertIsNone(cost("claude-opus-5-6", MILLION, None))

    def test_share_of_the_hour_cache(self):
        self.assertEqual(hour_share([said(100, 300), {"type": "user"}]), 0.75)
        self.assertIsNone(hour_share([{"type": "assistant", "message": {}}]))

    def test_cost_between_two_notes(self):
        points = [(100, 1.0), (300, 5.0)]
        self.assertEqual([cost_at(n, points) for n in (50, 100, 200, 300, 400)], [0.5, 1.0, 3.0, 5.0, 5.0])


if __name__ == "__main__":
    unittest.main()
