"""Research-only evidence convergence, with source-disjoint evaluation.

Train small statistical rankers on frozen UP test observations, select a
threshold on a separate calibration partition, then evaluate fresh UP dev.
All native candidates and their scores remain visible; no production rules.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

from scripts.gap_campaign_sources import load_campaign, UP_REV, fetch, up_pool, order, write_jsonl
from scripts.native_graph_benchmark import DEV_BLOB, dev_sample, pairs_from_graph
from scripts.gap_evidence_audit import rows
from seman_parser.srl import align


def fingerprint(items):
    return sha256(json.dumps(items,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()


def fresh_sample(cases):
    seen = {c["source_sha256"] for c in cases}
    seen.update(c["source_sha256"] for c in dev_sample(cases))
    url = f"https://raw.githubusercontent.com/UniversalPropositions/UP-1.0/{UP_REV}/UP_English-EWT/en_ewt-up-dev.conllu"
    out = []
    for ext in order("convergence-fresh-dev-v1",up_pool(fetch(url,DEV_BLOB,git=True))):
        text = ext["original_text"]
        if not text:
            continue
        digest = sha256(text.encode()).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        out.append({"id":"UPDEV:"+ext["id"],"cohort":"fresh_dev","text":text,"source_sha256":digest,"external":ext})
        if len(out)==100:
            return out
    raise ValueError("Insufficient new dev cases")


def prepare(a):
    cases,m=load_campaign(a.campaign)
    sample=fresh_sample(cases)
    a.out.mkdir(parents=True,exist_ok=True)
    write_jsonl(a.out/"cases.jsonl",sample)
    (a.out/"manifest.json").write_text(json.dumps({"manifest_sha256":fingerprint(sample),
        "discovery_manifest":m["manifest_sha256"],"dev_blob":DEV_BLOB,"rows":len(sample)},indent=2))


def load_fresh(directory):
    sample=list(rows(directory/"cases.jsonl"))
    m=json.loads((directory/"manifest.json").read_text())
    if len(sample)!=100 or fingerprint(sample)!=m["manifest_sha256"]:
        raise ValueError("Fresh sample drift")
    if any(sha256(c["text"].encode()).hexdigest()!=c["source_sha256"] for c in sample):
        raise ValueError("Source drift")
    return sample,m


def provider(a):
    from scripts.gap_campaign_run import srl, allen, write_summary, envelope
    sample,m=load_fresh(a.sample)
    a.out.mkdir(parents=True,exist_ok=True)
    if a.mode in ("hanlp","allen"):
        {"hanlp":srl,"allen":allen}[a.mode](a,sample,m)
        return
    from hashlib import file_digest
    from seman_parser import Parser
    from seman_parser.native_graph import native_graphs
    for path,expected in ((a.ace,"4e3726a9e017d1e3eaa99fb89b873dfeaac3c0c0bd1989927cef6c42421f57ca"),
                          (a.grammar,"2968621bf88d50cffa9ec52c5edead7b16aabff573421f2f97c113e056ff5c82")):
        with path.open("rb") as f:
            if file_digest(f,"sha256").hexdigest()!=expected:
                raise ValueError("Native hash mismatch")
    observations=[]
    start=perf_counter()
    with (a.out/"ace.stderr.log").open("w") as err,Parser(a.grammar,executable=a.ace,stderr=err) as parser:
        init=perf_counter()-start
        for c in sample:
            native=parser.parse(c["text"])
            observations.append(envelope(c,native=native,graph=native_graphs(native)))
    write_summary(a.out,m,"erg",observations,init,perf_counter()-start-init,
                  {"interpretation":"Native readings retained"})


def srl_candidates(report,tokens,predicates):
    if report["alignment"]!="exact" or [t["text"] for t in report["tokens"]]!=tokens:
        raise ValueError("SRL token alignment mismatch")
    triples=defaultdict(list)
    for frame in report["frames"]:
        for p in frame["predicates"]:
            i,j=p["token_span"]
            if j!=i+1 or i not in predicates:
                continue
            for arg in frame["arguments"]:
                lo,hi=arg["token_span"]
                if not 0<=lo<hi<=len(tokens):
                    raise ValueError("Bad span")
                for k in range(lo,hi):
                    triples[(i,arg["label"],k)].append({"span":[lo,hi],"predicate_span":[i,j]})
    return dict(triples)


def graph_features(paths,reading_count):
    out={}
    ranks={p["native_rank"] for p in paths}
    direct=[p for p in paths if len(p["path"])==1]
    variable=[p for p in direct if p["path"][0]["kind"]=="variable"]
    out["reading_support"]=len(ranks)
    out["reading_fraction"]=len(ranks)/reading_count if reading_count else 0
    out["rank1_support"]=float(1 in ranks)
    out["variable_support"]=len({p["native_rank"] for p in variable})
    out["rank1_variable"]=float(any(p["native_rank"]==1 for p in variable))
    out["direct_support"]=len({p["native_rank"] for p in direct})
    out["scope_support"]=len({p["native_rank"] for p in direct if p["path"][0]["kind"] in ("label","hcons")})
    out["two_edge_support"]=len({p["native_rank"] for p in paths if len(p["path"])==2})
    return out


def features(key,provider_maps,paths,reading_count,labeled):
    i,k=(key[0],key[-1])
    result={"distance":abs(i-k),"direction":float(k>i)}
    if labeled:
        result["label="+key[1]]=1
    for provider,items in provider_maps.items():
        spans=items.get(key,[])
        result[provider+":present"]=float(bool(spans))
        if spans:
            result[provider+":min_span"]=min(s["span"][1]-s["span"][0] for s in spans)
            result[provider+":left_offset"]=min(k-s["span"][0] for s in spans)
            result[provider+":right_offset"]=min(s["span"][1]-1-k for s in spans)
    result.update(graph_features(paths,reading_count))
    return result


def case_rows(case,graph,hanlp,allen):
    ext=case["external"]
    predicates={i for i,_,_ in ext["targets"]}
    gold_labeled={tuple(t) for t in ext["targets"]}
    gold_heads={(i,k) for i,_,k in gold_labeled}
    spans=align(case["text"],ext["tokens"])
    paths={}
    if graph["source_sha256"]!=case["source_sha256"]:
        raise ValueError("Graph source drift")
    if spans is not None:
        _,paths=pairs_from_graph(graph,spans,predicates)
    rc=sum(r["graph"] is not None for r in graph["readings"])
    sr={"hanlp":srl_candidates(hanlp,ext["tokens"],predicates),
        "allen":srl_candidates(allen,ext["tokens"],predicates)}
    hp={}
    for name,triples in sr.items():
        hp[name]=defaultdict(list)
        for (i,label,k),supports in triples.items():
            hp[name][(i,k)].extend(supports)
    heads=set(paths)|set(hp["hanlp"])|set(hp["allen"])
    triples=set(sr["hanlp"])|set(sr["allen"])
    groups={}
    for mode,keys,maps,gold in (("head",heads,hp,gold_heads),("labeled",triples,sr,gold_labeled)):
        records=[]
        for key in sorted(keys):
            evidence=paths.get((key[0],key[-1]),[])
            records.append({"key":key,"features":features(key,maps,evidence,rc,mode=="labeled"),
                "provider_support":{name:items.get(key,[]) for name,items in maps.items()},
                "native_paths":evidence,"gold":key in gold})
        groups[mode]={"gold":sorted(gold),"candidates":records}
    return {"id":case["id"],"source_sha256":case["source_sha256"],"source_text":case["text"],
            "tokens":ext["tokens"],"groups":groups}


def collect(cases,graph_rows,folders,manifest_sha):
    by_id={c["id"]:c for c in cases}
    sr={}
    for name in ("hanlp","allen"):
        d=folders[name]
        if json.loads((d/"summary.json").read_text())["manifest_sha256"]!=manifest_sha:
            raise ValueError("SRL manifest mismatch")
        sr[name]={}
        for row in rows(d/"observations.jsonl"):
            cid=row["id"]
            if cid in by_id:
                if cid in sr[name] or row["source_sha256"]!=by_id[cid]["source_sha256"]:
                    raise ValueError("SRL identity drift")
                sr[name][cid]=row["report"]
        if sr[name].keys()!=by_id.keys():
            raise ValueError("SRL cardinality drift")
    seen=set()
    out=[]
    for cid,graph in graph_rows:
        if cid not in by_id or cid in seen:
            raise ValueError("Graph identity drift")
        seen.add(cid)
        out.append(case_rows(by_id[cid],graph,sr["hanlp"][cid],sr["allen"][cid]))
    if seen!=by_id.keys():
        raise ValueError("Missing graph evidence")
    return out


def ablate(feature,mode):
    if mode=="full":
        return feature
    if mode=="srl_only":
        return {k:v for k,v in feature.items() if k.startswith(("hanlp:","allen:","label=")) or k in ("distance","direction")}
    if mode=="native_only":
        return {k:v for k,v in feature.items() if not k.startswith(("hanlp:","allen:"))}
    raise ValueError(mode)


def evaluate(data,task,scores,threshold):
    c=Counter()
    for row,ps in zip(data,scores,strict=True):
        group=row["groups"][task]
        gold={tuple(x) for x in group["gold"]}
        candidates=group["candidates"]
        chosen={tuple(x["key"]) for x,p in zip(candidates,ps,strict=True) if p>=threshold}
        c["gold"]+=len(gold)
        c["predicted"]+=len(chosen)
        c["matched"]+=len(chosen&gold)
        c["unmatched"]+=len(chosen-gold)
        c["missed"]+=len(gold-chosen)
    p=c["matched"]/c["predicted"] if c["predicted"] else 0
    r=c["matched"]/c["gold"] if c["gold"] else 0
    return {**c,"precision":p,"recall":r,"f1":2*p*r/(p+r) if p+r else 0}


def fit(train,calibration,test,task,mode):
    from sklearn.feature_extraction import DictVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import make_pipeline
    flat=[x for row in train for x in row["groups"][task]["candidates"]]
    model=make_pipeline(DictVectorizer(),StandardScaler(with_mean=False),
                        LogisticRegression(C=1.0,max_iter=1000,random_state=0))
    start=perf_counter()
    model.fit([ablate(x["features"],mode) for x in flat],[x["gold"] for x in flat])
    train_seconds=perf_counter()-start
    def score(data):
        flat=[ablate(x["features"],mode) for row in data for x in row["groups"][task]["candidates"]]
        scores=model.predict_proba(flat)[:,1].tolist()
        at=0; out=[]
        for row in data:
            n=len(row["groups"][task]["candidates"])
            out.append(scores[at:at+n]);at+=n
        return out
    cal=score(calibration)
    # Fixed grid, chosen by calibration F1 only. No test selection.
    thresholds=[i/100 for i in range(1,100)]
    threshold=max(thresholds,key=lambda t:(evaluate(calibration,task,cal,t)["f1"],t))
    start=perf_counter()
    predicted=score(test)
    seconds=perf_counter()-start
    return {"threshold":threshold,"calibration":evaluate(calibration,task,cal,threshold),
            "fresh_dev":evaluate(test,task,predicted,threshold),"train_seconds":train_seconds,
            "test_scoring_seconds":seconds},predicted


def report(a):
    cases,m=load_campaign(a.campaign)
    frozen=[c for c in cases if "external" in c]
    dev,dm=load_fresh(a.sample)
    prior=json.loads((a.graph/"summary.json").read_text())
    if prior["manifest_sha256"]!=m["manifest_sha256"] or dm["discovery_manifest"]!=m["manifest_sha256"]:
        raise ValueError("Discovery manifest drift")
    frozen_rows=collect(frozen,((r["id"],r["native_graphs"]) for r in rows(a.graph/"frozen_test.jsonl")),
                        {n:a.frozen/("gap-"+n) for n in ("hanlp","allen")},m["manifest_sha256"])
    if json.loads((a.results/"convergence-erg"/"summary.json").read_text())["manifest_sha256"]!=dm["manifest_sha256"]:
        raise ValueError("Dev graph manifest drift")
    test=collect(dev,((r["id"],r["graph"]) for r in rows(a.results/"convergence-erg"/"observations.jsonl")),
                 {n:a.results/("convergence-"+n) for n in ("hanlp","allen")},dm["manifest_sha256"])
    ordered=order("convergence-training-v1",frozen_rows)
    train,calibration=ordered[:500],ordered[500:]
    if len(train)!=500 or len(calibration)!=150 or len(test)!=100:
        raise ValueError("Partition drift")
    hashes=[{r["source_sha256"] for r in group} for group in (train,calibration,test)]
    if any(hashes[i]&hashes[j] for i in range(3) for j in range(i)):
        raise ValueError("Source overlap")
    result={}
    a.out.mkdir(parents=True,exist_ok=True)
    for task in ("head","labeled"):
        result[task]={}
        for baseline in ("hanlp","allen","union","intersection"):
            scores=[]
            for row in test:
                ps=[]
                for x in row["groups"][task]["candidates"]:
                    h,b=(bool(x["provider_support"][n]) for n in ("hanlp","allen"))
                    ps.append(float({"hanlp":h,"allen":b,"union":h or b,"intersection":h and b}[baseline]))
                scores.append(ps)
            result[task][baseline]=evaluate(test,task,scores,0.5)
        for mode in ("srl_only","native_only","full"):
            # Native-only labeled score would use provider-supplied labels; report as
            # conditioned on existing SRL candidates, never autonomous labeling.
            summary,scores=fit(train,calibration,test,task,mode)
            result[task][mode]=summary
            for row,ps in zip(test,scores,strict=True):
                for x,p in zip(row["groups"][task]["candidates"],ps,strict=True):
                    x.setdefault("scores",{})[mode]=p
        print(task,json.dumps(result[task]),flush=True)
    write_jsonl(a.out/"fresh_dev_scored.jsonl",test)
    write_jsonl(a.out/"training.jsonl",train)
    write_jsonl(a.out/"calibration.jsonl",calibration)
    summary={"discovery_manifest":m["manifest_sha256"],"fresh_manifest":dm["manifest_sha256"],
             "partitions":{"train":500,"calibration":150,"fresh_dev":100},
             "metrics":result,"limitations":["Gold predicate anchors; projected token heads, not complete SRL or semantic truth.",
             "Labeled candidate universe is native SRL labels only; native paths never manufacture a label.",
             "SRL spans expanded to tokens; unmatched may be legitimate span members.",
             "Threshold learned on calibration only; no filtering or new model in production.",
             "Independent source hashes and dev split; provider training overlap unknown."]}
    (a.out/"summary.json").write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=2))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode",choices=["prepare","erg","hanlp","allen","report"],required=True)
    for name in ("campaign","sample","graph","frozen","results","ace","grammar","out"):
        p.add_argument("--"+name,type=Path)
    a=p.parse_args()
    {"prepare":prepare,"report":report}.get(a.mode,provider)(a)


if __name__=="__main__":
    main()
