"""Research-only exact-padding experiment for GlossBERT 1.0.6."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import resource
from time import perf_counter

from scripts.gap_campaign_sources import (
    WSD_ROOT, fetch, load_campaign, select_wsd, write_jsonl, read_jsonl,
)
from seman_parser.wsd import WSD, UPOS_TO_WN


def trim_padding(module, args, kwargs):
    """Only remove suffix columns masked out for every row; keep native feature IDs."""
    mask = kwargs["attention_mask"]
    if mask.ndim != 2 or mask.shape[1] == 0:
        raise ValueError("Unexpected upstream mask")
    if not ((mask == 0) | (mask == 1)).all():
        raise ValueError("Expected binary attention mask")
    # Determine last nonpadding column, not a word-count heuristic.
    columns = mask.any(dim=0).nonzero().flatten()
    if not len(columns):
        raise ValueError("Empty upstream attention mask")
    stop = int(columns[-1]) + 1
    result = dict(kwargs)
    for name in ("input_ids", "token_type_ids", "attention_mask"):
        tensor = kwargs[name]
        if tensor.shape != mask.shape:
            raise ValueError("Upstream feature shape drift")
        result[name] = tensor[:, :stop]
    return args, result


def sample(campaign):
    cases, manifest = load_campaign(campaign)
    seen = {x["source_sha256"] for x in cases}
    heldout = select_wsd(
        fetch(WSD_ROOT + "ALLamended.data.xml", "39fd90273022aacfd35f69bea9aae313a9dbcd9e", git=True),
        fetch(WSD_ROOT + "ALLamended.gold.key.txt", "de5bbff78a903817b67291ee1cbdfa7048d24231", git=True),
        seen,
    )[:100]
    # No discovery sentences or score-driven selection.
    if len(heldout) != 100 or len({x["source_sha256"] for x in heldout}) != 100:
        raise ValueError("Held-out cardinality")
    return heldout, manifest


def run(a):
    from importlib.metadata import version
    import torch
    if version("glossbert") != "1.0.6":
        raise ValueError("Expected audited upstream version")
    # Validate that masked suffix removal retains all tokens and interior mask zeros.
    ids = torch.tensor([[1, 2, 0, 0], [1, 0, 3, 0]])
    mask = torch.tensor([[1, 1, 0, 0], [1, 0, 1, 0]])
    _, trimmed = trim_padding(None, (), {"input_ids": ids, "token_type_ids": ids,
                                          "attention_mask": mask, "labels": None})
    assert trimmed["attention_mask"].tolist() == [[1, 1, 0], [1, 0, 1]]
    assert trimmed["input_ids"].tolist() == [[1, 2, 0], [1, 0, 3]]
    cases, manifest = sample(a.campaign)
    start = perf_counter()
    wsd = WSD()
    init = perf_counter() - start
    rss_init = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    hook = None
    if a.mode == "trimmed":
        hook = wsd.backend.model.register_forward_pre_hook(trim_padding, with_kwargs=True)
    out = []
    try:
        for c in cases:
            t = c["wsd_target"]
            start = perf_counter()
            result = wsd.target(c["text"], *t["span"], t["lemma"], UPOS_TO_WN[t["pos"]])
            seconds = perf_counter() - start
            out.append({"id": c["id"], "source_sha256": c["source_sha256"],
                        "target": t, "result": result, "seconds": seconds})
    finally:
        if hook is not None:
            hook.remove()
    a.out.mkdir(parents=True, exist_ok=True)
    write_jsonl(a.out / "observations.jsonl", out)
    summary = {"mode": a.mode, "discovery_manifest": manifest["manifest_sha256"],
               "sample_sha256": sha256(json.dumps(cases, sort_keys=True, ensure_ascii=False,
                                                    separators=(",", ":")).encode()).hexdigest(),
               "provider": wsd.provenance, "rows": len(out), "initialization_seconds": init,
               "peak_rss_after_init_kib": rss_init,
               "peak_process_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
               "inference_seconds": sum(x["seconds"] for x in out),
               "threads": torch.get_num_threads()}
    (a.out / "summary.json").write_text(json.dumps(summary, indent=2))


def compare(a):
    dirs = [a.results / ("wsd-padding-" + mode) for mode in ("baseline", "trimmed")]
    meta = [json.loads((d / "summary.json").read_text()) for d in dirs]
    for key in ("sample_sha256", "discovery_manifest", "provider", "rows", "threads"):
        if meta[0][key] != meta[1][key]:
            raise ValueError("Non-comparable runs: " + key)
    before, after = [read_jsonl(d / "observations.jsonl") for d in dirs]
    if len(before) != 100 or len(after) != 100:
        raise ValueError("Incomplete evaluation")
    changes = []
    hit_counts = [0, 0]
    gains = losses = rank_changes = top_changes = 0
    max_score_delta = 0.0
    for b, t in zip(before, after):
        for key in ("id", "source_sha256", "target"):
            if b[key] != t[key]:
                raise ValueError("Paired target drift")
        alternatives = [x["result"]["alternatives"] for x in (b, t)]
        ids = [[s["id"] for s in alt] for alt in alternatives]
        if set(ids[0]) != set(ids[1]) or len(ids[0]) != len(ids[1]):
            raise ValueError("Candidate inventory changed")
        scores = [{s["id"]: s["score"] for s in alt} for alt in alternatives]
        delta = max((abs(scores[0][key] - scores[1][key]) for key in scores[0]), default=0.0)
        max_score_delta = max(max_score_delta, delta)
        gold = set(b["target"]["gold_keys"])
        hits = [bool(alt and gold.intersection(alt[0]["lemma_keys"])) for alt in alternatives]
        for i in range(2):
            hit_counts[i] += hits[i]
        gains += not hits[0] and hits[1]
        losses += hits[0] and not hits[1]
        rank_changes += ids[0] != ids[1]
        top_changes += ids[0][:1] != ids[1][:1]
        if ids[0] != ids[1]:
            changes.append({"id": b["id"], "baseline": b, "trimmed": t, "hits": hits})
    report = {"runs": meta, "hits": dict(zip(("baseline", "trimmed"), hit_counts)),
              "new_correct": gains, "new_incorrect": losses, "top1_changes": top_changes,
              "full_rank_changes": rank_changes, "max_absolute_score_delta": max_score_delta,
              "speedup": meta[0]["inference_seconds"] / meta[1]["inference_seconds"],
              "limitations": ["Same source dataset, disjoint sentence hashes; training overlap unknown.",
                              "Separate runner peak RSS, not allocation-level marginal memory.",
                              "No production change; numerical and rank drift reported, not hidden."]}
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "summary.json").write_text(json.dumps(report, indent=2))
    write_jsonl(a.out / "changes.jsonl", changes)
    print(json.dumps(report, indent=2))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode", choices=["baseline", "trimmed", "compare"], required=True)
    p.add_argument("--campaign", type=Path)
    p.add_argument("--results", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    (compare if a.mode == "compare" else run)(a)


if __name__ == "__main__":
    main()
