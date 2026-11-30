"""Evaluate actual opt-in recovery on all Novel-1000 sources.

Native baseline and reviewed recovery outputs are immutable. Exact output
hashes alone transfer a preliminary verdict. Unknown new readings do not
count as grammatical corrections.
"""
import argparse
from collections import Counter,defaultdict
from hashlib import file_digest
import json
from pathlib import Path
import resource
from time import perf_counter
from seman_parser import Parser
from scripts.novel_recovery import load
from scripts.novel_grammar_review import MANIFEST,GRAMMAR,ACE,LEDGER,reading_digest,VERDICTS

RECOVERY=LEDGER.with_name("recovery.json")


def known_verdict(native,known):
    if not native["results"]:
        return "failure" if native["status"]=="no_analysis_returned" else "unverified"
    return known.get(reading_digest(native["results"][0]),"unverified")


def index_reviews(*ledgers):
    known=defaultdict(dict)
    for ledger in ledgers:
        if ledger["manifest_sha256"]!=MANIFEST:
            raise ValueError("Review manifest drift")
        for r in ledger["reviews"]+ledger.get("alternative_reviews",[]):
            if r["verdict"] not in VERDICTS or not r["note"].strip():
                raise ValueError("Bad review")
            key=(r["case_id"],r["source_sha256"])
            h=r["reading_sha256"]
            if h in known[key] and known[key][h]!=r["verdict"]:
                raise ValueError("Contradictory review")
            known[key][h]=r["verdict"]
    return known


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("baseline","ace","grammar","out"):
        p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    for path,expected in ((a.ace,ACE),(a.grammar,GRAMMAR)):
        with path.open("rb") as f:
            if file_digest(f,"sha256").hexdigest()!=expected:
                raise ValueError("Native version drift")
    known=index_reviews(json.loads(LEDGER.read_text()),json.loads(RECOVERY.read_text()))
    a.out.mkdir(parents=True,exist_ok=True)
    baseline=Counter({k:0 for k in VERDICTS})
    result=Counter({k:0 for k in VERDICTS})
    transitions=Counter()
    stats=Counter()
    start=perf_counter()
    with (a.out/"ace.stderr.log").open("w") as err, (a.out/"cases.jsonl").open("w") as out, Parser(a.grammar,executable=a.ace,stderr=err) as parser:
        for c in load(a.baseline):
            old=c["whole"]
            report=parser.parse_unit(c["source_text"],c["source_constituents"],parse_components=False,resource_retry=True)
            new=report["whole"]
            if new["source_sha256"]!=old["source_sha256"]:
                raise ValueError("Source identity drift")
            if new["status"] in ("interface_error","incomplete_native_output"):
                raise ValueError("Native interface failure")
            k=known.get((c["case_id"],old["source_sha256"]),{})
            b,t=known_verdict(old,k),known_verdict(new,k)
            baseline[b]+=1
            result[t]+=1
            transitions[b+"->"+t]+=1
            attempts=report["whole_resource_attempts"]["attempts"]
            stats["cases"]+=1
            stats["retried"]+=len(attempts)>1
            stats["recovered_coverage"]+=not old["results"] and bool(new["results"])
            stats["lost_coverage"]+=bool(old["results"]) and not new["results"]
            stats["changed_previously_covered_rank1"]+=bool(old["results"] and new["results"] and reading_digest(old["results"][0])!=reading_digest(new["results"][0]))
            stats["known_perfect_reading_available"]+=any(k.get(reading_digest(r))=="perfect" for r in new["results"])
            out.write(json.dumps({"case_id":c["case_id"],"source_sha256":old["source_sha256"],
                "baseline_verdict":b,"retry_verdict":t,"report":report},ensure_ascii=False)+"\n")
            if stats["cases"]%50==0:
                print("RECOVERY",stats["cases"],dict(stats),flush=True)
    if stats["cases"]!=1000:
        raise ValueError("Incomplete replay")
    summary={"manifest_sha256":MANIFEST,"baseline_verdicts":baseline,"retry_verdicts":result,
             "transitions":transitions,"stats":stats,"seconds":perf_counter()-start,
             "child_peak_rss_kib":resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
             "interpretation":"First reading of selected native attempt; provisional exact-hash reviews. Unknown outputs remain unverified. No automatic ranking or production default change."}
    (a.out/"summary.json").write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=2))


if __name__=="__main__":
    main()
