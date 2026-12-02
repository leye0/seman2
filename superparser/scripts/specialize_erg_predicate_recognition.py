"""Specialize the experimental predicate algebra BEFORE chart recognition.

The legacy forest packs by span/category and checks feature constraints only
during extraction. Consequently one category for four verb forms creates
large impossible cross-products. Reify only positively evidenced form and
valence in recognition categories, without removing any original lexical
candidate. Compare this representation against the unspecialized algebra.
"""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from transfer_erg_predicate_algebra import P, FORMS
from transfer_erg_slot_composition import read_rows

def specialize(rows, lexical=True):
    counts=Counter()
    aliases={}
    for row in rows:
        if not row["id"].startswith("erg_alg_"):continue
        for symbol in [row["lhs"],*row["rhs"]]:
            f=symbol.get("features",{})
            form=f.get("vform")
            if symbol["category"]==P:
                if form not in FORMS:raise ValueError("Unproven predicate form")
                symbol["category"]=P+"-"+form.upper()
                counts["predicate_occurrences"]+=1
            elif lexical and symbol["category"]=="V":
                val=f.get("subcat")
                if form not in FORMS or not isinstance(val,str) or val.startswith("?"):
                    raise ValueError("Unproven lexical shape")
                category="V-ERG-"+form.upper()+"-"+val.upper()
                aliases[category]=(form,val)
                symbol["category"]=category
                counts["lexical_occurrences"]+=1
    return aliases,dict(counts)

def install(root,out,lexical=True):
    path=root/"data/grammar.jsonl"
    rows=read_rows(path)
    aliases,counts=specialize(rows,lexical)
    if not counts:raise ValueError("Install algebra before specialization")
    # Preserve comments and exact original rule text; only rewrite new rules.
    new={r["id"]:r for r in rows if r["id"].startswith("erg_alg_")}
    result=[]
    for line in path.read_text().splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            row=json.loads(line)
            if row["id"] in new:line=json.dumps(new[row["id"]],ensure_ascii=False)
        result.append(line)
    path.write_text("\n".join(result)+"\n")
    if lexical:
        path=root/"seman_parser/segmentation.py"
        raw=path.read_text()
        anchor="    return LexicalLattice(\n        text=text,\n        tokens=tokens,\n        candidates=tuple(kept),\n    )"
        if raw.count(anchor)!=1:raise ValueError("Lexical lattice interface drift")
        code="""
    # Additional indexed views, not a filter or a lexical sense substitution.
    # Every alias is supported by a positively established native hypothesis.
    _erg_shape_aliases = ALIASES
    _erg_index = {}
    for _category, (_form, _valence) in _erg_shape_aliases.items():
        _erg_index[(_form, _valence)] = _category
    _erg_views = []
    for _c in kept:
        if _c.category != "V":
            continue
        _f = _c.features.as_dict()
        if not isinstance(_f.get("vform"), str):
            continue
        _v = _f.get("subcat")
        _vs = _v if isinstance(_v, (list, tuple)) else [_v]
        for _val in _vs:
            if not isinstance(_val, str):
                continue
            _cat = _erg_index.get((_f.get("vform"), _val))
            if _cat:
                _erg_views.append(replace(_c, category=_cat))
    kept.extend(_erg_views)
""".replace("ALIASES",repr(aliases))
        path.write_text(raw.replace(anchor,code+anchor))
    out.mkdir(parents=True,exist_ok=True)
    (out/"summary.json").write_text(json.dumps({"aliases":aliases,"specialized":counts,"lexical_aliases":lexical},indent=2))
    print(json.dumps({"lexical_aliases":len(aliases),"specialized":counts},indent=2))

if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--form-only",action="store_true")
    a=p.parse_args();install(a.root,a.out,not a.form_only)
