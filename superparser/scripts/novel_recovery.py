"""Novel-1000 recovery experiment: native resource/search settings and independent syntax.

No source rewrites, handwritten grammar, or automatic promotion of candidate
coverage to correctness. Exact reviewed output hashes survive replay.
"""
import argparse
from collections import Counter
from hashlib import file_digest, sha256
import json
from pathlib import Path
import resource
from time import perf_counter

from scripts.novel_grammar_review import MANIFEST, GRAMMAR, ACE, LEDGER, reading_digest
from seman_parser.srl import align

MODES={"memory":dict(chart_megabytes=2400,unpack_megabytes=3000),
       "search":dict(chart_megabytes=2400,unpack_megabytes=3000,max_results=50,timeout=20)}


def load(directory):
    m=json.loads((directory/"summary.json").read_text())
    if (m["manifest_sha256"],m["grammar_sha256"],m["ace_sha256"])!=(MANIFEST,GRAMMAR,ACE) or not m["complete_corpus"] or m["evaluated_cases"]!=1000:
        raise ValueError("Unexpected native baseline")
    with (directory/"cases.jsonl").open() as f:
        for i,line in enumerate(f,1):
            c=json.loads(line)
            n=c["whole"]
            if c["case_id"]!=f"Q3-{i}" or n["source_text"]!=c["source_text"] or sha256(c["source_text"].encode()).hexdigest()!=n["source_sha256"]:
                raise ValueError("Native source drift")
            yield c
    if i!=1000:
        raise ValueError("Incomplete source corpus")


def choose(cases,ledger):
    reviewed={r["case_id"]:r for r in ledger["reviews"]}
    selected={}
    controls=[]
    for c in cases:
        cid=c["case_id"]
        n=c["whole"]
        if n["status"]=="no_analysis_returned":
            selected[cid]=(c,"no_result")
        elif cid in reviewed:
            r=reviewed[cid]
            if r["reading_sha256"]!=reading_digest(n["results"][0]):
                raise ValueError("Reviewed baseline changed")
            selected[cid]=(c,"review_"+r["verdict"])
        else:
            controls.append(c)
    if sum(g=="no_result" for _,g in selected.values())!=43:
        raise ValueError("Frozen no-result count changed")
    for c in sorted(controls,key=lambda c:sha256(("novel-recovery-controls-v1:"+c["case_id"]).encode()).hexdigest())[:25]:
        selected[c["case_id"]]=(c,"unreviewed_control")
    return selected


def compare(old,new,reviews):
    before=[reading_digest(r) for r in old["results"]]
    after=[reading_digest(r) for r in new["results"]]
    known={r["reading_sha256"]:r["verdict"] for r in reviews}
    return {"old_count":len(before),"new_count":len(after),
            "old_covered":bool(before),"new_covered":bool(after),
            "rank1_unchanged":bool(before and after and before[0]==after[0]),
            "old_rank1_verdict":known.get(before[0],"unverified") if before else "failure",
            "new_rank1_verdict":known.get(after[0],"unverified") if after else "failure",
            "new_reading_hashes":sorted(set(after)-set(before)),
            "lost_reading_hashes":sorted(set(before)-set(after)),
            "known_perfect_ranks":[i for i,h in enumerate(after,1) if known.get(h)=="perfect"],
            "old_error":old["native_response"].get("error"),
            "new_error":new["native_response"].get("error")}


