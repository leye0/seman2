"""Blind, independent audit of valid consolidated proposals from the three models.

Every eligible proposal gets the same source-only review protocol. No need
for a paired reference to exist; judge sees the original context and the
actual expanded proposal, but not its model identity or earlier verdict.
Technical failures stay in the denominator and are never counted correct.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor,as_completed
from hashlib import sha256
import json
import os
from pathlib import Path
from time import perf_counter
from urllib.error import HTTPError
from scripts.novel_mimo_compact import atoms,expand,request,read,check_source,validate,encode

MODELS={"flash":"xiaomi/mimo-v2.6-flash","pro":"xiaomi/mimo-v2.6-pro",
        "sonnet":"anthropic/claude-sonnet-4.6"}
JUDGE="google/gemini-3.1-pro-preview"

def audit_prompt(source,proposal):
    check_source(source)
    validate("synthesize",proposal,source)
    # The grammar evidence can include original native-reading hashes;
    # never include model name, request metadata, prior grades or cost.
    packet={"source":{k:source[k] for k in ("case_id","source_sha256","target","book_id","book_span","context_before","context_after")},
            "atoms":[[i,t[2]] for i,t in enumerate(atoms(source["target"]))],
            "proposal":proposal,"evidence_indices":[[0,"source"],[1,"proposal"]]}
    return ("Independently evaluate the entire proposed grammatical analysis against the literary target and context. "
            "Check every grammatical axis: lexical categories, morphology, constituents, clause hierarchy, "
            "functions, attachment, coordination, control/ellipsis, and quoted speech. "
            "A valid alternative interpretation or notation is not an error; do not require extra-semantic "
            "world knowledge. Assess grammatical completeness and correct source anchoring. "
            "Do not infer correctness from JSON validity, provider agreement or confidence. "
            "Perfect only if all relevant grammatical structure is correctly represented with no unresolved issue. "
            "Otherwise give imperfect with specific errors or unverified if insufficient evidence. "
            "Error claims use half-open atom indices a,b, concise explanation g and evidence index list e (0 source,1 proposal). "
            "Use the exact atom list, not character offsets. DATA:\n"+encode(packet))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("packets","flash","pro","sonnet","out"):
        p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--execute",action="store_true")
    a=p.parse_args()
    refs=read(a.packets/"reference.jsonl")
    cases=sorted(refs.values(),key=lambda c:sha256(("mimo-pilot-v1:"+c["case_id"]).encode()).hexdigest())[:6]
    ids={c["case_id"] for c in cases}
    tasks=[]
    result={}
    for label,model in MODELS.items():
        result[label]={"cases":6,"reference_valid":0,"synthesis_valid":0,
                       "reference_errors":{},"synthesis_errors":{},"generation_cost_usd":0.0,
                       "audit_verdicts":{}}
        directory=getattr(a,label)
        for stage in ("reference","synthesis"):
            rows=read(directory/stage/"results.jsonl")
            if set(rows)!=ids: raise ValueError("Sample drift "+label+" "+stage)
            valid=0
            errors=Counter()
            for cid,r in rows.items():
                if r["requested_model"]!=model or r["source_sha256"]!=refs[cid]["source_sha256"]:
                    raise ValueError("Model/source drift")
                result[label]["generation_cost_usd"]+=(r.get("response",{}).get("usage") or {}).get("cost") or 0
                if r["status"]!="ok":
                    errors[r.get("error","unknown")]+=1
                    continue
                validate("reference" if stage=="reference" else "synthesize",r["analysis"],refs[cid])
                valid+=1
                if stage=="synthesis":
                    tasks.append((label,refs[cid],r["analysis"]))
            result[label][stage+"_valid"]=valid
            result[label][stage+"_errors"]=dict(errors)
    a.out.mkdir(parents=True,exist_ok=True)
    print("PLAN",encode({"judge":JUDGE,"requests":len(tasks),"models":result}),flush=True)
    if not a.execute: return
    key=os.environ.get("OPENROUTER_API_KEY")
    if not key: raise RuntimeError("Missing secret")
    def run(task):
        label,c,proposal=task
        row={"model_label":label,"case_id":c["case_id"],"source_sha256":c["source_sha256"],
             "proposal_sha256":sha256(encode(proposal).encode()).hexdigest(),"judge":JUDGE}
        start=perf_counter()
        try:
            raw=request(JUDGE,"verify",audit_prompt(c,proposal),key,4000,reasoning="default")
            row["response"]=raw
            choice=raw["choices"][0]
            if choice["finish_reason"]!="stop": raise ValueError("Incomplete audit")
            verdict=expand("verify",json.loads(choice["message"]["content"]),c,["source","proposal"])
            row["judgment"]=verdict
            # A proposal explicitly unresolved cannot be credited as perfect.
            row["credited_verdict"]="unverified" if verdict["verdict"]=="perfect" and proposal["unresolved"] else verdict["verdict"]
            row["status"]="ok"
        except HTTPError as exc: row.update(status="error",error="HTTP "+str(exc.code))
        except Exception as exc: row.update(status="error",error=type(exc).__name__+": "+str(exc)[:160])
        row["elapsed_seconds"]=round(perf_counter()-start,3)
        return row
    audits=[]
    with (a.out/"audit.jsonl").open("x") as f,ThreadPoolExecutor(max_workers=2) as pool:
        for fut in as_completed([pool.submit(run,t) for t in tasks]):
            r=fut.result();audits.append(r)
            f.write(encode(r)+"\n");f.flush()
            print(r["model_label"],r["case_id"],r.get("credited_verdict",r.get("error")),flush=True)
    for label in MODELS:
        counts=Counter(r.get("credited_verdict","audit_error") for r in audits if r["model_label"]==label)
        counts["invalid_synthesis"]=6-result[label]["synthesis_valid"]
        if sum(counts.values())!=6: raise ValueError("Denominator drift")
        result[label]["audit_verdicts"]=dict(counts)
    summary={"models":result,"judge":JUDGE,"audit_requests":len(audits),
             "audit_cost_usd":sum((r.get("response",{}).get("usage") or {}).get("cost") or 0 for r in audits),
             "interpretation":"Six fixed sources, independent model audit of schema-valid consolidated proposals. Not certified gold or full-corpus accuracy."}
    (a.out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps(summary,indent=2))

if __name__=="__main__": main()
