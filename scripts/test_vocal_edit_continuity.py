"""Synthetic-only checks for the continuity audit."""
import unittest

import vocal_edit_continuity as vc


class Continuity(unittest.TestCase):
    @staticmethod
    def item(i):
        p = 150*2**(i*30/1200)
        x = dict(pitch80=p, consensus=p, lpc80=[500, 1400, 2500, 3200])
        return dict(a=x.copy(), b=x.copy(), i=i, run=1, rate=1.)

    def test_endpoints_are_not_interior_continuity(self):
        data = [self.item(i) for i in range(6)]
        self.assertTrue(vc.dynamics(data, "pitch80")[0]["smooth"])
        data[2]["a"]["pitch80"] = None
        result = vc.dynamics(data, "pitch80")[0]
        self.assertTrue(result["agree"])
        self.assertFalse(result["smooth"])
        data[-1]["run"] = 2
        self.assertFalse(vc.dynamics(data, "pitch80"))

    def test_band_boundaries(self):
        self.assertIsNone(vc.bucket(74.9))
        self.assertEqual(vc.bucket(-75), "75_to_300")
        self.assertEqual(vc.bucket(300), "300_to_600")
        self.assertEqual(vc.bucket(600), "other_steep")
        self.assertEqual(vc.bucket(-1201), "near_octave")
        self.assertEqual(vc.bucket(1301), "other_steep")

    def test_all_phases_reconcile(self):
        data = [self.item(i) for i in range(26)]
        data[3]["b"]["consensus"] = None
        data[11]["a"]["lpc80"] = None
        data[17]["a"]["lpc80"] = [650, 1400, 2500, 3200]
        report = vc.summary(data)
        joint = report["lpc_given_pitch_agreement"]
        self.assertEqual((joint["n"], joint["agree"]), (24, 23))
        x = report["consensus"]
        for key in ("n", "agree"):
            self.assertEqual(sum(v[key] for v in x["phases_100ms"]), x["total"][key])
            change = x["changes"]
            self.assertEqual(sum(v[key] for v in change["smooth_phases_200ms"]),
                             change["smooth"][key])


if __name__ == "__main__":
    unittest.main()
