"""Small labeled fixtures for the prospective detector lock."""
import unittest

import numpy as np

import vocal_anchor_fusion as fusion


class FusionTests(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(123)

    def test_no_known_speakers_or_prompts_in_holdout(self):
        self.assertFalse(set(fusion.VOICES)&set(fusion.r.SPEAKERS+fusion.a.SPEAKERS))
        self.assertFalse(set(fusion.TEXTS)&set(fusion.r.PROMPTS+fusion.a.PROMPTS))
        self.assertEqual(12,len(set(fusion.VOICES)))
        self.assertEqual(6,len(set(fusion.TEXTS)))

    def test_periodicity_tracks_tone_without_exploding_on_silence(self):
        tone = np.sin(2*np.pi*200*np.arange(640)/fusion.a.SR)
        self.assertGreater(fusion.periodicity(tone),.99)
        self.assertLess(fusion.periodicity(self.rng.normal(size=640)),.2)
        self.assertEqual(fusion.periodicity(np.zeros(640)),0.)

    def test_candidates_are_exactly_existing_union(self):
        t = np.arange(32000)/fusion.a.SR
        y = np.sin(2*np.pi*184*t)*(1+np.sin(2*np.pi*6*t))
        original,centers,z = fusion.features(y)
        self.assertEqual(original,fusion.a.detect(y))
        self.assertEqual(set(centers),{v for times in original.values() for v in times})
        self.assertEqual(z.shape,(len(centers),22))
        self.assertGreater(len(centers),0)
        self.assertTrue(np.isfinite(z).all())
        self.assertTrue((z[:,:4].sum(1)>=1).all())
        self.assertEqual(fusion.select(z,"support").shape[1],8)
        self.assertEqual(fusion.select(z,"no_acf").shape[1],18)

    def test_ordered_suppression_includes_exact_boundary(self):
        t = np.array([.1,.17,.18,.28,.35])
        values = np.array([1.,.2,.7,.8,.8])
        picked = list(fusion.suppress(t,values))
        self.assertEqual(picked,[(1.,.1),(.8,.28),(.7,.18)])

    def test_threshold_calculation_matches_brute_force_with_ties(self):
        trials = []
        for _ in range(8):
            times = np.arange(1,17)*.05
            x = self.rng.integers(0,2,(len(times),22)).astype(float)
            targets = np.sort(self.rng.random(7))
            trials.append((times,x,targets))
        for model_name in fusion.MODELS:
            model = fusion.train(trials,model_name)
            result = fusion.cutoff(trials,model)
            paths = [(list(fusion.ranking(t,z,model)),truth) for t,z,truth in trials]
            thresholds = {v for ranks,_ in paths for v,_ in ranks}
            def f1(cut):
                rows = [fusion.a.score(truth,[t for v,t in ranks if v>=cut])
                        for ranks,truth in paths]
                return fusion.a.totals(rows)["f1"]
            best = max((f1(h),h) for h in thresholds)
            self.assertAlmostEqual(result["training_f1"],best[0])
            self.assertAlmostEqual(result["cutoff"],best[1])

    def test_silence_has_no_candidates(self):
        original,t,z = fusion.features(np.zeros(fusion.a.SR))
        self.assertEqual(z.shape,(0,22))
        self.assertEqual(len(t),0)
        self.assertFalse(any(original.values()))


if __name__ == "__main__":
    unittest.main()
