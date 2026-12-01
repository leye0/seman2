"""Compact, atom-anchored grammar pilot. No linguistic rules or source edits.

Atoms are only a lossless indexing aid, not a tokenization judgment.
Model-generated grammatical tokens may span multiple atoms. Convert back to
the v1 representation before validation. Keep every raw response.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor,as_completed
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from time import perf_counter
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from scripts.novel_openrouter import (
    MODEL,ENDPOINT,AXES,SYSTEM,read,check_source,validate,compact_evidence,expand_evidence,encode,
)

CLAIM={"type":"object","additionalProperties":False,"properties":{
    "a":{"type":"integer"},"b":{"type":"integer"},"g":{"type":"string"},
    "e":{"type":"array","items":{"type":"integer"}}},"required":["a","b","g","e"]}

def schema(stage):
    if stage=="verify":
        fields={"verdict":{"type":"string","enum":["perfect","imperfect","failure","unverified"]},
                "errors":{"type":"array","items":CLAIM},"note":{"type":"string"}}
    else:
        fields={"analyses":{"type":"array","items":{"type":"object","additionalProperties":False,
                 "properties":{k:{"type":"array","items":CLAIM} for k in AXES},"required":list(AXES)}},
                "unresolved":{"type":"array","items":{"type":"string"}}}
    return {"type":"object","additionalProperties":False,"properties":fields,"required":list(fields)}

def atoms(text):
    return [(m.start(),m.end(),m.group()) for m in re.finditer(r"\w+|[^\w\s]",text)]

def expand(stage,raw,source,evidence_names):
    text=source["target"]
    units=atoms(text)
    def claim(c):
        if set(c)!={"a","b","g","e"}:
            raise ValueError("Claim fields")
        a,b=c["a"],c["b"]
        if type(a)!=int or type(b)!=int or not 0<=a<=b<=len(units):
            raise ValueError("Invalid atom interval")
        start=units[a][0] if a<len(units) else len(text)
        end=units[b-1][1] if b>a else start
        if not isinstance(c["e"],list) or not c["e"] or any(type(i)!=int or not 0<=i<len(evidence_names) for i in c["e"]):
            raise ValueError("Invalid evidence index")
        return {"start":start,"end":end,"surface":text[start:end],"analysis":c["g"],
                "evidence":[evidence_names[i] for i in c["e"]]}
    if set(raw)!=set(schema(stage)["required"]):
        raise ValueError("Unexpected response fields")
    obj={k:source[k] for k in ("case_id","source_sha256")}
    if stage=="verify":
        obj.update(verdict=raw["verdict"],errors=[claim(c) for c in raw["errors"]],note=raw["note"])
    else:
        obj.update(analyses=[{k:[claim(c) for c in a[k]] for k in a} for a in raw["analyses"]],
                   unresolved=raw["unresolved"])
    return validate(stage,obj,source)

def prepare(stage,source,evidence=None,reference=None,proposal=None):
    check_source(source)
    source={k:source[k] for k in ("case_id","source_sha256","target","book_id","book_span","context_before","context_after")}
    names=["source"]
    packet={"source":source,"atoms":[[i,t[2]] for i,t in enumerate(atoms(source["target"]))]}
    guide=("Use compact grammatical claims: a,b are zero-based half-open atom indices; "
           "g is a concise grammatical feature or relation, referencing other atom spans when needed; "
           "e lists evidence indices. Never repeat surface text or hashes in claims. "
           "Atoms are just indexing units, not grammatical tokens. Merge consecutive atoms into "
           "tokens when appropriate; each nonspace atom must occur in exactly one token. "
           "For implicit material use a=b, never add words. Be concise but complete across all nine axes. "
           "Avoid redundant prose; use one analysis for the intended reading, add another only if truly admissible. ")
    if stage=="reference":
        guide+="Annotate from source/context alone, independently. "
    elif stage=="synthesize":
        if any(evidence[k]!=source[k] for k in ("case_id","source_sha256","target")):
            raise ValueError("Evidence drift")
        packed=compact_evidence(evidence)
        if expand_evidence(packed)!=evidence: raise ValueError("Compression drift")
        names.append("HanLP")
        names.extend(c["reading_sha256"] for c in packed["candidates"])
        packet["syntax"]=packed["syntax"]
        packet["shared_candidate_strings"]=packed["shared_candidate_strings"]
        packet["candidates"]=[{**{k:v for k,v in c.items() if k!="reading_sha256"},"evidence_index":i+2}
                              for i,c in enumerate(packed["candidates"])]
        guide+="Consolidate complete grammar, using HanLP and all native candidates (tree_index/mrs_index refer to shared strings); use source evidence for corrections. Never fabricate native MRS. "
    elif stage=="verify":
        for obj in (reference,proposal):
            if any(obj[k]!=source[k] for k in ("case_id","source_sha256")): raise ValueError("Proposal drift")
        names.extend(["reference","proposal"])
        packet.update(reference=reference,proposal=proposal)
        guide+="Independently check the whole proposal against source and reference, which may itself be wrong. Perfect only if no grammatical error, omission or unresolved issue. Report specific errors. "
    else: raise ValueError("Unknown stage")
    packet["evidence_indices"]=[[i,("native candidate" if i>=2 and stage=="synthesize" else n)] for i,n in enumerate(names)]
    return guide+"DATA:\n"+encode(packet),names

PRICE_CAPS={
    MODEL:{"prompt":0.30,"completion":1.0},
    "xiaomi/mimo-v2.6-pro":{"prompt":0.60,"completion":1.5},
    "anthropic/claude-sonnet-4.6":{"prompt":3.5,"completion":17.0},
    "google/gemini-3.1-pro-preview":{"prompt":2.5,"completion":14.0},
    "google/gemini-2.5-flash-lite":{"prompt":0.30,"completion":1.0},
}

def request_payload(model,stage,body,max_tokens,*,reasoning="off"):
    if model not in PRICE_CAPS: raise ValueError("No approved model price cap")
    payload={"model":model,"messages":[{"role":"system","content":SYSTEM},{"role":"user","content":body}],
             "temperature":0,"max_tokens":max_tokens,
             "provider":{"require_parameters":True,"allow_fallbacks":False,
                         "max_price":PRICE_CAPS[model]},
             "response_format":{"type":"json_schema","json_schema":{"name":"compact_grammar_"+stage,
                "strict":True,"schema":schema(stage)}}}
    if reasoning!="default":
        payload["reasoning"]={"enabled":reasoning=="on"}
    return payload

def request(model,stage,body,key,max_tokens,*,reasoning="off",timeout=180):
    payload=request_payload(model,stage,body,max_tokens,reasoning=reasoning)
    req=Request(ENDPOINT,data=encode(payload).encode(),headers={"Authorization":"Bearer "+key,
        "Content-Type":"application/json"},method="POST")
    with urlopen(req,timeout=timeout) as resp: return json.load(resp)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("packets","out","reference","proposal"): p.add_argument("--"+k,type=Path,required=k in ("packets","out"))
    p.add_argument("--stage",required=True,choices=("reference","synthesize","verify"))
    p.add_argument("--model",default=MODEL)
    p.add_argument("--limit",type=int,default=6)
    p.add_argument("--workers",type=int,default=2)
    p.add_argument("--max-tokens",type=int,default=6000)
    p.add_argument("--reasoning",choices=("off","on","default"),default="off")
    p.add_argument("--request-timeout",type=int,default=180)
    p.add_argument("--execute",action="store_true")
    a=p.parse_args()
    if not 1<=a.limit<=20 or not 1<=a.workers<=4 or not 1<=a.max_tokens<=32000 or not 1<=a.request_timeout<=900: p.error("Pilot limits")
    refs=read(a.packets/"reference.jsonl")
    if len(refs)!=1000: raise ValueError("Source count")
    ev=read(a.packets/"evidence.jsonl") if a.stage=="synthesize" else {}
    if a.stage=="verify" and (not a.reference or not a.proposal): p.error("Missing paired inputs")
    rr=read(a.reference) if a.reference else {}
    pp=read(a.proposal) if a.proposal else {}
    cases=sorted(refs.values(),key=lambda c:sha256(("mimo-pilot-v1:"+c["case_id"]).encode()).hexdigest())[:a.limit]
    tasks=[]
    for c in cases:
        cid=c["case_id"]
        r,s=rr.get(cid),pp.get(cid)
        if a.stage=="verify":
            if not r or not s or r["status"]!="ok" or s["status"]!="ok": continue
            if a.model in (r["requested_model"],s["requested_model"]): raise ValueError("Non-independent verifier")
        body,names=prepare(a.stage,c,ev.get(cid),r["analysis"] if r else None,s["analysis"] if s else None)
        tasks.append((c,body,names))
    a.out.mkdir(parents=True,exist_ok=True)
    print("PLAN",json.dumps({"stage":a.stage,"requests":len(tasks),"input_bytes":sum(len(b.encode()) for _,b,_ in tasks),
                             "workers":a.workers,"reasoning":a.reasoning,"max_tokens":a.max_tokens,"request_timeout":a.request_timeout}),flush=True)
    if not a.execute: return
    key=os.environ.get("OPENROUTER_API_KEY")
    if not key: raise RuntimeError("Missing secret")
    def run(task):
        c,body,names=task
        row={"case_id":c["case_id"],"source_sha256":c["source_sha256"],"stage":a.stage,"requested_model":a.model,"reasoning":a.reasoning,"max_tokens":a.max_tokens}
        start=perf_counter()
        try:
            raw=request(a.model,a.stage,body,key,a.max_tokens,reasoning=a.reasoning,timeout=a.request_timeout)
            row["response"]=raw
            choice=raw["choices"][0]
            if choice["finish_reason"]!="stop": raise ValueError("Incomplete completion: "+str(choice["finish_reason"]))
            row["analysis"]=expand(a.stage,json.loads(choice["message"]["content"]),c,names)
            row["status"]="ok"
        except HTTPError as exc: row.update(status="error",error="HTTP "+str(exc.code))
        except Exception as exc: row.update(status="error",error=type(exc).__name__+": "+str(exc)[:160])
        row["elapsed_seconds"]=round(perf_counter()-start,3)
        return row
    rows=[]
    with (a.out/"results.jsonl").open("x") as out,ThreadPoolExecutor(max_workers=a.workers) as pool:
        for f in as_completed([pool.submit(run,t) for t in tasks]):
            row=f.result(); rows.append(row)
            out.write(json.dumps(row,ensure_ascii=False)+"\n"); out.flush()
            print(row["case_id"],row["status"],row["elapsed_seconds"],row.get("error",""),flush=True)
    usages=[r.get("response",{}).get("usage",{}) for r in rows]
    summary={"stage":a.stage,"requests":len(rows),"valid":sum(r["status"]=="ok" for r in rows),
             "errors":dict(Counter(r["error"] for r in rows if r["status"]!="ok")),
             "verdicts":dict(Counter(r["analysis"]["verdict"] for r in rows if a.stage=="verify" and r["status"]=="ok")),
             "prompt_tokens":sum(u.get("prompt_tokens") or 0 for u in usages),
             "completion_tokens":sum(u.get("completion_tokens") or 0 for u in usages),
             "reasoning_tokens":sum((u.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0 for u in usages),
             "reported_cost_usd":sum(u.get("cost") or 0 for u in usages),
             "requests_without_reported_cost":sum("cost" not in u for u in usages)}
    (a.out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n"); print(json.dumps(summary,indent=2),flush=True)

if __name__=="__main__": main()
