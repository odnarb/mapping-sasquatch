import unittest

import numpy as np

from vocal_open_set import calibrate, score, fold, cutoff, metrics, degrade, KEYS


class OpenSetTest(unittest.TestCase):
    def test_speaker_exclusion(self):
        d = np.tile(1.-np.eye(10),(6,6))
        truth = fold(d,2,3)
        d[:,20:40] = -50.
        np.testing.assert_allclose(fold(d,2,3),truth)
        with self.assertRaises(ValueError):
            fold(d,2,2)

    def test_calibration_excludes_query_and_gallery(self):
        d = np.random.default_rng(223).uniform(size=(60,60))
        a = calibrate(d)
        for j in range(6):
            changed = d.copy()
            changed[j*10:j*10+10,:] = 1.
            changed[:,j*10:j*10+10] = 1.
            self.assertEqual(calibrate(changed)[j],a[j])

    def test_admission_and_abstention(self):
        good = 1.-np.eye(10)
        np.testing.assert_allclose(metrics(good,.5),[0.,0.,1.,1.,0.,0.])
        np.testing.assert_allclose(metrics(good,0.),[0.,0.,1.,0.,0.,1.])
        bad = good.copy()
        bad[0,1] = -.4
        out = dict(zip(KEYS, metrics(bad,.5)))
        self.assertAlmostEqual(out["absent_false"],.1)
        self.assertAlmostEqual(out["wrong_accept"],8/90)
        self.assertAlmostEqual(out["candidate_false"],1/90)

    def test_search_calibration_aggregates_first(self):
        t = cutoff(np.arange(50))
        self.assertEqual(t,2.)
        self.assertEqual(cutoff(np.zeros(50)),0.)
        d = np.random.default_rng(73).uniform(size=(60,60))
        c = calibrate(d)
        self.assertTrue(all(row["search"]<=row["candidate"] for row in c))
        self.assertEqual(score(d,[.25]*6).shape,(6,6))

    def test_no_shared_noise_and_duration(self):
        y = np.random.default_rng(30).normal(size=2000)
        for c in ("white0","room0","pink12","room6"):
            a,b = [degrade(y,c,i) for i in range(2)]
            self.assertEqual(a.shape,y.shape)
            self.assertFalse(np.array_equal(a,b))
            np.testing.assert_array_equal(a,degrade(y,c,0))
        self.assertGreater(len(degrade(y,"slow",0)),len(y))
        self.assertLess(len(degrade(y,"fast",0)),len(y))
