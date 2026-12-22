"""Exhaustive small graphs and count-conserving speaker null checks."""
from itertools import product
import unittest

import numpy as np

import vocal_timing_color as c


def enumerate_states(a,b,k):
    edges = [(i,j) for i in range(len(a)) for j in range(i+1,len(a)) if b[i]>a[j]]
    return np.array([v for v in product(range(k),repeat=len(a))
                     if len(set(v))==k and all(v[i]!=v[j] for i,j in edges)])


class Colors(unittest.TestCase):
    def test_exact_marginals_include_all_colors(self):
        rng = np.random.default_rng(123)
        for _ in range(15):
            a = np.sort(rng.integers(0,18,6))
            b = a+rng.integers(1,6,6)
            for k in (2,3):
                states = enumerate_states(a,b,k)
                if not len(states):
                    with self.assertRaises(ValueError):
                        c.equality(a,b,k)
                    continue
                probs,n = c.equality(a,b,k)
                self.assertEqual(n,len(states))
                empirical = np.mean(states[:,:,None]==states[:,None,:],axis=0)
                np.testing.assert_allclose(probs,empirical,atol=1e-12)
                ix = c.pairs(a,b,30)
                np.testing.assert_allclose(c.expected(ix,probs),
                                           c.measures(ix,states).mean(0),atol=1e-12)

    def test_uniform_rejection_and_distribution(self):
        a,b = np.array([1,2,6,10]),np.array([5,3,8,11])
        states = enumerate_states(a,b,3)
        draws = c.uniform(a,b,3,30000,np.random.default_rng(123))
        u,n = np.unique(draws,axis=0,return_counts=True)
        np.testing.assert_array_equal(u,states)
        self.assertLess(float(np.max(abs(n/len(draws)-1/len(states)))),.007)

    def test_pair_flip_exact_quota(self):
        left,right = np.array([2,1,1,0]),np.array([1,2,1,1])
        probabilities, count = c.flip_probabilities(left,right)
        choices = []
        for flags in product((0,1),repeat=len(left)):
            target = left.sum()
            likely = 1.
            for i,flag in enumerate(flags):
                p = probabilities[i,target]
                likely *= p if flag else 1-p
                target -= right[i] if flag else left[i]
                if likely==0:
                    break
            if likely:
                self.assertEqual(target,0)
                choices.append(likely)
        self.assertEqual(len(choices),count)
        np.testing.assert_allclose(choices,1/count)

    def test_two_speakers_uniform_at_fixed_counts(self):
        a,b = np.array([0,1,4,7,8,12]),np.array([3,2,5,10,9,14])
        labels = np.array([0,1,0,1,0,1])
        legal = enumerate_states(a,b,2)
        valid = legal[legal.sum(1)==labels.sum()]
        out,sizes = c.balanced(a,b,labels,16000,np.random.default_rng(81))
        states,counts = np.unique(out,axis=0,return_counts=True)
        np.testing.assert_array_equal(states,valid)
        self.assertAlmostEqual(sizes[0],np.log2(len(valid)))
        self.assertLess(float(np.max(abs(counts/len(out)-1/len(valid)))),.012)

    def test_larger_palettes_and_frozen_pair_membership(self):
        rng = np.random.default_rng(128)
        for k in (3,4):
            a = np.arange(0,40,2)
            b = a+rng.integers(1,5,size=len(a))
            labels = np.arange(len(a))%k
            for i,plan in enumerate(c.pairings(k)):
                z,_ = c.balanced(a,b,labels,100,rng,fixed=i)
                for voice in range(k):
                    np.testing.assert_array_equal((z==voice).sum(1),np.sum(labels==voice))
                for group in plan:
                    self.assertTrue(np.all(np.isin(z[:,np.isin(labels,group)],group)))
                for j,live in enumerate(c.active_sets(a,b)):
                    self.assertFalse(np.any(z[:,live]==z[:,j,None]))

    def test_clip_and_ties(self):
        a,b = np.array([1,1,2,6]),np.array([4,5,9,12])
        np.testing.assert_array_equal(c.clipping(a,b,0), [2,2,6,12])
        np.testing.assert_array_equal(c.clipping(a,b,1), [2,2,5,12])
        with self.assertRaises(ValueError):
            c.uniform(a,b,2,5,np.random.default_rng(15))


if __name__=="__main__":
    unittest.main()
