"""Replay lexical interoperability on frozen native observations, not accuracy."""
import argparse
from collections import Counter
from pathlib import Path
import json
from seman_parser.lexical_bridge import LexicalBridge
from seman_parser.propbank import PropBank
from scripts.novel_openrouter import read,encode,check_source

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--packets",type=Path,required=True)
    p.add_argument("--propbank",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    ref=read(a.packets/"reference.jsonl")
    ev=read(a.packets/"evidence.jsonl")
    if set(ref)!=set(ev) or set(ref)!={f"Q3-{i}" for i in range(1,1001)}: raise ValueError("Corpus drift")
    bridge=LexicalBridge(propbank=PropBank(a.propbank))
    counts=Counter()
    phrase_keys=set()
    a.out.mkdir(parents=True,exist_ok=True)
    with (a.out/"bridge.jsonl").open("w") as out:
        for cid,r in ev.items():
            check_source(ref[cid])
            if any(ref[cid][k]!=r[k] for k in ("target","source_sha256")) or r["syntax"]["source_sha256"]!=r["source_sha256"]:
                raise ValueError("Source mismatch")
            result=bridge.inspect(r["syntax"],r["candidates"])
            counts[result["status"]]+=1
            matches=result["matches"]
            phrases=[m for m in matches if len(m["token_ids"])>1]
            counts["lexical_matches"]+=len(matches)
            counts["multi_token_matches"]+=len(phrases)
            counts["cases_with_multi_token_match"]+=bool(phrases)
            counts["wordnet_matches"]+=sum(bool(m["inventory"]["wordnet"]) for m in matches)
            counts["propbank_matches"]+=sum(bool(m["inventory"]["propbank"]) for m in matches)
            counts["multi_token_propbank_matches"]+=sum(bool(m["inventory"]["propbank"]) for m in phrases)
            counts["cases_with_propbank_match"]+=any(m["inventory"]["propbank"] for m in matches)
            phrase_keys.update(m["publisher_key"] for m in phrases)
            for n in result["native_links"]:
                counts["native_readings_"+n["status"]]+=1
                counts["native_span_edges"]+=len(n["edges"])
                counts["exact_native_span_edges"]+=sum(e["span_relation"]=="exact" for e in n["edges"])
            out.write(encode({"case_id":cid,"bridge":result})+"\n")
    summary={"cases":len(ref),"counts":dict(counts),"unique_multi_token_spellings":len(phrase_keys),
             "providers":bridge.provenance,
             "interpretation":"Actual published inventory retrieval and source-span interoperability, not grammatical accuracy or sense assignment."}
    (a.out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps(summary,indent=2),flush=True)
if __name__=="__main__": main()
