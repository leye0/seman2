"""Produce actual paired grammatical outputs on the frozen Novel-1000 sources."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
from seman_parser.integrated_grammar import Morphology,compose,native_primary
from seman_parser.lexical_bridge import LexicalBridge
from seman_parser.propbank import PropBank
from seman_parser.reading_ranker import replay_readings
from scripts.novel_openrouter import read,encode,check_source
def digest(x): return sha256(encode(x).encode()).hexdigest()
def main():
    p=argparse.ArgumentParser()
    for k in ("packets","propbank","out"): p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    refs=read(a.packets/"reference.jsonl"); ev=read(a.packets/"evidence.jsonl")
    ids=[f"Q3-{i}" for i in range(1,1001)]
    if set(ids)!=set(refs) or set(ids)!=set(ev): raise ValueError("Corpus drift")
    bridge=LexicalBridge(propbank=PropBank(a.propbank))
    morph=Morphology()
    a.out.mkdir(parents=True,exist_ok=True)
    counts=Counter()
    with (a.out/"pairs.jsonl").open("w") as f:
        for cid,m in zip(ids,morph.inspect_many(refs[c]["target"] for c in ids),strict=True):
            s,e=refs[cid],ev[cid]; check_source(s)
            if any(s[k]!=e[k] for k in ("target","source_sha256")): raise ValueError("Evidence drift")
            provider,readings=replay_readings(e)
            first=readings[0] if readings else None
            lexical=bridge.inspect(e["syntax"],readings)
            new=compose(e["syntax"],m,first,lexical)
            baseline=native_primary(first)
            old={"primary":baseline,"status":"native" if first else "no_analysis",
                 "source_sha256":s["source_sha256"]}
            # Only the selected grammatical representation is graded.
            # Full outputs, provenance and alternative evidence remain in pair artifact.
            pair={"case_id":cid,"source_sha256":s["source_sha256"],"source":s,
                  "baseline":old,"candidate":new,"baseline_provider":provider,
                  "native_reading_sha256":first["reading_sha256"] if first else None,
                  "output_hashes":{"baseline":digest(baseline),"candidate":digest(new["primary"])}}
            f.write(encode(pair)+"\n")
            counts[new["status"]]+=1
            counts["changed_primary"]+=baseline!=new["primary"]
            counts["baseline_native"]+=first is not None
            counts["exact_morphology_tokens"]+=sum(t[-1] is not None for t in (new["primary"] or {}).get("tokens",[]))
    summary={"cases":1000,"counts":dict(counts),"interpretation":"Actual output generation, not correctness."}
    (a.out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps(summary,indent=2),flush=True)
if __name__=="__main__": main()
