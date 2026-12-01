import unittest
from hashlib import sha256
from scripts.test_lexical_bridge import observation
from seman_parser.integrated_grammar import compose
from scripts.novel_whole_grammar_audit import assess,consensus,AXES,packet
from scripts.novel_integrated_outputs import digest
class WholeGrammarTests(unittest.TestCase):
    def test_compose_and_keep_native(self):
        o=observation()
        m={"source_sha256":o["source_sha256"],"provider":{"engine":"fixture"},"tokens":[
            {"span":[4,8],"text":"took","lemma":"take","pos":"VERB","tag":"VBD","features":{"Tense":"Past"}}]}
        native={"tree":"unchanged tree","mrs":"unchanged MRS"}
        r=compose(o,m,native)
        self.assertEqual(r["status"],"integrated")
        self.assertEqual(r["primary"]["tokens"][1][-1][-1],{"Tense":"Past"})
        self.assertIsNone(r["primary"]["tokens"][0][-1])
        self.assertEqual(r["native_semantic_evidence"]["mrs"],native["mrs"])
        self.assertEqual(native,{"tree":"unchanged tree","mrs":"unchanged MRS"})
    def test_invalid_structure_uses_native(self):
        o=observation();o["native_tasks"]["dep"][0]=[1,"dep"]
        r=compose(o,{"source_sha256":o["source_sha256"],"provider":{},"tokens":[]},{"tree":"t","mrs":"m"})
        self.assertEqual(r["status"],"native_fallback")
    def test_axis_errors_and_uncertainty(self):
        r={"id":"x","axes":{k:"correct" for k in AXES},"errors":[],"note":"Checked"}
        self.assertEqual(assess(r,{"target":"She spoke."}),"perfect")
        r["axes"]["morphology"]="uncertain"
        self.assertEqual(assess(r,{"target":"She spoke."}),"unverified")
        r["axes"]["morphology"]="error"
        with self.assertRaises(ValueError): assess(r,{"target":"She spoke."})
    def test_consensus_requires_both(self):
        p={"case_id":"Q3-1","candidate":{"primary":{}}}
        a={("Q3-1","candidate","mimo"):{"verdict":"perfect"}}
        self.assertEqual(consensus(p,"candidate",a),"unverified")
        a[("Q3-1","candidate","gemini")]={"verdict":"perfect"}
        self.assertEqual(consensus(p,"candidate",a),"perfect")
    def test_hash_binding(self):
        s={"case_id":"Q3-1","target":"She spoke.","source_sha256":sha256(b"She spoke.").hexdigest()}
        p={"case_id":s["case_id"],"source":s,"source_sha256":s["source_sha256"],
           "baseline":{"primary":None},"candidate":{"primary":{"x":1}},
           "output_hashes":{"baseline":digest(None),"candidate":digest({"x":1})}}
        _,rows=packet(p,"mimo")
        self.assertEqual(len(rows),1)
        p["candidate"]["primary"]["x"]=2
        with self.assertRaises(ValueError): packet(p,"mimo")
