"""Offline matched phrase controls. No speech API or recordings required."""
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import wave

import numpy as np

import vocal_matched_phrase as m


class MatchedPhraseTests(unittest.TestCase):
    def test_protocol(self):
        jobs = list(m.design())
        self.assertEqual(Counter(j["split"] for j in jobs),
                         {"anchor": 5, "calibration": 5, "test": 120})
        self.assertEqual(len(m.CARRIERS), len(set(m.CARRIERS)))
        self.assertEqual(len({j["text"] for j in jobs}), len(jobs))
        self.assertEqual(len({j["id"] for j in jobs}), len(jobs))
        for j in jobs:
            self.assertEqual(j["text"][j["start"]:j["after"]-1], j["phrase"])
            self.assertEqual(j["text"][j["second"]:j["after"]-1], j["phrase"].split()[1])
            self.assertTrue(j["text"][j["after"]].isalpha())
        pairs = Counter()
        for i in range(10, len(jobs), 5):
            trial = jobs[i:i+5]
            self.assertEqual(tuple(j["phrase"] for j in trial), m.PHRASES)
            self.assertEqual(len({(j["carrier"], j["rate"], j["offset"]) for j in trial}), 1)
            pairs[trial[0]["rate"], trial[0]["offset"]] += 1
        self.assertEqual(set(pairs.values()), {2})
        self.assertEqual(len(pairs), 12)

    def test_fixed_window_positions(self):
        self.assertEqual(m.LENGTH, 25600)
        self.assertEqual(m.INDEX.shape, (9, 40))
        self.assertEqual(m.INDEX[-1, -1], m.FRAMES-1)
        with TemporaryDirectory() as folder:
            path = Path(folder)/"test.wav"
            audio = np.zeros(m.LENGTH+5000, "<i2")
            audio[10000] = 16384
            with wave.open(str(path), "wb") as f:
                f.setparams((1, 2, 16000, 0, "NONE", ""))
                f.writeframes(audio.tobytes())
            offset = 4
            clip = m.extract(path, [10000, 15000, 18000], offset)
            self.assertEqual(len(clip), m.LENGTH)
            self.assertEqual(clip[m.STARTS[offset]*m.vp.FRAME], .5)
            for bad in ([50, 500, 1000], [10000, 8000, 16000], [12000, 12500, 12800]):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    m.extract(path, bad, offset)

    def test_equivalent_to_original_extractor_when_uncropped(self):
        y = np.random.default_rng(32).normal(size=m.LENGTH)
        original_starts, ref = m.vp.features(m.normalize(y))
        got = m.represent(y, False, 55)
        np.testing.assert_array_equal(m.STARTS, original_starts)
        for k in ref:
            np.testing.assert_allclose(ref[k], got[k], atol=1e-9)

    def test_warp_does_not_survive_time_erasure(self):
        rng = np.random.default_rng(5)
        t = rng.normal(size=(1, 40, 24))
        q = t[:, ::-1]
        anchors, windows = {"spectrum": t}, {"spectrum": q}
        self.assertGreater(m.distance(windows, anchors, "spectrum")[0], 1)
        self.assertAlmostEqual(m.distance(windows, anchors, "mean_spectrum")[0], 0)

    def test_gain_noise_and_length(self):
        y = np.random.default_rng(425).normal(size=m.LENGTH)
        for noisy in (False, True):
            data = m.represent(y, noisy, 255)
            louder = m.represent(y*3, noisy, 255)
            for k in data:
                np.testing.assert_allclose(data[k], louder[k], atol=1e-9)
        self.assertFalse(np.array_equal(m.represent(y, True, 11)["energy"],
                                        m.represent(y, True, 22)["energy"]))
        frames = m.normalize(y.reshape(m.FRAMES, -1))
        np.testing.assert_allclose(np.mean(frames**2, axis=1), m.LEVEL**2)
        with self.assertRaises(ValueError):
            m.represent(np.zeros_like(y), False, 5)
        with self.assertRaises(ValueError):
            m.represent(y[:-1], False, 5)

    def test_counts_and_pairing(self):
        scores = np.full((3, 5, 9), 4.)
        scores[0, 0, 4] = .25  # hit near position 3 and beats all
        scores[1, 0, 1] = .5   # hit but far, ties one negative
        scores[1, 2, 7] = .5
        scores[2, 3, 0] = .1  # missed target and false alarm
        r = m.summarize(scores, .5, [3, 6, 4])
        self.assertEqual([r[k] for k in ("target_hits", "near_onset_hits", "beats_all")],
                         [2, 1, 1])
        self.assertEqual(r["paired_wins"], [2, 1, 2, 2])
        self.assertEqual(r["paired_ties"], [1, 2, 0, 1])
        self.assertEqual(r["negative_hits"], [0, 1, 1, 0])
        with self.assertRaises(ValueError):
            m.summarize(scores[:,:,:8], .5, [3, 6, 4])

    def test_changed_session_rejected_before_processing(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            (path/"marks.json").write_text(json.dumps({"voice": "wrong"}))
            with self.assertRaises(ValueError):
                m.run(path)


if __name__ == "__main__":
    unittest.main()
