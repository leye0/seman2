"""Measure structural head-pair coverage AND unmatched candidates.

Gold predicate positions supplied; no roleset or label prediction. SRL spans
are expanded to token candidates, not scored as conventional span precision.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter
import resource

from seman_parser import Parser
from seman_parser.native_graph import native_graphs, native_paths
from seman_parser.propbank import PropBank
from seman_parser.srl import align
from scripts.gap_campaign_sources import load_campaign, UP_REV, fetch, up_pool, order
from scripts.gap_evidence_audit import rows

DEV_BLOB = "6a6de224be4d31ac587808f7db61ac1a616825f7"
MODES = ("rank1_variable", "all_variable", "all_one_edge", "all_two_edges")
CORE = {"ARG" + str(i) for i in range(6)}


def pairs_from_graph(report, spans, predicates):
    candidates = {mode: set() for mode in MODES}
    proof = defaultdict(list)
    for reading in report["readings"]:
        graph = reading["graph"]
        if graph is None:
            continue
        rank = reading["native_rank"]
        overlaps = {}
        for ep in graph["eps"]:
            a,b = ep["span"]
            overlaps[ep["id"]] = [i for i,(lo,hi) in enumerate(spans)
                                   if ep["span_status"] == "anchored" and a < hi and lo < b]
        for path in native_paths(graph):
            start, end = path[0]["from"], path[-1]["to"]
            for p in overlaps[start]:
                if p not in predicates:
                    continue
                for k in overlaps[end]:
                    pair = (p,k)
                    modes = ["all_two_edges"]
                    if len(path) == 1:
                        modes.append("all_one_edge")
                        if path[0]["kind"] == "variable":
                            modes.append("all_variable")
                            if rank == 1:
                                modes.append("rank1_variable")
                    for mode in modes:
                        candidates[mode].add(pair)
                    proof[pair].append({"native_rank": rank, "path": path, "modes": modes})
    return candidates, proof


def pairs_from_srl(report, ext, predicates):
    if report["alignment"] != "exact" or [x["text"] for x in report["tokens"]] != ext["tokens"]:
        raise ValueError("SRL alignment mismatch")
    out = set()
    for frame in report["frames"]:
        for p in frame["predicates"]:
            i, j = p["token_span"]
            if j != i + 1 or i not in predicates:
                continue
            for arg in frame["arguments"]:
                a,b = arg["token_span"]
                if not 0 <= a < b <= len(ext["tokens"]):
                    raise ValueError("SRL span mismatch")
                out.update((i,k) for k in range(a,b))
    return out


def metrics(counter, gold, predicted):
    counter["gold"] += len(gold)
    counter["candidates"] += len(predicted)
    counter["matched"] += len(gold & predicted)
    counter["unmatched"] += len(predicted - gold)
    counter["missed"] += len(gold - predicted)


def marginal(counter, gold, before, after):
    if not before <= after:
        raise ValueError("Expected cumulative candidates")
    added = after - before
    counter["added_candidates"] += len(added)
    counter["added_matched"] += len(added & gold)
    counter["added_unmatched"] += len(added - gold)


def report_metrics(counter):
    c = dict(counter)
    c["head_candidate_precision"] = c["matched"] / c["candidates"] if c["candidates"] else None
    c["head_pair_recall"] = c["matched"] / c["gold"] if c["gold"] else None
    return c


def dev_sample(cases):
    seen = {c["source_sha256"] for c in cases}
    url = f"https://raw.githubusercontent.com/UniversalPropositions/UP-1.0/{UP_REV}/UP_English-EWT/en_ewt-up-dev.conllu"
    out = []
    for ext in order("native-graph-dev-v1", up_pool(fetch(url, DEV_BLOB, git=True))):
        text = ext["original_text"]
        if not text:
            continue
        digest = sha256(text.encode()).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        out.append({"id":"UPDEV:" + ext["id"], "text":text, "source_sha256":digest, "external":ext})
        if len(out) == 100:
            return out
    raise ValueError("Insufficient independent source units")


def audit_case(case, native, pb, totals, increments, inventory, evidence, srl=None):
    if native["source_sha256"] != case["source_sha256"] or native["source_text"] != case["text"]:
        raise ValueError("Native source identity drift")
    ext = case["external"]
    predicates = {i for i,_,_ in ext["targets"]}
    gold = {(i,k) for i,_,k in ext["targets"]}
    spans = align(case["text"], ext["tokens"])
    report = native_graphs(native)
    inventory["cases"] += 1
    inventory["aligned_cases"] += spans is not None
    inventory["cases_with_native_readings"] += any(r["graph"] is not None for r in report["readings"])
    inventory["decode_errors"] += sum(r["status"] == "decode_error" for r in report["readings"])
    # All gold pairs remain in denominator, including unaligned or failed cases.
    if spans is None:
        predictions, proof = {mode:set() for mode in MODES}, {}
    else:
        predictions, proof = pairs_from_graph(report, spans, predicates)
    for mode in MODES:
        metrics(totals[mode], gold, predictions[mode])
    for prev, next_ in zip(MODES, MODES[1:]):
        marginal(increments[prev + "_to_" + next_], gold, predictions[prev], predictions[next_])
    if srl is not None:
        sr = {name:pairs_from_srl(r, ext, predicates) for name,r in srl.items()}
        for name,pairs in sr.items():
            metrics(totals[name], gold, pairs)
        union = set().union(*sr.values())
        metrics(totals["srl_union"], gold, union)
        for mode in MODES:
            combined = union | predictions[mode]
            metrics(totals["srl_union+"+mode], gold, combined)
            marginal(increments["srl_union_to_"+mode], gold, union, combined)
    definitions = {}
    rolesets = dict(ext["rolesets"])
    for i, label, k in ext["targets"]:
        roleset = rolesets[i]
        lookup = pb.lookup(roleset)
        inventory["labeled_targets"] += 1
        inventory["roleset_available"] += bool(lookup["entries"])
        if label in CORE:
            inventory["numeric_targets"] += 1
            found = any(child["tag"] == "roles" and any(
                role["tag"] == "role" and role["attributes"].get("n") == label[3:]
                for role in child["children"])
                for entry in lookup["entries"] for child in entry["roleset"]["children"])
            inventory["numeric_definition_available"] += found
            definitions[roleset + ":" + label] = found
    evidence.write(json.dumps({"id":case["id"], "source_sha256":case["source_sha256"],
        "source_text":case["text"], "tokens":ext["tokens"], "alignment":spans is not None,
        "gold_targets":ext["targets"], "native_status":native["status"],
        "native_graphs":report, "gold_inventory_available":definitions,
        "predictions":{mode:sorted(pairs) for mode,pairs in predictions.items()},
        "candidate_paths":[{"pair":pair,"paths":paths} for pair,paths in sorted(proof.items())]},
        ensure_ascii=False) + "\n")


def main():
    from hashlib import file_digest
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("campaign","results","propbank","ace","grammar","out"):
        p.add_argument("--"+name,type=Path,required=True)
    a = p.parse_args()
    for path, expected in ((a.ace,"4e3726a9e017d1e3eaa99fb89b873dfeaac3c0c0bd1989927cef6c42421f57ca"),
                           (a.grammar,"2968621bf88d50cffa9ec52c5edead7b16aabff573421f2f97c113e056ff5c82")):
        with path.open("rb") as f:
            if file_digest(f,"sha256").hexdigest() != expected:
                raise ValueError("Native version drift")
    cases, manifest = load_campaign(a.campaign)
    external = {c["id"]:c for c in cases if "external" in c}
    srl = {}
    for name in ("hanlp","allen"):
        folder = a.results / ("gap-"+name)
        meta = json.loads((folder/"summary.json").read_text())
        if meta["manifest_sha256"] != manifest["manifest_sha256"]:
            raise ValueError("SRL manifest mismatch")
        srl[name] = {}
        for row in rows(folder/"observations.jsonl"):
            cid = row["id"]
            if cid in external:
                if cid in srl[name] or row["source_sha256"] != external[cid]["source_sha256"]:
                    raise ValueError("SRL source mismatch")
                srl[name][cid] = row["report"]
        if srl[name].keys() != external.keys():
            raise ValueError("SRL cardinality")
    a.out.mkdir(parents=True,exist_ok=True)
    start = perf_counter()
    pb = PropBank(a.propbank)
    init = perf_counter() - start
    stats = {}
    dev = dev_sample(cases)
    for group in ("frozen_test","disjoint_dev"):
        totals, increments, inventory = defaultdict(Counter), defaultdict(Counter), Counter()
        start = perf_counter()
        seen = set()
        with (a.out/(group+".jsonl")).open("w") as out:
            if group == "frozen_test":
                folder = a.results/"gap-erg"
                meta = json.loads((folder/"summary.json").read_text())
                if meta["manifest_sha256"] != manifest["manifest_sha256"]:
                    raise ValueError("ERG manifest mismatch")
                for row in rows(folder/"observations.jsonl"):
                    cid = row["id"]
                    if cid not in external:
                        continue
                    if cid in seen:
                        raise ValueError("Duplicate native case")
                    seen.add(cid)
                    audit_case(external[cid],row["native"],pb,totals,increments,inventory,out,
                               {name:reports[cid] for name,reports in srl.items()})
                if seen != external.keys():
                    raise ValueError("Missing frozen cases")
            else:
                with (a.out/"ace.stderr.log").open("w") as err, Parser(a.grammar,executable=a.ace,stderr=err) as parser:
                    for case in dev:
                        native = parser.parse(case["text"])
                        audit_case(case,native,pb,totals,increments,inventory,out)
                        seen.add(case["id"])
                if len(seen) != 100:
                    raise ValueError("Missing independent cases")
        stats[group] = {"metrics":{k:report_metrics(v) for k,v in totals.items()},
                        "marginal":{k:dict(v) for k,v in increments.items()},
                        "inventory":dict(inventory),"seconds":perf_counter()-start}
        print(group,json.dumps(stats[group]),flush=True)
    report = {"manifest_sha256":manifest["manifest_sha256"],"dev_blob":DEV_BLOB,
              "dev_sample_sha256":sha256(json.dumps(dev,sort_keys=True,ensure_ascii=False).encode()).hexdigest(),
              "propbank":pb.provenance,"propbank_init_seconds":init,
              "peak_process_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
              "cohorts":stats,"limitations":[
                  "Gold predicate anchors; unlabeled head pairs, not end-to-end SRL.",
                  "Unmatched candidates are not necessarily wrong: gold is projected heads, not exhaustive semantic graph.",
                  "SRL span-expanded token candidates are deliberately scored against head pairs, not conventional span F1.",
                  "All-reading union is candidate coverage, not a selected parse.",
                  "Independent dev split, source-disjoint from discovery; training overlap unknown.",
                  "PropBank definition availability uses gold rolesets, not predicted roles."]}
    (a.out/"summary.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))


if __name__ == "__main__":
    main()
