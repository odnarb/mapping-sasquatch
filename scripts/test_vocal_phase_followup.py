"""CPU checks for packing and event-axis sensitivity analyses."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

import vocal_event_rotation as event
import vocal_packing_phase as packing
import vocal_phase_null as phase


class PhaseFollowup(unittest.TestCase):
    def setUp(self):
        self.x = phase.normalize(np.random.default_rng(18).normal(size=(12, 40, 3)))
        self.groups = np.array([0, 0, 1, 0, 1, 1, 2, 1, 1, 0, 0, 0])

    def test_signed_qr_is_orthogonal_on_contrasts(self):
        basis = event.helmert(7)
        np.testing.assert_allclose(basis.T@basis, np.eye(6), atol=1e-13)
        np.testing.assert_allclose(basis.sum(0), 0, atol=1e-13)
        transforms = event.matrices(basis, np.random.default_rng(930), 256)
        np.testing.assert_allclose(transforms.sum(2), 1, atol=1e-13)
        np.testing.assert_allclose(transforms@transforms.transpose(0, 2, 1),
                                   np.broadcast_to(np.eye(7), transforms.shape), atol=1e-13)
        # The orthogonal contrasts should have no systematic sign preference.
        self.assertLess(np.linalg.norm(transforms.mean(0)-1/7), .4)

    def test_preserved_means_and_time_band_covariance(self):
        y = np.concatenate(list(event.rotations(self.x, self.groups, 15, False, 6)))
        np.testing.assert_array_equal(y[0], self.x)
        for k in np.unique(self.groups):
            rows = self.groups == k
            x = self.x[rows].reshape(rows.sum(), -1)
            for sample in y[1:]:
                z = sample[rows].reshape(rows.sum(), -1)
                np.testing.assert_allclose(z.mean(0), x.mean(0), atol=1e-13)
                np.testing.assert_allclose(z.T@z, x.T@x, atol=1e-12)
        self.assertFalse(np.allclose((y[1]**2).mean((1, 2)), 1.))
        np.testing.assert_array_equal(y[1, 6], self.x[6])

    def test_paired_rescaling_and_batching(self):
        with patch.object(phase, "block_size", return_value=3):
            raw = np.concatenate(list(event.rotations(self.x, self.groups, 15, False, 7)))
        rescaled = np.concatenate(list(event.rotations(self.x, self.groups, 15, True, 7)))
        expected = raw/np.sqrt((raw**2).mean((2, 3), keepdims=True))
        np.testing.assert_allclose(rescaled, expected, atol=1e-13)
        with self.assertRaises(ValueError):
            next(event.rotations(self.x, [], 1, True, 1))

    def test_planted_correspondence_and_degenerate_template(self):
        # Distinct planted copies are a positive control for the search, not
        # a claim about sensitivity to real speech or unknown vocalizations.
        q = self.x[:6]
        z = phase.factors(421, 31)
        noise = np.random.default_rng(886).normal(scale=.01, size=q[:3].shape)
        with patch.object(phase, "distances", phase.reference):
            for common in (False, True):
                x = np.repeat(q[:1], len(q), axis=0) if common else q
                a = phase.normalize(x[[1, 3, 5]]+noise)
                controls = [phase.score(x, a, z, x.mean(0))]
                for rescale in (False, True):
                    batches = event.rotations(x, np.zeros(len(x)), 672, rescale, 31)
                    controls.append(phase.search(batches, a))
                # A shared template alone is held fixed. Ties count against identity.
                for control in controls:
                    for k in phase.METRICS:
                        self.assertEqual(control[k]["rank"], 32 if common else 1)

    def test_greedy_both_directions(self):
        centers = [.4, .7, 1.2, 1.5, 2., 2.3]
        sets = packing.selections(centers)
        np.testing.assert_array_equal(sets["early"], [0, 2, 4])
        np.testing.assert_array_equal(sets["late"], [1, 3, 5])
        self.assertAlmostEqual(packing.coverage(centers, sets["all"])["seconds"], 2.7)
        with self.assertRaises(ValueError):
            packing.selections([1., 1.])

    def test_packing_grid_matches_independent_search(self):
        q, a = self.x[:6], self.x[6:]
        qc = [.4, .7, 1.2, 1.5, 2., 2.3]
        ac = [.9, 1., 1.5, 1.8, 2.5, 2.9]
        z = phase.factors(12, 5)
        with patch.object(phase, "distances", phase.reference):
            report = packing.diagnose(q, a, qc, ac, z)
            self.assertEqual(len(report["grid"]), 9)
            for row in report["grid"]:
                x, y = q[packing.selections(qc)[row["query"]]], a[packing.selections(ac)[row["anchor"]]]
                for k, fixed in zip(phase.METHODS, (0., x.mean(0))):
                    expected = phase.score(x, y, z, fixed)
                    for m in phase.METRICS:
                        self.assertEqual(row["methods"][k][m]["rank"], expected[m]["rank"])
                        self.assertAlmostEqual(row["methods"][k][m]["median"], expected[m]["median"])
            with self.assertRaises(ValueError):
                packing.compare(dict(results=[]), report, False)

    def test_stress_resume_and_version_guard(self):
        with TemporaryDirectory() as tmp, patch.object(phase, "TRIALS", 2):
            path = Path(tmp)/"stress.json"
            seen = []

            def evaluate(q, a, i):
                seen.append(i)
                self.assertEqual((len(q), len(a)), phase.SHAPE)
                return {k: {m: {"rank": 100+i} for m in phase.METRICS} for k in event.METHODS}

            for _ in range(2):
                phase.stress(path, event.METHODS, dict(seed=99), evaluate)
            self.assertEqual(seen, [0]*3+[1]*3)
            self.assertEqual(np.sum(json.loads(path.read_text())["top100"]), 12)
            with self.assertRaises(ValueError):
                phase.stress(path, event.METHODS, dict(seed=98), evaluate)


if __name__ == "__main__":
    unittest.main()
