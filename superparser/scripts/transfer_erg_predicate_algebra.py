"""Compile a typed predicate algebra and ERG lexical inheritance offline.

The original engine remains untouched. All generated syntax uses the native
chart parser, no ACE or other parser at runtime. Finite, base, participial
and progressive projections share a selected-complement interface. Do not
treat a TDL ancestor as a license to ignore a subtype's extra constraints.
"""
from argparse import ArgumentParser
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re

from transfer_erg_slot_composition import read_rows, append_rows, symbol
import transfer_erg_valence_to_legacy as lexical

REV=lexical.ERG_COMMIT
P="TYPED-PRED"
# Only reviewed lexical *definitions*, not name patterns. Exact aliases
# of these definitions can inherit the mapping without dropping constraints.
ROOTS={
    "v_-_lexent":("intransitive",),
    "v_-_unacc_lexent":("intransitive",),
    "v_np_lexent":("transitive",),
    "v_np*_lexent":("transitive","intransitive"),
    "v_np-np_lexent":("ditransitive",),
    "v_vp_seq_lexent":("subject_control",),
    "v_np-vp_oeq_lexent":("object_control",),
    "v_cp_lexent":("clausal",),
    "v_vp_seq-bse_lexent":("bare_complement",),
    "v_vp_seq-prp_lexent":("gerund_complement",),
    "v_np-vp_oeq-bse_lexent":("bare_control",),
    "v_vp_ssr_lexent":("raising",),
    "v_ap_seq_lexent":("linking",),
}
# No generic PP license derived from a type requiring a specific preposition,
# no collapsing object raising into control, no collapsing question-only CP
# into declarative CP. Such distinctions remain explicit research debt.
TEMPLATES=("vp_transitive","vp_intransitive","vp_ditransitive",
    "vp_prep_ditransitive","vp_prepositional","vp_that","vp_zero_clause",
    "vp_wh_embed","vp_to_inf","vp_obj_control","vp_obj_control_bare",
    "vp_linking_adj","vp_obj_pred","vp_finite_raising_to_infinitive")
FORMS=("finite","base","ed","ing")


def donor_types(paths):
    """Index top-level inheritance only; never parse nested constraints as parents."""
    types={}
    for path in paths:
        raw=path.read_text()
        raw=re.sub(r"#\|[\s\S]*?\|#","",raw)
        raw=re.sub(r'"""[\s\S]*?"""',"",raw)
        raw=re.sub(r"(?m)^[ \t]*;[^\n]*","",raw)
        starts=list(re.finditer(r"(?m)^([^\s;\[\]<>:=]+)\s*:=",raw))
        for i,m in enumerate(starts):
            body=raw[m.end():starts[i+1].start() if i+1<len(starts) else len(raw)].strip()
            # Only the prefix before the first constraint matrix can be
            # interpreted as parents. Preserve other content via hash.
            head=body.split("[",1)[0].strip()
            parents=[x.strip() for x in head.rstrip(".").split("&") if re.fullmatch(r"[^\s.;]+",x.strip())]
            alias=re.fullmatch(r"([^\s.&;]+)\s*\.",body)
            row={"parents":parents,"alias":alias.group(1) if alias else None,
                "file":path.name,"definition_sha256":sha256(body.encode()).hexdigest()}
            if m.group(1) in types:
                # TDL may include alternative definitions. Abstain from
                # ambiguous alias claims instead of arbitrarily choosing.
                row["alias"]=None
                row["ambiguous"]=True
            types[m.group(1)]=row
    return types


def resolve_aliases(types):
    def resolve(name,seen):
        if name in seen or name not in types:return None
        if name in ROOTS:return (name,)
        parent=types[name]["alias"]
        if not parent:return None
        tail=resolve(parent,seen|{name})
        return (name,*tail) if tail else None
    chains={}
    for name in types:
        if not name.endswith("_le"):continue
        chain=resolve(name,set())
        if chain:chains[name]=chain
    return chains


