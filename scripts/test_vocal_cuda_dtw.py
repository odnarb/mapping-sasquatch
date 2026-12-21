"""Synthetic tests for optional Windows CUDA DTW. No field recordings."""
import unittest
from unittest.mock import patch

import numpy as np

import vocal_cuda_dtw as gpu
import vocal_phrase as reference


class Inputs(unittest.TestCase):
    def test_invalid_orders_rejected_before_driver(self):
        x = np.ones((1, 40, 24))
        with patch.object(gpu, "_driver", side_effect=AssertionError):
            for orders in (np.arange(40), np.arange(39)[None, :],
                           np.arange(40, dtype=float)[None, :], np.zeros((1, 40), int),
                           np.arange(-1, 39)[None, :], np.arange(40, dtype=np.uint64)[None, :]+2**32):
                with self.assertRaises(ValueError):
                    gpu.permutation_scores(x, x, orders)

    def test_invalid_windows_rejected_before_driver(self):
        x = np.ones((1, 40, 1))
        with patch.object(gpu, "_driver", side_effect=AssertionError):
            for bad in (x[0], x[:, 1:], x*np.nan, x*np.inf, x.astype("complex128"),
                        np.ones((1, 40, 24)), np.ones((1, 40, 65))):
                with self.assertRaises(ValueError):
                    gpu.distances(x, bad)

    def test_empty_sets_do_not_need_a_device(self):
        x = np.ones((3, 40, 1))
        with patch.object(gpu, "_driver", side_effect=AssertionError):
            self.assertEqual(gpu.distances(x[:0], x).shape, (0, 3))
            self.assertEqual(gpu.distances(x, x[:0]).shape, (3, 0))
            self.assertEqual(gpu.permutation_scores(x, x, np.empty((0, 40), int)).shape, (0, 3, 3))


@unittest.skipUnless(gpu.available(), "Optional CUDA 12 toolkit/device unavailable")
class GpuDistances(unittest.TestCase):
    def test_energy_shift_and_silence(self):
        x = np.zeros((3, 40, 1))
        x[0, 10:20] = 1
        x[1, 18:28] = 1  # exactly on the allowed band
        got = gpu.distances(x, x)
        self.assertEqual(got[0, 1], 0.)
        self.assertGreater(got[0, 2], 0.)
        np.testing.assert_allclose(got, reference.distances(x, x), atol=1e-12)

    def test_noncontiguous_spectra_and_multiple_order_batches(self):
        rng = np.random.default_rng(81)
        q = rng.normal(size=(6, 40, 24))[::2, ::-1]
        a = rng.normal(size=(5, 40, 24))
        orders = np.stack([rng.permutation(40) for _ in range(65)])
        got = gpu.permutation_scores(q, a, orders)
        self.assertEqual(got.shape, (65, 3, 5))
        for i in (0, 31, 63, 64):
            expected = reference.distances(q[:, orders[i]], a)
            np.testing.assert_allclose(got[i], expected, rtol=1e-12, atol=1e-12)

    def test_tiling_and_float32_conversion(self):
        rng = np.random.default_rng(91)
        x = rng.normal(size=(3, 40, 1)).astype(np.float32)
        y = rng.normal(size=(7, 40, 1)).astype(np.float32)
        orders = np.array([np.arange(40), np.arange(40)[::-1]])
        with patch.object(gpu, "_PAIRS", 4):
            got = gpu.permutation_scores(x, y, orders)
        self.assertEqual(got.dtype, np.float64)
        expected = np.stack([reference.distances(x[:, order].astype(float), y.astype(float))
                             for order in orders])
        np.testing.assert_allclose(got, expected, rtol=1e-12, atol=1e-12)


if __name__ == "__main__":
    unittest.main()
