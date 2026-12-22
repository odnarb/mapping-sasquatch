"""Verify the swap kernel and conditional exchangeability on small examples."""
from itertools import product
import unittest

import numpy as np

import vocal_timing_swaps as s


class Swaps(unittest.TestCase):
    def test_uniform_detailed_balance_and_ancestor_law(self):
        a = np.array([1,2,5,6,9])
        b = np.array([4,3,8,7,11])
        graph = s.neighbors(a,b)
        choices = [x for x in product(range(3),repeat=5)
                   if sorted(x)==[0,0,1,1,2] and x[0]!=x[1] and x[2]!=x[3]]
        proposals = np.array(list(product(range(5),repeat=2)))
        matrix = np.zeros((len(choices),len(choices)))
        for i,x in enumerate(choices):
            states = np.tile((*x,-1),(len(proposals),1))
            s.exchange(states,graph,*proposals.T)
            for dest in states[:,:-1]:
                matrix[i,choices.index(tuple(dest))]+=1
            # Applying the same legal or rejected proposal twice is identity.
            s.exchange(states,graph,*proposals.T)
            np.testing.assert_array_equal(states,np.tile((*x,-1),(len(proposals),1)))
        matrix /= len(proposals)
        np.testing.assert_array_equal(matrix,matrix.T)
        np.testing.assert_allclose(matrix.sum(0),1.)
        k = np.linalg.matrix_power(matrix,3)
        # Uniform prior, observed state given ancestor equals a forward three-step law.
        np.testing.assert_allclose((k/k.sum(0)).T,k,atol=1e-12)

    def test_every_trajectory_respects_counts_and_overlap(self):
        a = np.arange(24)
        b = a+np.resize([1,2,3],24)
        labels = np.arange(24)%4
        out,_ = s.sample(a,b,labels,120,2,np.random.default_rng(281))
        for i,row in enumerate(s.neighbors(a,b)):
            for j in row[row<len(a)]:
                self.assertFalse(np.any(out[:,i]==out[:,j]))
        for label in range(4):
            np.testing.assert_array_equal((out==label).sum(1),6)
        with self.assertRaises(ValueError):
            s.sample(a,b,np.zeros(24,int),5,1,np.random.default_rng(2))

    def test_disjoint_and_complete_graphs(self):
        for a,b in ((np.arange(4),np.arange(4)+1),(np.zeros(4,int),np.ones(4,int))):
            x = np.array([[0,1,2,3,-1]])
            accepted = s.exchange(x,s.neighbors(a,b),np.array([0]),np.array([3]))
            self.assertTrue(accepted[0])
            np.testing.assert_array_equal(x[0],[3,1,2,0,-1])


if __name__=="__main__":
    unittest.main()
