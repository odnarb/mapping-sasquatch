"""Offline checks for the animal-labeled control analysis. No corpus required."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

import vocal_animal_controls as animals


class AnimalControls(unittest.TestCase):
    def test_weighted_summary_and_one_source_one_vote(self):
        def row(source, path, start, n, queued, stacked):
            return dict(source_id=source, category="test", path=path, start_s=start,
                        samples=16000, mid_4db=queued, high_only=0, queued=queued,
                        spectral40=0, frames=n, periodic=stacked, stacked=stacked)
        data = [row("s1", "a", 5, 100, 4, 50), row("s2", "b", 1, 10, 0, 0),
                row("s1", "c", 2, 15, 0, 0)]
        report = animals.collection(data)
        self.assertEqual(report, animals.collection(data[::-1]))
        all_rows = report["all_clips"]
        self.assertEqual((all_rows["sources"], all_rows["clips"]), (2, 3))
        self.assertEqual(all_rows["sources_with_queue"], 1)
        self.assertEqual(all_rows["sources_with_stack"], 1)
        self.assertEqual(all_rows["stack_pct"], 40.)
        self.assertEqual(report["representatives"], ["b", "c"])
        self.assertEqual(report["one_per_source"]["queued"], 0)
        self.assertIsNone(animals.summarize([])["stack_pct"])

    def test_mono_silence_and_single_harmonic_source(self):
        t = np.arange(16000)/16000
        silence = animals.measure_clip("silence", np.zeros_like(t))
        self.assertEqual((silence["frames"], silence["stacked"], silence["queued"]), (94, 0, 0))
        burst = np.exp(-((t-.5)/.07)**2)
        x = .2*burst*sum(np.sin(2*np.pi*f*t) for f in [200, 400, 800])
        tone = animals.measure_clip("one-source", x)
        self.assertGreater(tone["stacked"], 0)
        self.assertEqual(tone["queued"], 1)

    def test_metadata_validation_before_measurement(self):
        with TemporaryDirectory() as temp:
            base = Path(temp)
            (base/"x.wav").write_bytes(b"sample")
            sha = hashlib.sha256(b"sample").hexdigest()
            header = "relative_path,category,source_id,sha256\n"
            good = f"x.wav,dog,1,{sha}\n"
            for record in (good+good, "x.wav,dog,1,wrong\n", "../x.wav,dog,1,z\n",
                           f"x.wav,,1,{sha}\n", "other.txt,dog,1,z\n"):
                (base/"provenance.csv").write_text(header+record, encoding="utf-8")
                with self.assertRaises(ValueError):
                    list(animals.catalog(base))
            (base/"provenance.csv").write_text(header+good, encoding="utf-8")
            self.assertEqual(list(animals.catalog(base))[0]["sha256"], sha)

    def test_ape_manifest_and_short_clip(self):
        header = "file_name,species,call,clip_id,recording,start_seconds,duration_seconds,recorded_by\n"
        content = ("audio/x.flac,Bonobo,Laugh,x,r1,2,0.06,recordist\n"
                   "audio/y.flac,Bonobo,Laugh,y,r1,4,1,recordist\n")
        with TemporaryDirectory() as temp:
            base = Path(temp)
            ape = base/"apecalls"
            (ape/"audio").mkdir(parents=True)
            for name in ("x", "y"):
                (ape/"audio"/(name+".flac")).write_bytes(name.encode())
            manifest = ape/"metadata.csv"
            manifest.write_text(header+content, encoding="utf-8")
            dest = base/"output.json"
            with patch.object(animals, "decode", side_effect=[ValueError(), np.zeros(16000)]):
                result = animals.run(base, dest)
            self.assertEqual(json.loads(dest.read_text(encoding="utf-8")), result)
            self.assertEqual(len(result["skipped"]), 1)
            self.assertEqual(result["collections"]["ApeCalls"]["all_clips"]["sources"], 1)
            with patch.object(animals, "decode", side_effect=[ValueError(), ValueError()]):
                with self.assertRaises(ValueError):
                    animals.run(base, dest)
            self.assertEqual(json.loads(dest.read_text(encoding="utf-8")), result)
            for bad in [content.replace("audio/x", "x"), content.replace("0.06", "nan")]:
                manifest.write_text(header+bad, encoding="utf-8")
                with self.assertRaises(ValueError):
                    list(animals.catalog(base))


if __name__ == "__main__":
    unittest.main()
