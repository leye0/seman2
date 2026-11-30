"""Paired offline evaluation on all 1000 sources, with no oracle selection.

Compare exact existing baseline, actual memory retry and a conservative
experimental YY fallback. Separately audit the HanLP rank suggestion.
No parser/model inference or production changes in this replay.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
from scripts.novel_grammar_review import MANIFEST,LEDGER,VERDICTS,reading_digest
from scripts.novel_retry_verdicts import RECOVERY,index_reviews,known_verdict
from scripts.novel_recovery import load

YY=LEDGER.with_name("yy.json")


def read_rows(path):
    with path.open() as f:
        for line in f:
            yield json.loads(line)


def by_case(path):
    result={}
    for row in read_rows(path):
        cid=row["case_id"]
        if cid in result:
            raise ValueError("Duplicate case: "+cid)
        result[cid]=row
    return result


def rescue(old,retry,yy):
    """Only replace a native empty response with a complete anchored result."""
    if old["results"] or old["status"]!="no_analysis_returned":
        return old,"original"
    if retry["results"] and retry["status"]=="has_native_analysis":
        return retry,"retry"
    if yy and not yy["invalid_offsets"]:
        n=yy["native_yy_response"]
        if n["results"] and n["status"]=="has_native_analysis":
            return n,"augmented_yy"
    return old,"original"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("baseline","retry","yy","syntax","out"):
        p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    for directory in (a.retry,a.yy,a.syntax):
        if json.loads((directory/"summary.json").read_text())["manifest_sha256"]!=MANIFEST:
            raise ValueError("Artifact manifest drift")
    if json.loads((a.yy/"summary.json").read_text())["mode"]!="augmented":
        raise ValueError("Expected augmented native lattice")
    known=index_reviews(*(json.loads(p.read_text()) for p in (LEDGER,RECOVERY,YY)))
    yy=by_case(a.yy/"observations.jsonl")
    syn=by_case(a.syntax/"agreement.jsonl")
    if len(syn)!=1000 or len(yy)!=107:
        raise ValueError("Artifact cardinality drift")
    policies=("baseline","actual_retry","conservative_fallback","syntax_suggestion")
    totals={p:Counter({v:0 for v in VERDICTS}) for p in policies}
    transitions={p:Counter() for p in policies if p!="baseline"}
    selected=Counter()
    coverage=Counter()
    changes=Counter()
    seen=set()
    a.out.mkdir(parents=True,exist_ok=True)
    with (a.out/"cases.jsonl").open("w") as f:
        for c,r in zip(load(a.baseline),read_rows(a.retry/"cases.jsonl"),strict=True):
            cid=c["case_id"]
            old=c["whole"]
            h=old["source_sha256"]
            n=r["report"]["whole"]
            s=syn[cid]
            y=yy.get(cid)
            if (r["case_id"]!=cid or r["source_sha256"]!=h or n["source_sha256"]!=h
                or s["agreement"]["source_sha256"]!=h or s["source_text"]!=c["source_text"]
                or y and (y["source_sha256"]!=h or y["source_text"]!=c["source_text"])):
                raise ValueError("Artifact source mismatch "+cid)
            seen.add(cid)
            k=known.get((cid,h),{})
            chosen,provider=rescue(old,n,y)
            rank=s["agreement"]["suggested_rank"]
            if rank is not None and not 1<=rank<=len(old["results"]):
                raise ValueError("Invalid suggested rank")
            selected[provider]+=1
            candidates={"baseline":old,"actual_retry":n,"conservative_fallback":chosen,
                        "syntax_suggestion":{**old,"results":old["results"][rank-1:rank]} if rank else old}
            verdicts={p:known_verdict(v,k) for p,v in candidates.items()}
            b=verdicts["baseline"]
            for p,v in candidates.items():
                totals[p][verdicts[p]]+=1
                coverage[p]+=bool(v["results"])
                if p!="baseline":
                    transitions[p][b+"->"+verdicts[p]]+=1
                    if old["results"] and (not v["results"] or reading_digest(old["results"][0])!=reading_digest(v["results"][0])):
                        changes[p]+=1
            f.write(json.dumps({"case_id":cid,"source_sha256":h,"verdicts":verdicts,
                                "fallback_provider":provider,"syntax_rank":rank,
                                "fallback_reading_sha256":reading_digest(chosen["results"][0]) if chosen["results"] else None},
                               ensure_ascii=False)+"\n")
    if len(seen)!=1000 or not yy.keys()<=seen or syn.keys()!=seen:
        raise ValueError("Incomplete corpus")
    if changes["conservative_fallback"]:
        raise ValueError("Fallback overwrote existing native analysis")
    summary={"manifest_sha256":MANIFEST,"cases":len(seen),"verdicts":totals,
             "coverage":coverage,"transitions":transitions,"fallback_provider_counts":selected,
             "changed_previously_covered_first":changes,
             "interpretation":"Frozen artifact replay, not a new live run. Exact reviewed hashes alone transfer preliminary verdicts. No gold used in fallback or syntax selection. YY is experimental, not deployed."}
    (a.out/"summary.json").write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=2))


if __name__=="__main__":
    main()
