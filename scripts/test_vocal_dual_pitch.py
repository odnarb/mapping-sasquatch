"""Independent checks of the dual-series screen. No media required."""
import json
import unittest

import numpy as np

import vocal_dual_pitch as dp


def moving(length=10):
    return np.column_stack((np.linspace(130, 145, length),
                            np.linspace(255, 240, length), np.ones(length)))


class DualPitch(unittest.TestCase):
    def test_silent_or_invalid(self):
        for bad in (np.zeros(1000), np.zeros((5000, 2)), np.full(5000, np.nan)):
            with self.assertRaises(ValueError):
                dp.estimate(bad)
        report = dp.screen(np.zeros(2*dp.SR))
        self.assertEqual(report["paired"], 0)
        self.assertEqual(report["runs"], 0)
        json.dumps(report, allow_nan=False)

    def test_harmonic_subsets_have_common_grid(self):
        # Six disjoint lines have apparent bases at 120 and 180 Hz but
        # all lie on a single 60 Hz grid, including the missing fundamental.
        freq = np.array([120, 240, 480, 180, 540, 900], float)
        self.assertIsNone(dp.pair(freq, np.ones(6)))
        self.assertIsNone(dp.pair(freq[:5], np.ones(5)))
        independent = np.array([125, 250, 375, 215, 430, 645], float)
        self.assertEqual(dp.pair(independent, np.ones(6))[:2], (125, 215))

    def test_motion_and_duration(self):
        self.assertEqual(len(dp.runs(moving(dp.MIN_FRAMES))), 1)
        self.assertFalse(dp.runs(moving(dp.MIN_FRAMES-1)))
        x = moving()
        x[4] = 0
        self.assertFalse(dp.runs(x))
        x = moving()
        x[:, 1] = 1.71*x[:, 0]
        self.assertFalse(dp.runs(x))
        x[:, 1] = 240.
        self.assertFalse(dp.runs(x))

    def test_full_window_replay_and_channel(self):
        end = ((10-1)*dp.HOP+dp.WINDOW)/dp.SR
        first = dp.runs(moving(), [(end, end+1)])
        self.assertEqual(first[0]["end_s"], end)
        self.assertFalse(first[0]["replay"])
        second = dp.runs(moving(), [(end-.001, end+1)])
        self.assertTrue(second[0]["replay"])
        dp.matched_both(first, second)
        self.assertFalse(first[0]["other_matches"])
        dp.matched_both(first, dp.runs(moving()))
        self.assertTrue(first[0]["other_matches"])

    def test_localized_clean_pair_and_polarity(self):
        y, truth = next((y, f) for k, y, f in dp.synthetic(2030) if k == "dual_clean")
        clean = dp.screen(y, truth=truth)
        self.assertTrue(clean["localized"])
        self.assertGreater(clean["pair_hits"], 20)
        self.assertEqual(clean["paired"], dp.screen(-.25*y)["paired"])
        json.dumps(clean, allow_nan=False)

    def test_parallel_ratio_is_not_independent_motion(self):
        y = next(y for k, y, f in dp.synthetic(2030) if k == "parallel_lock")
        report = dp.screen(y)
        self.assertGreater(report["paired"], 20)
        self.assertEqual(report["runs"], 0)

    def test_delayed_copy_can_trigger_screen(self):
        echo = dp.delayed_source(2030, 300, .9)
        self.assertGreater(dp.screen(echo)["runs"], 0)
        self.assertEqual(dp.screen(dp.delayed_source(2030, 300, 0))["runs"], 0)

    def test_dry_check_comparison(self):
        t = np.arange(dp.SR)/dp.SR
        a = np.sin(2*np.pi*125*t)
        b = np.sin(2*np.pi*200*t)
        events = [dict(start_s=.2, frames=10, trace_hz=[[125, 200]]*10),
                  dict(start_s=.5, frames=10, trace_hz=[[125, 270]]*10)]
        result = dp.dry_check(a, b, events)
        self.assertEqual(result["moving_runs"], 0)
        self.assertEqual([e["agrees_with_dry_frames"] for e in events], [10, 0])

    def test_synthetic_single_source_traps(self):
        for name, y, truth in dp.synthetic(2030):
            if truth is None:
                with self.subTest(case=name):
                    self.assertEqual(dp.screen(y)["runs"], 0)


if __name__ == "__main__":
    unittest.main()
