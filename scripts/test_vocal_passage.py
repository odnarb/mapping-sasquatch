"""Passage benchmark invariants. No speech engine or audio files needed."""
from collections import Counter
import re
import unittest

import numpy as np

import vocal_passage as p


class PassageTests(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(131)

    def test_disjoint_phrases_and_96_unique_matching_contexts(self):
        words = [x for lines in p.FAMILIES.values() for line in lines for x in line.split()]
        old = {x for lines in p.bench.FAMILIES.values() for line in lines for x in line.split()}
        self.assertFalse(set(words) & old)
        self.assertEqual(len(set(words)), 96)
        seen = set()
        for stage in p.FAMILIES:
            design = list(p.jobs(stage))
            n = len(p.FAMILIES[stage])
            self.assertEqual(len(design), 23*n)
            probes = [r for r in design if r["context"] >= 0]
            counts = Counter(r["voice"] for r in probes)
            self.assertEqual(sorted(counts.values()), [10*n, 10*n])
            for j in range(0,len(probes),5):
                rows = probes[j:j+5]
                self.assertEqual([r["variant"] for r in rows], [0,1,2,3,4])
                self.assertEqual(len({(r["rate"],r["voice"],r["tick"]) for r in rows}), 1)
                texts = {(r["text"][:r["start"]],r["text"][r["after"]:]) for r in rows}
                self.assertEqual(len(texts), 1)
                self.assertFalse(seen & texts)
                seen |= texts
                a,b,c,d = p.FAMILIES[stage][rows[0]["family"]].split()
                pair = [(r["text"][r["start"]:r["second"]-1],
                         r["text"][r["second"]:r["after"]-1]) for r in rows]
                self.assertEqual(pair, [(a,b),(b,a),(c,b),(a,d),(c,d)])
        self.assertEqual(len(seen), 96)

    def test_no_accidental_phrase_in_carrier_text(self):
        for stage, families in p.FAMILIES.items():
            for row in p.jobs(stage):
                target = families[row["family"]].split()[:2]
                words = re.findall("[a-z]+",row["text"].lower())
                count = sum(words[i:i+2] == target for i in range(len(words)-1))
                self.assertEqual(count, int(row["variant"] == 0))

    def test_all_57_distinct_positions_and_minimum_of_shared_starts(self):
        pos = np.arange(7)*8+4
        scans = self.rng.random((7,5,7,9))
        for count in p.SIZES:
            values, onset = p.nested(scans, pos, count)
            self.assertEqual(values.shape, (7,5,count*8+1))
            self.assertTrue(((onset >= 0) & (onset < count*8+1)).all())
            original = scans[np.arange(7),:,np.arange(7),4]
            np.testing.assert_array_equal(values[np.arange(7),:,onset], original)
        np.testing.assert_array_equal(values.min(-1), scans.min((-1,-2)))
        np.testing.assert_array_equal(values[:,:,8],np.minimum(scans[:,:,0,8],scans[:,:,1,0]))

    def test_negative_calibration_ignores_targets_and_held_out_channel(self):
        pos = np.arange(7)*8+3
        data = {m: {c: self.rng.random((7,5,7,9)) for c in (*p.FAMILIAR,p.SHIFTED)}
                for m in p.METHODS}
        model = {"selection": {m: {"cutoff": .5} for m in p.METHODS}}
        original = p.calibrate(data,pos,model)
        for probes in data.values():
            probes[p.SHIFTED][:] = -100.
            for c in p.FAMILIAR:
                probes[c][:,0] = -100.
        self.assertEqual(original, p.calibrate(data,pos,model))
        for thresholds in original.values():
            self.assertLessEqual(thresholds["whole10"], thresholds["short10"])
            self.assertLessEqual(thresholds["whole1"], thresholds["whole10"])

    def test_empirical_cutoff_conservative_on_ties(self):
        values = np.repeat(np.arange(10.), 3)
        for rate in p.RATES:
            cut = p.cutoff(values, rate)
            self.assertLessEqual((values <= cut).mean(), rate)
        with self.assertRaises(ValueError):
            p.cutoff(np.array([np.nan]), .1)

    def test_matching_signal_level_and_identical_room_trace(self):
        y = np.tile(self.rng.normal(size=p.LONG+p.bench.PREFIX), (5,1))
        for name in (*p.FAMILIAR,p.SHIFTED):
            x = p.waveform(y,name,22)
            self.assertEqual(x.shape, (5,p.LONG))
            np.testing.assert_allclose(np.sqrt((x*x).mean(1)), .03)
            np.testing.assert_allclose(x, np.tile(x[0],(5,1)))

    def test_first_crop_score_equal_to_original_benchmark(self):
        x = self.rng.normal(size=(5,p.LONG))
        a = p.bench.windows(p.bench.normalize(self.rng.normal(size=(3,p.bench.LENGTH))))
        model = {"models": {p.METHODS[0]: {"intercept": 2., "coefficients": [.1]*5}}}
        observed = p.score(x,a,model)
        f = p.bench.windows(p.bench.normalize(x[:,:p.bench.LENGTH]))
        raw = p.bench.compare(f,a)
        scores = {m: {"clean": cost} for m,cost in raw.items()}
        scores["nuisance"] = {"clean": f["nuisance"][None]}
        p.bench.extend(scores,model)
        for m in p.METHODS:
            np.testing.assert_allclose(observed[m][:,0], scores[m]["clean"][0],atol=1.e-10)

    def test_timing_and_alarm_accounting(self):
        costs = np.ones((3,5,57))
        costs[np.arange(3),0,[4,29,52]] = 0
        costs[0,1,[0,8,17]] = 0
        costs[1,3,[32]] = 0
        report = p.summarize(costs, np.array([4,28,54]), .5)
        self.assertEqual(report["hits"], 3)
        self.assertEqual(report["localized"], 2)
        self.assertEqual(report["early"], 1)
        self.assertEqual(report["false"], 2)
        self.assertEqual(report["false_starts"], 4)
        self.assertEqual(report["false_merged"], 3)
        self.assertEqual(report["localized_thirds"], [1,1,0])
        self.assertAlmostEqual(report["false_merged_per_hour"], 3*3600/(12*6.4))


if __name__ == "__main__":
    unittest.main()
