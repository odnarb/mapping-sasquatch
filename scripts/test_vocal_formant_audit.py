"""Independent source-filter and abstention checks, no external recordings."""
import unittest

import numpy as np

import vocal_formant_audit as a


class FormantAudit(unittest.TestCase):
    def test_harmonics_match_independent_polynomial_transfer(self):
        formants = np.array(a.SHAPES["open"])
        y = a.synth(formants, a.BW, 150, 44)
        observed = np.abs(np.fft.rfft(y))
        freq = np.arange(150, 5301, 150)
        poles = np.exp((-np.array(a.BW) + 2j*formants)*np.pi/a.RATE)
        z = np.exp(2j*np.pi*freq/a.RATE)
        response = np.polyval(np.poly(np.r_[poles, poles.conj()]), z)
        expected = 1/(freq*np.abs(response))
        np.testing.assert_allclose(observed[freq]/observed[150], expected/expected[0],
                                   rtol=1e-9, atol=1e-11)
        observed[freq] = 0
        self.assertLess(observed.max(), 1e-8)
        checks = a.transfer_checks()
        self.assertEqual(len(checks["open"]["transfer_peaks_hz"]), 4)
        self.assertEqual(len(checks["close"]["transfer_peaks_hz"]), 3)
        self.assertTrue(all(c["max_pole_difference_hz"] < 1e-6 for c in checks.values()))

    def test_playback_moves_filtered_lines_without_refiltering(self):
        params = (a.SHAPES["uniform"], a.BW, 150, 13)
        dry = np.fft.rfft(a.synth(*params))
        freq = np.arange(150, 5301, 150)
        for name in ("slow", "fast"):
            shifted = np.fft.rfft(a.synth(*params, name))
            index = np.rint(freq*a.SPEEDS[name]).astype(int)
            np.testing.assert_allclose(shifted[index], dry[freq], atol=1e-9)
        with self.assertRaises(ValueError):
            a.synth(params[0], a.BW, 151, 13, "fast")

    def test_echo_and_external_noise_are_added_after_filter(self):
        params = (a.SHAPES["rounded"], a.BW, 250, 17)
        clean = a.synth(*params)
        echo = a.synth(*params, "echo")
        np.testing.assert_allclose(echo[211:], clean[211:] + .65*clean[123:-88] + .35*clean[:-211])
        noise = a.synth(*params, "noise12") - clean
        snr_db = 10*np.log10(np.mean(clean**2)/np.mean(noise**2))
        self.assertAlmostEqual(snr_db, 12.)

    def test_pitch_and_lpc_can_abstain(self):
        frame = np.zeros(960)
        self.assertIsNone(a.pitch(frame))
        self.assertTrue(all(x is None for x in a.lpc(frame).values()))
        self.assertAlmostEqual(a.pitch(np.sin(2*np.pi*150*np.arange(960)/a.RATE)), 150)
        with self.assertRaises(ValueError):
            a.lpc(frame[:8])
        with self.assertRaises(ValueError):
            a.lpc(frame + np.nan)

    def test_dense_pitch_and_order_stability_are_different_gates(self):
        base = np.array(a.SHAPES["uniform"])
        estimates = dict.fromkeys(a.ORDERS, base)
        common = dict(a.methods(estimates, 200))
        self.assertIs(common["both"], base)
        self.assertIsNone(dict(a.methods(estimates, 201))["both"])
        self.assertIsNone(dict(a.methods(estimates, None))["low_pitch"])
        estimates[14] = base + [51, 0, 0, 0]
        unstable = dict(a.methods(estimates, 100))
        self.assertIsNone(unstable["stable"])
        self.assertIs(unstable["low_pitch"], base)
        estimates[10] = None
        self.assertIsNone(dict(a.methods(estimates, 100))["both"])

    def test_conditional_accuracy_does_not_hide_misses_or_nulls(self):
        truth = np.array(a.SHAPES["uniform"])
        def row(est, target=truth, grid="main"):
            return dict(a.measure(est, target, 1., 150), grid=grid, measured_f0=150, f0=150, speed=1.)
        result = a.summarize([row(truth), row(truth + [51, 0, 0, 0]), row(None)])
        self.assertEqual(result["reported"], 2)
        self.assertEqual(result["correct_fraction"], 1/3)
        self.assertEqual(result["precision"], .5)
        self.assertEqual(result["coverage"], 2/3)
        null = a.summarize([row(truth, (), "no_poles")])
        self.assertIsNone(null["precision"])
        self.assertIsNone(null["correct_fraction"])
        self.assertEqual(null["reported"], 1)

    def test_uniform_spacing_and_paired_original_scale_bias(self):
        truth = np.array(a.SHAPES["uniform"])
        self.assertEqual(a.spacing(truth), 1000.)
        rows = []
        for condition in ("clean", "slow", "fast"):
            speed = a.SPEEDS[condition]
            shifted = speed*truth
            m = a.measure(shifted, truth, speed, 150)
            self.assertTrue(m["accurate"])
            self.assertAlmostEqual(m["spacing_error_pct"], 0.)
            self.assertAlmostEqual(m["original_bias_pct"], 100*(1/speed-1))
            rows.append(dict(grid="main", shape="uniform", f0=150, seed=8, condition=condition,
                             method="lpc10", window_ms=80, returned=True,
                             **{f"f{i+1}": x for i, x in enumerate(shifted)}))
        rows.append(dict(rows[0], seed=9))
        report = a.paired_speed(rows)["lpc10"]
        self.assertEqual(report["paired"], 1)
        self.assertAlmostEqual(report["slow"][1], 100/9)
        self.assertAlmostEqual(report["fast"][1], -100/11)

    def test_direct_broadband_positive_control(self):
        truth = a.SHAPES["open"]
        y = a.synth(truth, a.BW, 0, 9110)
        estimates = a.lpc(y[5520:6480])
        self.assertTrue(a.measure(estimates[10], truth, 1., 0)["accurate"])
        self.assertIsNotNone(dict(a.methods(estimates, None))["stable"])
        self.assertIsNone(dict(a.methods(estimates, None))["both"])

    def test_noise_sweep_keeps_paired_controls_and_local_band_exposure(self):
        rows = [r for r in a.noise_sweep([12110]) if r["method"] == "lpc10"]
        self.assertEqual(len(rows), 9)
        self.assertTrue(all(r["n"] == 12 for r in rows))
        self.assertIsNone(rows[-1]["db"])
        self.assertEqual(rows[-1]["correct"], 12)
        snr = a.local_snr_36()
        self.assertEqual(set(snr), set(a.SHAPES))
        self.assertLess(snr["rounded"][3], 0)
        self.assertGreater(snr["rounded"][0], 36)


if __name__ == "__main__":
    unittest.main()
