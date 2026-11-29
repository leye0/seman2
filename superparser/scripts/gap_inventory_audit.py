"""Audit already installed inventories against frozen evidence; never infer sentence roles."""
import argparse
from collections import Counter
from functools import lru_cache
import json
from pathlib import Path
import resource
from time import perf_counter

from scripts.gap_evidence_audit import rows
from seman_parser.role_resources import RoleResources


def core_role_mappings(mapping, label):
    """Exact numeric role keys in each publisher's format; no C/R label folding."""
    if label not in {"ARG" + str(i) for i in range(6)}:
        return {"verbatlas": [], "semlink": {}}
    va_key = "A" + label[3:]
    va = [{"frame": row[0], "mapping": x} for row in mapping["verbatlas_mapping_rows"]
          for x in row[1:] if x.split(">", 1)[0] == va_key]
    vn = {cls: roles[label] for cls, roles in mapping["semlink_verbnet"].items()
          if label in roles}
    return {"verbatlas": va, "semlink": vn}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--evidence", type=Path, required=True)
    p.add_argument("--role-data", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    from nltk.corpus import wordnet as wn
    import spacy
    if wn.get_version() != "3.0":
        raise ValueError("Expected WordNet 3.0")
    start = perf_counter()
    roles = RoleResources(a.role_data)
    role_init = perf_counter() - start
    start = perf_counter()
    nlp = spacy.load("en_core_web_sm")
    spacy_init = perf_counter() - start
    original = json.loads((a.evidence / "summary.json").read_text())
    counts, srl, lexical, wsd = (Counter() for _ in range(4))
    timings = Counter()
    a.out.mkdir(parents=True, exist_ok=True)

    @lru_cache(maxsize=4096)
    def inventory(lemma, pos=None):
        return [{"synset": s.name(), "pos": s.pos(), "offset": s.offset(),
                 "lemma_keys": [l.key() for l in s.lemmas()]}
                for s in wn.synsets(lemma, pos=pos)]

    @lru_cache(maxsize=256)
    def observe(text):
        return [{"span": [t.idx, t.idx + len(t.text)], "text": t.text,
                 "lemma": t.lemma_, "pos": t.pos_, "tag": t.tag_, "dep": t.dep_,
                 "head_span": [t.head.idx, t.head.idx + len(t.head.text)]}
                for t in nlp(text)]

    with (a.out / "inventory_evidence.jsonl").open("w", encoding="utf-8") as f:
        for row in rows(a.evidence / "evidence.jsonl"):
            g = row["gap"]
            kind = g["kind"]
            counts[kind] += 1
            start = perf_counter()
            result = {"gap": g, "source_sha256": row["source_sha256"],
                      "interpretation": "Inventory availability only; not assigned arguments or repairs."}
            if kind == "srl_neither":
                label = g["target"][1]
                roleset = row["gold"]["roleset"]
                mapping = roles.propbank(roleset)
                relation = core_role_mappings(mapping, label)
                srl["relations"] += 1
                srl["roleset_verbatlas"] += bool(mapping["verbatlas_mapping_rows"])
                srl["roleset_semlink"] += bool(mapping["semlink_verbnet"])
                srl["exact_core_role_verbatlas"] += bool(relation["verbatlas"])
                srl["exact_core_role_semlink"] += bool(relation["semlink"])
                srl["exact_core_role_either"] += bool(relation["verbatlas"] or relation["semlink"])
                srl["numeric_core_targets"] += label in {"ARG" + str(i) for i in range(6)}
                result.update(gold_roleset=roleset, roleset_inventory=mapping, role_links=relation,
                              scope="Oracle lookup using annotated roleset; no runtime roleset prediction.")
            elif kind == "wordnet_no_candidate":
                t = g["token"]
                if inventory(t["lemma"], t["pos"]):
                    raise ValueError("Frozen lexical lookup drift")
                cross = inventory(t["lemma"])
                surface = inventory(t["text"], t["pos"])
                all_surface = inventory(t["text"])
                obs = [x for x in observe(row["source_text"]) if x["span"] == t["span"]]
                lexical["occurrences"] += 1
                lexical["lemma_other_pos_available"] += bool(cross)
                lexical["surface_same_pos_available"] += bool(surface)
                lexical["surface_any_pos_available"] += bool(all_surface)
                lexical["neither_lemma_nor_surface_available"] += not cross and not all_surface
                lexical["exact_spacy_token_observed"] += bool(obs)
                result.update(lemma_any_pos=cross, surface_same_pos=surface,
                              surface_any_pos=all_surface, spacy_native=obs,
                              scope="Diagnostic lookups only; no POS override or substitution.")
            elif kind == "wsd_gold_miss":
                w = row["wsd"]
                if w["target"]["pos"] != "VERB":
                    continue
                gold = set(w["target"]["gold_keys"])
                alternatives = [{"sense": s, "inventory": roles.wordnet(s["offset"], s["pos"])}
                                for s in w["prediction"]["alternatives"] if s["pos"] == "v"]
                correct = [x for x in alternatives if gold.intersection(x["sense"]["lemma_keys"])]
                wsd["verbal_misses"] += 1
                wsd["gold_verbatlas_available"] += any(x["inventory"]["matches"] for x in correct)
                wsd["predicted_verbatlas_available"] += bool(alternatives and alternatives[0]["inventory"]["matches"])
                result["verbal_alternatives"] = alternatives
            else:
                continue
            timings[kind] += perf_counter() - start
            f.write(json.dumps(result, ensure_ascii=False) + "\n")
    if dict(counts) != original["focus_counts"]:
        raise ValueError("Evidence cardinality drift")
    report = {"source_manifest": original["manifest_sha256"], "srl": dict(srl),
              "lexical": dict(lexical), "verbal_wsd": dict(wsd),
              "timings_seconds": dict(timings), "role_init_seconds": role_init,
              "spacy_init_seconds": spacy_init,
              "role_data_bytes": sum(x["bytes"] for x in roles.provenance),
              "peak_process_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
              "role_provenance": roles.provenance, "wordnet": wn.get_version(),
              "spacy": spacy.__version__, "spacy_model": nlp.meta["version"],
              "limitations": ["Gold rolesets are supplied; mapping availability is not accuracy.",
                              "Full native POS observations are repeat runs, not corrected tags.",
                              "No production data, model or candidate changes."]}
    (a.out / "summary.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