def compile_predicates(old, oldsem):
    rules,sem=[],[]
    def emit(name,lhs,rhs,score,actions,source):
        rid="erg_alg_"+name
        rules.append({"id":rid,"lhs":lhs,"rhs":rhs,"score":score,
            "provenance":{"source":"ERG typed predicate projection","revision":REV,
            "legacy_template":source,"contract":"selected-complements + recursively typed head"}})
        sem.append({"id":rid,"semantic":actions})
    def pred(form,n="?n",p="?p"):
        f={"vform":form,"voice":"active"}
        if form=="finite":f.update(number=n,person=p)
        return f
    def ps(form,n="?n",p="?p"):
        return symbol(P,pred(form,n,p),("vform","voice"),{"event":"event"})
    def ref(i,h="event"):return {"child":i,"handle":h}
    def bind(i):return {"bind":{"event":ref(i),"head":ref(i)}}
    def link(rel,a,b):return {"link":{"relation":rel,"source":a,"target":b}}
    for name in TEMPLATES:
        original=old[name]
        if original["lhs"]["category"]!="VP" or original["rhs"][0]["category"]!="V":
            raise ValueError("Template not a simple finite selected-complement projection: "+name)
        if original["rhs"][0]["features"]["vform"]!="finite":
            raise ValueError("Unexpected finite template "+name)
        for form in FORMS:
            rhs=deepcopy(original["rhs"])
            f=rhs[0]["features"]
            f["vform"]=form
            f.pop("number",None);f.pop("person",None)
            if form=="finite":f.update(number="?n",person="?p")
            rhs[0]["requires"]=sorted(set(rhs[0].get("requires",[]))|{"vform","subcat"})
            # Reuse historical complement recipes. A strict typed infinitive
            # replaces VP-NP only within the new algebra, keeping recursive
            # finite/base distinctions instead of accepting arbitrary VP-NP.
            for s in rhs[1:]:
                if s["category"]=="VP-NP":
                    s["category"]=P
                    s.setdefault("features",{}).update(vform="base",voice="active")
                    s["requires"]=sorted(set(s.get("requires",[]))|{"vform","voice"})
            actions=deepcopy(oldsem.get(name,[{"copy":{}}]))
            # 'raising_predicate' etc. are still available through original
            # aliases; explicitly bind semantic event to the lexical head.
            actions.append(bind(0))
            emit(name+"_"+form,symbol(P,pred(form)),rhs,
                 max(0.1,original["score"]-0.55),actions,name)
    # Auxiliary composition is independent of the selected lexical frame.
    # One operation per carrier/form pair, no cross-product of lexical frames.
    for carrier,complement,forms,relation in [
        ("HAVE","ed",FORMS,"ASPECT"),("COPULA","ing",FORMS,"ASPECT"),
        ("MODAL","base",("finite",),"MODALITY")]:
        for form in forms:
            emit(carrier.lower()+"_"+form,symbol(P,pred(form)),[
                symbol(carrier,pred(form) if carrier=="MODAL" else
                    {k:v for k,v in pred(form).items() if k!="voice"},("vform",)),
                ps(complement,"?cn","?cp")],0.6,
                [bind(1),link(relation,ref(1),ref(0))],"auxiliary head selection")
    for form in FORMS:
        for cat,position in (("ADV","pre"),("ADV","post"),("ADVP","pre"),("PP","post")):
            h=0 if position=="post" else 1
            rhs=[ps(form),symbol(cat)] if h==0 else [symbol(cat),ps(form)]
            emit(form+"_"+cat.lower()+"_"+position,symbol(P,pred(form)),rhs,0.3,
                [bind(h),link("ADJUNCT",ref(h),ref(1-h,"referent"))],"head modifier")
        emit(form+"_coord",symbol(P,pred(form)),[
            ps(form),symbol("COORD",{"nominal_coordination":"true"},("nominal_coordination",)),ps(form)
        ],0.35,[bind(0),link("CONJUNCT",ref(0),ref(2))],"verbal coordination")
    # Bridge only saturated base and finite forms. Participles cannot
    # accidentally become finite clauses or independent infinitives.
    for form,category in (("finite","VP"),("base","VP-NP")):
        emit("bridge_"+form,symbol(category,pred(form)),[ps(form)],0.05,[bind(0)],"typed saturation")
    return rules,sem


def main():
    p=ArgumentParser(description=__doc__)
    for a in ("root","resources","out","wordnet"):p.add_argument("--"+a,type=Path,required=True)
    p.add_argument("--variant",choices=("baseline","lexical","composition","combined"),required=True)
    a=p.parse_args()
    data=a.root/"data"
    a.out.mkdir(parents=True,exist_ok=True)
    types=donor_types([a.resources/n for n in ("lextypes.tdl","letypes.tdl","syntax.tdl")])
    missing=set(ROOTS)-types.keys()
    if missing:raise ValueError("Donor definitions missing: "+repr(missing))
    chains=resolve_aliases(types)
    lexical.MAPPING={k:ROOTS[v[-1]] for k,v in chains.items()}
    # Check that the seven previously reviewed types did not disappear.
    if len(chains)<13:raise ValueError("Insufficient audited alias projection")
    (a.out/"type_graph.json").write_text(json.dumps(types,indent=2))
    (a.out/"licensed_aliases.json").write_text(json.dumps(chains,indent=2))
    lexical_report=lexical.run(data,a.wordnet,a.resources/"lexicon.tdl",a.out/"lexical")
    old={r["id"]:r for r in read_rows(data/"grammar.jsonl")}
    oldsem={r["id"]:r["semantic"] for r in read_rows(data/"semantic_rules.jsonl")}
    rules,sem=compile_predicates(old,oldsem)
    (a.out/"rules.json").write_text(json.dumps(rules,indent=2))
    (a.out/"semantics.json").write_text(json.dumps(sem,indent=2))
    if a.variant in {"lexical","combined"}:
        append_rows(data/"syntax_lexicon.jsonl",read_rows(a.out/"lexical/supplement.jsonl"))
    if a.variant in {"composition","combined"}:
        append_rows(data/"grammar.jsonl",rules)
        append_rows(data/"semantic_rules.jsonl",sem)
    summary={"variant":a.variant,"donor_types":len(types),"reviewed_roots":len(ROOTS),
             "inherited_lexical_types":len(chains),"native_predicate_templates":len(TEMPLATES),
             "compiled_rules":len(rules),"lexical":lexical_report,
             "resources":{n:sha256((a.resources/n).read_bytes()).hexdigest() for n in
                ("lextypes.tdl","letypes.tdl","syntax.tdl","lexicon.tdl")}}
    (a.out/"summary.json").write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=2))

if __name__=="__main__":main()
