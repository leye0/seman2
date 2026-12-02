"""Compile a reusable ERG-inspired open-object interface into historical Seman2.

Offline experiment. No source sentence or case ID is read by the compiler.
ERG is a donor, not an execution dependency. This is a restricted projection
of SLASH/VAL and coordination, not a full HPSG-to-CFG translation.
"""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re

REV="f017ef8e9237bf7261bd12f605c4fab3d363cc9b"
GAP="OPEN-OBJ-VP"
REL="OPEN-OBJ-REL"
MARK="REL-OBJ-MARK"
DONORS=("non_wh_rel_cl","fin_non_wh_rel_cl","basic_basic_v_coord_phr","basic_v_coord_phr_fin")
MARKER_TYPES={"n_-_pr-rel-what_le","n_-_pr-rel-nwh_le"}


def read_rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()
            if line.strip() and not line.lstrip().startswith("#")]


def append_rows(path, rows):
    with path.open("a",encoding="utf8") as f:
        f.write("\n"+"".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows))


def symbol(cat, features=None, requires=(), exports=None):
    r={"category":cat}
    if features: r["features"]=features
    if requires: r["requires"]=list(requires)
    if exports: r["exports"]=exports
    return r


def compile_rules(old):
    rules, sem = [], []
    def emit(name, lhs, rhs, score, actions, donors):
        rid="erg_slot_"+name
        rules.append({"id":rid,"lhs":lhs,"rhs":rhs,"score":score,
            "provenance":{"source":"ERG","revision":REV,"donor_types":list(donors),
                "contract":"licensed_open_direct_object","scope":"general"}})
        sem.append({"id":rid,"semantic":actions})
    def gap(form, n="?n", p="?p"):
        return {"gap":"object","vform":form,"voice":"active","number":n,"person":p}
    def gs(form, n="?n", p="?p"):
        return symbol(GAP,gap(form,n,p),("gap","vform","voice"),{"event":"event"})
    def flow(indices, lexical=False):
        return {"slot_flow":{"slot":"object","children":indices,"lexical":lexical}}
    def link(relation,source,target):
        return {"link":{"relation":relation,"source":source,"target":target}}
    def ref(i,handle):
        return {"child":i,"handle":handle}

    # Project the existing saturated predicate rules into the same typed
    # open-object interface by removing precisely one overt object NP.
    for name,form in (("vp_transitive","finite"),("vp_perfect_trans","finite"),
                      ("vp_progressive_trans","finite"),("vp_bare_trans","base")):
        original=old[name]
        rhs=deepcopy(original["rhs"])
        objects=[i for i,s in enumerate(rhs) if s.get("exports",{}).get("referent")=="object"]
        if len(objects)!=1 or rhs[objects[0]]["category"]!="NP":
            raise ValueError("Unexpected historical valence template "+name)
        del rhs[objects[0]]
        lexical=[i for i,s in enumerate(rhs) if s["category"]=="V"]
        if len(lexical)!=1: raise ValueError("Expected unique lexical predicate")
        j=lexical[0]
        rhs[j].setdefault("features",{})["subcat"]="transitive"
        rhs[j]["requires"]=sorted(set(rhs[j].get("requires",[]))|{"subcat","vform"})
        lhs=gap(form)
        # Agreement comes from the lexical finite verb or finite carrier;
        # never from an embedded nonfinite predicate.
        if form=="finite":
            carrier=rhs[0]
            carrier.setdefault("features",{}).update({"number":"?n","person":"?p"})
        actions=[flow([j],True)]
        if len(rhs)>1:
            actions.append(link("ASPECT",ref(j,"event"),ref(0,"event")))
        emit(name,symbol(GAP,lhs),rhs,1.25,actions,DONORS[:2])
    # Modal, modifier and coordination operations consume exactly the same
    # interface independent of which lexical rule produced it.
    emit("modal",symbol(GAP,gap("finite")),[
        symbol("MODAL",{"vform":"finite","number":"?n","person":"?p"},("vform",)),
        gs("base","?bn","?bp")],0.6,[flow([1]),link("MODALITY",ref(1,"event"),ref(0,"event"))],DONORS[:2])
    for form in ("base","finite"):
        for cat,position in (("ADV","pre"),("ADV","post"),("PP","post")):
            head=0 if position=="post" else 1
            child=symbol(cat)
            rhs=[gs(form),child] if head==0 else [child,gs(form)]
            emit(f"{form}_{cat.lower()}_{position}",symbol(GAP,gap(form)),rhs,0.35,
                 [flow([head]),link("ADJUNCT",ref(head,"event"),ref(1-head,"referent"))],DONORS[:2])
        emit(form+"_coord",symbol(GAP,gap(form)),[
            gs(form),symbol("COORD",{"nominal_coordination":"true"},("nominal_coordination",)),gs(form)
        ],0.55,[flow([0,2]),link("CONJUNCT",ref(0,"event"),ref(2,"event"))],DONORS[2:])
    # Finite relative clauses consume the open subject locally, retain the
    # object slot, then discharge it against the nominal head.
    for overt in (False,True):
        rhs=([symbol(MARK)] if overt else [])+[symbol("NP",{"number":"?n","person":"?p"}),gs("finite")]
        k=len(rhs)-1
        emit("relative_"+("marked" if overt else "zero"),symbol(REL,{"gap":"object"}),rhs,
             0.7,[flow([k]),{"slot_subject":{"domain":k,"filler":k-1}}],DONORS[:2])
    emit("headed_relative",symbol("NP",{"number":"?hn","person":"?hp"}),[
        symbol("NP",{"number":"?hn","person":"?hp"},exports={"referent":"head"}),
        symbol(REL,{"gap":"object"},("gap",))
    ],1.7,[{"slot_bind":{"domain":1,"filler":0,"slot":"object"}}],DONORS[:2])
    return rules,sem


