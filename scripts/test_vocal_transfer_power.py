"""CPU-only invariants for disjoint planted-cluster sensitivity."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

import vocal_transfer_power as power


class TransferPower(unittest.TestCase):
    def test_scene_and_warp(self):
        for shape in power.SHAPES:
            q, groups, bank, use = power.scene(shape, 2)
            nq, na = shape
            self.assertEqual(q.shape, (nq, 40, 24))
            self.assertEqual(groups.shape, (nq,))
            self.assertEqual(use.shape, (37, na))
            self.assertEqual(bank.shape, (na+72, 40, 24))
            again = power.scene(shape, 2)
            np.testing.assert_array_equal(bank, again[2])
            np.testing.assert_array_equal(use, again[3])
            self.assertFalse(np.array_equal(bank, power.scene(shape, 3)[2]))
            target, pos = power.warp(np.random.default_rng(775), q)
            np.testing.assert_array_equal(pos[:, 0], 0)
            np.testing.assert_array_equal(pos[:, -1], 39)
            self.assertGreater(np.diff(pos, axis=1).min(), 0)
            self.assertLessEqual(np.max(abs(pos-power.GRID)), 4)
            for arr in [q, bank, target]:
                np.testing.assert_allclose(arr.mean(1), 0, atol=1e-13)
                np.testing.assert_allclose(arr.mean(2), 0, atol=1e-13)
                np.testing.assert_allclose((arr*arr).mean((1, 2)), 1)

    def test_exact_projection_reversal_and_unchanged_anchors(self):
        q, _, a, _ = power.scene(power.SHAPES[1], 1)
        a = a[:9]
        slots = np.array([3, 7, 1, 6, 0, 5])
        target = q[:6]
        bank, use = power.anchor_bank(a, slots, target)
        np.testing.assert_array_equal(bank[use[0]], a)
        for case, ids in zip(power.cases()[1:], use[1:]):
            k, f = case["copies"], case["fraction"]
            self.assertEqual(len(np.unique(ids)), len(a))
            np.testing.assert_array_equal(np.flatnonzero(ids != np.arange(len(a))), sorted(slots[:k]))
            y = bank[ids[slots[:k]]]
            if case["direction"] == "reverse":
                np.testing.assert_array_equal(y, bank[ids[slots[:k]]-6, ::-1])
                y = y[:, ::-1]
            np.testing.assert_allclose((y*target[:k]).mean((1, 2)), np.sqrt(f), atol=1e-13)

    def test_greedy_disjoint_statistics(self):
        d = np.array([[[1., 2., 3., 4.], [4., 7., 8., 11.], [5., 6., 9., 10.]]])
        # Greedy picks (0,0), (2,1), (1,2). The median allows query reuse.
        np.testing.assert_allclose(power.statistics(d), [[1., 2.5, 5., 8.]])
        with self.assertRaises(ValueError):
            power.statistics(d[:, :2])

    def test_banked_search_matches_separate_cpu_runs(self):
        rng = np.random.default_rng(99)
        q = rng.normal(size=(4, 40, 3))
        a = rng.normal(size=(8, 40, 3))
        use = np.array([[0, 1, 2, 3, 4], [0, 7, 2, 6, 5]])
        z = power.phase.factors(630, 6)
        fixed = q.mean(0)
        expected = []
        for ids in use:
            costs = [power.phase.reference(x, a[ids]) for x in power.phase.rotate(q, z, fixed)]
            s = power.statistics(np.stack(costs))
            expected.append((s <= s[0]+1e-10).sum(0))
        with patch.object(power.phase, "block_size", return_value=3), \
             patch.object(power.phase, "distances", power.phase.reference):
            result = power.replay(q, a, use, z, fixed)
        np.testing.assert_array_equal(result, expected)

    def test_intervals_and_paired_summary(self):
        np.testing.assert_allclose(power.wilson(0, 10), [0, .2775328], atol=1e-6)
        positive = np.array([True, False, True, True])
        negative = np.array([False, True, True, False])
        delta = power.paired(positive, negative)
        self.assertEqual((delta["forward_only"], delta["reverse_only"]), (2, 1))
        self.assertEqual(delta["difference"], .25)
        self.assertLess(delta["interval"][0], 0)
        self.assertGreater(delta["interval"][1], .25)
        ranks = np.full((10, 2, 2, 37, 4), 11)
        ranks[:8, 0, 0, 1, 0] = 10
        ranks[:2, 0, 0, 4, 0] = 1
        first = power.summary(ranks)[0]["counts"][0]
        self.assertEqual(first["first_80"], {"fraction": .02, "high_reverse": True})
        self.assertEqual(first["curve"][0]["paired"]["forward_only"], 6)
        ranks[0, 1, 1, 1, 1] = 201
        with self.assertRaises(ValueError):
            power.summary(ranks)

    def test_count_and_checkpoint_guard(self):
        design = power.design(200)
        self.assertEqual(design["gpu_paths_per_trial"], 2376000)
        self.assertEqual(design["equivalent_paths_per_trial"], 15451200)
        sample = np.full((2, 2, 37, 4), 100).tolist()
        with TemporaryDirectory() as tmp, patch.object(power, "DEST", Path(tmp)), \
             patch.object(power, "trial", return_value=sample) as compute, redirect_stdout(StringIO()):
            power.run(2)
            power.run(2)
            self.assertEqual(compute.call_count, 2)
            power.run(2, verify=True)
            self.assertTrue(compute.call_args.kwargs["cpu"])
            file, = Path(tmp).glob("*.json")
            d = json.loads(file.read_text())
            d["summary"] = []
            file.write_text(json.dumps(d))
            with self.assertRaises(ValueError):
                power.run(2)


if __name__ == "__main__":
    unittest.main()
