"""Offline controls for the simulation and lag-veto protocol."""
import unittest

import numpy as np

import vocal_echo_audit as va


class EchoStudy(unittest.TestCase):
    def test_replay_seed_and_disjoint_holdout(self):
        self.assertLess(max(va.DEV), va.HOLDOUT)
        shapes = list(va.profiles(False).values())
        one = list(va.cases(31021, shapes))
        two = list(va.cases(31021, shapes))
        self.assertEqual(len(one), 36)
        self.assertEqual(len({x[0] for x in one}), len(one))
        for (name, y, truth, lag), (other, z, ref, delay) in zip(one, two):
            self.assertEqual(name, other)
            self.assertEqual(lag, delay)
            np.testing.assert_array_equal(y, z)
            np.testing.assert_array_equal(truth, ref)
            self.assertEqual(y.shape, (va.N,))
            self.assertTrue(np.isfinite(y).all())
            self.assertEqual(truth is not None, name.startswith("dual"))

    def test_noisy_conditions_share_noise_and_preserve_snr(self):
        shapes = list(va.profiles(False).values())
        a = {k: y for k, y, _, _ in va.cases(2000, shapes)}
        residuals = []
        for key, base in (("single", "single"), ("dual_echo", "dual_echo_shared")):
            for snr in (18, 9, 0):
                dry = va.unit(a[base])
                extra = a[f"{key}_colored_{snr}db"]-dry
                observed = 20*np.log10(np.linalg.norm(dry)/np.linalg.norm(extra))
                self.assertAlmostEqual(observed, snr, 6)
                residuals.append(va.unit(extra))
        for other in residuals[1:]:
            np.testing.assert_allclose(residuals[0], other, atol=1e-12)

    def test_lag_picker_and_inverse_for_broadband(self):
        y = np.random.default_rng(34).normal(size=va.N)
        for delay in (va.FIRST, 3888, va.LAST):
            for gain in (.65, -.51):
                echoed = va.reflect(y, delay, gain)
                for lag, strength in va.lags(echoed):
                    self.assertEqual(lag, delay)
                    self.assertEqual(np.sign(gain), np.sign(strength))
                cleaned = va.inverse(echoed, delay)
                self.assertLess(np.linalg.norm(cleaned-y)/np.linalg.norm(echoed-y), .1)

    def test_invalid_delay_or_silence(self):
        with self.assertRaises(ValueError):
            va.lags(np.zeros(va.N))
        with self.assertRaises(ValueError):
            va.color_shape(np.zeros(va.N))
        with self.assertRaises(ValueError):
            va.unit(np.zeros(200))
        for func, args in ((va.reflect, (1.,)), (va.inverse, ())):
            for delay in (0, -1, va.N):
                with self.assertRaises(ValueError):
                    func(np.ones(va.N), delay, *args)

    def test_survival_needs_same_time_and_pitches(self):
        def mark(start, pitches):
            return dict(start_s=start, frames=8, trace_hz=[pitches]*8)
        event = mark(.4, [100, 300])
        self.assertTrue(va.survives(event, [mark(.48, [101, 302])]))
        self.assertFalse(va.survives(event, [mark(.50, [100, 300])]))
        self.assertFalse(va.survives(event, [mark(.40, [100, 350])]))
        self.assertFalse(va.survives(event, []))

    def test_change_counts_and_intervals(self):
        # One saved detection, one removed detection, and one miss.
        data = [[1, 1, 1, 1, 1, 0, 1], [1, 0, 1, 0, 1, 0, 0], [0]*7]
        result = va.summarize({"dual": data})["dual"]
        self.assertEqual((result["raw"], result["veto"], result["rescue"]), (2, 0, 1))
        self.assertEqual(result["rescue_removed"], 1)
        self.assertEqual(result["veto_removed"], 2)
        self.assertTrue(result["dual"])
        self.assertEqual(va.wilson(0, 100), [0., .036993])
        self.assertEqual(va.wilson(100, 100), [.963007, 1.])
        self.assertIsNone(va.wilson(0, 0))
        with self.assertRaises(ValueError):
            va.summarize({"dual": [[0, 0, 1, 1, 0, 0, 1]]})

    def test_no_veto_when_no_echo_test(self):
        shapes = list(va.profiles(False).values())
        _, y, truth, lag = next(c for c in va.cases(1991, shapes) if c[0] == "dual")
        result = va.trial(y, truth, lag, dict(index=0, threshold=2.))
        self.assertEqual(result[0], 0)
        self.assertEqual(result[2], result[3])
        self.assertEqual(result[4], result[5])
        self.assertEqual(result[4], result[6])


if __name__ == "__main__":
    unittest.main()