def native(a):
    from seman_parser import Parser
    for path,expected in ((a.ace,ACE),(a.grammar,GRAMMAR)):
        with path.open("rb") as f:
            if file_digest(f,"sha256").hexdigest()!=expected:
                raise ValueError("Native binary drift")
    ledger=json.loads(LEDGER.read_text())
    if ledger["manifest_sha256"]!=MANIFEST:
        raise ValueError("Review manifest drift")
    sample=choose(load(a.baseline),ledger)
    by_id={}
    for r in ledger["reviews"]+ledger.get("alternative_reviews",[]):
        by_id.setdefault(r["case_id"],[]).append(r)
    stats={}
    start=perf_counter()
    with (a.out/"ace.stderr.log").open("w") as err, (a.out/"observations.jsonl").open("w") as out, Parser(a.grammar,executable=a.ace,stderr=err,**MODES[a.mode]) as parser:
        options=parser.options
        for cid,(c,group) in sample.items():
            n=parser.parse(c["source_text"])
            if n["source_sha256"]!=c["whole"]["source_sha256"] or n["status"] in ("interface_error","incomplete_native_output"):
                raise ValueError("Native failure "+cid)
            d=compare(c["whole"],n,by_id.get(cid,[]))
            s=stats.setdefault(group,Counter())
            s["cases"]+=1
            s["recovered_coverage"]+=not d["old_covered"] and d["new_covered"]
            s["lost_coverage"]+=d["old_covered"] and not d["new_covered"]
            s["rank1_unchanged"]+=d["rank1_unchanged"]
            s["new_readings"]+=len(d["new_reading_hashes"])
            s["cases_with_new_readings"]+=bool(d["new_reading_hashes"])
            s["known_perfect_rank1_before"]+=d["old_rank1_verdict"]=="perfect"
            s["known_perfect_rank1_after"]+=d["new_rank1_verdict"]=="perfect"
            s["known_perfect_any_after"]+=bool(d["known_perfect_ranks"])
            s["changed_to_unverified"]+=d["old_rank1_verdict"] in ("perfect","imperfect","failure") and d["new_rank1_verdict"]=="unverified"
            out.write(json.dumps({"case_id":cid,"group":group,"comparison":d,"native":n},ensure_ascii=False)+"\n")
            out.flush()
            print(a.mode,cid,group,d["old_count"],d["new_count"],len(d["new_reading_hashes"]),flush=True)
    report={"manifest_sha256":MANIFEST,"mode":a.mode,"options":options,"cases":len(sample),
            "groups":stats,"seconds":perf_counter()-start,"child_peak_rss_kib":resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
            "limitations":"New native readings are unverified. Exact reviewed hashes alone transfer verdicts; runtime differences may alter derivation IDs. No production selection or settings changed."}
    (a.out/"summary.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))


def serialize(x):
    """Retain native tree bracket notation and native array/dict values."""
    if hasattr(x,"pformat") and hasattr(x,"leaves"):
        return {"native_tree":x.pformat(margin=1000000),"leaves":list(x.leaves())}
    if isinstance(x,dict):
        return {k:serialize(v) for k,v in x.items()}
    if isinstance(x,(tuple,list)):
        return [serialize(v) for v in x]
    if x is None or isinstance(x,(str,int,float,bool)):
        return x
    raise TypeError("Unsupported native value "+str(type(x)))


def syntax(a):
    from seman_parser.srl import SRL
    model=SRL()
    stats=Counter()
    start=perf_counter()
    batch=[]
    def process(batch,out):
        texts=[c["source_text"] for c in batch]
        native=model.backend(texts,tasks=["tok","lem","pos","udep","con"])
        keys=list(native)
        tok=[k for k in keys if k=="tok" or k.startswith("tok/")]
        if len(tok)!=1 or not all(any(k==t or k.startswith(t+"/") for k in keys) for t in ("lem","pos","udep","con")):
            raise ValueError("Unexpected native tasks "+repr(keys))
        if any(len(v)!=len(batch) for v in native.values()):
            raise ValueError("Native batch cardinality drift")
        for i,c in enumerate(batch):
            tokens=list(native[tok[0]][i])
            spans=align(c["source_text"],tokens)
            stats["cases"]+=1
            stats["exact_alignment"]+=spans is not None
            stats["native_no_result"]+=not c["whole"]["results"]
            stats["native_no_result_with_exact_syntax"]+=not c["whole"]["results"] and spans is not None
            out.write(json.dumps({"case_id":c["case_id"],"source_text":c["source_text"],
                "source_sha256":c["whole"]["source_sha256"],"token_spans":spans,
                "native_tasks":{k:serialize(v[i]) for k,v in native.items()}},ensure_ascii=False)+"\n")
        out.flush()
        if stats["cases"]%80==0:
            print("SYNTAX_PROGRESS",dict(stats),flush=True)
    with (a.out/"syntax.jsonl").open("w") as out:
        for c in load(a.baseline):
            batch.append(c)
            if len(batch)==8:
                process(batch,out)
                batch=[]
        if batch:
            process(batch,out)
    if stats["cases"]!=1000:
        raise ValueError("Incomplete syntax inventory")
    report={"manifest_sha256":MANIFEST,"provider":model.provenance,"tasks":["tok","lem","pos","udep","con"],
            "counts":stats,"seconds":perf_counter()-start,
            "peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "interpretation":"Independent syntax observations, not a new Seman2 grammatical engine or correctness verdict."}
    (a.out/"summary.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode",choices=[*MODES,"syntax"],required=True)
    for key in ("baseline","ace","grammar","out"):
        p.add_argument("--"+key,type=Path,required=key in ("baseline","out"))
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    (syntax if a.mode=="syntax" else native)(a)


if __name__=="__main__":
    main()
