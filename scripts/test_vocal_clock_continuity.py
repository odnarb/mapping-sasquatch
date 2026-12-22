"""Generated clocks, decoys and an independent scalar placement check."""
import unittest

import numpy as np

import vocal_clock_continuity as c
import vocal_clock_search as search
import vocal_clock_power as power


def stamps():
    return dict(whistle=np.array([1., 1.5]), burst1=np.array([3., 3.4, 4.2, 4.8]),
                burst2=np.array([6., 6.4, 7.2]), burst3=np.array([9., 9.6, 10.4]),
                observer=np.array([12., 13.]), tail=np.array([15., 16.]))


class ClockContinuity(unittest.TestCase):
    def test_gate_depth_overlap_and_no_cues(self):
        x = np.ones(c.SR*3)
        gated = c.gate(x, [1., 1.05], 20, .01, .1)
        self.assertAlmostEqual(gated[0], .1)
        self.assertAlmostEqual(gated[int(1.08*c.SR)], 1.)
        self.assertLessEqual(gated.max(), 1.)
        np.testing.assert_array_equal(c.gate(x, [1.], 0, .2, .1), x)
        with self.assertRaises(ValueError):
            c.gate(x, [2.95], 10, .3, .1)

    def test_training_and_decoy_cues(self):
        schedule = stamps()
        x = np.ones(c.SR*20)
        class Reversal:
            def permutation(self, gaps):
                return gaps[::-1]
        trials = dict(c.cases(x, schedule, 1., 1., Reversal()))
        np.testing.assert_array_equal(trials["continuous"], x)
        for k in search.TEST:
            i = np.rint((schedule[k]+.05)*c.SR).astype(int)
            np.testing.assert_allclose(trials["training_only"][i], .001)
            np.testing.assert_allclose(trials["gap_decoy"][i], 1.)
        self.assertFalse(np.array_equal(trials["quiet_edges"], trials["gap_decoy"]))

    def test_scalar_placement_matches_vectorized_fit(self):
        rng = np.random.default_rng(65)
        curves = [rng.random(n).astype("f") for n in (1254, 1679, 2005)]
        schedule = stamps()
        train = np.concatenate([schedule[k] for k in search.TRAIN])
        scales = np.array([[1., .99], [.5, .51]])
        layouts = [[search.grid(curves, schedule, r) for r in row] for row in scales]
        hits = search.fit(curves, schedule, train, layouts, scales)
        for row, hit in zip(scales, hits):
            candidates = []
            for speed in row:
                for i, curve in enumerate(curves):
                    for start in range(21, len(curve), 2):
                        if start+round(15*speed*100) >= len(curve)-21:
                            continue
                        samples = [float(curve[start+round((t-1)*speed*100)]) for t in train]
                        candidates.append((sum(samples)/len(samples), i, start, speed))
            expected = max(candidates, key=lambda t:t[0])
            self.assertEqual(expected[1:], hit[1:])
            self.assertAlmostEqual(expected[0], hit[0], places=6)

    def test_only_half_clock_can_fit(self):
        curve = np.zeros(1032, dtype="f")
        schedule = stamps()
        for v in schedule.values():
            curve[121+np.rint((v-1)*50).astype(int)] = 1.
        result = power.localize(curve, schedule, .9, np.array([1.225, 8.725]))
        self.assertTrue(result["recovered"])
        self.assertAlmostEqual(result["alignment_error_s"], 0.)
        self.assertAlmostEqual(result["test_score"], 1.)


if __name__ == "__main__":
    unittest.main()
