"""Exercise the metadata benchmark offline, with an optional local snapshot check."""
import json
from pathlib import Path
import tempfile
import unittest

import vocal_meter as vm


class MeterTests(unittest.TestCase):
    def test_projection_drops_text_and_normalizes_durations(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "metadata.csv"
            source.write_text('text,file_name,session,n_syll,duration,meter,take\n'
                              '"a,b",audio/one.wav,a,2,1.2,anuṣṭubh,1\n'
                              'c,audio/two.wav,b,3,1,,2\n', encoding="utf-8")
            data = vm.extract_bytes(vm.read_clips(source))
            self.assertEqual(data.decode(), "file_name,session,n_syll,duration,meter\n"
                             "audio/one.wav,a,2,1.200,anuṣṭubh\n"
                             "audio/two.wav,b,3,1.000,\n")

    def test_holdout_uses_other_sessions_and_pools_errors_by_clip(self):
        clips = [vm.Clip("one", "a", 2, 1., ""), vm.Clip("two", "a", 3, 1., ""),
                 vm.Clip("three", "b", 8, 2., "meter")]
        stats = vm.benchmark(clips)
        folds = stats["held_out_sessions"]
        self.assertEqual(folds["a"]["train_median_rate"], 4.)
        self.assertEqual(folds["b"]["train_median_rate"], 2.5)
        self.assertEqual(folds["b"]["train_constant"], 3)
        self.assertEqual(stats["duration_only"]["mae"], (2 + 1 + 3) / 3)
        self.assertEqual(stats["constant_count"]["absolute_error_sum"], 6 + 5 + 5)
        self.assertEqual(stats["missing_meter"], 2)
        with self.assertRaises(ValueError):
            vm.benchmark(clips[:2])

    def test_round_half_up_and_zero_error(self):
        clips = [vm.Clip("one", "a", 5, 2., ""), vm.Clip("two", "b", 3, 1., "")]
        scores = vm.benchmark(clips)["duration_only"]
        self.assertEqual(scores["exact"], 1)
        self.assertEqual(scores["mae"], .5)

    def test_reject_malformed_or_duplicate_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.csv"
            for text in ("a,g,2,nan,", "a,g,0,1,", "a,g,1,0,", "a,,1,1,",
                         "a,g,2,1,\na,h,2,2,", "a,g,2,1", "a,g,2,1,,extra"):
                with self.subTest(row=text), self.assertRaises(ValueError):
                    path.write_text("file_name,session,n_syll,duration,meter\n" + text,
                                    encoding="utf-8")
                    vm.read_clips(path)

    def test_snapshot_mismatch_does_not_overwrite_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, extract, output = (Path(tmp) / name for name in ("s.csv", "x.csv", "out.json"))
            source.write_text("file_name,session,n_syll,duration,meter\na,g,1,1,\nb,h,2,1,\n")
            extract.write_bytes(b"original")
            with self.assertRaisesRegex(ValueError, "snapshot mismatch"):
                vm.run(source, extract, output)
            self.assertEqual(extract.read_bytes(), b"original")
            self.assertFalse(output.exists())

    @unittest.skipUnless(vm.EXTRACT.is_file(), "local CC BY 4.0 extract unavailable")
    def test_local_snapshot_and_rebuild(self):
        with tempfile.TemporaryDirectory() as tmp:
            extract, output = Path(tmp) / "rebuilt.csv", Path(tmp) / "out.json"
            stats = vm.run(vm.EXTRACT, extract, output)
            self.assertEqual(extract.read_bytes(), vm.EXTRACT.read_bytes())
            self.assertEqual(json.loads(output.read_text(encoding="utf-8")), stats)
            self.assertEqual((stats["clips"], stats["sessions"]), (703, 10))
            self.assertEqual(stats["annotated_syllables"], 34880)
            self.assertEqual(stats["seconds"], 9496.406)
            self.assertEqual(stats["duration_only"]["absolute_error_sum"], 2504)
            self.assertEqual(stats["constant_count"]["absolute_error_sum"], 7620)


if __name__ == "__main__":
    unittest.main()
