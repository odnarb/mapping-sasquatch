import unittest
import vocal_edit_graph as g


class GraphTest(unittest.TestCase):
    def test_coverage(self):
        out = g.coverage([(0,2),(1,3)],[(2,4),(6,7)],[(2.1,2.9),(6,6.5)])
        self.assertEqual(out,dict(prior=3,supported=3,combined=5,added=2,prior_only=2,
                                  high_correlation=1.3,core_added=.5))

    def test_isolated_peaks(self):
        rows = [{"start_s":i/10,"raw_r":-.86,"shifts":{"-1":.2,"1":-.4}} for i in range(10)]
        rows[4]["shifts"]["1"] = .8
        self.assertEqual(g.core_blocks({"waveform":rows}),[(.5,1)])

    def test_graph(self):
        inv = {k:dict(path=k, seconds=10, sha256=k) for k in ("a","b")}
        base = lambda a,b:dict(query=a,reference=b,paths=[],source_sha256=a,sha256=b)
        p = dict(first=1.4,last=2.6,rate=1,offset_s=5,waveform=[],n=6,
                 summary=dict(supported=True,median_abs=.78,off_median_abs=.31))
        scans = [base("a","a"),base("b","b"),base("a","b")]
        with self.assertRaises(ValueError):
            g.graphs(inv,[],scans[:2])
        scans[-1]["paths"].append(p)
        scans[0]["paths"].extend([p,p])
        out = g.graphs(inv,[],scans)
        self.assertEqual(out["clocks"]["a"]["combined"]["supported"],4)
        self.assertEqual(out["clocks"]["a"]["cross"]["supported"],2)
        self.assertEqual(out["clocks"]["b"]["combined"]["supported"],2)
        scans[-1]["sha256"] = "z"
        with self.assertRaises(ValueError):
            g.graphs(inv,[],scans)
