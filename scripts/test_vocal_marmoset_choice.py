"""Synthetic-only checks of conditional-choice prediction and exact weights."""
from itertools import product
import unittest

import numpy as np

import vocal_marmoset_choice as v
import vocal_marmoset_power as p
import vocal_marmoset as m


def corpus(words=("AKP", "AAP", "PA")):
    return p.Corpus([m.Bout(str(i), x, y, "before", 1, word)
                     for i, (x, y, word) in enumerate(zip("abc", "def", words))])


class ConditionalChoiceTests(unittest.TestCase):
    def test_choice_score_equations_and_fit(self):
        x = np.zeros((4, m.K, m.K))
        x[1, 0, 1], x[1, 1, 0] = 270, 310
        x[2, 0, 3], x[2, 0, 4] = 11, 12
        x[3] = np.random.default_rng(555).integers(0, 16, (m.K, m.K))*v.OFF
        w = v.estimate(x)
        self.assertTrue((w>0).all())
        np.testing.assert_allclose(w.sum(-1), 1)
        pred = v.OFF * w[:, None, :]
        pred /= pred.sum(-1, keepdims=True)
        expected = (x.sum(-1, keepdims=True)*pred).sum(-2) + .5*m.K*w
        np.testing.assert_allclose(expected, x.sum(-2)+.5, rtol=1e-7)
        # If one origin dominates, observed destination proportions deviate
        # from underlying weights because that origin can never be selected.
        self.assertGreater(w[2, 0], .1)
        np.testing.assert_allclose(w[0], np.full(m.K, 1/m.K))
        with self.assertRaises(ArithmeticError):
            v.estimate(x, iterations=1)

    def test_basic_estimator_matches_original(self):
        c = corpus(("AKAPPPP", "AAAAP", "APTKSK"))
        d = p.Design(c, np.arange(3))
        reference = d.score(d.train, d.test)
        self.assertAlmostEqual(v.scores(d, d.train, d.test)[0], reference)

    def test_exact_paths_preserve_multiplicity_and_margins(self):
        c = corpus(("TKKAAATKKTKTKKT", "AKPA", "AKPSR"))
        result = v.exact_endpoints(c)
        values = []
        d = p.Design(c, np.arange(3))
        actual = v.scores(d, d.train, d.test)
        for paths in product(*(m.run_choices(r.word, True) for r in c.rows)):
            train = np.array([np.bincount(x, minlength=m.BINS) for x in paths])
            values.append(v.scores(d, train, train/train.sum(1, keepdims=True)))
        self.assertLess(result["configurations"], len(values))
        self.assertEqual(result["run_orders"], len(values))
        for j, name in enumerate(v.METRICS):
            tail = np.mean(np.array(values)[:, j] >= actual[j]-1e-10)
            self.assertAlmostEqual(result[name]["tail"], tail)
        with self.assertRaises(ValueError):
            v.exact_endpoints(c, max_combinations=2)

    def test_weighted_conditional_tail_matches_brute_force(self):
        c = corpus()
        d = p.Design(c, np.arange(3))
        law = p.Alternatives(c, "runs")
        rng = np.random.default_rng(100)
        gains, tails = v.trial(d, law, rng, rng, 50)
        outcomes = [p.support(r.word, False, c.start, c.repeat) for r in c.rows]
        expected = np.zeros((2, 2, 2))
        uniform = 1 / np.prod([len(t) for t, _ in outcomes])
        for chosen in product(*(list(zip(x, y)) for x, y in outcomes)):
            tables, mass = (np.asarray(k) for k in zip(*chosen))
            vals = v.scores(d, tables, tables/tables.sum(1, keepdims=True))
            passed = vals >= gains-v.EPS
            expected[0] += uniform*passed
            expected[1] += mass.prod()*passed
        np.testing.assert_allclose(tails, expected, atol=1e-12)

    def test_reuses_original_mc_panel(self):
        c = corpus(("AKPSR", "RAKAP", "RAKKP"))
        d = p.Design(c, np.arange(3))
        law = p.Alternatives(c, "runs")
        rg1, rg2, other = [np.random.default_rng(s) for s in (1, 1, 2)]
        for _ in range(3):
            _, original, ps, exact = d.trial(law, rg1, 19)
            self.assertFalse(exact)
            gains, tails = v.trial(d, law, rg2, other, 19)
            np.testing.assert_allclose(gains[:, 0], original[[0, 2]], atol=1e-10)
            np.testing.assert_allclose(tails[0, :, 0], ps[[0, 2]])
            self.assertTrue((tails >= 1/20).all() and (tails <= 1).all())

    def test_fully_fixed_control(self):
        c = corpus(("AAA", "PPP", "KKK"))
        report = v.exact_endpoints(c)
        self.assertEqual(report["files"], 0)
        self.assertEqual(report["choice_fit"]["tail"], 1.)
        result = v.experiment(c, p.Alternatives(c, "runs"), 3, 5, 2, 9)
        for case, metric, test in product(v.CASES, v.METRICS, v.TESTS):
            self.assertEqual(result[case][metric][test]["positive025"], 0)


if __name__ == "__main__":
    unittest.main()
