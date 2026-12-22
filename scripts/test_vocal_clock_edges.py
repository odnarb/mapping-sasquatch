import unittest
import numpy as np

from vocal_clock_edges import edge_curve, spacing
from vocal_clock_search import onset


class ClockEdges(unittest.TestCase):
    def test_abrupt_edge(self):
        x = np.full(100,-80.)
        x[40:80] = -28.
        self.assertGreater(np.count_nonzero(onset(x)),20)
        y = edge_curve(x)
        self.assertEqual(np.count_nonzero(y),9)
        self.assertLessEqual(abs(y.argmax()-40),2)
        self.assertLess(y.max(),1.)

    def test_exclusions(self):
        self.assertFalse(edge_curve(np.zeros(30)).any())
        self.assertFalse(edge_curve(np.array([-80.]*20+[-73.]*21)).any())
        with self.assertRaises(ValueError):
            edge_curve(np.array([np.nan]))
        with self.assertRaises(ValueError):
            spacing({"x":np.array([1.,1.12,1.9])})
        spacing({"x":np.array([1.,1.23,1.9])})
