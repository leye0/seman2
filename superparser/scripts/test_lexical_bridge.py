import unittest
from hashlib import sha256
from seman_parser.lexical_bridge import LexicalBridge
from seman_parser.propbank import PropBank

def observation():
    text="She took off."
    return {"source_text":text,"source_sha256":sha256(text.encode()).hexdigest(),
        "provider":{"engine":"fixture"},"token_spans":[[0,3],[4,8],[9,12],[12,13]],
        "task_keys":{k:k for k in ("tok","lem","pos","dep","con")},
        "native_tasks":{"tok":["She","took","off","."],"lem":["she","take","off","."],
                        "pos":["PRP","VBD","RP","."],"dep":[[2,"nsubj"],[0,"root"],[2,"compound:prt"],[2,"punct"]],
                        "con":{"native_tree":"(TOP (S (NP (PRP She)) (VP (VBD took) (PRT (RP off))) (. .)))",
                               "leaves":["She","took","off","."]}}}

class LexicalBridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.bridge=LexicalBridge()
    def test_published_phrase_and_native_lemma(self):
        result=self.bridge.inspect(observation(),[])
        phrase=next(m for m in result["matches"] if m["publisher_key"]=="take off")
        self.assertEqual(phrase["source_span"],[4,12])
        self.assertEqual(phrase["token_ids"],[2,3])
        self.assertEqual(phrase["matching_channels"],["lemma"])
        self.assertTrue(phrase["inventory"]["wordnet"])
        self.assertIn("take_off",{r["lemma"] for r in phrase["inventory"]["wordnet"]})
    def test_native_mrs_span_connection(self):
        mrs='[ TOP: h0 INDEX: e2 RELS: < [ _take_v_off<4:12> LBL: h1 ARG0: e2 ] > HCONS: < h0 qeq h1 > ]'
        result=self.bridge.inspect(observation(),[{"native_rank":1,"mrs":mrs}])
        links=result["native_links"][0]
        self.assertEqual(links["status"],"linked")
        ids={m["id"] for m in result["matches"] if m["publisher_key"]=="take off"}
        self.assertTrue(any(e["lexical_id"] in ids and e["span_relation"]=="exact" for e in links["edges"]))
    def test_drift_fails(self):
        o=observation()
        o["source_text"]="Other sentence."
        with self.assertRaises(ValueError): self.bridge.inspect(o,[])
    def test_alias_preserves_publisher_pos_and_ids(self):
        pb=PropBank.__new__(PropBank)
        pb._index={"fixture.01":[{"roleset":{"children":[{"tag":"aliases","children":[
            {"tag":"alias","text":"take_off","attributes":{"pos":"v"}}]}]}}]}
        pb.provenance={"revision":"fixture"}
        self.assertEqual(pb.aliases(),[("take_off","v","fixture.01")])
        result=LexicalBridge(propbank=pb).inspect(observation(),[])
        phrase=next(m for m in result["matches"] if m["publisher_key"]=="take off")
        self.assertEqual(phrase["inventory"]["propbank"],[{"alias":"take_off","pos":"v","roleset":"fixture.01"}])
