"""Paired historical Seman2 / native ERG coverage and grammatical review.

A complete tree is coverage only. Human review of whole grammar is distinct
from semantic graph completeness. No selection policy or production rules.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from statistics import median

MANIFEST = "93bb915a30a956fef8c465a7dd684e57cfd2b2866f225409c9fd4686d0b2e5af"
IDS = [f"Q3-{i}" for i in range(1, 1001)]
VERDICTS = ("plausible", "defect", "failure", "unverified")


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False,
        sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def load_legacy(root):
    cases = {}
    for group in (500, 600, 700, 800, 900, 1000):
        paths = list(root.rglob(f"novel-{group}-parses.jsonl"))
        if len(paths) != 1:
            raise ValueError(f"Missing or ambiguous historical cohort {group}")
        with paths[0].open() as f:
            for line in f:
                c = json.loads(line)
                cid = c["transfer_id"]
                if cid in cases:
                    raise ValueError("Duplicate historical case")
                cases[cid] = c
    if set(cases) != set(IDS):
        raise ValueError("Historical frozen IDs drift")
    return cases


def load_native(root):
    paths = list(root.rglob("erg-full/summary.json"))
    if len(paths) != 1:
        raise ValueError("Missing or ambiguous native full benchmark")
    path = paths[0]
    meta = json.loads(path.read_text())
    if (meta["manifest_sha256"] != MANIFEST or
        meta["evaluated_cases"] != 1000 or not meta["complete_corpus"]):
        raise ValueError("Native manifest or denominator drift")
    with path.with_name("cases.jsonl").open() as f:
        rows = [json.loads(line) for line in f]
    if [r["case_id"] for r in rows] != IDS:
        raise ValueError("Native frozen IDs drift")
    return {r["case_id"]:r for r in rows}, meta


def check_review(review, source_hash, old_hash, new_hash):
    if review["source_sha256"] != source_hash:
        raise ValueError("Review source drift")
    results = {}
    for key, actual in (("legacy", old_hash), ("erg", new_hash)):
        r = review[key]
        if r["verdict"] not in VERDICTS or not r["note"].strip():
            raise ValueError("Invalid grammatical review")
        results[key] = r if r["reading_sha256"] == actual else None
    return results


def compare(legacy_root, native_root, review_path, out):
    old = load_legacy(legacy_root)
    new, meta = load_native(native_root)
    reviews = {}
    if review_path:
        for r in json.loads(review_path.read_text())["cases"]:
            if r["case_id"] in reviews or r["case_id"] not in old:
                raise ValueError("Duplicate or unknown review")
            reviews[r["case_id"]] = r
    out.mkdir(parents=True, exist_ok=True)
    coverage, statuses, reviewed_pairs = Counter(), Counter(), Counter()
    old_verdicts, new_verdicts = Counter(), Counter()
    old_times, new_times = [], []
    old_forest = old_kbest = 0
    with (out/"cases.jsonl").open("w") as f:
        for cid in IDS:
            a, b = old[cid], new[cid]
            w = b["whole"]
            source = b["source_text"]
            source_hash = hashlib.sha256(source.encode()).hexdigest()
            if (a["source_text"], a["text"], a["book_id"],
                a["structural_core_source_span"]) != (source, source, b["book_id"], b["source_span"]):
                raise ValueError(f"Historical/native source drift: {cid}")
            if w["source_text"] != source or w["source_sha256"] != source_hash:
                raise ValueError(f"Native source drift: {cid}")
            readings = w["results"]
            if w["n_results"] != len(readings) or [r["native_rank"] for r in readings] != list(range(1,len(readings)+1)):
                raise ValueError(f"Native reading count/rank drift: {cid}")
            o = a["status"] == "complete" and bool(a["tree"]) and bool(a["selected_graph"])
            n = w["status"] == "has_native_analysis" and bool(readings)
            coverage["both" if o and n else "legacy_only" if o else "erg_only" if n else "neither"] += 1
            statuses[f'{a["status"]}|{w["status"]}'] += 1
            old_forest += bool(a["forest_budget_exceeded"])
            old_kbest += bool(a["kbest_budget_exceeded"])
            old_times.append(a["wall_ms"])
            new_times.append(w["elapsed_seconds"]*1000)
            oh = digest([a["tree"], a["selected_graph"]]) if o else None
            nh = digest([readings[0][k] for k in ("tree","mrs","derivation")]) if n else None
            review = check_review(reviews[cid], source_hash, oh, nh) if cid in reviews else {}
            ov = review.get("legacy")
            nv = review.get("erg")
            vo = ov["verdict"] if ov else "unverified"
            vn = nv["verdict"] if nv else ("failure" if w["status"] == "no_analysis_returned" and not readings else "unverified")
            old_verdicts[vo] += 1
            new_verdicts[vn] += 1
            if ov and nv:
                reviewed_pairs[f"{vo}|{vn}"] += 1
            f.write(json.dumps({"case_id":cid,"source_text":source,"source_sha256":source_hash,
                "source_span":b["source_span"],"book_id":b["book_id"],"legacy_covered":o,
                "erg_covered":n,"legacy_status":a["status"],"erg_status":w["status"],
                "legacy_reading_sha256":oh,"erg_reading_sha256":nh,"legacy_verdict":vo,
                "erg_verdict":vn,"legacy_review":ov,"erg_review":nv,"legacy_wall_ms":old_times[-1],
                "erg_wall_ms":new_times[-1],"legacy_tree":a["tree"],"legacy_display_tree":a["display_tree"],
                "legacy_graph":a["selected_graph"],"erg_readings":readings},ensure_ascii=False)+"\n")
    report = {"cases":1000,"manifest_sha256":MANIFEST,
        "coverage":dict(coverage),"statuses":dict(statuses),
        "legacy_forest_flags":old_forest,"legacy_kbest_flags":old_kbest,
        "legacy_ms":{"median":median(old_times),"sum":sum(old_times)},
        "erg_ms":{"median":median(new_times),"sum":sum(new_times)},
        "legacy_verdicts":dict(old_verdicts),"erg_verdicts":dict(new_verdicts),
        "matched_review_pairs":dict(reviewed_pairs),"native_provenance":meta,
        "interpretation":"Coverage is not correctness. Plausible = preliminary whole syntax review, not semantic certification. Targeted paired reviews are not a representative accuracy sample. Union coverage is not a hybrid result."}
    (out/"summary.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--legacy",type=Path,required=True)
    p.add_argument("--native",type=Path,required=True)
    p.add_argument("--reviews",type=Path)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    compare(a.legacy,a.native,a.reviews,a.out)


if __name__=="__main__":
    main()
