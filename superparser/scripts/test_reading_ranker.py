import unittest
from seman_parser.reading_ranker import select,replay_readings
from scripts.novel_reading_ranker import evaluate,fit
class ReadingRankerTests(unittest.TestCase):
    def row(self,id,rank,x,gold):
        return {"reading_sha256":id,"native_rank":rank,"features":{"tree_comparable":1,
            "hanlp_unlabeled_f1":x,"lex:test":x},"gold_bracket_f1":gold}
    def test_scores_and_tie_keep_rank(self):
        rows=[self.row("a",1,.2,.2),self.row("b",2,.8,.8)]
        model={"format":"seman2-linear-brackets-v1","coefficients":{"lex:test":1},"intercept":0}
        self.assertEqual(select(rows,model)["suggested_reading_sha256"],"b")
        model["coefficients"]={}
        self.assertEqual(select(rows,model)["suggested_reading_sha256"],"a")
        self.assertIsNone(select([],model))
    def test_native_provider_separation(self):
        evidence={"candidates":[{"reading_sha256":"b","origins":[{"provider":"retry","native_rank":1}]},
           {"reading_sha256":"a","origins":[{"provider":"original","native_rank":1}]}]}
        provider,rows=replay_readings(evidence)
        self.assertEqual(provider,"original")
        self.assertEqual([r["reading_sha256"] for r in rows],["a"])
    def test_fit_and_all_case_denominator(self):
        c={"id":"1","source_sha256":"a","candidates":[self.row("a",1,0,0),self.row("b",2,1,1)]}
        model=fit([c],"full")
        self.assertEqual(select(c["candidates"],model)["suggested_reading_sha256"],"b")
        result,_=evaluate([c,{"id":"2","source_sha256":"b","candidates":[]}],{"full":model})
        self.assertEqual(result["mean_bracket_f1_all_cases"]["full"],.5)
    def test_nonfinite_model_rejected(self):
        with self.assertRaises(ValueError):
            select([self.row("a",1,0,0)],{"format":"seman2-linear-brackets-v1",
                "coefficients":{},"intercept":float("nan")})
