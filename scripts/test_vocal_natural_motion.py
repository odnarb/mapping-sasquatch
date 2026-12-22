"""Synthetic-only tests of natural-control bookkeeping and dry selection."""
import json
import unittest

import numpy as np

import vocal_natural_motion as nm


class NaturalMotion(unittest.TestCase):
    def test_center_padding_and_shifts(self):
        y = np.arange(3277, dtype=float)
        z = nm.center(y)
        self.assertAlmostEqual(np.std(z), 1.)
        self.assertAlmostEqual(np.mean(z), 0.)
        left = (nm.N-len(y))//2
        self.assertTrue(np.all(z[:left] == 0))
        self.assertTrue(np.all(z[left+len(y):] == 0))
        for hops in (3, -4):
            back = nm.shift(nm.shift(z, hops), -hops)
            np.testing.assert_array_equal(z, back)
        for bad in (np.ones(nm.N+1), np.zeros(70)):
            with self.assertRaises(ValueError):
                nm.center(bad)

    def test_dry_geometry_keeps_coactivity_separate(self):
        a = np.tile([0., 1., 100.], (nm.F, 1))
        b = np.tile([0., 1., 150.], (nm.F, 1))
        b[:20, 0] = -13.
        b[-8:, 2] = 105.
        active, eligible, ref = nm.geometry(a, b)
        self.assertEqual(nm.longest(active), nm.F)
        self.assertEqual(nm.longest(eligible), nm.F-28)
        self.assertEqual(nm.moving(ref, eligible), [])
        self.assertEqual(nm.longest(np.array([False, False])), 0)

    def test_enrichment_uses_dry_motion_not_longest_alone(self):
        a = np.tile([0., 1., 120.], (nm.F, 1))
        a[:15, 2] = np.linspace(120, 135, 15)
        flat = np.tile([0., 1., 200.], (nm.F, 1))
        dynamic = flat.copy()
        dynamic[:15, 2] = np.linspace(205, 180, 15)
        dynamic[16:, 2] = 0
        key, hops = nm.choose(a, {"flat": flat, "dynamic": dynamic})
        self.assertEqual(key, "dynamic")
        self.assertEqual(hops, 0)
        with self.assertRaises(ValueError):
            nm.choose(a, {})

    def test_ranking_uses_only_calibration_take(self):
        meta, refs = {}, {}
        for i in range(6):
            for j in range(10):
                for group, f in (("fsdd_rank", 100+i*10), ("fsdd_eval", 400-i*10)):
                    key = f"{group}-{i}-{j}"
                    meta[key] = dict(source=i, group=group)
                    refs[key] = np.array([[0., 1., f]])
        ranks = nm.rank_speakers(meta, refs)
        self.assertEqual(list(ranks), list(range(6)))
        self.assertEqual(ranks[5], 150.)

    def test_same_trajectory_and_single_source_counts(self):
        self.assertEqual(nm.movement("a"), nm.movement("a"))
        self.assertNotEqual(nm.movement("b"), nm.movement("a"))
        def row(a):
            return dict(kind="single", a=a, b=None,
                        dry=dict(alarm=False, raw=False, rescue=False),
                        echo=dict(alarm=True, raw=True, rescue=False))
        value = nm.summarize([row("a"), row("b")],
                             {k: dict(file=k, source="reader") for k in ("a", "b")})
        self.assertEqual(value["echo"]["files_raw"], 2)
        self.assertEqual(value["echo"]["sources_raw"], 1)
        self.assertEqual(value["echo"]["raw_lost_to_rescue"], 2)
        self.assertEqual(value["new_after_injection_raw"], 2)

    def test_known_two_sources_report_and_json(self):
        x = np.arange(nm.N)/nm.SR
        phase = np.array([[160+29*np.sin(2*np.pi*x)], [276+41*np.cos(2*np.pi*x)]])
        angle = 2*np.pi*np.cumsum(phase, axis=-1)/nm.SR
        h = np.arange(1., 9.)[:, None]
        a, b = [nm.va.unit(np.sum(np.sin(t*h)/h, axis=0)) for t in angle]
        record = nm.trial(("paired", "test", "a", "b", 0, None, a, b, nm.movement("a")))
        self.assertTrue(record["active_run"])
        self.assertTrue(record["eligible_run"])
        self.assertTrue(record["moving_run"])
        for treatment in ("dry", "echo"):
            stats = record[treatment]
            self.assertLessEqual(stats["agree_frames"], stats["paired_frames"])
            self.assertLessEqual(stats["supported_rescue"], stats["rescue"])
        json.dumps(record, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
