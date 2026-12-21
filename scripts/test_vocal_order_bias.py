"""Checks of the paired order sensitivity design. No GPU required."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

import vocal_order_bias as bias


class OrderBias(unittest.TestCase):
    def test_exact_cartesian_orders(self):
        idx = bias.orders()
        self.assertEqual(idx.shape, (576, 40))
        np.testing.assert_array_equal(idx[0], np.arange(40))
        self.assertEqual(len(np.unique(idx, axis=0)), 576)
        self.assertTrue((np.sort(idx, axis=1) == np.arange(40)).all())
        self.assertTrue((idx[:, 16:24] == np.arange(16, 24)).all())
        self.assertTrue((idx[:, :16] < 16).all() and (idx[:, 24:] >= 24).all())
        self.assertTrue((np.diff(idx.reshape(-1, 10, 4), axis=-1) == 1).all())

    def test_autoregression_and_pairing(self):
        z = np.random.default_rng(77).standard_normal((8, 40, 24))
        same = z.copy()
        x = bias.spectra(z, .8, "stationary")
        innovation = z-z.mean(axis=2, keepdims=True)
        np.testing.assert_allclose(x[:, 0], innovation[:, 0])
        np.testing.assert_allclose(x[:, 1:]-.8*x[:, :-1], .6*innovation[:, 1:], atol=1e-13)
        np.testing.assert_array_equal(z, same)
        x_tilt = bias.spectra(z, .8, "tilt")
        np.testing.assert_allclose((x_tilt-x)[0], (x_tilt-x)[7], atol=1e-13)
        self.assertTrue(np.allclose(x_tilt.mean(axis=2), 0))
        x_disp = bias.spectra(z, .8, "dispersion")
        self.assertLess(np.linalg.norm(x_disp[:, 0]), .25*np.linalg.norm(x[:, 0]))
        self.assertGreater(np.linalg.norm(x_disp[:, 19]), .99*np.linalg.norm(x[:, 19]))
        with self.assertRaises(ValueError):
            bias.spectra(z, 1., "stationary")

    def test_full_search_for_each_order_and_ties(self):
        costs = np.array([[[1., 10., 6.], [7., 9., 8.]],
                          [[8., 2., 2.], [2., 8., 8.]],
                          [[1., 7., 9.], [8., 8., 8.]]])
        # Best costs 1, 2, 1. Median nearest costs 6, 2, 7.
        self.assertEqual(bias.rank_search(costs), [2, 2])
        self.assertEqual(bias.rank_search(np.zeros((576, 2, 3))), [576, 576])

    def test_residuals_and_reproducible_noise(self):
        seen = []

        def fake(q, a, orders):
            seen.append(np.vstack([q, a]))
            return np.ones((len(orders), len(q), len(a)))

        with patch.object(bias, "permutation_scores", side_effect=fake):
            for scenario in ("stationary", "stationary"):
                bias.replicate((2, 3), 5, scenario, bias.orders())
        np.testing.assert_array_equal(seen[:6], seen[6:])
        for x, y in zip(seen[::2], seen[1::2]):
            np.testing.assert_allclose(y, x-x.mean(axis=1, keepdims=True))

    def test_resume_and_bad_summary(self):
        row = np.full((3, 2, 2), 29, dtype=int)
        row[:, 0, :] = 28
        with TemporaryDirectory() as folder, patch.object(bias, "replicate", return_value=row.tolist()) as fn:
            path = Path(folder)
            bias.run_group(path, (2, 3), "stationary", 11)
            bias.run_group(path, (2, 3), "stationary", 11)
            self.assertEqual(fn.call_count, 11)
            output, = path.glob("*.json")
            data = json.loads(output.read_text())
            self.assertEqual(data["summary"][0]["frame_centered"]["top28"], 11)
            self.assertEqual(data["summary"][0]["time_residual"]["top28"], 0)
            data["summary"] = []
            output.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                bias.run_group(path, (2, 3), "stationary", 11)


if __name__ == "__main__":
    unittest.main()
