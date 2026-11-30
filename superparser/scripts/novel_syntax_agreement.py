"""Run independent syntax and compare all 8,450 original native readings."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
import resource
from time import perf_counter
from scripts.novel_recovery import load
from scripts.novel_grammar_review import MANIFEST,LEDGER,reading_digest
from seman_parser.syntax import Syntax,syntax_agreement


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--observations",type=Path,help="Replay prior syntax output rather than run model")
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    ledger=json.loads(LEDGER.read_text())
    if ledger["manifest_sha256"]!=MANIFEST:
        raise ValueError("Ledger manifest drift")
    known=defaultdict(dict)
    for r in ledger["reviews"]+ledger.get("alternative_reviews",[]):
        known[(r["case_id"],r["source_sha256"])][r["reading_sha256"]]=r["verdict"]
    counts=Counter()
    transitions=Counter()
    start=perf_counter()
    model=None if a.observations else Syntax()
    previous={}
    if a.observations:
        with a.observations.open() as f:
            for line in f:
                r=json.loads(line)
                if r["case_id"] in previous:
                    raise ValueError("Duplicate syntax row")
                previous[r["case_id"]]=r["observation"]
    def process(batch,out,score_out):
        observations=[previous[c["case_id"]] for c in batch] if a.observations else model.inspect_many([c["source_text"] for c in batch])
        for c,obs in zip(batch,observations,strict=True):
            n=c["whole"]
            score=syntax_agreement(n,obs)
            rank=score["suggested_rank"]
            counts["cases"]+=1
            counts["exact_token_alignment"]+=obs["alignment"]=="exact"
            counts["native_covered"]+=bool(n["results"])
            counts["comparable_cases"]+=rank is not None
            counts["changed_suggestion"]+=rank is not None and rank!=1
            counts["native_readings"]+=len(score["scores"])
            counts["comparable_readings"]+=sum(s["status"]=="compared" for s in score["scores"])
            review=known[(c["case_id"],n["source_sha256"])]
            first=review.get(reading_digest(n["results"][0]),"unverified") if n["results"] else "failure"
            suggested=review.get(reading_digest(n["results"][rank-1]),"unverified") if rank else first
            transitions[first+"->"+suggested]+=1
            counts["known_perfect_first"]+=first=="perfect"
            counts["known_perfect_suggested"]+=suggested=="perfect"
            if rank and rank!=1 and first=="perfect" and suggested=="unverified":
                counts["known_perfect_changed_requires_review"]+=1
            out.write(json.dumps({"case_id":c["case_id"],"observation":obs},ensure_ascii=False)+"\n")
            score_out.write(json.dumps({"case_id":c["case_id"],"source_text":c["source_text"],
                "first_verdict":first,"suggested_verdict":suggested,"agreement":score},ensure_ascii=False)+"\n")
        out.flush()
        score_out.flush()
        if counts["cases"]%80==0:
            print("SYNTAX",dict(counts),flush=True)
    batch=[]
    with (a.out/"syntax.jsonl").open("w") as out,(a.out/"agreement.jsonl").open("w") as score_out:
        for c in load(a.baseline):
            batch.append(c)
            if len(batch)==8:
                process(batch,out,score_out)
                batch=[]
        if batch:
            process(batch,out,score_out)
    if counts["cases"]!=1000 or a.observations and len(previous)!=1000:
        raise ValueError("Incomplete corpus")
    summary={"manifest_sha256":MANIFEST,"counts":dict(counts),"verdict_transitions":dict(transitions),
             "provider":model.provenance if model else "artifact replay",
             "seconds":perf_counter()-start,"peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
             "limitations":["Fixed unsupervised bracket overlap, no gold used in scoring.",
                 "Punctuation and case ignored ONLY in bracket comparison; source and provider outputs unchanged.",
                 "Different treebank conventions and dependency representations; agreement is not grammatical accuracy.",
                 "Changed unknown readings must be individually reviewed; no production reranking."]}
    (a.out/"summary.json").write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=2))


if __name__=="__main__":
    main()
