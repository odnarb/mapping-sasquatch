"""Synthetic tests for edit orientation, coverage and displaced comparisons."""
from pathlib import Path
import unittest

import numpy as np

import vocal_edit_agreement as ve


class EditAgreement(unittest.TestCase):
    def test_clock_inversion_and_frequency_scaling(self):
        row = dict(file_a="mix", file_b="target", a_start_s="10", a_end_s="15",
                   b_start_s="1", b_end_s="6.05", seconds_b_per_second_a="1.01",
                   method="speed_fit")
        lookup = {Path("mix"): dict(role="mixed", id="mix"),
                  Path("target"): dict(role="target", id="target")}
        edit = ve.overlap(row, lookup)
        self.assertAlmostEqual(edit.reference_s(1.), 10.)
        self.assertAlmostEqual(edit.reference_s(6.05), 15.)
        self.assertAlmostEqual(edit.rate, 1/1.01)
        self.assertAlmostEqual(ve.distance(200., 202., edit.rate)[1], 0.)
        lookup[Path("mix")]["role"] = "target"
        lookup[Path("target")]["role"] = "mixed"
        edit = ve.overlap(row, lookup)
        self.assertAlmostEqual(edit.reference_s(10.), 1.)
        self.assertAlmostEqual(edit.reference_s(15.), 6.05)
        self.assertTrue(ve.distance([505., 1515.], [500., 1500.], edit.rate)[0])

    def test_only_complete_frames_and_map_priority(self):
        a = ve.Edit("test", "a", 0., 1., 1., 1., "fixed")
        b = ve.Edit("test", "b", .1, .3, 1., 2., "native")
        cases = ve.select([a, b, a])
        self.assertEqual(cases, ve.select([b, a]))
        self.assertEqual(len(cases), len({q for q, _ in cases}))
        self.assertTrue(any(x == b for _, x in cases))
        for (_, i), x in cases:
            t = (10+i*ve.HOP)/1000
            self.assertGreaterEqual(t-.04, x.first-1.e-8)
            self.assertLessEqual(t+.04, x.last+1.e-8)
            if .14 < t < .26:
                self.assertEqual(x, b)

    def test_coverage_and_run_discontinuity(self):
        def item(i):
            p = 120. if i < 25 else 230.
            return dict(i=i, run=1, a={"pitch80": p}, b={"pitch80": p}, rate=1.)
        rows = [item(i) for i in range(50)]
        x = ve.agreement(rows, "pitch80")
        self.assertEqual((x["agree"], x["triplets"], x["aligned"], x["displaced"]), (50, 25, 25, 0))
        change = ve.changes(rows, "pitch80")
        self.assertEqual((change["both"], change["agree"]), (5, 5))
        for row in rows[25:]:
            row["run"] = 2
        self.assertEqual(ve.agreement(rows, "pitch80")["triplets"], 0)
        self.assertEqual(ve.changes(rows, "pitch80")["both"], 0)
        rows[2]["b"]["pitch80"] = None
        self.assertEqual(ve.agreement(rows, "pitch80")["both"], 49)

    def test_pitch_consensus_and_silence(self):
        def p(f0):
            return dict(pitch30=f0, pitch80=f0)
        self.assertEqual(ve.consensus(p(150.), p(151.), p(152.)), 151.)
        self.assertIsNone(ve.consensus(p(150.), p(151.), p(170.)))
        self.assertIsNone(ve.consensus(p(150.), p(None), p(155.)))
        self.assertIsNone(ve.features(np.zeros(960)))
        t = np.arange(960)/ve.RATE
        f = ve.features(np.sin(2*np.pi*150*t))
        self.assertAlmostEqual(f["pitch80"], 150.)
        self.assertAlmostEqual(f["pitch30"], 150.)
        with self.assertRaises(ValueError):
            ve.frame(t, .02)

    def test_lpc_tolerance_and_pitch_error(self):
        self.assertTrue(ve.distance([500., 2000.], [550., 2100.], 1.)[0])
        self.assertFalse(ve.distance([500., 2000.], [550., 2101.], 1.)[0])
        self.assertEqual(ve.distance(100., 200., 1.), (False, 1200.))


if __name__ == "__main__":
    unittest.main()
