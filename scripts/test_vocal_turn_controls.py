from pathlib import Path
import tempfile
import unittest

import numpy as np
import vocal_turn_controls as tc


class TurnControlTests(unittest.TestCase):
    fixture = [(1, 6, "A"), (5, 7, "B"), (6, 9, "C"), (10, 13, "B"), (16, 18, "A")]

    def test_input_time(self):
        self.assertEqual(tc.tick("02:11.5"), 1315)
        for t in ["00:01.23", "00:60.0", "01:-3.2"]:
            with self.assertRaises(ValueError):
                tc.tick(t)

    def test_loader(self):
        with tempfile.TemporaryDirectory() as directory:
            f = Path(directory) / "timing.csv"
            label = "Participant,Start,End,Duration\n"
            sample = "2.A.1,00:00.0,00:01.5,00:01.4\n"
            f.write_text(label+sample+"2.B.1,00:04.1,00:04.1,00:00.0\n")
            groups, checks = tc.read(f)
            self.assertEqual(groups, {2: [(0, 15, "A")]})
            self.assertEqual(checks, dict(rows=2, zero_span=1, duration_disagrees=1))
            for row in [sample, "2.A.2,00:02.7,00:02.6,00:00.1\n"]:
                f.write_text(label+sample+row)
                with self.assertRaises(ValueError):
                    tc.read(f)

    def test_linear_bounds(self):
        events = [(5, 17, "A"), (12, 15, "B"), (17, 18, "B"), (22, 24, "C"), (23, 25, "D")]
        found = tc.signed_counts(events)
        # Negative gaps are 12-17, 23-24 and 22-25. A speaker cannot answer itself.
        self.assertEqual(list(found), [3, 3, 1])

    def test_all_pair_lags_against_explicit_rotation(self):
        x = tc.tracks(self.fixture)
        n = x.shape[-1]
        i, j, table = tc.pair_lookup(x)
        for k, (a, b) in enumerate(zip(i, j)):
            for d in range(n):
                first, second = np.roll(x[a], d, axis=-1), x[b]
                def pairs(h):
                    return sum(np.dot(p[1], np.roll(q[0], -h)) for p, q in
                               ((first, second), (second, first)))
                post = sum(pairs(h) for h in range(1, 6))
                pre = sum(pairs(-h) for h in range(1, 6))
                close = sum(first[0] @ np.roll(second[0], h) for h in range(-5, 6))
                expected = np.array([post, pre, pairs(0), post-pre, close])/len(self.fixture)
                np.testing.assert_allclose(table[k, d], np.r_[expected, first[2] @ second[2]/n])

    def test_reproducibility_and_analytic_center(self):
        a = tc.summarize({1: self.fixture}, 99)
        self.assertEqual(a, tc.summarize({1: list(reversed(self.fixture))}, 99))
        self.assertAlmostEqual(a["all"]["expected_exact"][3], 0)
        self.assertEqual(a["all"]["n"], 1)
        self.assertNotIn("even", a)

    def test_no_speaker_or_clock(self):
        for events in [[(0, 20, "A")], [(0, 6, "A"), (2, 3, "B")]]:
            with self.assertRaises(ValueError):
                tc.tracks(events)
