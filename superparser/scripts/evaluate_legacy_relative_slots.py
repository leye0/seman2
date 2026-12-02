"""Independent gold relative-object diagnostic for historical Seman2.

Use raw EWT test text, never annotated tokens as parser input. Gold enhanced
obj arcs and marked object relatives supply exact antecedent/predicate
targets; alignment failures and unsupported cases are explicitly counted.
"""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import signal

UD_COMMIT="491be069d36e378f67c29f183699eea88308ea42"


def gold_cases(raw):
    counts=Counter()
    cases=[]
    for block in raw.split("\n\n"):
        meta={}
        tokens={}
        for line in block.splitlines():
            if line.startswith("# ") and " = " in line:
                k,v=line[2:].split(" = ",1)
                meta[k]=v
            elif not line.startswith("#"):
                row=line.split("\t")
                if len(row)==10 and row[0].isdigit():
                    tokens[int(row[0])]=row
        text=meta.get("text","")
        if not text or not tokens: continue
        targets=[]
        for i,row in tokens.items():
            if row[7]!="acl:relcl" or row[3]!="VERB" or not row[6].isdigit(): continue
            head=tokens.get(int(row[6]))
            if head is None or head[3] not in {"NOUN","PROPN","PRON"}: continue
            # An enhanced object edge on the antecedent or an explicitly
            # relative object pronoun. No assumption from mere adjacency.
            marked=any(t[6]==str(i) and t[7]=="obj" and
                       ("PronType=Rel" in t[5] or f"{head[0]}:ref" in t[8].split("|"))
                       for t in tokens.values())
            enhanced=f"{i}:obj" in head[8].split("|")
            if marked or enhanced: targets.append((i,int(head[0])))
        if not targets: continue
        counts["eligible"]+=1
        spans={}
        cursor=0
        for i,t in tokens.items():
            while cursor<len(text) and text[cursor].isspace(): cursor+=1
            if not text.startswith(t[1],cursor): break
            spans[i]=[cursor,cursor+len(t[1])]
            cursor+=len(t[1])
        if len(spans)!=len(tokens) or text[cursor:].strip():
            counts["unaligned"]+=1
            continue
        if not 4<=len(tokens)<=32:
            counts["length_excluded"]+=1
            continue
        cases.append({"id":meta["sent_id"],"text":text,"targets":[
            {"predicate":spans[i],"antecedent":spans[j],"predicate_text":tokens[i][1],
             "antecedent_text":tokens[j][1]} for i,j in targets]})
    return cases,counts


def hit(graph,t):
    nodes={n["id"]:n for n in graph.get("nodes",[])}
    return any(e["relation"] in {"OBJECT","AFFECTED","PATIENT","THEME","TARGET","CONTENT"} and
               nodes.get(e["source"],{}).get("span")==t["predicate"] and
               nodes.get(e["target"],{}).get("span")==t["antecedent"]
               for e in graph.get("relations",[]))


def controls():
    # Independent composed grammar probes, not used in acquisition.
    rows=[
        ("The portrait she painted vanished.","painted","portrait",True),
        ("The portrait which she painted vanished.","painted","portrait",True),
        ("The report that he had written disappeared.","written","report",True),
        ("The report which he can revise disappeared.","revise","report",True),
        ("The article she carefully edited appeared.","edited","article",True),
        ("The parcel she packed and mailed arrived.","packed","parcel",True),
        ("The parcel she packed and mailed arrived.","mailed","parcel",True),
        ("The story she is writing sounds familiar.","writing","story",True),
        ("The book she slept arrived.","slept","book",False),
        ("The parcel she packed and slept arrived.","slept","parcel",False),
        ("The book she read the letter arrived.","read","book",False),
    ]
    grouped={}
    for text,pred,ant,expected in rows:
        c=grouped.setdefault(text,{"id":f"control-{len(grouped)+1}","text":text,"targets":[]})
        def span(w):
            i=text.index(w);return [i,i+len(w)]
        c["targets"].append({"predicate":span(pred),"antecedent":span(ant),
            "predicate_text":pred,"antecedent_text":ant,"expected":expected})
    return list(grouped.values())


def run(wordnet,source,out):
    from scripts.evaluate_novel_transfer import measure,Parser,ParserResources,ROOT,MAX_ITEMS,_deadline
    parser=Parser(ParserResources.from_dir(ROOT/"data",wordnet_dict=wordnet),cache_size=0,max_items=MAX_ITEMS)
    parser.parse("John opened the box.")
    gold,selection=gold_cases(source.read_text())
    if not gold: raise ValueError("No independently annotated object-relative cases")
    out.mkdir(parents=True,exist_ok=True)
    report={"source_sha256":sha256(source.read_bytes()).hexdigest(),"ud_commit":UD_COMMIT,"selection":dict(selection)}
    old=signal.signal(signal.SIGALRM,_deadline)
    try:
        for name,cases in (("controls",controls()),("gold",gold)):
            counts=Counter()
            with (out/(name+".jsonl")).open("w") as f:
                for c in cases:
                    text=c["text"]
                    case={"text":text,"source_text":text,"balanced_analysis_text":text,
                          "balanced_synthetic_prefix":"","balanced_synthetic_suffix":"","balanced_synthetic_terminal":False}
                    r=measure(parser,case,with_semantics=True)
                    graph=(r.get("selected_graph") or {}).get("graph",{})
                    targets=[{**t,"hit":hit(graph,t)} for t in c["targets"]]
                    counts[r["status"]]+=1
                    for t in targets:
                        expected=t.get("expected",True)
                        counts["positive_targets" if expected else "negative_targets"]+=1
                        counts["positive_hit" if expected else "negative_false_link"]+=int(t["hit"])
                    f.write(json.dumps({**c,"targets":targets,"output":r},ensure_ascii=False)+"\n")
            report[name]={"cases":len(cases),**counts}
    finally:
        signal.signal(signal.SIGALRM,old)
    (out/"summary.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for arg in ("wordnet","source","out"): p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args()
    run(a.wordnet,a.source,a.out)
