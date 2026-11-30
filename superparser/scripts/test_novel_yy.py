import unittest
from types import SimpleNamespace
from scripts.novel_yy import exact_tokens,spacy_lattice,native_lattice
from delphin.tokens import YYTokenLattice

class YYTests(unittest.TestCase):
    def test_exact_source_and_quotes(self):
        text='"Hi!"'
        doc=[SimpleNamespace(idx=i,text=t,tag_=tag,is_space=False)
             for i,t,tag in [(0,'"','PUNCT'),(1,'Hi','UH'),(3,'!','.'),(4,'"',"''")]]
        tokens=exact_tokens(text,doc)
        raw=spacy_lattice(tokens)
        self.assertEqual(len(YYTokenLattice.from_string(raw).tokens),4)
        self.assertIn(r'\"',raw)
        with self.assertRaises(ValueError):
            exact_tokens(text,doc[1:])
    def test_native_augmentation_preserves_existing_tag(self):
        native={"native_response":{"ninputs":1,"tokens":{"initial":'(1, 0, 1, <0:4>, 1, "cast", 0, "null", "VB" 1.0)'}}}
        tokens=[{"span":[0,4],"text":"cast","tag":"NN"}]
        raw,n=native_lattice(native,"cast",tokens,augment=True)
        self.assertEqual(n,1)
        t=YYTokenLattice.from_string(raw).tokens[0]
        self.assertEqual(t.form,"cast")
        self.assertEqual(t.pos,[("VB",.5),("NN",.5)])
        self.assertEqual(native_lattice(native,"cast",tokens)[0],native["native_response"]["tokens"]["initial"])
