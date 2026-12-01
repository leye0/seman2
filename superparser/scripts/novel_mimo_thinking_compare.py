"""Paired six-case audit of MiMo Pro with and without reasoning.

Reuse previous completed blind Gemini audits where exact proposal hashes
match; retry only the previously incomplete audit with a larger budget.
No gold labels are used for generation. Neither agreement nor schema
validity constitutes grammatical correctness.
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

from scripts.novel_mimo_compact import expand,request,read,validate,encode
from scripts.novel_model_comparison import audit_prompt,JUDGE

MODEL="xiaomi/mimo-v2.6-pro"

def proposal_hash(proposal):
    return sha256(encode(proposal).encode()).hexdigest()

def reusable(row,source,proposal):
    return (row is not None and row.get("status")=="ok" and
            row.get("judge")==JUDGE and row.get("case_id")==source["case_id"] and
            row.get("source_sha256")==source["source_sha256"] and
            row.get("proposal_sha256")==proposal_hash(proposal))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("packets","off","on","prior-audit","out"):
        p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--execute",action="store_true")
    a=p.parse_args()
    sources=read(a.packets/"reference.jsonl")
    if len(sources)!=1000: raise ValueError("Frozen corpus size")
    cases=sorted(sources.values(),key=lambda c:sha256(("mimo-pilot-v1:"+c["case_id"]).encode()).hexdigest())[:6]
    ids={c["case_id"] for c in cases}
    old={}
    with a.prior_audit.open() as f:
        for line in f:
            r=json.loads(line)
            if r["model_label"]=="pro":
                if r["case_id"] in old: raise ValueError("Duplicate prior audit")
                old[r["case_id"]]=r
    stats={}
    tasks=[]
    audits=[]
    for label in ("off","on"):
        counts={"cases":6,"generation_cost_usd":0.0,"reasoning_tokens":0,
                "completion_tokens":0,"elapsed_request_seconds":0.0}
        stats[label]=counts
        for stage in ("reference","synthesis"):
            rows=read(getattr(a,label)/stage/"results.jsonl")
            if set(rows)!=ids: raise ValueError("Sample drift")
            valid=0
            errors=Counter()
            for cid,r in rows.items():
                source=sources[cid]
                if r["requested_model"]!=MODEL or r["source_sha256"]!=source["source_sha256"]:
                    raise ValueError("Model/source drift")
                if label=="on" and (r.get("reasoning")!="on" or r.get("max_tokens")!=32000):
                    raise ValueError("Thinking configuration drift")
                usage=r.get("response",{}).get("usage") or {}
                counts["generation_cost_usd"]+=usage.get("cost") or 0
                counts["reasoning_tokens"]+=(usage.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0
                counts["completion_tokens"]+=usage.get("completion_tokens") or 0
                counts["elapsed_request_seconds"]+=r.get("elapsed_seconds",0)
                if r["status"]!="ok":
                    errors[r.get("error","unknown")]+=1
                    continue
                proposal=validate("reference" if stage=="reference" else "synthesize",r["analysis"],source)
                valid+=1
                if stage!="synthesis": continue
                prior=old.get(cid) if label=="off" else None
                if reusable(prior,source,proposal):
                    audits.append({**prior,"mode":label,"reused":True})
                else:
                    tasks.append((label,source,proposal))
            counts[stage+"_valid"]=valid
            counts[stage+"_errors"]=dict(errors)
    a.out.mkdir(parents=True,exist_ok=True)
    print("PLAN",encode({"judge":JUDGE,"new_audits":len(tasks),"reused_audits":len(audits),"modes":stats}),flush=True)
    if not a.execute: return
    key=os.environ.get("OPENROUTER_API_KEY")
    if not key: raise RuntimeError("Missing secret")
    def run(task):
        label,c,proposal=task
        row={"mode":label,"case_id":c["case_id"],"source_sha256":c["source_sha256"],
             "proposal_sha256":proposal_hash(proposal),"judge":JUDGE,"reused":False}
        start=perf_counter()
        try:
            raw=request(JUDGE,"verify",audit_prompt(c,proposal),key,16000,reasoning="default",timeout=600)
            row["response"]=raw
            choice=raw["choices"][0]
            if choice["finish_reason"]!="stop": raise ValueError("Incomplete audit: "+str(choice["finish_reason"]))
            verdict=expand("verify",json.loads(choice["message"]["content"]),c,["source","proposal"])
            row["judgment"]=verdict
            row["credited_verdict"]="unverified" if verdict["verdict"]=="perfect" and proposal["unresolved"] else verdict["verdict"]
            row["status"]="ok"
        except HTTPError as exc: row.update(status="error",error="HTTP "+str(exc.code))
        except Exception as exc: row.update(status="error",error=type(exc).__name__+": "+str(exc)[:160])
        row["elapsed_seconds"]=round(perf_counter()-start,3)
        return row
    with (a.out/"audit.jsonl").open("x") as out,ThreadPoolExecutor(max_workers=2) as pool:
        for r in audits: out.write(encode(r)+"\n")
        out.flush()
        for f in as_completed([pool.submit(run,t) for t in tasks]):
            r=f.result();audits.append(r)
            out.write(encode(r)+"\n");out.flush()
            print(r["mode"],r["case_id"],r.get("credited_verdict",r.get("error")),flush=True)
    by_case={}
    for label in stats:
        counts=Counter(r.get("credited_verdict","audit_error") for r in audits if r["mode"]==label)
        counts["invalid_synthesis"]=6-stats[label]["synthesis_valid"]
        if sum(counts.values())!=6: raise ValueError("Denominator drift")
        stats[label]["audit_verdicts"]=dict(counts)
        rows={r["case_id"]:r.get("credited_verdict","audit_error") for r in audits if r["mode"]==label}
        for cid in sorted(ids):
            by_case.setdefault(cid,{})[label]=rows.get(cid,"invalid_synthesis")
    summary={"modes":stats,"case_verdicts":by_case,"judge":JUDGE,"new_audit_requests":len(tasks),
             "new_audit_cost_usd":sum((r.get("response",{}).get("usage") or {}).get("cost") or 0 for r in audits if not r["reused"]),
             "interpretation":"Same six sources, identical generation prompts, changed reasoning and completion budget. Independent provisional model audit; not certified gold or full-corpus accuracy. Prior complete audit judgments reused by exact proposal hash."}
    (a.out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps(summary,indent=2),flush=True)
if __name__=="__main__": main()
