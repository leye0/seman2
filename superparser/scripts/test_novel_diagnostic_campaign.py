import unittest
from hashlib import sha256
from scripts.novel_diagnostic_campaign import packet,choose,validate_report,decode,unverified
class DiagnosticTests(unittest.TestCase):
    def setUp(self):
        t="He spoke."
        self.s={"case_id":"Q3-1","source_sha256":sha256(t.encode()).hexdigest(),"target":t,
                "book_id":1,"book_span":[0,len(t)],"context_before":"","context_after":""}
        self.c={"reading_sha256":"a","tree":"tree","mrs":"mrs","origins":[{"provider":"original","native_rank":1}],"quality_flags":[]}
        self.e={**self.s,"syntax":{},"candidates":[self.c]}
    def test_frozen_selection(self):
        retry={**self.c,"reading_sha256":"b","origins":[{"provider":"retry","native_rank":1}]}
        self.e["candidates"]=[retry,self.c]
        self.assertEqual(choose(self.e),("original",self.c))
        self.assertEqual(packet(self.s,self.e)["selected"]["mrs"],"mrs")
    def test_exact_quote_and_binding(self):
        p=packet(self.s,self.e)
        r={"case_id":"Q3-1","verdict":"imperfect","note":"review","errors":[{
            "axis":"grammatical_function","cause":"candidate_ranking","source_quote":"He",
            "observed":"object","expected":"subject","motivation":"finite clause subject",
            "resource":"ERG","lookup_or_experiment":"inspect alternatives"}]}
        self.assertEqual(validate_report(r,p)["reading_sha256"],"a")
        r["errors"][0]["source_quote"]="She"
        with self.assertRaises(ValueError): validate_report(r,p)
    def test_missing_report_not_correct(self):
        import json
        p=packet(self.s,self.e)
        raw={"choices":[{"finish_reason":"stop","message":{"content":json.dumps({"reports":[]})}}]}
        self.assertEqual(decode(raw,[p])[0]["verdict"],"unverified")
    def test_absent_candidate_is_failure(self):
        self.e["candidates"]=[]
        p=packet(self.s,self.e)
        self.assertEqual(unverified(p,"missing")["verdict"],"failure")
        with self.assertRaises(ValueError):
            validate_report({"case_id":"Q3-1","verdict":"perfect","note":"bad","errors":[]},p)
