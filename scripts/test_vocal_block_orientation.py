"""Independent CPU orientation and synthetic control checks."""
import unittest

import numpy as np

import vocal_block_orientation as block
import vocal_orientation_controls as controls


class BlockOrientation(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(519)
        self.q = rng.normal(size=(3, 40, 4))
        self.a = rng.normal(size=(4, 40, 4))

    def test_need_four_orientations_and_reselect(self):
        bank = block.distances(self.q, self.a)
        self.assertGreater(np.max(np.abs(bank[0]-bank[3])), .01)
        signs, exact = block.assignments(7)
        self.assertTrue(exact)
        self.assertEqual(len(signs), 128)
        qi, ai = np.arange(3), 3+np.arange(4)
        actual = block.contrasts(bank, signs, qi, ai)
        for k in (0, 1, 8, 15, 19, 42, 61, 110, 127):
            q, a = self.q.copy(), self.a.copy()
            q[signs[k, qi]] = q[signs[k, qi], ::-1]
            a[signs[k, ai]] = a[signs[k, ai], ::-1]
            costs = np.stack([block.phase.reference(q, x) for x in (a, a[:, ::-1])])
            forward, reverse = block.power.statistics(costs)
            np.testing.assert_allclose(actual[k], forward-reverse, atol=1e-12)
        sym = block.symmetric(bank)
        np.testing.assert_array_equal(sym[0], sym[3])
        np.testing.assert_array_equal(sym[1], sym[2])

    def test_assignments_and_bouts(self):
        q = [("a", 1.), ("a", 2.6), ("a", 5.), ("b", 2.)]
        a = [("c", 1.), ("c", 1.9)]
        for mode, expected in zip(block.CLOCKS, [3, 6, 4, 3, 2]):
            qi, ai = block.group_ids(q, a, mode)
            self.assertEqual(len(np.unique(np.r_[qi, ai])), expected)
        fixed, exact = block.assignments(10, anchors_only=True)
        self.assertTrue(exact)
        self.assertEqual(len(np.unique(fixed, axis=0)), 512)
        self.assertFalse(fixed[:, 0].any())
        events, exact = block.assignments(61)
        self.assertFalse(exact)
        self.assertEqual(events.shape, (8192, 61))
        self.assertFalse(events[0].any())
        np.testing.assert_array_equal(events, block.assignments(61)[0])

    def test_ties_and_paired_worse_channel(self):
        pairs = [block.distances(self.q, self.a), block.distances(self.q, self.a[:, ::-1])]
        results = block.evaluate(pairs, np.arange(3), 3+np.arange(4))
        for metric in block.power.METRICS:
            x, y = [r[metric] for r in results["channels"]]
            value = results["worse_channel"][metric]["actual"]
            self.assertAlmostEqual(value, max(x["actual"], y["actual"]))
        tied = block.ranks(np.zeros((17, 4)))["best"]
        self.assertEqual((tied["better"], tied["ties"], tied["rank"]), (0, 17, 17))

    def test_perturbations(self):
        rng = np.random.default_rng(7)
        x = controls.features(rng.normal(size=(12, controls.LENGTH)))
        z = dict(block.variants(x))
        for arr in z.values():
            np.testing.assert_allclose((arr*arr).mean((1, 2)), 1)
        np.testing.assert_allclose((z["flat_frame_rms"]**2).mean(2), 1., atol=1e-8)
        np.testing.assert_allclose(z["remove_tilt"]@np.linspace(-1., 1., 24), 0, atol=1e-12)
        np.testing.assert_allclose(np.linspace(-1., 1., 40)@z["remove_slope"], 0, atol=1e-12)
        np.testing.assert_array_equal(z["mask_center"][:, 16:24], 0)

    def test_deletions_and_fixed_origin(self):
        bank = block.distances(self.a, self.a)
        x, y = block.drop_one(bank, 0)
        self.assertEqual(x.shape, (4, 4))
        self.assertEqual(y.shape, x.shape)
        np.testing.assert_allclose(x[:, 0], 0, atol=1e-12)
        data = np.zeros(2*controls.LENGTH)
        data[controls.LENGTH+13] = 1
        clip = controls.peak_window(data)
        self.assertEqual(len(clip), controls.LENGTH)
        self.assertAlmostEqual(clip.max(), 1.)

    def test_synthetic_modes_and_control_grid(self):
        rows = [block.power.cases()[i] for i in controls.simulation_cases()]
        self.assertEqual([(r["direction"], r["copies"]) for r in rows],
                         [("independent", 0), ("forward", 1), ("forward", 3), ("reverse", 1), ("reverse", 3)])
        ranks = np.asarray(controls.simulate((16, 36), 0))
        self.assertEqual(ranks.shape, (2, 5, 4))
        self.assertGreaterEqual(ranks.min(), 1)
        self.assertLessEqual(ranks.max(), controls.DRAWS)


if __name__ == "__main__":
    unittest.main()
