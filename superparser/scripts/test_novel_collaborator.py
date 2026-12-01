import unittest
from hashlib import sha256
from copy import deepcopy
from scripts.novel_collaborator import (AXES, EDITOR, JUDGE, Budget, BudgetStop,
    apply_patch, collaborate, expand, proposal_hash)

class CollaboratorTests(unittest.TestCase):
    def setUp(self):
        t="He spoke."
        self.s={"case_id":"Q3-1","source_sha256":sha256(t.encode()).hexdigest(),
                "target":t,"book_id":1,"book_span":[0,len(t)],"context_before":"","context_after":""}
        self.e={**self.s,"syntax":{},"candidates":[]}
        a={k:[] for k in AXES}
        a["tokens"]=[{"a":i,"b":i+1,"g":"token","e":[0]} for i in range(3)]
        a["functions"]=[{"a":0,"b":1,"g":"object","e":[0]}]
        self.base={"analyses":[a],"unresolved":[]}
        self.proposal=expand("synthesize",self.base,self.s,["source","HanLP"])
        self.patch={"replace_axes":[{"analysis":0,"axis":"functions","claims":[{"a":0,"b":1,"g":"subject","e":[0]}]}],
                    "remove_analyses":[],"append_analyses":[],"unresolved":[],
                    "rationale":"Subject, not object","resource_hypotheses":[]}
    def response(self,value):
        import json
        return {"choices":[{"finish_reason":"stop","message":{"content":json.dumps(value)}}]}
    def seed(self,perfect=False):
        judgment={"case_id":self.s["case_id"],"source_sha256":self.s["source_sha256"],
                  "verdict":"perfect" if perfect else "imperfect",
                  "errors":[] if perfect else [{"start":0,"end":2,"surface":"He","analysis":"subject mislabeled","evidence":["source"]}],"note":"Review"}
        r={"case_id":self.s["case_id"],"source_sha256":self.s["source_sha256"],
           "requested_model":EDITOR,"status":"ok","analysis":self.proposal,"response":self.response(self.base)}
        prior={"case_id":self.s["case_id"],"source_sha256":self.s["source_sha256"],
               "status":"ok","judge":JUDGE,"proposal_sha256":proposal_hash(self.proposal),
               "judgment":judgment,"credited_verdict":judgment["verdict"]}
        return r,prior
    def test_patch_preserves_unmodified_axes(self):
        original=deepcopy(self.base)
        r=apply_patch(self.base,self.patch)
        self.assertEqual(self.base,original)
        self.assertEqual(r["analyses"][0]["tokens"],original["analyses"][0]["tokens"])
        self.assertEqual(r["analyses"][0]["functions"][0]["g"],"subject")
    def test_duplicate_target_rejected(self):
        self.patch["replace_axes"]*=2
        with self.assertRaises(ValueError): apply_patch(self.base,self.patch)
    def test_noop_rejected(self):
        self.patch["replace_axes"]=[]
        with self.assertRaises(ValueError): apply_patch(self.base,self.patch)
    def test_perfect_is_not_touched(self):
        row,prior=self.seed(True)
        def fail(*args): self.fail("unexpected paid call")
        r=collaborate(self.s,self.e,row,prior,fail,2,lambda e:None)
        self.assertEqual(r["stop"],"already_perfect")
    def test_autonomous_two_rounds(self):
        row,prior=self.seed()
        patch2=deepcopy(self.patch)
        patch2["replace_axes"][0]["claims"][0]["g"]="subject of spoke"
        responses=iter([self.patch,{"verdict":"imperfect","errors":[{"a":0,"b":1,"g":"missing governor","e":[0]}],"note":"Still incomplete"},
                        patch2,{"verdict":"perfect","errors":[],"note":"All checked"}])
        roles=[]; events=[]
        def transport(role,body):
            roles.append(role)
            if role=="audit": self.assertNotIn("missing governor",body)
            return self.response(next(responses))
        r=collaborate(self.s,self.e,row,prior,transport,2,events.append)
        self.assertEqual(roles,["repair","audit","repair","audit"])
        self.assertEqual(r["final"],"perfect")
        self.assertEqual(r["selected"]["round"],2)
    def test_imperfect_does_not_replace_seed(self):
        row,prior=self.seed()
        responses=iter([self.patch,{"verdict":"imperfect","errors":[{"a":0,"b":1,"g":"still incomplete","e":[0]}],"note":"Incomplete"}])
        r=collaborate(self.s,self.e,row,prior,lambda *a:self.response(next(responses)),1,lambda e:None)
        self.assertEqual(r["selected"]["proposal"],self.proposal)
    def test_budget_atomic_gate(self):
        b=Budget(2,1)
        b.reserve(.6)
        with self.assertRaises(BudgetStop): b.reserve(.5)
        b.settle(.6,.1)
        b.reserve(.5); b.settle(.5,None)
        self.assertEqual(b.summary()["calls_without_reported_cost"],1)
        with self.assertRaises(BudgetStop): b.reserve(.1)
