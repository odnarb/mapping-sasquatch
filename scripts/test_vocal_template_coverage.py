"""Synthetic invariants for the complete-template transfer test."""
import unittest

import numpy as np

import vocal_template_coverage as coverage


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(417)

    def test_short_dtw_matches_scalar_dynamic_program(self):
        for width in (15,20,30,40):
            x = self.rng.normal(size=(2, width, 3))
            y = self.rng.normal(size=(3, width, 3))
            actual = coverage.distance(x, y)
            for p in range(len(x)):
                for q in range(len(y)):
                    dp = np.full((width+1, width+1), np.inf)
                    dp[0, 0] = 0
                    for i in range(1, width+1):
                        for j in range(1, width+1):
                            if abs(i-j) > width//5:
                                continue
                            cost = ((x[p,i-1]-y[q,j-1])**2).sum()
                            dp[i,j] = cost+min(dp[i-1,j],dp[i,j-1],dp[i-1,j-1]+cost)
                    self.assertAlmostEqual(actual[p,q], dp[-1,-1]/(2*width))

    def test_both_halves_must_match_same_donor(self):
        scores = np.ones((1,5,9,3,2))
        # Either half alone has a median of .1 but only one donor
        # matches both halves, so this should fail.
        scores[0,0,0] = [[.1,.1],[.1,1],[1,.1]]
        scores[0,1,0] = [[.1,.1],[.1,.1],[1,1]]
        got = coverage.combine(scores)
        self.assertAlmostEqual(got[coverage.RULE][0,0,0], 1.)
        self.assertAlmostEqual(got[coverage.RULE][0,1,0], .1)
        self.assertAlmostEqual(got["half_mean_raw"][0,0,0], .55)
        self.assertEqual(got["half_max_raw"][0,0,0], 1.)

    def test_ratio_invariance_and_no_cross_clip_normalization(self):
        x = self.rng.random((3,5,9,3,2))
        scale = .1+self.rng.random((3,5,1,3,2))
        np.testing.assert_allclose(coverage.relative(x*scale), coverage.relative(x))
        original = coverage.combine(x)
        x[1:] *= 100
        again = coverage.combine(x)
        for k,v in original.items():
            np.testing.assert_array_equal(v[0], again[k][0])

    def test_short_slots_and_search_opportunities(self):
        tokens = {(i,s,d): coverage.pairs.token(self.rng.normal(size=2880), "fixed", 13)
                  for i in (1,10) for s in coverage.pairs.SPEAKERS for d in range(10)}
        trial = next(coverage.pairs.trials())
        y, spans = coverage.pairs.block(tokens, trial, 0, (1,10), coverage.TEST_OFFSET)
        np.testing.assert_array_equal(spans, 30*coverage.vp.FRAME)
        self.assertEqual(y.shape, (8, coverage.bench.PREFIX+coverage.bench.LENGTH))
        z = coverage.bench.windows(y[:, coverage.bench.PREFIX:])
        short = coverage.restrict(z["broad_rank"], "broad_rank", 30)
        self.assertEqual(short.shape, (8,9,30,8))
        np.testing.assert_allclose(short.mean(-2), 0., atol=1e-12)
        np.testing.assert_allclose((short**2).mean((-2,-1)), 1.)

    def test_calibration_uses_only_degraded_conditions(self):
        q = self.rng.random((8,5,5,9))
        model = {"selection": {coverage.FROZEN: {"cutoff": -.1}}}
        first = coverage.calibrate({"test": q}, model)
        q[:, 0] = -10.
        q[:, -1] = -20.
        second = coverage.calibrate({"test": q}, model)
        self.assertEqual(first, second)
        self.assertEqual(first["frozen"], -.1)
        self.assertGreater(first["test"], -1.)

    def test_position_recovery_and_post_hoc_order_loss(self):
        positions = np.array([3,4,5])
        original = 1+self.rng.random((3,5,9))
        original[:,0,1] = .8
        original[:,1,0] = .5
        raw = original[np.arange(3),:,positions]
        ratio = coverage.relative(original)
        archive = {"positions": positions}
        for c in coverage.CONDITIONS:
            for key in ("rank", "broad_rank"):
                archive["aligned_"+key+"_"+c] = raw
            archive["rank_contrast_"+c] = ratio
            archive[coverage.FROZEN+"_"+c] = ratio-.12
        results = coverage.decompose(archive)
        for profile in results["clean"].values():
            self.assertEqual(profile["reversal_wins"]["raw_scan"], 0)
            self.assertEqual(profile["reversal_losses"], 3)
            self.assertEqual(profile["absolute_offset_ticks_for_losses"], [0,0,0,1,1,1,0])


if __name__ == "__main__":
    unittest.main()
