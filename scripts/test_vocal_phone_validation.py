import unittest
import numpy as np
import vocal_phone_validation as v


class TransferValidation(unittest.TestCase):
    def test_forbidden_nearest(self):
        a = np.array([[0.,1.,4.],[1.,0.,3.],[2.,1.,0.]])
        allowed = ~np.eye(3,dtype=bool)
        z = v.competitors(a,allowed,k=2)
        self.assertEqual(z["margin"][0,1], -3.)
        self.assertEqual(z["density"][0,1],2-2.5-1)
        self.assertTrue(np.isinf(z["reciprocal"][0,0]))
        self.assertEqual(z["reciprocal"][0,1],1)
        self.assertTrue(np.isinf(z["reciprocal"][0,2]))

    def test_holdout_collision(self):
        src = [dict(speaker="a", utterance=1, pcm_sha256="z", prompt_sha256="p")]
        test = [dict(speaker="b", utterance=2, pcm_sha256="q", prompt_sha256="x")]
        v.ensure_disjoint(src,test)
        for k in src[0]:
            with self.assertRaises(ValueError):
                v.ensure_disjoint(src,[dict(test[0], **{k:src[0][k]})])

    def test_ties_and_infinite(self):
        a = np.ones((3,3))
        g = v.competitors(a,np.ones_like(a,bool),k=2)
        self.assertTrue((g["margin"] == 0).all())
        data = np.array([[.01,1,1,.1,10,0],[.02,1,0,.2,10,1],
                         [.02,0,0,0,10,1],[np.inf,0,0,0,10,1]])
        z = v.operating_point(data)
        self.assertEqual(z["cutoff"],.02)
        self.assertEqual(z["accepted"],1)
        self.assertEqual(z["precision"],1.)
        self.assertEqual(v.operating_point(data,.03)["incorrect_present"],1.)

    def test_too_small(self):
        with self.assertRaises(ValueError):
            v.competitors(np.ones((2,2)),np.ones((2,2),bool),k=3)
