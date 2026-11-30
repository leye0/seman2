import unittest
from unittest.mock import patch
from hashlib import sha256
from seman_parser.native_graph import native_graphs, native_edges, native_paths
from seman_parser.propbank import PropBank, REVISION

class NativeGraphTests(unittest.TestCase):
    def test_preserve_native_scope_and_variable_types(self):
        raw='[ TOP: h0 INDEX: e2 RELS: < [ "_say_v_1_rel"<0:3> LBL: h1 ARG0: e2 ARG1: x3 ARG2: h5 ] [ "_dog_n_1_rel"<4:7> LBL: h4 ARG0: x3 ] [ "_run_v_1_rel"<8:11> LBL: h6 ARG0: e7 ARG1: x3 ] > HCONS: < h0 qeq h1 h5 qeq h6 > ]'
        text="say dog run"
        result={"source_text":text,"source_sha256":sha256(text.encode()).hexdigest(),
                "status":"has_native_analysis","results":[{"native_rank":1,"quality_flags":[],"mrs":raw}]}
        g=native_graphs(result)["readings"][0]["graph"]
        self.assertEqual(len(g["eps"]),3)
        self.assertEqual(g["hcons"][1],{"hi":"h5","relation":"qeq","lo":"h6"})
        edges=native_edges(g)
        self.assertIn({"from":0,"to":1,"kind":"variable","argument":"ARG1","value":"x3"},edges)
        self.assertTrue(any(e["kind"]=="hcons" and e["to"]==2 for e in edges))
        self.assertTrue(any(len(p)==2 and p[0]["from"]==0 and p[-1]["to"]==1 for p in native_paths(g)))
        self.assertEqual(result["results"][0]["mrs"],raw)

    def test_missing_and_wrong_source_are_explicit(self):
        text="a"
        row={"source_text":text,"source_sha256":sha256(text.encode()).hexdigest(),
             "status":"incomplete_native_output","results":[{"native_rank":1,"quality_flags":["missing_native_output"]}]}
        self.assertEqual(native_graphs(row)["readings"][0]["status"],"missing_mrs")
        with self.assertRaises(ValueError):
            native_graphs({**row,"source_sha256":"bad"})

class PropBankTests(unittest.TestCase):
    def test_exact_lookup_and_defensive_copy(self):
        p=PropBank.__new__(PropBank)
        p._index={"run.01":[{"roleset":{"attributes":{"id":"run.01"}}}]}
        p.provenance={"revision":REVISION}
        first=p.lookup("run.01")
        first["entries"].clear()
        self.assertEqual(len(p.lookup("run.01")["entries"]),1)
        self.assertEqual(p.lookup("run")["status"],"unmapped")
