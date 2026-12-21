"""Synthetic examples for a low-variance matching failure."""
import unittest

import numpy as np

import vocal_residual_audit as audit


class ResidualAudit(unittest.TestCase):
    def test_baseline_can_predict_an_unrelated_pair(self):
        a, b, phrase = np.random.default_rng(11).normal(size=(3, 40, 24))
        x = np.stack([a*.01, phrase])
        y = np.stack([b*.01, phrase*1.8])
        d = audit.cost_audit(x, y, [1, 2], [3, 4])
        self.assertEqual(d["dispersion_winner"], [1, 3])
        self.assertEqual(d["methods"]["raw"]["winner"], [1, 3])
        self.assertEqual(d["pairs"], 4)
        for mode in audit.AXES:
            self.assertEqual(d["methods"][mode]["winner"], [2, 4])
            self.assertGreater(d["methods"][mode]["raw_winner_rank"], 1)

    def test_scale_and_limits(self):
        x = np.random.default_rng(7).normal(size=(3, 40, 24))
        for mode, axis in audit.AXES.items():
            scaled = audit.rescale(x, mode)
            np.testing.assert_allclose((scaled**2).mean(axis), 1.)
            with self.assertRaises(ValueError):
                audit.rescale(x*0, mode)
        np.testing.assert_allclose(audit.dispersion(x), audit.dispersion(x[:, ::-1]))

    def test_telemetry(self):
        t = np.arange(audit.FRAME*audit.WIDTH)/audit.SR
        x = np.stack([np.sin(2*np.pi*400*t), np.zeros_like(t)])
        r = audit.diagnostics(x, np.stack([np.ones((40, 24)), np.zeros((40, 24))]))
        self.assertAlmostEqual(r[0]["rms_dbfs"], -3.0103, places=4)
        self.assertGreater(r[0]["fraction_300_800"], .99)
        self.assertEqual(r[1]["floored_bands"], 40*24)
        self.assertEqual(r[1]["residual_rms_rank"], 1)


if __name__ == "__main__":
    unittest.main()
