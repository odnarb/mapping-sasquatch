"""Offline checks for masked listening sessions. No source recordings needed."""
import base64
import csv
import io
import json
import shutil
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

import vocal_review as review


def fixture(i):
    return dict(id=f"hidden-{i}", role=f"role-{i%3}", path="hidden.wav",
                start_s="0.1", end_s="0.3", channel=str(i%2))


class ReviewTests(unittest.TestCase):
    def test_reproducible_sampling(self):
        rows = [fixture(i) for i in range(25)]
        chosen = review.select(rows, seed=5, limit=9, repeats=2)
        self.assertEqual(chosen, review.select(rows, 5, 9, 2))
        self.assertEqual(len(chosen), 11)
        self.assertEqual(len({r["id"] for r in chosen}), 9)
        self.assertEqual(len({r["role"] for r in chosen}), 3)
        self.assertTrue(all(x != y for x,y in zip(chosen, chosen[1:])))

    def test_invalid_inputs(self):
        row = fixture(0)
        with self.assertRaises(ValueError):
            review.select([row, row], 5, 2, 0)
        for overrides in (dict(channel=2), dict(path="../outside.wav"), dict(path="10 911 Call.mp3")):
            with self.assertRaises(ValueError):
                review.media([dict(row, **overrides)], Path("."))

    @unittest.skipUnless(shutil.which("ffmpeg"), "Requires ffmpeg")
    def test_mask_and_channel_alignment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            x = np.zeros((review.RATE,2),dtype="<i2")
            x[2000,1]=10000
            with wave.open(str(root / "hidden.wav"), "wb") as f:
                f.setparams((2, 2, review.RATE, 0, "NONE", "not compressed"))
                f.writeframes(x.tobytes())
            page, key, count = review.build([fixture(0),fixture(1)],root,root,repeats=0)
            html = page.read_text(encoding="utf-8")
            self.assertNotIn("hidden.wav",html)
            self.assertNotIn("hidden-0",html)
            self.assertNotIn("role-1",html)
            clips = json.loads(html.split('type="application/json">')[1].split('</script>')[0])
            self.assertEqual(len(clips),count)
            with key.open(encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    clip = clips[int(row["trial"])-1]
                    self.assertEqual(clip["seconds"],0.2)
                    self.assertTrue(base64.b64decode(clip["plot"]).startswith(b"\x89PNG"))
                    with wave.open(io.BytesIO(base64.b64decode(clip["sound"]))) as w:
                        pcm = np.frombuffer(w.readframes(w.getnframes()),"<i2")
                        expected=x[1600:4800,int(row["channel"])]
                        np.testing.assert_array_equal(pcm,expected)
