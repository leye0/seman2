"""Exact-span MRS graph evidence and official PropBank inventory audit.

Research only: do not equate MRS ARGn with PropBank ARGn, do not infer
a roleset from an ERG predicate, and do not infer contextual roles from inventories.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from time import perf_counter
from xml.etree import ElementTree as ET

from scripts.gap_campaign_sources import load_campaign, UP_URL, UP_SHA, fetch, order, up_pool
from scripts.gap_evidence_audit import rows
from scripts.gap_inventory_audit import core_role_mappings

PB_REV = "ccafedadc65bbb73e8b0dfff47ade8bf4ae7db3e"
PB_LICENSE = "CC BY-SA 4.0"


def exact_spans(text, tokens):
    """Only skip actual whitespace; never normalize, substitute or search ahead."""
    spans, cursor = [], 0
    for token in tokens:
        while cursor < len(text) and text[cursor].isspace():
            cursor += 1
        if not token or not text.startswith(token, cursor):
            return None
        spans.append((cursor, cursor + len(token)))
        cursor += len(token)
    return spans if not text[cursor:].strip() else None


def overlaps(ep, span):
    return 0 <= ep.cfrom < ep.cto and ep.cfrom < span[1] and span[0] < ep.cto


def ep_record(ep):
    return {"predicate": ep.predicate, "label": ep.label, "span": [ep.cfrom, ep.cto],
            "args": dict(ep.args)}


def graph_evidence(mrs, pspan, aspan):
    preds = [ep for ep in mrs.rels if overlaps(ep, pspan)]
    args = [ep for ep in mrs.rels if overlaps(ep, aspan)]
    edges = []
    for p in preds:
        for a in args:
            if p is a or a.iv is None:
                continue
            for name, value in p.args.items():
                if name != "ARG0" and value == a.iv:
                    edges.append({"from": ep_record(p), "argument_name": name,
                                  "variable": value, "to": ep_record(a)})
    return {"predicate_overlap": [ep_record(ep) for ep in preds],
            "argument_overlap": [ep_record(ep) for ep in args], "direct_variable_edges": edges}


def frame_index(directory):
    """Index publisher IDs exactly, including multiple occurrences if any."""
    index = defaultdict(list)
    files = sorted((directory / "frames").glob("*.xml"))
    if not files:
        raise ValueError("Missing PropBank frames")
    for path in files:
        for roleset in ET.parse(path).getroot().iter("roleset"):
            index[roleset.attrib["id"]].append({
                "file": path.name, "id": roleset.attrib["id"],
                "definition": roleset.get("name"), "roles": [
                    {"attributes": dict(r.attrib), "vnroles": [dict(v.attrib) for v in r.findall("vnrole")]}
                    for r in roleset.findall("./roles/role")],
                "aliases": [{"attributes": dict(x.attrib), "text": x.text}
                            for x in roleset.findall("./aliases/alias")],
            })
    return dict(index), sum(p.stat().st_size for p in files), len(files)


def official_roles(index, roleset, label):
    if label not in {"ARG" + str(i) for i in range(6)}:
        return []
    return [{"file": frame["file"], "definition": frame["definition"], "role": role}
            for frame in index.get(roleset, []) for role in frame["roles"]
            if role["attributes"].get("n") == label[3:]]


def audit(a):
    from delphin.codecs import simplemrs
    from seman_parser.role_resources import RoleResources
    cases, manifest = load_campaign(a.campaign)
    by_id = {c["id"]: c for c in cases}
    external = {c["id"]: c for c in cases if "external" in c}
    missed = defaultdict(set)
    for g in rows(a.report / "gaps.jsonl"):
        if g["kind"] == "srl_neither":
            missed[g["id"]].add(tuple(g["target"]))
    if sum(map(len, missed.values())) != 247:
        raise ValueError("Unexpected gap count")
    start = perf_counter()
    index, data_bytes, files = frame_index(a.propbank)
    pb_init = perf_counter() - start
    roles = RoleResources(a.role_data)
    counts = defaultdict(Counter)
    a.out.mkdir(parents=True, exist_ok=True)

    def inspect_inventory(group, ext, target):
        i, label, _ = target
        roleset = dict(ext["rolesets"])[i]
        official = official_roles(index, roleset, label)
        other = core_role_mappings(roles.propbank(roleset), label)
        existing = bool(other["verbatlas"] or other["semlink"])
        c = counts[group]
        c["targets"] += 1
        c["roleset_present"] += roleset in index
        if label in {"ARG" + str(i) for i in range(6)}:
            c["numeric_core_targets"] += 1
            c["official_definition"] += bool(official)
            c["existing_role_link"] += existing
            c["definition_without_existing_role_link"] += bool(official) and not existing
        return {"roleset": roleset, "official_roles": official, "existing_links": other}

    seen = set()
    with (a.out / "evidence.jsonl").open("w", encoding="utf-8") as f:
        for row in rows(a.erg / "observations.jsonl"):
            cid = row["id"]
            if cid not in external:
                continue
            if cid in seen or row["source_sha256"] != external[cid]["source_sha256"]:
                raise ValueError("Native source identity drift")
            seen.add(cid)
            case = external[cid]
            ext = case["external"]
            spans = exact_spans(case["text"], ext["tokens"])
            native = row["native"]
            if native["source_text"] != case["text"]:
                raise ValueError("Native text mismatch")
            parsed = [(r["native_rank"], r["quality_flags"], simplemrs.decode(r["mrs"]))
                      for r in native["results"] if r.get("mrs")]
            for target in ext["targets"]:
                i, label, k = target
                group = "common_miss" if tuple(target) in missed[cid] else "other_gold"
                inventory = inspect_inventory(group, ext, target)
                c = counts[group]
                c["exact_source_alignment"] += spans is not None
                c["native_available"] += bool(parsed)
                observations = []
                if spans is not None:
                    for rank, flags, mrs in parsed:
                        evidence = graph_evidence(mrs, spans[i], spans[k])
                        observations.append({"native_rank": rank, "quality_flags": flags, **evidence})
                c["any_predicate_overlap"] += any(x["predicate_overlap"] for x in observations)
                c["any_argument_overlap"] += any(x["argument_overlap"] for x in observations)
                c["any_direct_variable_edge"] += any(x["direct_variable_edges"] for x in observations)
                c["rank1_direct_variable_edge"] += any(x["native_rank"] == 1 and x["direct_variable_edges"] for x in observations)
                if group == "common_miss":
                    f.write(json.dumps({"id": cid, "source_sha256": case["source_sha256"],
                                        "target": target, "native_status": row["status"],
                                        "inventory": inventory, "native_graph_observations": observations},
                                       ensure_ascii=False) + "\n")
    if seen != external.keys() or counts["common_miss"]["targets"] != 247 or counts["other_gold"]["targets"] != 2987:
        raise ValueError("Frozen target drift")

    # Independent source units, not selected by prediction, for inventory availability only.
    seen_hashes = {c["source_sha256"] for c in cases}
    from hashlib import sha256
    pool = up_pool(fetch(UP_URL, UP_SHA))
    previous = {x["id"] for x in order("up-srl-v1", pool)[:200]}
    heldout = 0
    for ext in order("propbank-inventory-holdout-v1", pool):
        text = ext["original_text"]
        if not text or ext["id"] in previous:
            continue
        digest = sha256(text.encode()).hexdigest()
        if digest in seen_hashes:
            continue
        seen_hashes.add(digest)
        heldout += 1
        for target in ext["targets"]:
            inspect_inventory("disjoint_inventory", ext, target)
        if heldout == 100:
            break
    if heldout != 100:
        raise ValueError("Insufficient held-out inventory cases")
    report = {"manifest_sha256": manifest["manifest_sha256"], "propbank_revision": PB_REV,
              "propbank_license": PB_LICENSE, "propbank_files": files, "propbank_xml_bytes": data_bytes,
              "propbank_rolesets": len(index), "propbank_init_seconds": pb_init,
              "disjoint_cases": heldout, "counts": {k: dict(v) for k,v in counts.items()},
              "limitations": ["PropBank 3.1 is a pinned candidate; exact UP source frame revision not established.",
                              "Gold rolesets supplied for inventory lookup. Availability is not accuracy.",
                              "MRS character overlap includes nonlexical EPs; direct variable edges do not assign PropBank labels.",
                              "Missing direct edge does not imply absence of indirect or handle constraints.",
                              "All native readings retained, including quality flags; no production changes."]}
    (a.out / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("campaign", "report", "erg", "propbank", "role-data", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    audit(parser.parse_args())


if __name__ == "__main__":
    main()
