"""Signal-level checks for the independent peak and spectral screens."""
import unittest

import numpy as np

from vocal_segment_controls import fixtures
import vocal_segments as vs
from vocal_stack_noise import add_noise


class Segments(unittest.TestCase):
    def test_paired_noise_power(self):
        rng = np.random.default_rng(44)
        x = rng.normal(size=8192)
        noise = rng.normal(size=len(x))
        for db in (0, 12):
            y = add_noise(x, noise, db)
            self.assertAlmostEqual(20*np.log10(np.linalg.norm(x)/np.linalg.norm(y-x)), db, 5)
        with self.assertRaises(ValueError):
            add_noise(x, noise[:-1], 12)
        with self.assertRaises(ValueError):
            add_noise(x*0, noise, 12)

    def test_invalid_and_silent(self):
        for y in [np.zeros(999), np.zeros((4096, 2)), np.full(4096, np.nan)]:
            with self.assertRaises(ValueError):
                vs.analyze(y)
        for n in (1024, 24000):
            events, counts = vs.analyze(np.zeros(n))
            self.assertEqual(events, [])
            self.assertEqual(counts["spectral"], [])

    def test_cores_order_and_gain(self):
        _, y, _ = next(fixtures())
        events, counts = vs.analyze(y)
        quieter, _ = vs.analyze(.25*y)
        self.assertEqual(counts["mid"], [12, 12, 12])
        self.assertEqual([x["center_s"] for x in events], [x["center_s"] for x in quieter])
        self.assertTrue(all(x["start_s"] < x["center_s"] < x["end_s"] for x in events))
        self.assertTrue(all(a["end_s"] <= b["start_s"] for a, b in zip(events, events[1:])))
        self.assertTrue(all(x["periodic"] and x["spectral_match"] for x in events))

    def test_distant_shallow_valley(self):
        d = np.interp(np.arange(80), [0, 22, 36, 48, 79], [-40, -10, -15, -10, -40])
        events = list(vs.cores(d, [(22, 5), (48, 5)]))
        self.assertEqual(events[0]["end_s"], events[1]["start_s"])
        self.assertFalse(events[0]["deep"])

    def test_separate_high_band(self):
        t = np.arange(vs.SR)/vs.SR
        y = .5*np.sin(2*np.pi*6000*t)*np.exp(-((t-.5)/.05)**2)
        events, _ = vs.analyze(y)
        self.assertEqual([e["band"] for e in events], ["high_only"])
        self.assertAlmostEqual(events[0]["center_s"], .5, delta=.01)

    def test_stereo_and_replay_flags_are_independent(self):
        events, _ = vs.analyze(next(fixtures())[1])
        vs.compare(events, [{**events[0], "center_s": events[0]["center_s"]+.03}, events[1]])
        self.assertEqual(sum(e["other_channel"] for e in events), 2)
        vs.label(events, "clip", [(events[0]["start_s"]-.5, events[0]["start_s"]+.001)])
        self.assertEqual(sum(e["replay_flag"] for e in events), 1)
        self.assertEqual(vs.shortlist(events), [events[1]])

    def test_non_speech_can_trigger_both(self):
        data = {k: vs.analyze(y)[0] for k, y, _ in fixtures() if k.startswith("nonspeech")}
        self.assertTrue(all(e["spectral_match"] for e in data["nonspeech_knock"]))
        self.assertEqual(sum(e["periodic"] for e in data["nonspeech_sweep"]), 12)

    def test_no_empty_rows_or_bad_spacings(self):
        for _, y, _ in fixtures():
            events, counts = vs.analyze(y)
            mid = [e for e in events if e["band"] == "mid"]
            self.assertEqual(len(mid), counts["mid"][1])
            for centers in ([e["center_s"] for e in mid], counts["spectral"], counts["spectral40"]):
                self.assertTrue(np.all(np.diff(centers) >= .08-1e-10))
            self.assertTrue(all(e["end_s"] <= len(y)/vs.SR for e in events))


if __name__ == "__main__":
    unittest.main()
