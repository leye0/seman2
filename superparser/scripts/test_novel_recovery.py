import unittest
from scripts.novel_recovery import compare,serialize
from scripts.novel_grammar_review import reading_digest

class RecoveryTests(unittest.TestCase):
    def test_review_follows_exact_output_not_rank(self):
        a={"tree":"a","mrs":"a","derivation":"a"}
        b={"tree":"b","mrs":"b","derivation":"b"}
        old={"results":[a,b],"native_response":{}}
        new={"results":[b,a],"native_response":{}}
        result=compare(old,new,[{"reading_sha256":reading_digest(a),"verdict":"imperfect"},
                                {"reading_sha256":reading_digest(b),"verdict":"perfect"}])
        self.assertEqual(result["new_rank1_verdict"],"perfect")
        self.assertEqual(result["known_perfect_ranks"],[1])
        self.assertFalse(result["rank1_unchanged"])
    def test_new_result_not_correctness(self):
        a={"tree":"a","mrs":"a","derivation":"a"}
        r=compare({"results":[],"native_response":{}},{"results":[a],"native_response":{}},[])
        self.assertTrue(r["new_covered"])
        self.assertEqual(r["new_rank1_verdict"],"unverified")
    def test_native_arrays(self):
        self.assertEqual(serialize({"x":[(1,"a")]}),{"x":[[1,"a"]]})
