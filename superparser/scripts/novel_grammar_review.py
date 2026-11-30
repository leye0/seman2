"""Primary Novel-1000 grammatical correctness ledger, not coverage.

Every positive or negative review binds to exact source and native reading.
Do not automatically promote agreement, absence of flags, or native coverage
to a correct verdict. Changes invalidate old judgments until re-reviewed.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

MANIFEST = "93bb915a30a956fef8c465a7dd684e57cfd2b2866f225409c9fd4686d0b2e5af"
GRAMMAR = "2968621bf88d50cffa9ec52c5edead7b16aabff573421f2f97c113e056ff5c82"
ACE = "4e3726a9e017d1e3eaa99fb89b873dfeaac3c0c0bd1989927cef6c42421f57ca"
LEDGER = Path(__file__).resolve().parents[1] / "research" / "novel_grammar_review" / "ledger.json"
VERDICTS = ("perfect","imperfect","failure","unverified")


def digest(text):
    return sha256(text.encode()).hexdigest()


def reading_digest(reading):
    return digest(json.dumps([reading[k] for k in ("tree","mrs","derivation")],
                             ensure_ascii=False,separators=(",",":")))


def verdict(case, review):
    native = case["whole"]
    source_hash = digest(case["source_text"])
    if native["source_text"] != case["source_text"] or native["source_sha256"] != source_hash:
        raise ValueError("Source identity drift")
    readings = native["results"]
    if native["n_results"] != len(readings) or [r["native_rank"] for r in readings] != list(range(1,len(readings)+1)):
        raise ValueError("Native reading cardinality or rank drift")
    if review and review["source_sha256"] != source_hash:
        raise ValueError("Review source drift")
    if native["status"] == "no_analysis_returned" and not readings:
        return "failure","no_native_analysis",False
    if native["status"] != "has_native_analysis" or not readings:
        return "unverified","native_interface_or_empty",False
    if review is None:
        return "unverified","not_reviewed",False
    if review["rank"] != 1 or reading_digest(readings[0]) != review["reading_sha256"]:
        return "unverified","reading_changed_requires_review",False
    if review["verdict"] not in VERDICTS or not review["note"].strip():
        raise ValueError("Invalid review")
    return review["verdict"],"preliminary_review",True


def run(native_dir,ledger_path,out):
    meta = json.loads((native_dir/"summary.json").read_text())
    if (meta["manifest_sha256"],meta["grammar_sha256"],meta["ace_sha256"]) != (MANIFEST,GRAMMAR,ACE):
        raise ValueError("Native baseline provenance drift")
    if meta["evaluated_cases"] != 1000 or not meta["complete_corpus"]:
        raise ValueError("Incomplete corpus")
    ledger=json.loads(ledger_path.read_text())
    if ledger["manifest_sha256"]!=MANIFEST:
        raise ValueError("Ledger manifest drift")
    reviews={}
    for r in ledger["reviews"]:
        if r["case_id"] in reviews:
            raise ValueError("Duplicate review")
        reviews[r["case_id"]]=r
    alternatives={}
    for r in ledger.get("alternative_reviews",[]):
        key=(r["case_id"],r["rank"])
        if key in alternatives or r["rank"]<=1 or r["verdict"] not in VERDICTS or not r["note"].strip():
            raise ValueError("Invalid alternative review")
        alternatives[key]=r
    matched_alternatives=set()
    any_perfect=0
    alternative_only=0
    counts=Counter({v:0 for v in VERDICTS})
    reasons=Counter()
    categories=Counter()
    records=[]
    seen=[]
    with (native_dir/"cases.jsonl").open() as f:
        for line in f:
            c=json.loads(line)
            cid=c["case_id"]
            seen.append(cid)
            review=reviews.get(cid)
            v,reason,matched=verdict(c,review)
            counts[v]+=1
            reasons[reason]+=1
            if matched and review.get("category"):
                categories[review["category"]]+=1
            verified=[]
            for reading in c["whole"]["results"]:
                key=(cid,reading["native_rank"])
                alt=alternatives.get(key)
                if alt:
                    if alt["source_sha256"]!=c["whole"]["source_sha256"]:
                        raise ValueError("Alternative source drift")
                    if alt["reading_sha256"]==reading_digest(reading):
                        verified.append(alt)
                        matched_alternatives.add(key)
            alternative_perfect=any(r["verdict"]=="perfect" for r in verified)
            any_perfect+=v=="perfect" or alternative_perfect
            alternative_only+=v!="perfect" and alternative_perfect
            records.append({"alternative_reviews":verified,"case_id":cid,"source_text":c["source_text"],
                "source_sha256":c["whole"]["source_sha256"],"verdict":v,"reason":reason,
                "native_status":c["whole"]["status"],"n_results":c["whole"]["n_results"],
                "first_reading_sha256":reading_digest(c["whole"]["results"][0]) if c["whole"]["results"] else None,
                "review":review if matched else None})
    if seen != [f"Q3-{i}" for i in range(1,1001)] or not reviews.keys() <= set(seen):
        raise ValueError("Frozen case IDs drift")
    if sum(counts.values())!=1000:
        raise ValueError("Verdict cardinality drift")
    report={"manifest_sha256":MANIFEST,"cases":1000,"rank_one_verdicts":dict(counts),
            "reasons":dict(reasons),"reviewed_error_categories":dict(categories),
            "matched_reviews":reasons["preliminary_review"],
            "matched_alternative_reviews":len(matched_alternatives),
            "unmatched_alternative_reviews":len(alternatives)-len(matched_alternatives),
            "cases_with_reviewed_perfect_reading":any_perfect,
            "cases_with_perfect_alternative_but_no_perfect_rank_one":alternative_only,
            "verified_perfect_lower_bound_under_current_review":counts["perfect"]/1000,
            "review_status":"preliminary single-reviewer judgments, not independently certified",
            "interpretation":"Unverified is not a failure or success; no full-corpus accuracy estimate. Rank-one verdicts primary; individually reviewed whole alternatives separate; no oracle union."}
    out.mkdir(parents=True,exist_ok=True)
    (out/"summary.json").write_text(json.dumps(report,indent=2)+"\n")
    with (out/"cases.jsonl").open("w") as f:
        for r in records:
            f.write(json.dumps(r,ensure_ascii=False)+"\n")
    print(json.dumps(report,indent=2))
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--native",type=Path,required=True)
    p.add_argument("--ledger",type=Path,default=LEDGER)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    run(a.native,a.ledger,a.out)


if __name__=="__main__":
    main()
