import unittest
from collections import Counter
from scripts.roleset_evidence import role_evidence, count

class RoleEvidenceTests(unittest.TestCase):
    def test_no_candidate_is_silently_removed(self):
        class R:
            def propbank(self,id):
                return {"verbatlas_mapping_rows":[[id+">f1","A0>Agent"]] if id!="run.03" else []}
            def wordnet(self,offset,pos):
                return {"matches":[{"frame_id":"f1"}]}
        ev=role_evidence("run",{"run":{"run.01","run.02","run.03"}},R(),
                         [{"id":"run.v.01","offset":1,"pos":"v"}])
        self.assertEqual(len(ev["candidates"]),3)
        self.assertEqual(ev["top_supported_rolesets"],["run.01","run.02"])
        c=Counter()
        count(c,ev,"run.02")
        self.assertEqual(c["best_rank_tied"],1)
        self.assertEqual(c["best_rank_unique_correct"],0)
        self.assertEqual(c["best_rank_set_contains_gold"],1)

    def test_missing_alias_stays_missing(self):
        ev=role_evidence("run",{},None,[])
        c=Counter()
        count(c,ev,"run.01")
        self.assertEqual(c["targets"],1)
        self.assertEqual(c["alias_coverage"],0)
        self.assertEqual(c["best_rank_unmapped"],1)
