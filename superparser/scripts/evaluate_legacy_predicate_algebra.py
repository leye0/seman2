"""Evaluate broad grammatical relations on a fixed independently annotated sample.

Gold annotations are for scoring only: the input to Seman2 is raw text.
A restricted graph projection is not UD LAS, and no gold reading is
injected into candidate selection. Preserve all selected outputs for review.
"""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import signal

REV="491be069d36e378f67c29f183699eea88308ea42"
ROLES={
    "nsubj":{"SUBJECT","AGENT","EXPERIENCER","PREDICAND","ACTOR","THEME","POSSESSOR","PATIENT"},
    "obj":{"OBJECT","AFFECTED","PATIENT","THEME","CONTENT","TARGET","SOURCE","POSSESSED","RECIPIENT"},
    "iobj":{"RECIPIENT","ADDRESSEE","INDIRECT_OBJECT"},
    "ccomp":{"COMPLEMENT","CONTENT"},
    "xcomp":{"COMPLEMENT","CONTENT","RAISING","RAISED_PREDICATE"},
    "advmod":{"MODIFIER","MANNER","ADJUNCT","TEMPORAL","DEGREE","FREQUENCY","DURATION","LOCATION","EMPHASIS"},
    "amod":{"MODIFIER","ATTRIBUTE","PROPERTY","ATTRIBUTIVE_MODIFIER"},
    "conj":{"CONJUNCT","COORDINATION","COORD","AND","OR"},
}
def inventory(text):
    for block in text.split("\n\n"):
        meta={}
        words={}
        for line in block.splitlines():
            if line.startswith("# ") and " = " in line:
                k,v=line[2:].split(" = ",1);meta[k]=v
            elif not line.startswith("#"):
                row=line.split("\t")
                if len(row)==10 and row[0].isdigit():words[int(row[0])]=row
        if words and "text" in meta and "sent_id" in meta:
            yield meta,words

def cases(raw,per_family):
    candidates={k:[] for k in ROLES}
    exclusions=Counter()
    for meta,words in inventory(raw):
        text=meta["text"]
        if not 4<=len(words)<=32:
            exclusions["length"]+=1;continue
        spans={};cursor=0
        for i,w in words.items():
            while cursor<len(text) and text[cursor].isspace():cursor+=1
            if not text.startswith(w[1],cursor):break
            spans[i]=[cursor,cursor+len(w[1])];cursor+=len(w[1])
        if len(spans)!=len(words) or text[cursor:].strip():
            exclusions["alignment"]+=1;continue
        targets=[]
        for i,w in words.items():
            rel=w[7]
            if rel not in ROLES or not w[6].isdigit():continue
            h=int(w[6]);head=words.get(h)
            if not head:continue
            if rel in {"nsubj","obj","iobj"}:
                if head[3]!="VERB" or w[3] not in {"NOUN","PROPN","PRON"}:continue
                if any(t[6]==str(h) and t[7] in {"aux:pass","nsubj:pass"} for t in words.values()):continue
            elif rel in {"ccomp","xcomp","conj"}:
                if head[3]!="VERB" or w[3]!="VERB":continue
            elif rel=="advmod":
                if head[3] not in {"VERB","ADJ"} or w[3]!="ADV" or w[2] in {"not","n't","never"}:continue
            elif rel=="amod" and (head[3]!="NOUN" or w[3]!="ADJ"):continue
            targets.append({"relation":rel,"head":spans[h],"dep":spans[i],"head_text":head[1],"dep_text":w[1]})
        row={"id":meta["sent_id"],"text":text,"targets":targets}
        for k in set(t["relation"] for t in targets):candidates[k].append(row)
    chosen={}
    for k,rows in candidates.items():
        rows.sort(key=lambda r:sha256(("erg-algebra-v1:"+k+":"+r["id"]).encode()).digest())
        for row in rows[:per_family]:chosen[row["id"]]=row
    return sorted(chosen.values(),key=lambda r:r["id"]),dict(exclusions),{k:len(v) for k,v in candidates.items()}

def hit(graph,t):
    nodes={n["id"]:n for n in graph.get("nodes",[])}
    return any(e["relation"] in ROLES[t["relation"]] and
               nodes.get(e["source"],{}).get("span")==t["head"] and
               nodes.get(e["target"],{}).get("span")==t["dep"]
               for e in graph.get("relations",[]))

def run(wordnet,source,out,per_family):
    from scripts.evaluate_novel_transfer import measure,Parser,ParserResources,ROOT,MAX_ITEMS,_deadline
    raw=source.read_text()
    chosen,excluded,eligible=cases(raw,per_family)
    if not chosen:raise ValueError("Empty external test sample")
    parser=Parser(ParserResources.from_dir(ROOT/"data",wordnet_dict=wordnet),cache_size=0,max_items=MAX_ITEMS)
    parser.parse("John opened the box.")
    out.mkdir(parents=True,exist_ok=True)
    (out/"manifest.json").write_text(json.dumps(chosen,ensure_ascii=False,indent=2))
    totals=Counter();families={k:Counter() for k in ROLES}
    old=signal.signal(signal.SIGALRM,_deadline)
    try:
        with (out/"cases.jsonl").open("w") as f:
            for c in chosen:
                text=c["text"]
                case={"text":text,"source_text":text,"balanced_analysis_text":text,
                      "balanced_synthetic_prefix":"","balanced_synthetic_suffix":"","balanced_synthetic_terminal":False}
                r=measure(parser,case,with_semantics=True)
                graph=(r.get("selected_graph") or {}).get("graph",{})
                targets=[{**t,"hit":hit(graph,t)} for t in c["targets"]]
                totals[r["status"]]+=1
                for t in targets:
                    families[t["relation"]]["gold"]+=1
                    families[t["relation"]]["hit"]+=t["hit"]
                f.write(json.dumps({**c,"targets":targets,"output":r},ensure_ascii=False)+"\n")
    finally:signal.signal(signal.SIGALRM,old)
    report={"source_sha256":sha256(source.read_bytes()).hexdigest(),"ud_commit":REV,
            "sample_sha256":sha256(json.dumps(chosen,sort_keys=True).encode()).hexdigest(),
            "cases":len(chosen),"excluded":excluded,"eligible":eligible,
            "statuses":dict(totals),"by_relation":families,
            "warning":"Restricted exact-span relation recall, not LAS or full grammatical accuracy."}
    (out/"summary.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))

if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for a in ("wordnet","source","out"):p.add_argument("--"+a,type=Path,required=True)
    p.add_argument("--per-family",type=int,default=25)
    a=p.parse_args();run(a.wordnet,a.source,a.out,a.per_family)
