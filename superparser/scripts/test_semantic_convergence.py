import unittest
from scripts.semantic_convergence import graph_features, evaluate, ablate

class ConvergenceTests(unittest.TestCase):
    def test_reading_support_not_path_count(self):
        p={"native_rank":1,"path":[{"kind":"variable"}]}
        f=graph_features([p,p,{"native_rank":2,"path":[{"kind":"hcons"}]}],4)
        self.assertEqual(f["reading_support"],2)
        self.assertEqual(f["reading_fraction"],.5)
        self.assertEqual(f["variable_support"],1)
        self.assertEqual(f["scope_support"],1)

    def test_missing_gold_in_denominator(self):
        row={"groups":{"head":{"gold":[[0,1],[0,2]],"candidates":[{"key":[0,1]},{"key":[0,3]}]}}}
        out=evaluate([row],"head",[[.9,.8]],.5)
        self.assertEqual(out["matched"],1)
        self.assertEqual(out["missed"],1)
        self.assertEqual(out["unmatched"],1)

    def test_ablation(self):
        f={"hanlp:present":1,"reading_support":3,"distance":2}
        self.assertEqual(ablate(f,"srl_only"),{"hanlp:present":1,"distance":2})
        self.assertEqual(ablate(f,"native_only"),{"reading_support":3,"distance":2})
