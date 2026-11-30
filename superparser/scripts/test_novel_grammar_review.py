import unittest
from scripts.novel_grammar_review import digest,reading_digest,verdict

class GrammarReviewTests(unittest.TestCase):
    def setUp(self):
        self.reading={"native_rank":1,"tree":"tree","mrs":"mrs","derivation":"derivation","quality_flags":[]}
        self.case={"source_text":"Hello.","whole":{"source_text":"Hello.","source_sha256":digest("Hello."),
                     "n_results":1,"results":[self.reading],"status":"has_native_analysis"}}
        self.review={"source_sha256":digest("Hello."),"reading_sha256":reading_digest(self.reading),
                     "rank":1,"verdict":"perfect","note":"explicit review"}
    def test_clean_native_is_not_correctness(self):
        self.assertEqual(verdict(self.case,None)[0],"unverified")
    def test_only_exact_review_is_accepted(self):
        self.assertEqual(verdict(self.case,self.review),("perfect","preliminary_review",True))
        self.reading["mrs"]="changed"
        self.assertEqual(verdict(self.case,self.review)[0],"unverified")
    def test_empty_is_failure(self):
        self.case["whole"].update(status="no_analysis_returned",results=[],n_results=0)
        self.assertEqual(verdict(self.case,None)[0],"failure")
    def test_interface_not_grammar_failure(self):
        self.case["whole"].update(status="interface_error",results=[],n_results=0)
        self.assertEqual(verdict(self.case,None)[0],"unverified")
    def test_source_drift_rejected(self):
        self.case["source_text"]="Different."
        with self.assertRaises(ValueError):
            verdict(self.case,self.review)
