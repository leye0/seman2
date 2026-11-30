import unittest
from collections import Counter
from scripts.roleset_ranking import feature, ablate, top_set, measure

class RankingTests(unittest.TestCase):
    def test_prior_and_context_separate(self):
        ev={"lemma":"run","wordnet_senses":[{"rank":1,"sense":{"score":.8}}],"candidates":[{}]}
        c={"roleset":"run.02","matches":[{"sense_rank":1,"shared_frames":["f"]}],
           "best_support_rank":1,"verbatlas_frames":["f"]}
        f=feature(ev,c,Counter({("run","run.02"):2}),Counter({"run":4}))
        self.assertEqual(f["prior:frequency"],.5)
        self.assertEqual(f["context:best_score"],.8)
        self.assertNotIn("context:best_score",ablate(f,"frequency"))
        self.assertNotIn("prior:frequency",ablate(f,"context"))

    def test_ties_and_absence(self):
        self.assertEqual(top_set([{"roleset":"a"},{"roleset":"b"}],[0,0]),["a","b"])
        self.assertEqual(top_set([],[]),[])
        row={"gold_roleset":"a","conditions":{"native_lemma":{"candidates":[{"roleset":"a"}]}}}
        r=measure([row],"native_lemma",[["a","b"]])
        self.assertEqual(r["set_covered"],1)
        self.assertEqual(r["unique_correct"],0)
        self.assertEqual(r["ties"],1)
