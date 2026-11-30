import unittest
from hashlib import sha256
from seman_parser.syntax import erg_tree,hanlp_tree,brackets,syntax_agreement,Syntax,TASKS
from seman_parser.srl import SRL
from nltk import Tree

class SyntaxTests(unittest.TestCase):
    def test_source_content_not_rewritten(self):
        text="The dog barks."
        a=brackets(erg_tree('("S" ("NP" ("The") ("dog")) ("VP" ("barks") (".")))'),text)
        b=brackets(hanlp_tree('(TOP (S (NP (DT The) (NN dog)) (VP (VBZ barks)) (. .)))'),text,ptb=True)
        self.assertEqual(a["spans"],b["spans"])
        self.assertIsNone(brackets(erg_tree('("S" ("The") ("cat") ("barks"))'),text))
    def test_all_scores_preserved_and_tie_keeps_native_rank(self):
        text="The dog barks."
        h=sha256(text.encode()).hexdigest()
        tree='("S" ("NP" ("the") ("dog")) ("VP" ("barks") (".")))'
        native={"source_text":text,"source_sha256":h,"results":[{"native_rank":1,"tree":tree},{"native_rank":2,"tree":tree}]}
        obs={"source_text":text,"source_sha256":h,"task_keys":{"con":"con"},"native_tasks":{"con":{"native_tree":"(S (NP The dog) (VP barks) (. .))"}}}
        r=syntax_agreement(native,obs)
        self.assertEqual(r["best_agreement_ranks"],[1,2])
        self.assertEqual(r["suggested_rank"],1)
        self.assertEqual(len(r["scores"]),2)
        native["results"][1]["tree"]='("S" ("cat"))'
        self.assertIsNone(syntax_agreement(native,obs)["suggested_rank"])
    def test_real_task_names_and_native_arrays(self):
        def backend(texts,tasks):
            self.assertEqual(tasks,list(TASKS))
            return {"tok":[["Dogs","bark","."]],"lem":[["dog","bark","."]],
                    "pos":[["NNS","VBP","."]],"dep":[[(2,"nsubj"),(0,"root"),(2,"punct")]],
                    "con":[Tree.fromstring("(S (NP (NNS Dogs)) (VP (VBP bark)) (. .))")]}
        row=Syntax(srl=SRL(backend=backend)).inspect("Dogs bark.")
        self.assertEqual(row["alignment"],"exact")
        self.assertEqual(row["native_tasks"]["dep"][0],[2,"nsubj"])
        self.assertEqual(row["native_tasks"]["con"]["leaves"],["Dogs","bark","."])
