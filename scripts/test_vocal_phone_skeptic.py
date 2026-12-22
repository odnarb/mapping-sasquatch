import unittest
from types import SimpleNamespace

import numpy as np

import vocal_phone_skeptic as s


def example(prompt,with_gap=False):
    f = np.arange(121*24).reshape(121,24)
    times = np.arange(121)*.005
    labels = [(0,.05,"pau"),(.05,.1,"a"),(.1,.15,"b"),(.15,.2,"c"),
              (.2,.25,"ssil" if with_gap else "d"),(.25,.3,"e"),
              (.3,.35,"f"),(.35,.4,"g"),(.4,.55,"pau")]
    return prompt,labels,f,times


class Audit(unittest.TestCase):
    def test_template_slots(self):
        first = example(1,True)
        raw = s.extract([first],3)
        np.testing.assert_array_equal(raw.tag,["a b c","e f g"])
        np.testing.assert_array_equal(raw.offset,[0,3])
        np.testing.assert_array_equal(raw.count,[6,6])
        self.assertTrue(raw.pause.all())
        self.assertTrue(raw.spills.all())
        crop = s.extract([first],3,crop=True)
        np.testing.assert_array_equal(crop.mel[0,0],first[2][13])
        np.testing.assert_array_equal(crop.mel[0,-1],first[2][37])
        original = s.frozen.bank([first],3)
        np.testing.assert_array_equal(raw.clips().series,original.series)

    def test_trial_ignores_same_prompt_and_shares_ties(self):
        a = SimpleNamespace(tag=np.array(["x","z"]),prompt=np.array([1,1]))
        b = SimpleNamespace(tag=np.array(["z","y","x"]),prompt=np.array([1,2,2]))
        best,yes,c,tie = s.trial(a,b,np.array([[0.,1,1],[0.,1,2]]))
        np.testing.assert_array_equal(best,[1,1])
        np.testing.assert_array_equal(yes,[True,False])
        np.testing.assert_array_equal(c,[.5,0.])
        np.testing.assert_array_equal(tie.sum(1),[2,1])

    def test_budget(self):
        d = np.array([1.,2.,2.,2.,3.])
        c = np.array([1.,1.,0.,0.,1.])
        self.assertEqual(s.budget_credit(d,c,0),0.)
        self.assertAlmostEqual(s.budget_credit(d,c,3),1.+2/3)
        self.assertAlmostEqual(s.budget_credit(d,c,5),3.)

    def test_lookup_counts_ties_without_consuming_labels(self):
        a = SimpleNamespace(tag=np.array(["x","z"]),prompt=np.array([1,1]),
                            count=np.array([5,5]),offset=np.array([0,1]))
        b = SimpleNamespace(tag=np.array(["x","z","y"]),prompt=np.array([1,1,2]),
                            count=np.array([5,5,5]),offset=np.array([0,1,0]))
        self.assertEqual(s.lookup(a,b,True),(2,2.))
        self.assertEqual(s.lookup(a,b,False),(2,1.5))

    def test_votes_track_query_and_gallery_voice(self):
        calls = [(0,0,1,"a",True),(0,0,2,"a",True),(0,0,3,"b",False),
                 (3,0,1,"a",True),(0,1,2,"b",False)]
        votes = s.votes(calls)
        self.assertEqual(votes[1],{"groups":4,"correct":2})
        self.assertEqual(votes[2],{"groups":1,"correct":1})
        self.assertEqual(votes[3],{"groups":0,"correct":0})
        with self.assertRaises(ValueError):
            s.votes(calls+[calls[0]])

    def test_rotation_conserves_positions_and_occurrence_counts(self):
        a = s.extract([example(1),example(2)],3)
        b = a.select([1,2])
        # One speaker missing a three-phone window crossing a pause.
        b = s.Slots(*(np.delete(t,2,axis=0) for t in vars(b).values()))
        ids,tags,cells = s.template_grid([a,b])
        draws = s.rotations(tags,cells,30,np.random.default_rng(17))
        self.assertTrue(np.any(draws!=tags))
        for x in draws:
            for slot,bank in zip(ids,[a,b]):
                for p in (1,2):
                    ix = slot[bank.prompt==p]
                    self.assertCountEqual(x[ix],tags[ix])
            for i,j in [(0,1),(1,0)]:
                valid = [a,b][i].prompt[:,None]!=[a,b][j].prompt
                def n(z):
                    return int((valid & (z[ids[i]][:,None]==z[ids[j]])).any(1).sum())
                self.assertEqual(n(x),n(tags))

    def test_no_shared_prompts_in_adaptation(self):
        with self.assertRaises(ValueError):
            s.evaluate([], [1,2], [2,3], speaker_train=True)

    def test_reciprocal_and_overlapping_hit_counts(self):
        pairs = [((1,2,0),(3,5,1)),((3,5,1),(1,2,0)),((1,2,1),(3,5,0)),
                 ((1,3,2),(3,6,1)),((1,6,2),(3,9,0)),((1,6,2),(3,10,0))]
        self.assertEqual(s.distinct_hits(pairs,3),
                         dict(unique_clip_pairs=5, mutual_pairs=1, unique_template_pairs=4,
                              overlapping_runs_collapsed=3))


if __name__=="__main__":
    unittest.main()
