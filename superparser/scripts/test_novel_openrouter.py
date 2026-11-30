import unittest
from hashlib import sha256
from scripts.novel_openrouter import prompt,validate,AXES

class PilotTests(unittest.TestCase):
    def setUp(self):
        self.source={"case_id":"Q3-1","source_sha256":sha256(b"He spoke.").hexdigest(),
                     "target":"He spoke.","book_id":1,"book_span":[0,9],
                     "context_before":"","context_after":"","secret_prediction":"do not leak"}
    def test_blind_prompt(self):
        self.assertNotIn("do not leak",prompt("reference",self.source))
    def test_token_coverage(self):
        a={k:[] for k in AXES}
        a["tokens"]=[{"start":i,"end":j,"surface":s,"analysis":"token","evidence":["source"]}
                      for i,j,s in [(0,2,"He"),(3,8,"spoke"),(8,9,".")]]
        result={k:self.source[k] for k in ("case_id","source_sha256")}
        result.update(analyses=[a],unresolved=[])
        self.assertEqual(validate("reference",result,self.source),result)
        a["tokens"].pop()
        with self.assertRaises(ValueError): validate("reference",result,self.source)
    def test_inconsistent_perfect(self):
        r={k:self.source[k] for k in ("case_id","source_sha256")}
        r.update(verdict="perfect",errors=[{}],note="error")
        with self.assertRaises(ValueError): validate("verify",r,self.source)
