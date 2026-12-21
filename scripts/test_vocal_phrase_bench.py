"""Synthetic-only invariants for the speaker-held-out phrase benchmark."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

import vocal_phrase_bench as bench
from vocal_matched_phrase import LEVEL


class PhraseBenchTests(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(42)

    def test_disjoint_design_and_matched_blocks(self):
        self.assertEqual(len(set(bench.VOICE.values())), 3)
        words = [set(" ".join(families).split()) for families in bench.FAMILIES.values()]
        self.assertFalse(words[0] & words[1])
        carriers = sum(bench.CARRIERS.values(), ())
        self.assertEqual(len(set(carriers)), len(carriers))
        for stage in bench.FAMILIES:
            jobs = list(bench.jobs(stage))
            n = len(bench.FAMILIES[stage])
            c = len(bench.CARRIERS[stage])
            self.assertEqual(len(set(j["id"] for j in jobs)), n*(3+5*c))
            anchors = [j for j in jobs if j["split"] == "anchor"]
            self.assertEqual(len(anchors), 3*n)
            self.assertTrue(all(j["step"] == 4 and j["variant"] == 0 for j in anchors))
            probes = [j for j in jobs if j["split"] == stage]
            for i in range(0, len(probes), 5):
                block = probes[i:i+5]
                self.assertEqual([j["variant"] for j in block], list(range(5)))
                self.assertEqual(len({(j["voice"], j["rate"], j["step"], j["family"],
                                       j["text"][:j["start"]], j["text"][j["after"]:])
                                      for j in block}), 1)
                a, b, c, d = bench.FAMILIES[stage][block[0]["family"]].split()
                observed = [(j["text"][j["start"]:j["second"]-1],
                             j["text"][j["second"]:j["after"]-1]) for j in block]
                self.assertEqual(observed, [(a,b), (b,a), (c,b), (a,d), (c,d)])

    def test_simulated_rooms_and_noise_match_each_block_at_fixed_level(self):
        block = np.tile(self.rng.normal(size=bench.PREFIX+bench.LENGTH), (5, 1))
        for condition in ("clean", *bench.DEGRADED, bench.STRESS):
            x = bench.scenario(block, condition, 7)
            self.assertEqual(x.shape, (5, bench.LENGTH))
            np.testing.assert_allclose(np.sqrt((x*x).mean(1)), LEVEL, atol=1e-12)
            np.testing.assert_allclose(x, np.tile(x[0], (5, 1)), atol=1e-12)
            np.testing.assert_array_equal(bench.scenario(block, condition, 7), x)
            if condition != "clean":
                self.assertGreater(np.linalg.norm(x-bench.scenario(block, condition, 8)), 0)
        with self.assertRaises(ValueError):
            bench.scenario(block[:, :-1], "clean", 1)
        with self.assertRaises(ValueError):
            bench.scenario(block, "unknown", 1)

    def test_soft_rank_ties_and_channel_scale(self):
        x = self.rng.normal(size=(3, 80, 24))**2
        np.testing.assert_array_equal(bench.soft_rank(np.ones_like(x)), 0.)
        scale = np.arange(1, 25)
        np.testing.assert_allclose(bench.soft_rank(x), bench.soft_rank(scale*x), atol=1e-11)

    def test_baseline_matches_original_and_all_use_nine_positions(self):
        x = self.rng.normal(size=(5, bench.LENGTH))
        starts, original = bench.vp.features(x[0])
        np.testing.assert_array_equal(starts, bench.STARTS)
        features = bench.windows(x)
        for name in ("spectrum", "energy"):
            np.testing.assert_allclose(features[name][0], original[name], atol=1e-10)
        scores = bench.compare(features, {k: v[:3] for k, v in features.items()})
        self.assertEqual(set(scores), {*bench.METHODS, *bench.EXTRA})
        for key, values in scores.items():
            self.assertEqual(values.shape, (1, 5, 9))
            self.assertTrue(np.isfinite(values).all())
            if key.endswith("_contrast"):
                np.testing.assert_allclose(np.median(values, axis=-1), 1.)

    def test_unordered_control_ignores_order(self):
        x = self.rng.normal(size=(3, bench.vp.WIDTH, 5))
        y = x[:, ::-1]
        distances = bench.unordered_distances(y, x)
        np.testing.assert_allclose(distances.diagonal(), 0, atol=1e-12)
        np.testing.assert_allclose(distances, bench.unordered_distances(x, x), atol=1e-12)
        self.assertTrue(np.all(bench.vp.distances(y, x).diagonal() > 0.1))

    def test_capacity_controlled_cutoff_including_ties(self):
        for values in (self.rng.integers(0, 10, (25, 5)),
                       self.rng.normal(size=(20, 5)), np.ones((5, 5))):
            cutoff = bench.fit_cutoff(values)
            summary = bench.summary(values, cutoff)
            self.assertLessEqual(summary["false"], bench.FALSE_CAP*len(values)*4)
            for candidate in np.unique(values):
                test = bench.summary(values, candidate)
                if test["false"] <= bench.FALSE_CAP*len(values)*4:
                    self.assertGreaterEqual(summary["balanced"]+1e-12, test["balanced"])
            self.assertGreaterEqual(summary["balanced"], .5)
        for invalid in (np.zeros((3, 4)), np.zeros(5), np.empty((0, 5)), np.full((5, 5), np.nan)):
            with self.assertRaises(ValueError):
                bench.fit_cutoff(invalid)

    def test_calibration_ignores_the_positive_clip_covariates_and_scores(self):
        stats = self.rng.normal(size=(4, 7, 5, 5))
        scores = self.rng.normal(size=(4, 7, 5))
        model = bench.fit_ridge(stats, scores)
        stats[:, :, 0] = 1000.
        scores[:, :, 0] = -1000.
        self.assertEqual(model, bench.fit_ridge(stats, scores))

    def test_no_fold_leakage_and_ineligible_controls(self):
        scores = {name: {c: self.rng.normal(size=(6, 4, 5, 5 if name == "nuisance" else 9))
                         for c in bench.DEGRADED}
                  for name in (*bench.METHODS, *bench.EXTRA, "nuisance")}
        # Perfect orderless scores cannot win the candidate search.
        for name in bench.EXTRA:
            for c in bench.DEGRADED:
                scores[name][c][:, :, 0, :] = -1000.
        before = bench.select(scores)
        self.assertNotIn("bag_", before["method"])
        self.assertNotEqual("nuisance_only", before["method"])
        for group in scores.values():
            for probes in group.values():
                probes[0] = 100*self.rng.normal(size=probes[0].shape)
        after = bench.select(scores)
        for name, result in before["selection"].items():
            self.assertEqual(result["folds"][0]["cutoff"],
                             after["selection"][name]["folds"][0]["cutoff"])
        bench.extend(scores, before)
        self.assertEqual(set(scores), set(before["selection"]))
        self.assertEqual(scores["nuisance_only"]["room"].shape, (6, 4, 5, 1))
        self.assertEqual(scores["adjusted_rank_contrast"]["room"].shape, (6, 4, 5, 9))

    def test_family_sign_flip_and_holm(self):
        self.assertEqual(bench.sign_flip(np.ones(8)), 2/256)
        self.assertEqual(bench.sign_flip(np.zeros(8)), 1.)
        reports = {k: {"families": [{"balanced": float(k in bench.ORDERLESS)}]*8}
                   for k in (*bench.BASELINES, *bench.ORDERLESS, *bench.ORDERLESS.values())}
        comparisons = bench.comparisons(reports, bench.ORDERLESS)
        self.assertEqual(len(comparisons), 8)
        for item in comparisons.values():
            self.assertEqual(item["holm"], 8*2/256)

    def test_refuse_to_read_holdout_after_source_or_cutoff_change(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"selection.json"
            lock = {"source_sha256": "frozen", "cutoff": 0.5}
            lock["selection_sha256"] = bench.fingerprint(lock)
            path.write_text(json.dumps(lock), encoding="utf8")
            self.assertEqual(bench.load_lock(path, "frozen"), lock)
            with self.assertRaises(ValueError):
                bench.load_lock(path, "changed")
            lock["cutoff"] = 0.7
            path.write_text(json.dumps(lock), encoding="utf8")
            with self.assertRaises(ValueError):
                bench.load_lock(path, "frozen")


if __name__ == "__main__":
    unittest.main()
