import unittest
from seman_parser.wsd import WSD

class FakeSynset:
    def name(self): return "sample.n.01"
    def offset(self): return 1
    def pos(self): return "n"
    def lexname(self): return "noun.object"
    def definition(self): return "sample definition"
    def lemmas(self): return []

class WSDAdapterTests(unittest.TestCase):
    def test_passes_exact_context_span_and_lemma(self):
        calls=[]
        def engine(text,a,b,lemma,pos=None):
            calls.append((text,a,b,lemma,pos))
            return [(0.8,FakeSynset())]
        p=WSD(backend=engine)
        report=p.inspect("A sample.",[{"text":"sample","span":[2,8],"lemma":"sample","pos":"NOUN"}])
        self.assertEqual(calls,[("A sample.",2,8,"sample","n")])
        self.assertEqual(report["targets"][0]["prediction"]["id"],"sample.n.01")
        self.assertEqual(report["targets"][0]["prediction"]["score"],0.8)

    def test_no_candidate_and_invalid_span(self):
        p=WSD(backend=lambda *args,**kwargs: [])
        self.assertEqual(p.target("Hello",0,5,"hello","n")["status"],"no_wordnet_candidate")
        with self.assertRaises(ValueError):
            p.target("Hello",0,6,"hello","n")
        with self.assertRaises(ValueError):
            p.inspect("Hello",[{"text":"bad","span":[0,5],"lemma":"hello","pos":"NOUN"}])

    def test_exact_runtime_gate(self):
        from seman_parser.wsd import supports_trimmed_padding, MODEL, AUDITED_REVISION
        p={"model":MODEL,"revision":AUDITED_REVISION,"device":"cpu",
           "package_version":"1.0.6","wordnet":"3.0","torch":"2.8.0+cpu","transformers":"4.53.3"}
        self.assertTrue(supports_trimmed_padding(p))
        self.assertFalse(supports_trimmed_padding({**p,"device":"cuda"}))
        self.assertFalse(supports_trimmed_padding({**p,"package_version":"1.0.7"}))
        with self.assertRaises(ValueError):
            WSD(backend=lambda *args,**kwargs: [],trim_masked_padding=True)

    def test_padding_keeps_internal_mask_and_tokens(self):
        try:
            import torch
        except ImportError:
            self.skipTest("Optional WSD runtime not installed")
        from seman_parser.wsd import trim_padding
        ids=torch.tensor([[1,2,0,0],[1,0,3,0]])
        mask=torch.tensor([[1,1,0,0],[1,0,1,0]])
        _, out=trim_padding(None,(),{"input_ids":ids,"token_type_ids":ids,"attention_mask":mask})
        self.assertEqual(out["input_ids"].tolist(),[[1,2,0],[1,0,3]])
        self.assertEqual(out["attention_mask"].tolist(),[[1,1,0],[1,0,1]])
        self.assertEqual(ids.shape,(2,4))
        with self.assertRaises(ValueError):
            trim_padding(None,(),{"input_ids":ids,"token_type_ids":ids,"attention_mask":torch.zeros_like(mask)})
