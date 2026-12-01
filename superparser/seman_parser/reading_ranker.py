"""Learned whole-reading ranking from independent constituency annotations.

Features are observations of native engines and publisher inventories, not
handwritten linguistic rules. Never alter native ranks or discard readings.
The returned score predicts bracket overlap, not complete grammatical truth.
"""
from collections import Counter
from hashlib import sha256
from math import isfinite,log1p
from .syntax import erg_tree,hanlp_tree,brackets,agreement
from .lexical_bridge import LexicalBridge

def reading_id(reading):
    # Native replay packets already carry the full reading identity.
    return reading.get("reading_sha256") or sha256(
        __import__("json").dumps([reading[k] for k in ("tree","mrs","derivation")],
            ensure_ascii=False,separators=(",",":")).encode()).hexdigest()

def reading_features(text,readings,observation,bridge):
    if observation["source_text"]!=text or observation["source_sha256"]!=sha256(text.encode()).hexdigest():
        raise ValueError("Source drift")
    raw=observation["native_tasks"][observation["task_keys"]["con"]]
    reference=brackets(hanlp_tree(raw["native_tree"]),text,ptb=True)
    lexical=bridge.inspect(observation,readings)
    if len(lexical["native_links"]) not in (0,len(readings)):
        raise ValueError("Reading link cardinality drift")
    matches={m["id"]:m for m in lexical["matches"]}
    rows=[]
    for i,r in enumerate(readings):
        try: b=brackets(erg_tree(r["tree"]),text)
        except ValueError: b=None
        features={"native_rank_reciprocal":1/(i+1),"reading_count":log1p(len(readings)),
                  "source_length":log1p(len(text)),
                  "tree_comparable":float(b is not None and reference is not None)}
        for flag,count in Counter(r["quality_flags"]).items():
            features["native_flag:"+flag]=count
        if b is not None:
            features["native_bracket_count"]=log1p(len(b["spans"]))
        if reference is not None:
            features["hanlp_bracket_count"]=log1p(len(reference["spans"]))
        if b is not None and reference is not None:
            features["hanlp_unlabeled_f1"]=agreement(b["spans"],reference["spans"])
            features["hanlp_exact_label_f1"]=agreement(b["labels"],reference["labels"])
            features["hanlp_shared_brackets"]=log1p(len(b["spans"]&reference["spans"]))
        native=lexical["native_links"][i] if lexical["native_links"] else {"status":"unavailable","edges":[]}
        features["native_mrs_linked"]=float(native["status"]=="linked")
        for name,predicate in (
            ("any",lambda m:True),("multiword",lambda m:len(m["token_ids"])>1),
            ("wordnet",lambda m:bool(m["inventory"]["wordnet"])),
            ("propbank",lambda m:bool(m["inventory"]["propbank"]))):
            eligible={mid for mid,m in matches.items() if predicate(m)}
            edges=[e for e in native["edges"] if e["lexical_id"] in eligible]
            for relation in ("exact","lexical_contains_ep","ep_contains_lexical","overlap"):
                subset=[e for e in edges if e["span_relation"]==relation]
                features["lex:"+name+":"+relation]=log1p(len({e["lexical_id"] for e in subset}))
            features["lex:"+name+":matched_fraction"]=len({e["lexical_id"] for e in edges})/len(eligible) if eligible else 0
        rows.append({"reading_sha256":reading_id(r),"native_rank":r.get("native_rank",i+1),
                     "features":features,"brackets":sorted(b["spans"]) if b is not None else None})
    return rows

def select(rows,model):
    """JSON linear model; no executable model serialization."""
    if not rows: return None
    if model.get("format")!="seman2-linear-brackets-v1": raise ValueError("Unknown model format")
    coefficients=model["coefficients"]
    if not all(isinstance(v,(int,float)) and isfinite(v) for v in [model["intercept"],*coefficients.values()]):
        raise ValueError("Invalid model coefficients")
    scores=[model["intercept"]+sum(coefficients.get(k,0)*v for k,v in r["features"].items()) for r in rows]
    if not all(isfinite(s) for s in scores): raise ValueError("Invalid reading score")
    chosen=max(range(len(scores)),key=lambda i:(scores[i],-i))
    return {"suggested_reading_sha256":rows[chosen]["reading_sha256"],
            "suggested_native_rank":rows[chosen]["native_rank"],
            "scores":[{"reading_sha256":r["reading_sha256"],"native_rank":r["native_rank"],"score":s}
                      for r,s in zip(rows,scores,strict=True)],
            "interpretation":"Learned bracket-overlap suggestion; retain every native reading. Not a grammatical verdict."}

def replay_readings(evidence):
    """Use one provider's whole ranked readings, never an oracle union."""
    for provider in ("original","retry","augmented_yy"):
        rows=[(o["native_rank"],r) for r in evidence["candidates"] for o in r["origins"] if o["provider"]==provider]
        if rows:
            rows.sort(key=lambda x:x[0])
            if len({rank for rank,_ in rows})!=len(rows): raise ValueError("Duplicate native rank")
            return provider,[{**r,"native_rank":rank} for rank,r in rows]
    return None,[]