def marker_rows(lexicon):
    rows=[]
    for name,typ,surface in re.findall(r'(?m)^([\w+/-]+)\s*:=\s*([^\s&]+)\s*&\s*\[\s*ORTH\s*<\s*"([a-z]+)"\s*>',lexicon):
        if typ in MARKER_TYPES:
            rows.append({"lemma":surface,"surfaces":[surface],"senses":[
                {"id":"erg-slot-marker-"+name,"category":MARK,"features":{},"score":1,
                 "provenance":{"source":"ERG","revision":REV,"type":typ,"entry":name}}],
                "provenance":{"source":"ERG","merge_wordnet":True,"exact_surface_only":True}})
    if not rows: raise ValueError("No donor relative markers")
    return rows


# Operations on argument-slot evidence, not on sentence patterns. The selected
# lexical predicate owns the gap; an auxiliary cannot substitute for it.
FLOW_CODE = '''
            if action.kind == "slot_flow":
                groups = []
                for index in action.args["children"]:
                    child = item.children[index]
                    cp = children[index]
                    if action.args.get("lexical"):
                        candidate = child.lexical_candidate
                        owner = cp.handles.get("event")
                        node = graph.nodes.get(owner)
                        vals = candidate.features.as_dict() if candidate is not None else {}
                        subcat = vals.get("subcat")
                        if child.category != "V" or not (subcat == "transitive" or
                                isinstance(subcat,list) and "transitive" in subcat):
                            groups = []
                            break
                        if node is None or node.span != (child.start,child.end) or node.kind != "event":
                            groups = []
                            break
                        groups.append(ArgumentGroup(action.args["slot"],(owner,),()))
                    else:
                        matching = [g for g in cp.argument_groups if g.slot == action.args["slot"]]
                        if not matching:
                            groups = []
                            break
                        groups.extend(matching)
                owners = tuple(dict.fromkeys(owner for g in groups for owner in g.owners))
                if owners:
                    argument_groups.append(ArgumentGroup(action.args["slot"],owners,()))
                    package.handles["event"] = owners[0]
                continue
            if action.kind in {"slot_subject","slot_bind"}:
                domain = action.args["domain"]
                fi = action.args["filler"]
                filler = children[fi].handles.get("referent")
                if filler is None or not matches_referent(item.children[fi],graph.nodes.get(filler)):
                    continue
                if item.children[fi].category != "NP":
                    continue
                for group in children[domain].argument_groups:
                    if group.slot != "object":
                        continue
                    for owner in group.owners:
                        if action.kind == "slot_subject":
                            graph.add_relation("SUBJECT",owner,filler)
                        else:
                            graph.add_relation("OBJECT",owner,filler)
                            graph.add_relation("RELATIVE_MODIFIER",filler,owner)
                if action.kind == "slot_bind":
                    package.handles["referent"] = filler
                    package.handles["head"] = filler
                continue
'''


def install(root, syntax, lexicon, out, apply):
    data=root/"data"
    old={r["id"]:r for r in read_rows(data/"grammar.jsonl")}
    donor_text=syntax.read_text()
    for name in DONORS:
        if not re.search(r"(?m)^"+re.escape(name)+r"\s*:=",donor_text):
            raise ValueError("Pinned donor type missing: "+name)
    rules,sem=compile_rules(old)
    markers=marker_rows(lexicon.read_text())
    out.mkdir(parents=True,exist_ok=True)
    for name,rows in (("rules",rules),("semantic",sem),("markers",markers)):
        (out/(name+".json")).write_text(json.dumps(rows,indent=2)+"\n")
    report={"revision":REV,"rules":len(rules),"marker_entries":len(markers),
        "donor_types":list(DONORS),"syntax_sha256":sha256(syntax.read_bytes()).hexdigest(),
        "lexicon_sha256":sha256(lexicon.read_bytes()).hexdigest(),"applied":apply}
    (out/"summary.json").write_text(json.dumps(report,indent=2)+"\n")
    if apply:
        if any(r["id"] in old for r in rules): raise ValueError("Already installed")
        path=root/"seman_parser/semantics.py"
        code=path.read_text()
        anchor='        for action in actions:\n'
        if code.count(anchor)!=1: raise ValueError("Historical semantic interpreter drift")
        path.write_text(code.replace(anchor,anchor+FLOW_CODE))
        append_rows(data/"grammar.jsonl",rules)
        append_rows(data/"semantic_rules.jsonl",sem)
        append_rows(data/"function_words.jsonl",markers)
    print(json.dumps(report,indent=2))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for x in ("root","syntax","lexicon","out"):
        p.add_argument("--"+x,type=Path,required=True)
    p.add_argument("--apply",action="store_true")
    a=p.parse_args()
    install(a.root,a.syntax,a.lexicon,a.out,a.apply)


if __name__=="__main__":
    main()
