import unittest
from collections import Counter
from scripts.native_graph_benchmark import pairs_from_graph, metrics, marginal

class GraphMetricTests(unittest.TestCase):
    def test_unmatched_count_and_rank_union(self):
        graph={"eps":[{"id":0,"span":[0,1],"span_status":"anchored","label":"h1","intrinsic_variable":"e1","args":{"ARG0":"e1","ARG1":"x2"}},
                      {"id":1,"span":[2,3],"span_status":"anchored","label":"h2","intrinsic_variable":"x2","args":{"ARG0":"x2","ARG1":"x3"}},
                      {"id":2,"span":[4,5],"span_status":"anchored","label":"h3","intrinsic_variable":"x3","args":{"ARG0":"x3"}}],
               "hcons":[]}
        report={"readings":[{"native_rank":2,"graph":graph}]}
        modes,_=pairs_from_graph(report,[(0,1),(2,3),(4,5)],{0})
        self.assertEqual(modes["rank1_variable"],set())
        self.assertEqual(modes["all_variable"],{(0,1)})
        self.assertEqual(modes["all_two_edges"],{(0,1),(0,2)})
        c=Counter()
        metrics(c,{(0,1)},modes["all_two_edges"])
        self.assertEqual(c["matched"],1)
        self.assertEqual(c["unmatched"],1)
        d=Counter()
        marginal(d,{(0,1)},modes["all_variable"],modes["all_two_edges"])
        self.assertEqual(d["added_unmatched"],1)
