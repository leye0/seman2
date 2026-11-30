import unittest
from hashlib import sha256
from scripts.novel_mimo_compact import atoms,expand,prepare,AXES
class CompactPilotTests(unittest.TestCase):
    def setUp(self):
        t="He didn't."
        self.source={"case_id":"Q3-1","source_sha256":sha256(t.encode()).hexdigest(),"target":t,
                     "book_id":1,"book_span":[0,len(t)],"context_before":"","context_after":""}
    def test_source_atoms_and_merge(self):
        self.assertEqual([x[2] for x in atoms(self.source["target"])],["He","didn","'","t","."])
        a={k:[] for k in AXES}
        a["tokens"]=[{"a":i,"b":j,"g":"token","e":[0]} for i,j in [(0,1),(1,4),(4,5)]]
        r=expand("reference",{"analyses":[a],"unresolved":[]},self.source,["source"])
        self.assertEqual(r["analyses"][0]["tokens"][1]["surface"],"didn't")
        a["tokens"].pop()
        with self.assertRaises(ValueError): expand("reference",{"analyses":[a],"unresolved":[]},self.source,["source"])
    def test_reference_blind(self):
        self.source["provider"]="secret prediction"
        body,names=prepare("reference",self.source)
        self.assertNotIn("secret prediction",body)
        self.assertEqual(names,["source"])

    def test_model_specific_price_caps_and_reasoning(self):
        from scripts.novel_mimo_compact import request_payload
        p=request_payload("xiaomi/mimo-v2.6-pro","reference","test",6000)
        self.assertGreaterEqual(p["provider"]["max_price"]["prompt"],0.387)
        self.assertEqual(p["reasoning"],{"enabled":False})
        p=request_payload("google/gemini-3.1-pro-preview","verify","test",4000,reasoning="default")
        self.assertNotIn("reasoning",p)
        with self.assertRaises(ValueError):
            request_payload("unknown","reference","test",6000)
