import unittest
from scripts.gap_mrs_propbank_audit import exact_spans, graph_evidence, official_roles

class EvidenceTest(unittest.TestCase):
    def test_exact_alignment(self):
        self.assertEqual(exact_spans("A cat's here.", ["A","cat","'s","here","."]),
                         [(0,1),(2,5),(5,7),(8,12),(12,13)])
        self.assertIsNone(exact_spans("can't",["can","not"]))
        self.assertIsNone(exact_spans("A cat.",["A","cat"]))

    def test_no_propbank_role_guessing(self):
        index={"succeed.01":[{"file":"succeed.xml","definition":"test",
                              "roles":[{"attributes":{"n":"1","descr":"task"}}]}]}
        self.assertEqual(len(official_roles(index,"succeed.01","ARG1")),1)
        self.assertEqual(official_roles(index,"succeed.01","C-ARG1"),[])
        self.assertEqual(official_roles(index,"succeed.02","ARG1"),[])

    def test_direct_variable_not_role_equivalence(self):
        from delphin.codecs import simplemrs
        mrs=simplemrs.decode('[ TOP: h0 INDEX: e2 RELS: < [ "_run_v_1_rel"<2:6> LBL: h1 ARG0: e2 ARG1: x3 ] [ "_dog_n_1_rel"<0:1> LBL: h4 ARG0: x3 ] > HCONS: < h0 qeq h1 > ]')
        evidence=graph_evidence(mrs,(2,6),(0,1))
        self.assertEqual(len(evidence["direct_variable_edges"]),1)
        self.assertEqual(evidence["direct_variable_edges"][0]["argument_name"],"ARG1")
