"""Acquire selected nominal/adjectival complements and structural modifiers.

Read only independently reviewed ERG lexical types and overt selected
preposition keys. No runtime external parser, no corpus phrase lookup.
Preserve the original hypotheses and distinguish syntactic from thematic
edges. Lexical views prove a possible shape, not an aligned WordNet sense.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

from transfer_erg_slot_composition import read_rows, append_rows, symbol
from transfer_erg_predicate_algebra import REV, donor_types

# Exact reviewed types, not a prefix heuristic: predicative-only, tough,
# expletive, subject raising, comparative and idiomatic subtypes excluded.
ATTR={"aj_-_i_le","aj_-_i-att_le"}
ADJ_PP={"aj_pp_i_le","aj_pp_i-obl_le","aj_pp_i-prd_le"}
NOUN_PP={"n_pp_c_le","n_pp_mc_le","n_pp_m_le"}
NOUN_OF={"n_pp_c-of_le","n_pp_mc-of_le"}
ADJ_INF={"aj_vp_i-seq_le"}
NOUN_INF={"n_vp_c_le","n_vp_mc_le","n_vp_m_le"}
ADJ_CP={"aj_cp_i-fin_le"}
NOUN_CP={"n_cp_c-optc_le","n_cp_mc-optc_le","n_cp_m-optc_le"}
ALL=ATTR|ADJ_PP|NOUN_PP|NOUN_OF|ADJ_INF|NOUN_INF|ADJ_CP|NOUN_CP
AP="ERG-ATTR-AP"

# Narrow lexical declarations with no unhandled local constraints.
SIMPLE=re.compile(
    r'(?m)^([\w*+/-]+)\s*:=\s*([^\s&]+)\s*&\s*\[\s*ORTH\s*<\s*"([a-z]+)"\s*>\s*,'
    r'\s*SYNSEM\s*\[\s*LKEYS\.KEYREL\.PRED\s*"?(_[a-z]+_[an]_[^"\s]+?_rel)"?\s*,'
    r'\s*PHON\.ONSET\s+(?:con|voc)\s*\]\s*\]\s*\.')
SELECTED_PP=re.compile(
    r'(?m)^([\w*+/-]+)\s*:=\s*([^\s&]+)\s*&\s*\[\s*ORTH\s*<\s*"([a-z]+)"\s*>\s*,'
    r'\s*SYNSEM\s*\[\s*LKEYS\s*\[\s*--COMPKEY\s+_([a-z]+)_p_sel_rel\s*,'
    r'\s*KEYREL\.PRED\s*"?(_[a-z]+_[an]_[^"\s]+?_rel)"?\s*\]\s*,'
    r'\s*PHON\.ONSET\s+(?:con|voc)\s*\]\s*\]\s*\.')

def inventory(raw,types):
    out=defaultdict(lambda:defaultdict(list))
    def add(lemma,pos,shape,entry,typ,pred):
        if typ not in types or not pred.startswith("_"+lemma+"_"+pos+"_"):return
        out[("ADJ" if pos=="a" else "N",lemma)][shape].append(
            {"entry":entry,"type":typ,"predicate":pred})
    for entry,t,lemma,pred in SIMPLE.findall(raw):
        if t in ATTR:add(lemma,"a","ATTR",entry,t,pred)
        elif t in ADJ_INF:add(lemma,"a","INF",entry,t,pred)
        elif t in NOUN_INF:add(lemma,"n","INF",entry,t,pred)
        elif t in ADJ_CP:add(lemma,"a","CP",entry,t,pred)
        elif t in NOUN_CP:add(lemma,"n","CP",entry,t,pred)
        elif t in NOUN_OF:add(lemma,"n","PP-OF",entry,t,pred)
    for entry,t,lemma,prep,pred in SELECTED_PP.findall(raw):
        if t in ADJ_PP:add(lemma,"a","PP-"+prep.upper(),entry,t,pred)
        elif t in NOUN_PP:add(lemma,"n","PP-"+prep.upper(),entry,t,pred)
    return out

def compiler(entries):
    rules,sem=[],[]
    def ref(i,h="referent"):return {"child":i,"handle":h}
    def link(rel,a,b):return {"link":{"relation":rel,"source":a,"target":b}}
    def bind(i):return {"bind":{"referent":ref(i),"head":ref(i)}}
    def emit(id,lhs,rhs,actions,score=0.45):
        id="erg_nom_"+id
        rules.append({"id":id,"lhs":lhs,"rhs":rhs,"score":score,
                      "provenance":{"source":"ERG","revision":REV,
                          "contract":"selected head complement or structural modifier"}})
        sem.append({"id":id,"semantic":actions})
    def noun(cat="N"):
        return symbol(cat,{"number":"?n","bare_nominal":"?bare"},
                      exports={"referent":"head"})
    # Attributive adjective projection, with recursive degree/manner and
    # coordination. Never license a predicative-only donor as attributive.
    emit("attr",symbol(AP),[symbol("ADJ-ERG-ATTR")],[bind(0)],0.1)
    for category in ("ADV","DEGREE"):
        emit("attr_"+category.lower(),symbol(AP),[symbol(category),symbol(AP)],
             [bind(1),link("MODIFIER",ref(1),ref(0))],0.4)
    emit("attr_coord",symbol(AP),[symbol(AP),symbol("COORD",{"nominal_coordination":"true"},("nominal_coordination",)),symbol(AP)],
         [bind(0),link("CONJUNCT",ref(0),ref(2))],0.5)
    emit("noun_attr",noun(),[symbol(AP),noun()],
         [bind(1),link("ATTRIBUTIVE_MODIFIER",ref(1),ref(0))],0.7)
    shapes=sorted({(pos,shape) for (pos,_),values in entries.items() for shape in values if shape!="ATTR"})
    for pos,shape in shapes:
        head=pos+"-ERG-"+shape
        lhs=noun() if pos=="N" else symbol("ADJP")
        first=noun(head) if pos=="N" else symbol(head)
        if shape.startswith("PP-"):
            prep=shape[3:]
            rhs=[first,symbol("PREP-ERG-"+prep),symbol("NP")]
            actions=[bind(0),link("SELECTED_PP",ref(0),ref(2)),
                     link("PREPOSITION",ref(2),ref(1))]
            emit(pos.lower()+"_"+shape.lower(),lhs,rhs,actions,0.85)
        elif shape=="INF":
            rhs=[first,symbol("TO"),symbol("VP-NP")]
            emit(pos.lower()+"_inf",lhs,rhs,[bind(0),link("COMPLEMENT",ref(0),ref(2,"event"))],0.8)
        elif shape=="CP":
            for overt in (True,False):
                rhs=[first]+([symbol("COMP-THAT")] if overt else [])+[symbol("CLAUSE")]
                emit(pos.lower()+"_cp_"+("that" if overt else "zero"),lhs,rhs,
                     [bind(0),link("COMPLEMENT",ref(0),ref(len(rhs)-1,"event"))],0.8)
    return rules,sem,shapes

def project_nominal_edges(root):
    """Expose simple, selected structural modification without guessing roles."""
    data=root/"data"
    grammar=read_rows(data/"grammar.jsonl")
    path=data/"semantic_rules.jsonl"
    existing={r["id"]:r for r in read_rows(path)}
    updated={}
    for rule in grammar:
        if rule["id"].startswith("erg_"):continue
        if rule["lhs"]["category"] not in {"N","NP"}:continue
        rhs=rule["rhs"]
        heads=[i for i,s in enumerate(rhs) if s["category"]=="N" and s.get("exports",{}).get("referent")=="head"]
        if len(heads)!=1:continue
        i=heads[0]
        # Only directly selected ADJ children to the left of the overt
        # nominal head, never predicates, relative or embedded clauses.
        if any(s["category"] in {"V","VP","CLAUSE","VP-NP"} for s in rhs):continue
        deps=[j for j,s in enumerate(rhs) if j<i and s["category"]=="ADJ"]
        if not deps:continue
        row=existing.get(rule["id"],{"id":rule["id"],"semantic":[{"copy":{}}]})
        for j in deps:
            row["semantic"].append({"link":{"relation":"ATTRIBUTIVE_MODIFIER",
                "source":{"child":i,"handle":"referent"},"target":{"child":j,"handle":"referent"}}})
        updated[rule["id"]]=row
    lines=[]
    for line in path.read_text().splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            rid=json.loads(line)["id"]
            if rid in updated:line=json.dumps(updated.pop(rid),ensure_ascii=False)
        lines.append(line)
    lines.extend(json.dumps(r,ensure_ascii=False) for r in updated.values())
    path.write_text("\n".join(lines)+"\n")

def install(root,resources,out,semantic_only=False):
    raw=(resources/"lexicon.tdl").read_text()
    types=donor_types([resources/"letypes.tdl",resources/"lextypes.tdl",resources/"syntax.tdl"])
    entries=inventory(raw,types)
    if len(entries)<100:raise ValueError("Unexpected donor inventory")
    rules,sem,shapes=compiler(entries)
    data=root/"data"
    project_nominal_edges(root)
    if not semantic_only:
        append_rows(data/"grammar.jsonl",rules)
        append_rows(data/"semantic_rules.jsonl",sem)
        # Install positively licensed views without altering other readings.
        mapping={(pos,lemma):tuple(sorted(pos+"-ERG-"+shape for shape in values))
                 for (pos,lemma),values in entries.items()}
        preps=tuple(sorted({shape[3:].lower() for _,shape in shapes if shape.startswith("PP-")}))
        path=root/"seman_parser/segmentation.py"
        code=path.read_text()
        anchor="    return LexicalLattice(\n        text=text,\n        tokens=tokens,\n        candidates=tuple(kept),\n    )"
        if code.count(anchor)!=1:raise ValueError("Historical lattice interface drift")
        insert="""
    from .erg_nominal_views import HEAD_VIEWS, SELECTED_PREPOSITIONS
    _erg_nominal_views = []
    for _c in kept:
        for _cat in HEAD_VIEWS.get((_c.category, _c.lemma.casefold()), ()):
            _erg_nominal_views.append(replace(_c, category=_cat))
        if _c.category == "PREP" and _c.surface.casefold() in SELECTED_PREPOSITIONS:
            _erg_nominal_views.append(replace(_c, category="PREP-ERG-"+_c.surface.upper()))
    kept.extend(_erg_nominal_views)
