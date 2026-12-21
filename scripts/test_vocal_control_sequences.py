"""Corpus-free controls for source-out acoustic sequence diagnostics."""
from dataclasses import replace
import unittest

import numpy as np

import vocal_control_sequences as seq


def clip(name, group):
    x = np.tile(np.eye(4), (3, 1))
    return seq.Clip(name, group, name, x, np.arange(len(x) - 1) % 4)


class ControlSequences(unittest.TestCase):
    def test_held_groups_never_enter_codebook(self):
        clips = [clip("one", "a"), clip("two", "a"), clip("three", "b"), clip("four", "c")]
        train, held, states = next(seq.folds(clips))
        self.assertEqual((train, held), ([2, 3], [0, 1]))
        # Force unseen held spectra outside the entire train cloud.
        changed = [replace(c, spectra=c.spectra * 1000) if c.group == "a" else c for c in clips]
        _, _, states2 = next(seq.folds(changed))
        for i in train:
            np.testing.assert_array_equal(states[i], states2[i])
        a = np.random.default_rng(17).standard_normal((25, 6))
        np.testing.assert_array_equal(seq.codebook(a), seq.codebook(a[::-1]))
        with self.assertRaises(ValueError):
            list(seq.folds(clips[:2]))
        with self.assertRaises(ValueError):
            seq.analyze([clips[0], clips[0]], 9)

    def test_frame_screen_searches_other_offsets_only_outside_group(self):
        frame = b"x" * (4 * seq.WIN)
        x = replace(clip("x", "a"), pcm=frame, centers=(0,))
        y = replace(clip("y", "a"), pcm=b"same" + frame)
        z = replace(clip("z", "b"), pcm=b"diff" + frame)
        self.assertEqual(seq.frame_copies([x, y, z]), [["x", 0, "z"]])

    def test_shuffle_modes_and_identity_row(self):
        rng = np.random.default_rng(2)
        for mode in ["gaps", "shuffle", "interior", "reverse"]:
            order = seq.permutations(7, mode, 29, rng)
            np.testing.assert_array_equal(order[0], np.arange(7))
            self.assertTrue(np.all(np.sort(order, axis=1) == np.arange(7)))
            self.assertTrue(np.any(order[1:] != order[0]))
            if mode == "interior":
                self.assertTrue(np.all(order[:, [0, -1]] == [0, 6]))
            if mode == "reverse":
                self.assertTrue(np.all(np.abs(np.diff(order, axis=1)) == 1))
        with self.assertRaises(ValueError):
            seq.permutations(7, "unknown", 1, rng)

    def test_fit_is_independent_in_every_surrogate_row(self):
        first = np.array([[0, 1, 2, 3], [0, 0, 0, 0]])
        second = np.array([[1, 1], [1, 1]])
        both = np.hstack([seq.pairs(x, False) for x in (first, second)])
        # No transition connects the two clips.
        np.testing.assert_array_equal(both, [[1, 6, 11, 5], [0, 0, 0, 5]])
        np.testing.assert_array_equal(seq.pairs(first, True)[0], [0, 5, 6, 11])
        ratios = seq.gain(both, False)
        np.testing.assert_allclose(ratios[0], seq.gain(both[:1], False)[0])
        self.assertNotEqual(ratios[0, 1], ratios[1, 1])
        self.assertTrue(np.all(ratios[:, 12:] == 0))  # Unobserved context.

    def test_cycle_is_predictable_but_constant_tokens_have_no_shuffle_advantage(self):
        clips = [clip(str(i), str(i)) for i in range(6)]
        result = seq.analyze(clips, repeats=39)
        test = result["tests"]["transition"]
        self.assertGreater(test["bits"], 1.5)
        self.assertEqual(test["tail"], 1/40)
        for key in ("transition_reverse", "transition_fixed_ends"):
            self.assertAlmostEqual(test["bits"], result["tests"][key]["bits"])
        const = [replace(c, spectra=np.tile(np.eye(4)[i % 4], (12, 1)))
                 for i, c in enumerate([clip(str(i), str(i)) for i in range(8)])]
        result = seq.analyze(const, repeats=19)
        self.assertEqual(result["persistence"]["constant_clips"], 8)
        self.assertEqual(result["tests"]["transition"]["tail"], 1.)
        self.assertAlmostEqual(result["tests"]["transition"]["excess"], 0.)

    def test_clips_then_groups_receive_equal_weight(self):
        clips = [clip("one", "a"), clip("two", "a"), clip("three", "b")]
        labels = [np.array([0, 0, 0, 0]), np.array([1, 1]), np.array([0, 0, 0, 0])]
        clips = [replace(c, spectra=c.spectra[:len(x)]) for c, x in zip(clips, labels)]
        scores = seq.score_cv(clips, [([2], [0, 1], labels)], "shuffle", False,
                              0, np.random.default_rng(9))
        fitted = seq.gain(np.array([[0, 0, 0]]), False)[0]
        self.assertAlmostEqual(scores[0, 0], (fitted[0] + fitted[5]) / 2)
        summary = seq.summarize(np.array([[2., 2.], [-1., -1.]]))
        self.assertEqual(summary["bits"], .5)
        self.assertEqual(summary["tail"], 1.)

    def test_holm_monotone_and_capped(self):
        tests = [{"tail": x} for x in (.12, .92, .03, .04)]
        seq.holm(tests)
        np.testing.assert_allclose([r["holm"] for r in tests], [.24, .92, .12, .12])
        tests = [{"tail": .6}, {"tail": .7}]
        seq.holm(tests)
        self.assertEqual([r["holm"] for r in tests], [1., 1.])

    def test_adjacency_penalizes_both_missing_and_extra_events(self):
        truth = [1., 2., 3., 4., 5.]
        times = [1., 2., 4., 4.5, 5.]
        np.testing.assert_array_equal(seq.adjacency(truth, times), [5, 5, 4, 4, 4, 1])
        np.testing.assert_array_equal(seq.adjacency(truth, []), [5, 0, 0, 4, 0, 0])

    def test_paired_detectors_on_slow_positive_controls(self):
        result = seq.pulse_detectors(240, range(6200, 6204))
        oracle = result["arms"]["oracle"]
        self.assertEqual((oracle["matched"], oracle["adjacent"]), (48, 44))
        self.assertGreater(oracle["bits"], 1.)
        for arm in result["arms"].values():
            self.assertGreaterEqual(arm["eligible"], len(result["common_groups"]))
            self.assertLessEqual(arm["adjacent"], arm["observed_pairs"])
            self.assertLessEqual(arm["adjacent"], arm["true_pairs"])

    def test_missing_arm_prevents_paired_scoring(self):
        result = seq.pulse_detectors(110, range(6200, 6204))
        self.assertFalse(result["common_groups"])
        self.assertIsNone(result["arms"]["oracle"]["bits"])
        self.assertGreater(result["arms"]["oracle"]["own_eligible_bits"], 1.)
        self.assertIsNone(result["arms"]["mid4"]["own_eligible_bits"])

    def test_known_cycle_can_be_lost_by_subsampling(self):
        result = seq.pulse_loss(19)
        self.assertEqual(result["known"], 240)
        self.assertEqual(result["observed_pairs"], result["matched"] - 20)
        self.assertLess(result["consecutive_pairs"], result["observed_pairs"])
        self.assertGreater(result["all_bits"] - result["at_detected_subset_bits"], 1.)


if __name__ == "__main__":
    unittest.main()
