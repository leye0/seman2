"""Research-only paired ACE resource-limit replay, no source or grammar edits."""
import argparse
from collections import Counter
from hashlib import file_digest, sha256
import json
from pathlib import Path
import resource
from time import perf_counter

from scripts.gap_campaign_sources import UP_URL, UP_SHA, fetch, load_campaign, order, up_pool
from scripts.gap_evidence_audit import rows
from seman_parser import Parser


class ExpandedParser(Parser):
    @property
    def options(self):
        # Keep timeout, word cap, result cap, grammar and ACE version identical.
        return [("--max-chart-megabytes=2400" if x == "--max-chart-megabytes=1200"
                 else "--max-unpack-megabytes=3000" if x == "--max-unpack-megabytes=1500"
                 else x) for x in super().options]


def sample(campaign, erg):
    cases, manifest = load_campaign(campaign)
    by_id = {c["id"]: c for c in cases}
    diagnostic = []
    for row in rows(erg / "observations.jsonl"):
        if row["source_sha256"] != by_id[row["id"]]["source_sha256"]:
            raise ValueError("Native source drift")
        error = row["native"]["native_response"].get("error")
        if row["status"] == "no_analysis_returned" and error in (
            "ran out of RAM while building forest", "ran out of RAM while unpacking"
        ):
            diagnostic.append(dict(by_id[row["id"]], experiment="resource_diagnostic"))
    if len(diagnostic) != 33:
        raise ValueError("Unexpected diagnostic count")
    seen = {c["source_sha256"] for c in cases}
    pool = up_pool(fetch(UP_URL, UP_SHA))
    previous = {x["id"] for x in order("up-srl-v1", pool)[:200]}
    holdout = []
    for x in order("erg-resource-holdout-v1", pool):
        text = x["original_text"]
        if not text or x["id"] in previous:
            continue
        digest = sha256(text.encode()).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        holdout.append({"id": "UP:" + x["id"], "text": text, "source_sha256": digest,
                        "experiment": "unseen_source"})
        if len(holdout) == 60:
            break
    if len(holdout) != 60:
        raise ValueError("Insufficient disjoint controls")
    return diagnostic + holdout, manifest


def run(a):
    for path, expected in (
        (a.ace, "4e3726a9e017d1e3eaa99fb89b873dfeaac3c0c0bd1989927cef6c42421f57ca"),
        (a.grammar, "2968621bf88d50cffa9ec52c5edead7b16aabff573421f2f97c113e056ff5c82"),
    ):
        with path.open("rb") as f:
            if file_digest(f, "sha256").hexdigest() != expected:
                raise ValueError("Native version drift")
    cases, manifest = sample(a.campaign, a.erg)
    cls = ExpandedParser if a.mode == "expanded" else Parser
    a.out.mkdir(parents=True, exist_ok=True)
    start = perf_counter()
    with (a.out / "ace.stderr.log").open("w") as err, \
         (a.out / "observations.jsonl").open("w") as out, \
         cls(a.grammar, executable=a.ace, stderr=err) as parser:
        init = perf_counter() - start
        options = parser.options
        total = 0.0
        for c in cases:
            t = perf_counter()
            native = parser.parse(c["text"])
            elapsed = perf_counter() - t
            total += elapsed
            if native["source_sha256"] != c["source_sha256"]:
                raise ValueError("Native input drift")
            if native["status"] in ("interface_error", "incomplete_native_output"):
                raise ValueError("Native interface failure: " + c["id"])
            row = {"id": c["id"], "source_sha256": c["source_sha256"],
                   "experiment": c["experiment"], "seconds": elapsed, "native": native}
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
    summary = {"mode": a.mode, "manifest_sha256": manifest["manifest_sha256"],
               "sample_sha256": sha256(json.dumps(cases, sort_keys=True, ensure_ascii=False,
                                                    separators=(",", ":")).encode()).hexdigest(),
               "options": options, "rows": len(cases), "initialization_seconds": init,
               "inference_seconds": total,
               "child_peak_rss_kib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
               "python_peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    (a.out / "summary.json").write_text(json.dumps(summary, indent=2))


def compare(a):
    dirs = [a.results / ("erg-resource-" + mode) for mode in ("baseline", "expanded")]
    meta = [json.loads((d / "summary.json").read_text()) for d in dirs]
    for key in ("manifest_sha256", "sample_sha256", "rows"):
        if meta[0][key] != meta[1][key]:
            raise ValueError("Non-comparable runs: " + key)
    counts = {}
    errors = {}
    costs = {}
    changes = []
    before, after = [rows(d / "observations.jsonl") for d in dirs]
    n = 0
    for b, t in zip(before, after, strict=True):
        n += 1
        for key in ("id", "source_sha256", "experiment"):
            if b[key] != t[key]:
                raise ValueError("Paired source drift")
        group = b["experiment"]
        c = counts.setdefault(group, Counter())
        e = errors.setdefault(group, Counter())
        time = costs.setdefault(group, Counter())
        bn, tn = b["native"], t["native"]
        bh, th = [x["status"] == "has_native_analysis" for x in (bn, tn)]
        c["cases"] += 1
        c["baseline_covered"] += bh
        c["expanded_covered"] += th
        c["newly_covered"] += not bh and th
        c["lost_coverage"] += bh and not th
        c["both_covered_ranked_mrs_changed"] += bool(bh and th and
            [x["mrs"] for x in bn["results"]] != [x["mrs"] for x in tn["results"]])
        for mode, row in (("baseline", b), ("expanded", t)):
            e[mode + ":" + str(row["native"]["native_response"].get("error"))] += 1
            time[mode] += row["seconds"]
        if bh != th:
            changes.append({"id": b["id"], "experiment": group,
                            "baseline_status": bn["status"], "expanded_status": tn["status"]})
    if n != 93 or n != meta[0]["rows"]:
        raise ValueError("Incomplete paired experiment")
    report = {"runs": meta, "coverage": counts, "native_errors": errors,
              "inference_seconds_by_group": costs, "coverage_changes": changes,
              "limitations": ["Coverage not correctness; no annotated native reading gold.",
                              "Diagnostic cohort selected by prior failures; unseen-source cohort disjoint.",
                              "Separate runner peak RSS, not per-sentence allocation.",
                              "No production settings changed."]}
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "summary.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode", choices=["baseline", "expanded", "compare"], required=True)
    for name in ("campaign", "erg", "ace", "grammar", "results"):
        p.add_argument("--" + name, type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    (compare if a.mode == "compare" else run)(a)


if __name__ == "__main__":
    main()
