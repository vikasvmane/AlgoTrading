import unittest

from backend.strategy import (
    calculate_reference_levels,
    detect_crossover,
    rolling_sma,
    wilder_atr,
)


class RollingSMATests(unittest.TestCase):
    def test_returns_aligned_values_and_warmup_nones(self):
        self.assertEqual(rolling_sma([1, 2, 3, 4], 3), [None, None, 2.0, 3.0])

    def test_period_one_matches_input(self):
        self.assertEqual(rolling_sma([2.5, 4], 1), [2.5, 4.0])

    def test_rejects_non_positive_period(self):
        with self.assertRaises(ValueError):
            rolling_sma([1, 2], 0)


class WilderATRTests(unittest.TestCase):
    def test_uses_true_range_and_wilder_smoothing(self):
        candles = [
            {"high": 12, "low": 10, "close": 11},
            {"high": 13, "low": 11, "close": 12},
            {"high": 17, "low": 15, "close": 16},
        ]
        self.assertEqual(wilder_atr(candles, 2), [None, 2.0, 3.5])

    def test_returns_none_until_initial_period_is_available(self):
        candles = [{"high": 2, "low": 1, "close": 1.5}]
        self.assertEqual(wilder_atr(candles, 2), [None])

    def test_rejects_non_positive_period(self):
        with self.assertRaises(ValueError):
            wilder_atr([], 0)


class CrossoverTests(unittest.TestCase):
    def test_detects_bullish_cross_from_equal_or_below(self):
        self.assertEqual(detect_crossover(10, 10, 11, 10), "Bullish")
        self.assertEqual(detect_crossover(9, 10, 11, 10), "Bullish")

    def test_detects_bearish_cross_from_equal_or_above(self):
        self.assertEqual(detect_crossover(10, 10, 9, 10), "Bearish")
        self.assertEqual(detect_crossover(11, 10, 9, 10), "Bearish")

    def test_no_cross_or_missing_input_has_no_signal(self):
        self.assertIsNone(detect_crossover(11, 10, 12, 10))
        self.assertIsNone(detect_crossover(None, 10, 11, 10))


class ReferenceLevelTests(unittest.TestCase):
    def test_bullish_stop_and_targets(self):
        result = calculate_reference_levels("Bullish", 100, 2)
        self.assertEqual(result, {
            "stop_price": 97.0,
            "targets": [103.0, 106.0],
            "risk_per_share": 3.0,
            "levels_available": True,
        })

    def test_bearish_levels_are_mirrored(self):
        result = calculate_reference_levels("Bearish", 100, 2)
        self.assertEqual(result["stop_price"], 103.0)
        self.assertEqual(result["targets"], [97.0, 94.0])

    def test_non_positive_level_prices_are_omitted(self):
        result = calculate_reference_levels("Bullish", 2, 2)
        self.assertFalse(result["levels_available"])
        self.assertIsNone(result["stop_price"])
        self.assertEqual(result["targets"], [None, None])

    def test_rejects_unknown_direction(self):
        with self.assertRaises(ValueError):
            calculate_reference_levels("Sideways", 100, 2)

    def test_rejects_non_positive_risk_configuration(self):
        with self.assertRaises(ValueError):
            calculate_reference_levels("Bullish", 100, 0)
        with self.assertRaises(ValueError):
            calculate_reference_levels("Bullish", 100, 2, stop_atr_multiple=0)
        with self.assertRaises(ValueError):
            calculate_reference_levels("Bullish", 100, 2, target_r_multiples=())



if __name__ == "__main__":
    unittest.main()
