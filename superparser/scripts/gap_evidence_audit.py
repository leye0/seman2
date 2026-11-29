"""Offline research audit of frozen provider evidence; no production inference."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

MODES = ("erg", "hanlp", "allen", "lexical")
FOCUS = ("srl_neither", "wsd_gold_miss", "wordnet_no_candidate", "erg_no_native_analysis")


def rows(path):
    with path.open(encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)


def digest(text):
    return sha256(text.encode()).hexdigest()


def index(source):
    result = {}
    for row in source:
        if row["id"] in result:
            raise ValueError("Duplicate observation: " + row["id"])
        result[row["id"]] = row
    return result


def srl_evidence(report, tokens, target):
    i, label, k = target
    if report["alignment"] != "exact" or [t["text"] for t in report["tokens"]] != tokens:
        raise ValueError("External token alignment drift")
    if not (0 <= i < len(tokens) and 0 <= k < len(tokens)):
        raise ValueError("Gold target outside tokens")
    frames = [f for f in report["frames"]
              if any(p["token_span"] == [i, i + 1] for p in f["predicates"])]
    args = [a for f in frames for a in f["arguments"]]
    for a in args:
        lo, hi = a["token_span"]
        if not 0 <= lo < hi <= len(tokens):
            raise ValueError("Invalid native argument span")
    covering = [a for a in args if a["token_span"][0] <= k < a["token_span"][1]]
    same = [a for a in args if a["label"] == label]
    kind = ("hit" if any(a["label"] == label for a in covering)
            else "predicate_absent" if not frames
            else "other_label" if covering
            else "same_label_elsewhere" if same
            else "head_and_label_absent")
    return {"classification": kind, "covering": covering, "same_label": same,
            "matched_frames": frames}


def gold_rank(w):
    gold = set(w["target"]["gold_keys"])
    return next((i for i, s in enumerate(w["prediction"]["alternatives"], 1)
                 if gold.intersection(s["lemma_keys"])), None)


def native_failure(row):
    native = row["native"]["native_response"]
    return {"status": row["status"], "native_error": native.get("error"),
            "notes": native.get("NOTES"), "warnings": native.get("WARNINGS"),
            "errors": native.get("ERRORS"), "reused": row["reused"]}


def audit(campaign, results, report, out):
    cases = list(rows(campaign / "cases.jsonl"))
    manifest = json.loads((campaign / "manifest.json").read_text())
    fingerprint = digest(json.dumps(cases, sort_keys=True, ensure_ascii=False, separators=(",", ":")))
    if fingerprint != manifest["manifest_sha256"]:
        raise ValueError("Campaign manifest drift")
    by_id = index(cases)
    if Counter(c["cohort"] for c in cases) != manifest["counts"]:
        raise ValueError("Campaign cohort drift")
    if any(digest(c["text"]) != c["source_sha256"] for c in cases):
        raise ValueError("Source hash drift")
    gaps = list(rows(report / "gaps.jsonl"))
    previous = json.loads((report / "summary.json").read_text())
    if previous["manifest"] != manifest or previous["gap_records"] != len(gaps):
        raise ValueError("Original report mismatch")
    models = {}
    for mode in MODES:
        d = results / ("gap-" + mode)
        summary = json.loads((d / "summary.json").read_text())
        if summary["manifest_sha256"] != fingerprint or summary["mode"] != mode:
            raise ValueError("Provider manifest mismatch: " + mode)
        # Stream large native records; preserve failure evidence, not all derivations in RAM.
        def compact():
            for row in rows(d / "observations.jsonl"):
                if row["source_sha256"] != by_id[row["id"]]["source_sha256"]:
                    raise ValueError("Provider source mismatch")
                if mode == "erg" and row["status"] == "has_native_analysis":
                    row = {k: v for k, v in row.items() if k != "native"}
                yield row
        models[mode] = index(compact())
        expected = {c["id"] for c in cases if mode != "allen" or "external" in c}
        if models[mode].keys() != expected or summary["rows"] != len(expected):
            raise ValueError("Provider cardinality: " + mode)
    # Independently reproduce every external head score, not only reported misses.
    paired = Counter()
    for cid, a in models["allen"].items():
        ext = by_id[cid]["external"]
        h = models["hanlp"][cid]
        for model in (a, h):
            if [x["target"] for x in model["checks"]] != ext["targets"]:
                raise ValueError("Gold target drift")
        for hc, ac in zip(h["checks"], a["checks"]):
            hits = []
            for model, check in ((h, hc), (a, ac)):
                ev = srl_evidence(model["report"], ext["tokens"], check["target"])
                hit = ev["classification"] == "hit"
                if hit != check["hit"] or bool(ev["matched_frames"]) != check["predicate_found"]:
                    raise ValueError("Original SRL scorer disagreement")
                hits.append(hit)
            paired[str(tuple(hits))] += 1
    counts = Counter()
    srl_pairs, srl_roles, wsd_ranks, lexical_pos, native_errors = (Counter() for _ in range(5))
    lexical_pairs = set()
    out.mkdir(parents=True, exist_ok=True)
    with (out / "evidence.jsonl").open("w", encoding="utf-8") as f:
        for g in gaps:
            if g["kind"] not in FOCUS:
                continue
            cid, kind = g["id"], g["kind"]
            c = by_id[cid]
            if g["cohort"] != c["cohort"]:
                raise ValueError("Gap cohort drift")
            counts[kind] += 1
            e = {"gap": g, "source_sha256": c["source_sha256"], "source_text": c["text"],
                 "adjudication": "unreviewed"}
            if kind == "srl_neither":
                ext = c["external"]
                i, label, k = g["target"]
                if g["target"] not in ext["targets"]:
                    raise ValueError("Unknown gold relation")
                e["gold"] = {"roleset": dict(ext["rolesets"])[i], "predicate": ext["ud_rows"][i],
                             "argument": ext["ud_rows"][k], "tokens": ext["tokens"]}
                for mode in ("hanlp", "allen"):
                    e[mode] = srl_evidence(models[mode][cid]["report"], ext["tokens"], g["target"])
                    if e[mode]["classification"] == "hit":
                        raise ValueError("Gap is a hit")
                pair = "|".join(e[m]["classification"] for m in ("hanlp", "allen"))
                srl_pairs[pair] += 1
                srl_roles[label] += 1
            elif kind == "wsd_gold_miss":
                w = models["lexical"][cid]["wsd"]
                rank = gold_rank(w)
                if w["hit"] or rank == 1 or w["gold_in_inventory"] != (rank is not None):
                    raise ValueError("WSD gap drift")
                e.update(wsd=w, gold_rank=rank)
                wsd_ranks[str(rank)] += 1
            elif kind == "wordnet_no_candidate":
                t = g["token"]
                if t not in models["lexical"][cid]["tokens"] or t["senses"]:
                    raise ValueError("Lexical gap drift")
                lexical_pos[t["pos"]] += 1
                lexical_pairs.add((t["lemma"], t["pos"]))
                e["native_status"] = models["erg"][cid]["status"]
                e["hanlp_alignment"] = models["hanlp"][cid]["report"]["alignment"]
            else:
                row = models["erg"][cid]
                if row["status"] == "has_native_analysis":
                    raise ValueError("Native gap drift")
                e["native_failure"] = native_failure(row)
                native_errors[str(e["native_failure"]["native_error"])] += 1
                e["hanlp_frame_count"] = len(models["hanlp"][cid]["report"]["frames"])
                e["constituents"] = c.get("constituents", [])
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    if counts["srl_neither"] != paired["(False, False)"]:
        raise ValueError("Missing paired gaps")
    all_wsd_ranks = Counter(str(gold_rank(x["wsd"])) for x in models["lexical"].values()
                           if x["wsd"] is not None)
    output = {"manifest_sha256": fingerprint, "focus_counts": dict(counts),
              "paired_heads": dict(paired), "srl_evidence_pairs": dict(srl_pairs),
              "srl_missed_roles": dict(srl_roles), "wsd_missed_gold_ranks": dict(wsd_ranks),
              "wsd_all_gold_ranks": dict(all_wsd_ranks), "lexical_missing_pos": dict(lexical_pos),
              "lexical_missing_distinct_lemma_pos": len(lexical_pairs),
              "erg_native_errors": dict(native_errors),
              "limitations": ["Evidence classifications are not adjudicated causes.",
                              "Head containment is recall, not span precision or F1.",
                              "No candidate filtering or production changes."]}
    (out / "summary.json").write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps(output, indent=2))
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("campaign", "results", "report", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    a = parser.parse_args()
    audit(a.campaign, a.results, a.report, a.out)


if __name__ == "__main__":
    main()
