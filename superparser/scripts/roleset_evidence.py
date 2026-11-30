"""Audit contextual WordNet -> VerbAtlas -> PropBank roleset evidence.

Exact publisher aliases and frame IDs only. Gold predicate anchors and two
lemma conditions are evaluated separately. No handcrafted sense rules, no
candidate suppression, no claim that WSD directly predicts PropBank labels.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from time import perf_counter
import resource

from scripts.gap_campaign_sources import load_campaign, order, write_jsonl
from scripts.semantic_convergence import fresh_sample, fingerprint
from seman_parser.propbank import PropBank
from seman_parser.role_resources import RoleResources
from seman_parser.srl import align


def aliases_index(pb):
    """Use only the exact spelling and POS published in alias elements."""
    index=defaultdict(set)
    for roleset in pb._index:
        for entry in pb.lookup(roleset)["entries"]:
            for child in entry["roleset"]["children"]:
                if child["tag"]!="aliases":
                    continue
                for alias in child["children"]:
                    if alias["tag"]=="alias" and alias["attributes"].get("pos")=="v" and alias["text"]:
                        index[alias["text"]].add(roleset)
    return dict(index)


def frames_for_roleset(roles,roleset):
    mapping=roles.propbank(roleset)
    return {row[0].split(">",1)[1] for row in mapping["verbatlas_mapping_rows"]}


def role_evidence(lemma, index, roles, alternatives):
    """Attach all publisher frame links to every exact alias candidate."""
    senses=[]
    for rank,sense in enumerate(alternatives,1):
        if sense["pos"]!="v":
            raise ValueError("Unexpected nonverbal sense")
        mapping=roles.wordnet(sense["offset"],sense["pos"])
        senses.append({"rank":rank,"sense":sense,
                       "frames":sorted({m["frame_id"] for m in mapping["matches"]}),
                       "mapping":mapping})
    candidates=[]
    for roleset in sorted(index.get(lemma,set())):
        frames=frames_for_roleset(roles,roleset)
        matches=[{"sense_rank":s["rank"],"sense_id":s["sense"]["id"],
                  "shared_frames":sorted(frames.intersection(s["frames"]))}
                 for s in senses if frames.intersection(s["frames"])]
        candidates.append({"roleset":roleset,"verbatlas_frames":sorted(frames),
                           "matches":matches,"best_support_rank":min((x["sense_rank"] for x in matches),default=None)})
    supported=[c for c in candidates if c["best_support_rank"] is not None]
    best=min((c["best_support_rank"] for c in supported),default=None)
    return {"lemma":lemma,"wordnet_senses":senses,"candidates":candidates,
            "top_supported_rolesets":[c["roleset"] for c in supported if c["best_support_rank"]==best],
            "top1_sense_rolesets":[c["roleset"] for c in supported if c["best_support_rank"]==1]}


def count(counter,ev,gold):
    candidates=[x["roleset"] for x in ev["candidates"]]
    top=ev["top_supported_rolesets"]
    first=ev["top1_sense_rolesets"]
    support=[c["roleset"] for c in ev["candidates"] if c["matches"]]
    counter["targets"]+=1
    counter["alias_candidates"]+=len(candidates)
    counter["alias_coverage"]+=gold in candidates
    counter["single_alias"]+=len(candidates)==1
    counter["single_alias_correct"]+=len(candidates)==1 and gold in candidates
    counter["lexicographic_first_correct"]+=bool(candidates and candidates[0]==gold)
    counter["any_wordnet_candidate"]+=bool(ev["wordnet_senses"])
    counter["any_linked_candidate"]+=bool(support)
    counter["gold_linked_candidate"]+=gold in support
    counter["top1_sense_set_size"]+=len(first)
    counter["top1_sense_set_contains_gold"]+=gold in first
    counter["best_rank_set_size"]+=len(top)
    counter["best_rank_set_contains_gold"]+=gold in top
    counter["best_rank_unique"]+=len(top)==1
    counter["best_rank_unique_correct"]+=len(top)==1 and gold in top
    # Evaluate explicit abstention; no tie-breaking based on example IDs.
    counter["best_rank_tied"]+=len(top)>1
    counter["best_rank_unmapped"]+=not top


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("campaign","propbank","role-data","out"):
        p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    from seman_parser.wsd import WSD
    import spacy
    from nltk.corpus import wordnet
    if wordnet.get_version()!="3.0":
        raise ValueError("WordNet version drift")
    cases,m=load_campaign(a.campaign)
    frozen=order("roleset-frozen-v1",[c for c in cases if "external" in c])[:100]
    dev=fresh_sample(cases)
    a.out.mkdir(parents=True,exist_ok=True)
    start=perf_counter()
    pb=PropBank(a.propbank)
    index=aliases_index(pb)
    roles=RoleResources(a.role_data)
    nlp=spacy.load("en_core_web_sm")
    wsd=WSD()
    init=perf_counter()-start
    results={}
    for group,sample in (("frozen",frozen),("fresh_dev",dev)):
        stats=defaultdict(Counter)
        cost=Counter()
        with (a.out/(group+".jsonl")).open("w") as out:
            for case in sample:
                text=case["text"]
                ext=case["external"]
                spans=align(text,ext["tokens"])
                gold_roles=dict(ext["rolesets"])
                observed={}
                for t in nlp(text):
                    observed[(t.idx,t.idx+len(t.text))]={"lemma":t.lemma_,"pos":t.pos_,"text":t.text}
                cache={}
                for i in sorted({i for i,_,_ in ext["targets"]}):
                    gold=gold_roles[i]
                    span=tuple(spans[i]) if spans is not None else None
                    native=observed.get(span)
                    gold_lemma=ext["ud_rows"][i][2]
                    record={"id":case["id"],"source_sha256":case["source_sha256"],"source_text":text,
                            "predicate_index":i,"span":span,"gold_roleset":gold,"gold_lemma":gold_lemma,
                            "native_token":native,"conditions":{}}
                    for name,lemma in (("gold_lemma",gold_lemma),("native_lemma",native["lemma"] if native and native["pos"]=="VERB" else None)):
                        c=stats[name]
                        c["gold_roleset_in_propbank"]+=bool(pb.lookup(gold)["entries"])
                        c["span_aligned"]+=span is not None
                        c["lemma_available"]+=bool(lemma)
                        if not span or not lemma:
                            ev={"lemma":lemma,"wordnet_senses":[],"candidates":[],
                                "top_supported_rolesets":[],"top1_sense_rolesets":[],"status":"missing_anchor_or_lemma"}
                        else:
                            key=(span,lemma)
                            if key not in cache:
                                t=perf_counter()
                                pred=wsd.target(text,*span,lemma,"v")
                                cost["wsd_seconds"]+=perf_counter()-t
                                cost["wsd_calls"]+=1
                                t=perf_counter()
                                cache[key]=role_evidence(lemma,index,roles,pred["alternatives"])
                                cost["lookup_seconds"]+=perf_counter()-t
                            ev=cache[key]
                        count(c,ev,gold)
                        record["conditions"][name]=ev
                    out.write(json.dumps(record,ensure_ascii=False)+"\n")
        results[group]={"cases":len(sample),"sample_sha256":fingerprint(sample),
                        "counts":{k:dict(v) for k,v in stats.items()},"cost":dict(cost)}
        print(group,json.dumps(results[group]),flush=True)
    summary={"discovery_manifest":m["manifest_sha256"],"propbank":pb.provenance,
             "role_resources":roles.provenance,"wsd":wsd.provenance,
             "spacy":spacy.__version__,"spacy_model":nlp.meta["version"],
             "alias_count":len(index),"initialization_seconds":init,
             "peak_process_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
             "results":results,"limitations":["Gold predicate anchors and verbal POS in both conditions; not end-to-end predicate detection.",
                 "Native-lemma condition requires exact spaCy span and VERB POS; misses remain in denominator.",
                 "Exact publisher aliases only, no phrasal expansion or normalization.",
                 "Lexicographic first is a deterministic inventory baseline, not a frequency prior.",
                 "Best WordNet rank with shared frame yields a set; ties and abstentions retained.",
                 "PropBank 3.1 versus UP1 original version not established; no roleset equivalence assumed.",
                 "Fresh source split; provider training overlap unknown; no production selection."]}
    (a.out/"summary.json").write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=2))


if __name__=="__main__":
    main()