"""
        path.write_text(code.replace(anchor,insert+anchor))
        (root/"seman_parser/erg_nominal_views.py").write_text(
            "HEAD_VIEWS = "+repr(mapping)+"\nSELECTED_PREPOSITIONS = frozenset("+repr(preps)+")\n")
    out.mkdir(parents=True,exist_ok=True)
    report={"lexical_heads":len(entries),"licensed_shapes":len(shapes),
            "rules":len(rules),"types_reviewed":sorted(ALL),
            "semantic_only":semantic_only,"lexicon_sha256":sha256(raw.encode()).hexdigest(),
            "by_shape":dict(Counter(pos+":"+shape for (pos,_),v in entries.items() for shape in v))}
    (out/"summary.json").write_text(json.dumps(report,indent=2))
    (out/"evidence.json").write_text(json.dumps([{"pos":pos,"lemma":lemma,"shapes":v}
        for (pos,lemma),v in entries.items()],indent=2))
    (out/"rules.json").write_text(json.dumps(rules,indent=2))
    print(json.dumps(report,indent=2))

if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for a in ("root","resources","out"):p.add_argument("--"+a,type=Path,required=True)
    p.add_argument("--semantic-only",action="store_true")
    a=p.parse_args();install(a.root,a.resources,a.out,a.semantic_only)
