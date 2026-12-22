"""Invariant tests without audio files or fitted synthetic models."""
from collections import Counter
import unittest

import numpy as np

import vocal_digit_pairs as digits


class DigitPairsTests(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(4450)

    def test_all_roles_cover_all_pairs_and_donors_exclude_probe(self):
        expected = Counter((a, b) for a in range(10) for b in range(10) if a != b)
        for name in digits.SPEAKERS:
            rows = list(row for row in digits.trials() if row[0] == name)
            self.assertEqual(len(rows), 90)
            for speaker, donors, pairs, position in rows:
                self.assertEqual(len({speaker, *donors}), 4)
                self.assertIn(position, (3, 4, 5, 6))
                a, b = pairs[0]
                c, e = pairs[-1]
                self.assertEqual(len({a, b, c, e}), 4)
                self.assertEqual(pairs, ((a,b), (b,a), (c,b), (a,e), (c,e)))
            for j in range(5):
                self.assertEqual(Counter(row[2][j] for row in rows), expected)

    def test_pitch_preserved_for_steady_tone(self):
        for n in [1600, 2880, 4000, 8800]:
            x = np.sin(2*np.pi*np.arange(n)*200/digits.HZ)
            y = digits.token(x, "fixed")
            self.assertEqual(len(y), digits.SLOT)
            freq = np.fft.rfftfreq(len(y), 1/digits.vp.SR)
            self.assertAlmostEqual(freq[np.argmax(abs(np.fft.rfft(y)))], 200, delta=3.)
            native = digits.token(x, "native")
            self.assertEqual(len(native), 2*n+2*digits.GAP)
            self.assertTrue((native[:digits.GAP] == 0).all())
            self.assertTrue((native[-digits.GAP:] == 0).all())
        with self.assertRaises(ValueError):
            digits.stretch(np.zeros(160))
        with self.assertRaises(ValueError):
            digits.active(np.zeros(1600))

    def test_exact_duration_identity_and_upsampling(self):
        x = self.rng.normal(size=2880)
        np.testing.assert_allclose(digits.stretch(x), x, atol=1e-12)
        x = np.sin(2*np.pi*np.arange(2880)*2500/digits.HZ)
        y = digits.token(x, "native")
        spectrum = np.abs(np.fft.rfft(y))
        freqs = np.fft.rfftfreq(len(y), 1/digits.vp.SR)
        self.assertLess(spectrum[freqs > 4000].max(), spectrum.max()*.001)

    def test_identical_carrier_and_exact_token_reversal(self):
        tokens = {(i,s,d): digits.token(self.rng.normal(size=2880), "fixed")
                  for i in [0,9] for s in digits.SPEAKERS for d in range(10)}
        for i, trial in enumerate(digits.trials()):
            if i % 17:
                continue
            y, spans = digits.block(tokens, trial, i)
            np.testing.assert_array_equal(spans, 2*digits.SLOT)
            start = digits.bench.PREFIX+digits.vp.FRAME*digits.vp.STEP*trial[-1]
            end = start+2*digits.SLOT
            for row in y[4:]:
                np.testing.assert_array_equal(row[:start], y[3,:start])
                np.testing.assert_array_equal(row[end:], y[3,end:])
            np.testing.assert_array_equal(y[3, start:start+digits.SLOT], y[4, start+digits.SLOT:end])
            np.testing.assert_array_equal(y[3, start+digits.SLOT:end], y[4, start:start+digits.SLOT])

    def test_orderless_cost_ties_for_clean_fixed_slots(self):
        tokens = {(i,s,d): digits.token(self.rng.normal(size=2880), "fixed")
                  for i in [0,9] for s in digits.SPEAKERS for d in range(10)}
        trial = next(digits.trials())
        y, _ = digits.block(tokens, trial, 0)
        anchors = digits.bench.windows(digits.bench.normalize(y[:3, digits.bench.PREFIX:]))
        probes = digits.bench.windows(digits.bench.scenario(y[3:], "clean", 15))
        for name in ("rank", "broad_rank"):
            reference = anchors[name][:, 4]
            pair = probes[name][:2, trial[-1]]
            cost = digits.bench.unordered_distances(pair, reference)
            np.testing.assert_allclose(cost[0], cost[1], atol=1e-10)

    def test_fixed_and_native_summary_use_the_same_nine_start_scan_grid(self):
        pos = np.array([row[3] for row in digits.trials()])
        data = np.ones((len(pos), 5, len(digits.bench.STARTS)))
        data[np.arange(len(pos)), 0, pos] = .2
        result = digits.describe(data, .3, pos)
        self.assertEqual(result["hits"], len(pos))
        self.assertEqual(result["false"], 0)
        self.assertEqual(result["aligned"]["top"], len(pos))
        self.assertEqual(result["near_hits"], len(pos))


if __name__ == "__main__":
    unittest.main()
