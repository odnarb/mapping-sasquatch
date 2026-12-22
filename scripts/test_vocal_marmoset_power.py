"""Offline, synthetic tests for sparse marmoset controls."""
from collections import Counter
from itertools import permutations, product
from dataclasses import replace
import unittest

import numpy as np

import vocal_marmoset_power as p
import vocal_marmoset as m


def fixture(word=None):
    rows = []
    words = ["PA", "AAA", "AKPA", "AAAP", "AKPRAA", "AKP"]
    for j, (x, y) in enumerate(product("abc", "def")):
        for i in range(6):
            a, b = (x, y) if i%2 else (y, x)
            rows.append(m.Bout(str(len(rows)), a, b, "before", i//2 + 1,
                               word or words[(i+j)%6], copies=1 + (i%2)))
    return rows


def laws(c):
    return {name: p.Alternatives(c, name) for name in p.MODES}


class MarmosetPowerTests(unittest.TestCase):
    def test_repeat_only_law_matches_brute_force(self):
        start, repeat = p.generator(fixture())
        for word in ("AAA", "AAP", "APAPA", "AAKKP", "AKPRAA", "AKPAAP"):
            for fix in (False, True):
                def diag(w):
                    return Counter(i for i, j in zip(w, w[1:]) if i == j)
                mass = Counter()
                for order in set(permutations(word)):
                    if diag(order) != diag(word):
                        continue
                    if fix and (order[0], order[-1]) != (word[0], word[-1]):
                        continue
                    values = p.table(order)
                    prob = start[m.ALPHABET.index(order[0])]
                    mass[tuple(values)] += prob * np.prod(repeat.ravel()**values)
                tables, weight = p.support(word, fix, start, repeat)
                actual = Counter()
                for t, w in zip(tables, weight):
                    actual[tuple(t)] += w
                self.assertEqual(set(mass), set(actual))
                for k in mass:
                    self.assertAlmostEqual(mass[k]/sum(mass.values()), actual[k])
                if fix:
                    self.assertAlmostEqual(np.ptp(weight), 0)

    def test_whole_bouts_unique_animals_and_recording_boundaries(self):
        c = p.Corpus(fixture())
        self.assertEqual(len(c.matchings), 6)
        rng = np.random.default_rng(40)
        for pairs, budget in ((3, 7), (3, 20), (9, 40)):
            for _ in range(30):
                ix = c.sample(pairs, budget, rng)
                self.assertEqual(len(ix), len(set(ix)))
                self.assertEqual(len(set(c.pair[ix])), pairs)
                self.assertEqual(len({v for i in ix for v in c.rows[i].dyad}), 6)
                d = p.Design(c, ix)
                self.assertEqual(d.train.sum(), sum(len(c.rows[i].word)-1 for i in ix))
                np.testing.assert_allclose(d.test.sum(1), 1)
                np.testing.assert_array_equal(d.disjoint.sum(1), 2 if pairs==3 else 4)
                for pair in set(c.pair[ix]):
                    part = ix[c.pair[ix] == pair]
                    selected = Counter(c.recording[part])
                    self.assertLessEqual(sum(n<2 for n in selected.values()), 1)

    def test_exact_identity_with_reference_prediction(self):
        c = p.Corpus(fixture())
        rng = np.random.default_rng(107)
        for ix in (np.arange(len(c.rows)), c.sample(3, 28, rng), c.sample(9, 60, rng)):
            d = p.Design(c, ix)
            rows = [c.rows[i] for i in ix]
            known = np.concatenate([m.edges(r.word) for r in rows])[None, :]
            truth = m.Design(rows).scores(known)[False, "dyad"][0, :, 2].mean()
            self.assertAlmostEqual(d.score(d.train, d.test), truth)
            for law in laws(c).values():
                self.assertAlmostEqual(d.trial(law, rng, 13)[1][0], truth)

    def test_exact_conditional_tail_matches_direct_computation(self):
        c = p.Corpus(fixture("AAP"))
        ix = np.array([0, 24, 48])
        c.rows[ix[1]] = replace(c.rows[ix[1]], word="AKP")
        c = p.Corpus(c.rows)
        law = p.Alternatives(c, "runs")
        d = p.Design(c, ix)
        n, scores, tails, exact = d.trial(law, np.random.default_rng(1), 30)
        self.assertEqual(n, 3)
        self.assertTrue(exact)
        rows = [c.rows[i] for i in ix]
        all_options = [m.run_choices(row.word, False) for row in rows]
        ref = m.Design(rows)
        null = np.array([np.concatenate(parts) for parts in product(*all_options)])
        direct = ref.scores(null)[False, "dyad"][:, :, 2].mean(1)
        for x, tail in zip(scores, tails):
            self.assertAlmostEqual(tail, np.mean(direct >= x - 1e-10))
        self.assertFalse(d.trial(law, np.random.default_rng(1), 3)[3])

    def test_constant_data_preserves_ties_and_is_not_a_discovery(self):
        c = p.Corpus(fixture("AAA"))
        result = p.analyze(c, laws(c), 3, 7, trials=5, draws=9)
        for mode in p.MODES:
            self.assertEqual(result[mode]["no_movable"], 5)
            for case in p.SCENARIOS:
                self.assertEqual(result[mode][case]["positive"], 0)
                self.assertEqual(result[mode][case]["tail05"], 0)

    def test_reproducibility_and_guards(self):
        c = p.Corpus(fixture())
        known = laws(c)
        self.assertEqual(p.analyze(c, known, 3, 22, 10, 9),
                         p.analyze(c, known, 3, 22, 10, 9))
        for args in ((3, 2), (6, 80), (9, 10000)):
            with self.assertRaises(ValueError):
                c.sample(*args, np.random.default_rng(22))
        with self.assertRaises(ValueError):
            p.Corpus([*c.rows, c.rows[0]])
        with self.assertRaises(ValueError):
            p.Design(c, np.arange(8))
        with self.assertRaises(ValueError):
            p.analyze(c, known, 3, 7, 5, 0)


if __name__ == "__main__":
    unittest.main()
