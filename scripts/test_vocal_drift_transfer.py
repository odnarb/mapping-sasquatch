"""No detector scores or local recordings are used by these tests."""
import unittest

import numpy as np

import vocal_drift_transfer as vk

vd = vk.vd


class KernelTransfer(unittest.TestCase):
    def test_fixed_delay_impulse(self):
        y = np.zeros(vd.N)
        y[[1000, 5984]] = [1., -.4]
        z = vk.delay(y, vk.kernel(3000, 0))
        np.testing.assert_allclose(z[:3000], 0, atol=1.e-12)
        np.testing.assert_allclose(z[3000:], y[:-3000], atol=1.e-12)

    def test_fractional_sine_moving_and_bending(self):
        omega = 2*np.pi*641/vd.SR
        y = np.sin(omega*vd.GRID)
        for drift, bend in ((27.4, 0.), (-93.1, 0.), (18., -21.)):
            expected = vd.GRID-4000.64-drift*vk.TIME-bend*np.sin(np.pi*vk.TIME)
            z = vk.delay(y, vk.kernel(4000.64, drift, bend))
            valid = expected > 12
            self.assertLess(np.max(abs(z[valid]-np.sin(omega*expected[valid]))), .005)
            self.assertTrue((z[expected < 0] == 0).all())

    def test_distinct_challenge_and_paired_sources(self):
        self.assertLess(vd.HOLDOUT+4096, min(vk.SEEDS))
        self.assertEqual(len(vk.SEEDS), 512)
        shapes = list(vk.va.profiles(False).values())
        cases = {k: (y, ref, actual) for k, y, ref, actual in vk.cases(1010, shapes)}
        self.assertEqual(len(cases), 12)
        residual = []
        for group in ("single", "dual"):
            rows = {k: cases[group+"/"+k] for k in vk.CONDITIONS}
            for variant, (y, truth, actual) in rows.items():
                self.assertEqual(truth is None, group == "single")
                self.assertEqual(actual is None, variant == "dry")
                self.assertTrue(np.isfinite(y).all())
            self.assertEqual(rows["linear"][2], rows["lanczos"][2])
            self.assertGreater(np.linalg.norm(rows["linear"][0]-rows["lanczos"][0]), 1.e-5)
            self.assertTrue(72 <= abs(rows["outside"][2][1]) <= 112)
            self.assertTrue(12 <= abs(rows["curved"][2][2]) <= 24)
            self.assertEqual(rows["curved"][2][:2], rows["linear"][2][:2])
            r = rows["colored9db"][0]-vk.va.unit(rows["lanczos"][0])
            self.assertAlmostEqual(np.sqrt(np.mean(r*r)), 10**(-9/20))
            residual.append(r)
        np.testing.assert_allclose(*residual, atol=1.e-12)

    def test_change_summary_preserves_discordant_pairs(self):
        hit = [1, 1]+[1, 1, 1, 1, 0, 1]*3
        miss = [0]*len(hit)
        records = {"dual/"+c: [hit, miss] for c in vk.CONDITIONS}
        records["dual/linear"] = [miss, hit]
        result = vk.compare(records)["dual/lanczos"]
        self.assertEqual(result["motion"]["veto_removed"], 1)
        self.assertEqual(result["motion"]["rescue_removed"], 0)
        self.assertEqual(result["minus_linear"]["motion/rescue"]["gained"], 1)
        self.assertEqual(result["minus_linear"]["motion/rescue"]["lost"], 1)
        self.assertEqual(result["raw_minus_dry"]["gained"], 0)


if __name__ == "__main__":
    unittest.main()
