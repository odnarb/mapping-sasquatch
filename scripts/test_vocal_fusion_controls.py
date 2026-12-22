"""Source accounting checks for event timing controls."""
import unittest

import numpy as np

import vocal_fusion_controls as controls


class SpecificityTests(unittest.TestCase):
    def test_repeated_clips_count_once_by_source(self):
        rows = []
        for source,length,n in (("a",1,3),("a",2,1),("b",1,0)):
            rows.append(dict(source=source,seconds=length,
                             events={m:list(range(n)) for m in controls.f.NAMES}))
        out = controls.summary(rows)
        m = out["methods"]["combined"]
        self.assertEqual(out["sources"],2)
        self.assertEqual(m["sources_with_events"],1)
        self.assertEqual(m["clips_with_events"],2)
        self.assertEqual(m["events_per_second"],1.)
        self.assertEqual(m["median_clip_rate"],.5)

    def test_silent_input_has_no_predictions(self):
        model = {"name":"combined","intercept":1.,"coefficients":[0.]*22,"cutoff":.5}
        results = controls.apply(np.zeros(16000),{"combined":model})
        self.assertEqual(results["combined"],[])

    def test_no_empty_summary(self):
        with self.assertRaises(ValueError):
            controls.summary([])


if __name__ == "__main__":
    unittest.main()
