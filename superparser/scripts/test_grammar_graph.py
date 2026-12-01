import unittest
from hashlib import sha256
from seman_parser.grammar_graph import project_grammar

class GrammarGraphTests(unittest.TestCase):
    def observation(self):
        text="He spoke."
        return {"source_text":text,"source_sha256":sha256(text.encode()).hexdigest(),
                "provider":{"engine":"test"},"token_spans":[[0,2],[3,8],[8,9]],
                "task_keys":{k:k for k in ("tok","lem","pos","dep","con")},
                "native_tasks":{"tok":["He","spoke","."],"lem":["he","speak","."],
                    "pos":["PRP","VBD","."],"dep":[[2,"nsubj"],[0,"root"],[2,"punct"]],
                    "con":{"native_tree":"(TOP (S (NP (PRP He)) (VP (VBD spoke)) (. .)))","leaves":["He","spoke","."]}}}
    def test_native_relations_and_anchors(self):
        r=project_grammar(self.observation())
        self.assertEqual(r["root_token"],2)
        self.assertEqual(r["tokens"][0]["relation"],"nsubj")
        self.assertEqual(r["tokens"][0]["head"],2)
        self.assertEqual(r["tokens"][1]["source_span"],[3,8])
        self.assertEqual(r["constituents"][0]["source_span"],[0,9])
    def test_cycle_rejected(self):
        o=self.observation()
        o["native_tasks"]["dep"]=[[3,"dep"],[0,"root"],[1,"dep"]]
        with self.assertRaises(ValueError): project_grammar(o)
    def test_unmapped_never_fabricated(self):
        o=self.observation()
        o["token_spans"][0]=[0,1]
        self.assertEqual(project_grammar(o)["status"],"unmapped_source")
    def test_tree_mismatch(self):
        o=self.observation()
        o["native_tasks"]["con"]["native_tree"]="(TOP (NN Other))"
        with self.assertRaises(ValueError): project_grammar(o)
