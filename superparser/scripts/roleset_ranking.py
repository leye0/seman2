"""Research-only roleset ranking with corpus frequency and contextual evidence.

Learn from prior annotated observations and evaluate on new, disjoint
UP dev sentences. Preserve every published candidate and all sense evidence.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from math import log1p
from pathlib import Path
from time import perf_counter
import resource

from scripts.gap_campaign_sources import UP_REV, fetch, load_campaign, order, up_pool, write_jsonl
from scripts.native_graph_benchmark import DEV_BLOB, dev_sample
from scripts.semantic_convergence import fresh_sample, fingerprint
from scripts.roleset_evidence import aliases_index, role_evidence
from scripts.gap_evidence_audit import rows
from seman_parser.srl import align

TRAIN_BLOB="dd8eb16b1bda3787d600735f3b3ad50c4203865c"
ROOT=f"https://raw.githubusercontent.com/UniversalPropositions/UP-1.0/{UP_REV}/UP_English-EWT/"
CONDITIONS=("gold_lemma","native_lemma")


def new_sample(cases,previous):
    seen={c["source_sha256"] for c in cases}
    seen.update(c["source_sha256"] for c in dev_sample(cases))
    seen.update(c["source_sha256"] for c in fresh_sample(cases))
    seen.update(r["source_sha256"] for r in previous)
    result=[]
    for ext in order("roleset-ranking-new-dev-v1",up_pool(fetch(ROOT+"en_ewt-up-dev.conllu",DEV_BLOB,git=True))):
        text=ext["original_text"]
        if not text:
            continue
        digest=sha256(text.encode()).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        result.append({"id":"UPDEV:"+ext["id"],"source_sha256":digest,"text":text,"external":ext})
        if len(result)==100:
            return result
    raise ValueError("Insufficient disjoint dev cases")


def frequencies(raw,excluded):
    """Count only annotated predicates in the official training split."""
    counts=Counter()
    lemmas=Counter()
    used=0
    for ext in up_pool(raw):
        text=ext["original_text"]
        if not text or sha256(text.encode()).hexdigest() in excluded:
            continue
        used+=1
        roles=dict(ext["rolesets"])
        for i in {i for i,_,_ in ext["targets"]}:
            lemma=ext["ud_rows"][i][2]
            counts[(lemma,roles[i])]+=1
            lemmas[lemma]+=1
    return counts,lemmas,used


def feature(ev,candidate,counts,lemmas):
    lemma=ev["lemma"]
    n=counts[(lemma,candidate["roleset"])]
    total=lemmas[lemma]
    senses={s["rank"]:s["sense"] for s in ev["wordnet_senses"]}
    matches=candidate["matches"]
    best=candidate["best_support_rank"]
    f={"prior:log_count":log1p(n),"prior:frequency":n/total if total else 0,
       "prior:seen":float(n>0),"prior:lemma_count":log1p(total),
       "context:linked":float(bool(matches)),"context:best_reciprocal_rank":1/best if best else 0,
       "context:matching_senses":len(matches),"context:top1_match":float(best==1),
       "context:best_score":max((senses[m["sense_rank"]]["score"] for m in matches),default=0),
       "context:shared_frames":len({v for m in matches for v in m["shared_frames"]}),
       "context:roleset_frames":len(candidate["verbatlas_frames"]),
       "context:wordnet_senses":len(senses),"common:alias_count":len(ev["candidates"])}
    return f


def ablate(f,mode):
    if mode=="full":
        return f
    prefix={"frequency":"prior:","context":"context:"}[mode]
    return {k:v for k,v in f.items() if k.startswith((prefix,"common:"))}


def top_set(candidates,scores):
    if not candidates:
        return []
    best=max(scores)
    return sorted(c["roleset"] for c,s in zip(candidates,scores,strict=True) if s==best)


def measure(records,condition,rankings):
    c=Counter()
    for row,chosen in zip(records,rankings,strict=True):
        ev=row["conditions"][condition]
        gold=row["gold_roleset"]
        c["targets"]+=1
        c["inventory_covered"]+=any(x["roleset"]==gold for x in ev["candidates"])
        c["set_covered"]+=gold in chosen
        c["set_size"]+=len(chosen)
        c["unique"]+=len(chosen)==1
        c["unique_correct"]+=len(chosen)==1 and gold in chosen
        c["ties"]+=len(chosen)>1
        c["abstentions"]+=not chosen
    return {**c,"unique_precision":c["unique_correct"]/c["unique"] if c["unique"] else None,
            "unique_recall":c["unique_correct"]/c["targets"],
            "set_recall":c["set_covered"]/c["targets"]}


def observe(sample,pb,index,roles,nlp,wsd):
    out=[]
    for case in sample:
        text=case["text"]
        ext=case["external"]
        spans=align(text,ext["tokens"])
        native={(t.idx,t.idx+len(t.text)):{"lemma":t.lemma_,"pos":t.pos_,"text":t.text} for t in nlp(text)}
        cache={}
        for i in sorted({i for i,_,_ in ext["targets"]}):
            span=tuple(spans[i]) if spans is not None else None
            token=native.get(span)
            row={"id":case["id"],"source_sha256":case["source_sha256"],"source_text":text,
                 "predicate_index":i,"span":span,"gold_roleset":dict(ext["rolesets"])[i],
                 "gold_lemma":ext["ud_rows"][i][2],"native_token":token,"conditions":{}}
            for condition,lemma in (("gold_lemma",row["gold_lemma"]),
                    ("native_lemma",token["lemma"] if token and token["pos"]=="VERB" else None)):
                if not span or not lemma:
                    ev={"lemma":lemma,"wordnet_senses":[],"candidates":[],
                        "top_supported_rolesets":[],"top1_sense_rolesets":[],"status":"missing_anchor_or_lemma"}
                else:
                    key=(span,lemma)
                    if key not in cache:
                        pred=wsd.target(text,*span,lemma,"v")
                        cache[key]=role_evidence(lemma,index,roles,pred["alternatives"])
                    ev=cache[key]
                row["conditions"][condition]=ev
            out.append(row)
    return out


def run(a):
    from sklearn.feature_extraction import DictVectorizer
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from seman_parser.propbank import PropBank
    from seman_parser.role_resources import RoleResources
    from seman_parser.wsd import WSD
    import spacy
    from nltk.corpus import wordnet
    cases,m=load_campaign(a.campaign)
    old=json.loads((a.previous/"summary.json").read_text())
    if old["discovery_manifest"]!=m["manifest_sha256"]:
        raise ValueError("Previous observation manifest drift")
    training=[]
    for group in ("frozen","fresh_dev"):
        part=list(rows(a.previous/(group+".jsonl")))
        if len(part)!=old["results"][group]["counts"]["gold_lemma"]["targets"]:
            raise ValueError("Previous observation count drift")
        training.extend(part)
    if len({(r["id"],r["predicate_index"]) for r in training})!=len(training):
        raise ValueError("Duplicate training predicate")
    for row in training:
        if sha256(row["source_text"].encode()).hexdigest()!=row["source_sha256"]:
            raise ValueError("Previous source hash drift")
    sample=new_sample(cases,training)
    train_hashes={r["source_sha256"] for r in training}
    test_hashes={r["source_sha256"] for r in sample}
    if train_hashes&test_hashes:
        raise ValueError("Ranking train/test overlap")
    excluded={c["source_sha256"] for c in cases}|train_hashes|test_hashes
    counts,lemmas,prior_sentences=frequencies(fetch(ROOT+"en_ewt-up-train.conllu",TRAIN_BLOB,git=True),excluded)
    if wordnet.get_version()!="3.0":
        raise ValueError("WordNet version drift")
    start=perf_counter()
    pb=PropBank(a.propbank)
    roles=RoleResources(a.role_data)
    index=aliases_index(pb)
    wsd=WSD()
    nlp=spacy.load("en_core_web_sm")
    init=perf_counter()-start
    if pb.provenance!=old["propbank"] or wsd.provenance!=old["wsd"] or roles.provenance!=old["role_resources"]:
        raise ValueError("Provider provenance drift")
    start=perf_counter()
    test=observe(sample,pb,index,roles,nlp,wsd)
    observe_seconds=perf_counter()-start
    results={}
    for condition in CONDITIONS:
        result={}
        for mode in ("lexicographic_first","frequency_prior","context_best"):
            selections=[]
            for row in test:
                ev=row["conditions"][condition]
                cs=ev["candidates"]
                if mode=="lexicographic_first":
                    chosen=[cs[0]["roleset"]] if cs else []
                elif mode=="frequency_prior":
                    chosen=top_set(cs,[counts[(ev["lemma"],c["roleset"])] for c in cs])
                else:
                    chosen=ev["top_supported_rolesets"]
                selections.append(chosen)
                row.setdefault("rankings",{}).setdefault(condition,{})[mode]=chosen
            result[mode]=measure(test,condition,selections)
        for mode in ("frequency","context","full"):
            X=[]
            y=[]
            for row in training:
                ev=row["conditions"][condition]
                for c in ev["candidates"]:
                    X.append(ablate(feature(ev,c,counts,lemmas),mode))
                    y.append(c["roleset"]==row["gold_roleset"])
            model=make_pipeline(DictVectorizer(),StandardScaler(with_mean=False),
                                LogisticRegression(C=1.0,max_iter=1000,random_state=0))
            start=perf_counter()
            model.fit(X,y)
            train_seconds=perf_counter()-start
            start=perf_counter()
            selections=[]
            for row in test:
                ev=row["conditions"][condition]
                cs=ev["candidates"]
                scores=model.predict_proba([ablate(feature(ev,c,counts,lemmas),mode) for c in cs])[:,1].tolist() if cs else []
                chosen=top_set(cs,scores)
                selections.append(chosen)
                row.setdefault("rankings",{}).setdefault(condition,{})[mode]={"top_set":chosen,
                    "candidate_scores":[{"roleset":c["roleset"],"score":s} for c,s in zip(cs,scores,strict=True)]}
            result[mode]={**measure(test,condition,selections),"fit_seconds":train_seconds,
                          "score_seconds":perf_counter()-start,"training_candidates":len(y)}
        results[condition]=result
        print(condition,json.dumps(result),flush=True)
    a.out.mkdir(parents=True,exist_ok=True)
    write_jsonl(a.out/"scored.jsonl",test)
    write_jsonl(a.out/"sample.jsonl",sample)
    summary={"discovery_manifest":m["manifest_sha256"],"sample_sha256":fingerprint(sample),
             "prior_train_blob":TRAIN_BLOB,"prior_sentences":prior_sentences,"prior_predicates":sum(counts.values()),
             "ranking_training_predicates":len(training),"test_sentences":len(sample),"test_predicates":len(test),
             "propbank":pb.provenance,"wsd":wsd.provenance,"results":results,
             "initialization_seconds":init,"observation_seconds":observe_seconds,
             "peak_process_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
             "limitations":["Research ranking only; no candidate removed or production policy changed.",
                 "Gold predicate position supplied; gold lemma is oracle condition, native lemma uses exact spaCy token.",
                 "Prior counts are from official UP train; exact source hashes excluded from all evaluation cohorts.",
                 "Ranking fit uses previous 379 observations; no evaluation-driven tuning on fresh sample.",
                 "PropBank version mismatch and provider training overlap unknown. Exact top score ties retained."]}
    (a.out/"summary.json").write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=2))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("campaign","previous","propbank","role-data","out"):
        p.add_argument("--"+name,type=Path,required=True)
    run(p.parse_args())


if __name__=="__main__":
    main()
