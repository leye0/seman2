"""Train on NLTK Treebank constituency annotations, then replay Novel-1000.

Treebank sources are reconstructed from published terminal tokens for this
experiment; Novel source packets are never reconstructed or changed.
Split by treebank file, deduplicate source hashes, train before test/replay.
No Novel judgments or gold features enter training or score calculation.
"""
import argparse
from collections import Counter
from hashlib import sha256,file_digest
import json
from pathlib import Path
from time import perf_counter

from seman_parser.reading_ranker import reading_features,select,replay_readings
from seman_parser.lexical_bridge import LexicalBridge
from seman_parser.propbank import PropBank
from seman_parser.syntax import Syntax,brackets,content,agreement
from scripts.novel_openrouter import read,encode,check_source

def corpus():
    from nltk.corpus import treebank
    from nltk.tree import Tree
    from nltk.tokenize.treebank import TreebankWordDetokenizer
    from seman_parser.syntax import _PTB
    def clean(node):
        # PTB empty categories are annotations, not spoken/written terminals.
        if node.label()=="-NONE-": return None
        children=[]
        for child in node:
            if isinstance(child,Tree):
                v=clean(child)
                if v is not None: children.append(v)
            else: children.append(child)
        return Tree(node.label(),children) if children else None
    def convert(node):
        return [node.label(),*[convert(c) if isinstance(c,Tree) else [c] for c in node]]
    files=sorted(treebank.fileids(),key=lambda f:sha256(("ranker-file-v1:"+f).encode()).hexdigest())
    split={"train":files[:int(len(files)*.75)],"test":files[int(len(files)*.75):]}
    targets={"train":240,"test":100}
    out={}
    seen=set()
    for group in ("train","test"):
        candidates=[]
        for file in split[group]:
            for i,t in enumerate(treebank.parsed_sents(file)):
                t=clean(t)
                if t is None: continue
                leaves=t.leaves()
                text=TreebankWordDetokenizer().detokenize([_PTB.get(w,w) for w in leaves])
                gold=brackets(convert(t),text,ptb=True)
                if not text.strip() or gold is None or not gold["spans"]: continue
                h=sha256(text.encode()).hexdigest()
                candidates.append({"id":file+":"+str(i),"file":file,"source_text":text,"source_sha256":h,
                                   "gold_brackets":sorted(gold["spans"])})
        chosen=[]
        for c in sorted(candidates,key=lambda x:sha256(("ranker-case-v1:"+x["id"]).encode()).hexdigest()):
            if c["source_sha256"] in seen: continue
            seen.add(c["source_sha256"])
            chosen.append(c)
            if len(chosen)==targets[group]: break
        if len(chosen)!=targets[group]: raise ValueError("Insufficient independent treebank sources")
        out[group]=chosen
    return out

def produce(cases,parser,syntax,bridge,out):
    rows=[]
    for i in range(0,len(cases),8):
        chunk=cases[i:i+8]
        obs=syntax.inspect_many([c["source_text"] for c in chunk])
        for c,o in zip(chunk,obs,strict=True):
            native=parser.parse(c["source_text"])
            if native["source_sha256"]!=c["source_sha256"]: raise ValueError("Native drift")
            candidates=reading_features(c["source_text"],native["results"],o,bridge)
            gold={tuple(x) for x in c["gold_brackets"]}
            for r in candidates:
                b=r["brackets"]
                r["gold_bracket_f1"]=agreement({tuple(x) for x in b},gold) if b is not None else 0.0
            row={**c,"candidates":candidates,"native_status":native["status"]}
            rows.append(row)
            out.write(encode(row)+"\n");out.flush()
        print("OBSERVED",len(rows),len(cases),flush=True)
    return rows

def fit(train,mode):
    from sklearn.feature_extraction import DictVectorizer
    from sklearn.linear_model import Ridge
    from sklearn.preprocessing import StandardScaler
    data=[r for c in train for r in c["candidates"]]
    if not data: raise ValueError("No training readings")
    def use(f):
        return f if mode=="full" else {k:v for k,v in f.items() if not k.startswith("lex:")}
    vec=DictVectorizer()
    x=vec.fit_transform([use(r["features"]) for r in data])
    scaler=StandardScaler(with_mean=False)
    x=scaler.fit_transform(x)
    model=Ridge(alpha=1.0,solver="lsqr")
    # Each source carries equal total weight rather than rewarding ambiguity.
    weights=[1/len(c["candidates"]) for c in train for _ in c["candidates"]]
    model.fit(x,[r["gold_bracket_f1"] for r in data],sample_weight=weights)
    return {"format":"seman2-linear-brackets-v1","mode":mode,"intercept":float(model.intercept_),
            "coefficients":{k:float(v/s) for k,v,s in zip(vec.get_feature_names_out(),model.coef_,scaler.scale_,strict=True)},
            "training_sources":len(train),"training_readings":len(data),
            "training_source_hashes":[c["source_sha256"] for c in train]}

def evaluate(data,models):
    counts=Counter()
    sums=Counter()
    changes=Counter()
    full=[]
    for c in data:
        rows=c["candidates"]
        counts["cases"]+=1
        if not rows:
            full.append({"id":c["id"],"source_sha256":c["source_sha256"],"status":"no_reading"})
            continue
        counts["covered"]+=1
        first=rows[0]
        # HanLP bracket agreement is the fixed existing unsupervised baseline.
        hanlp=max(rows,key=lambda r:r["features"].get("hanlp_unlabeled_f1",-1)) if all(
            r["features"]["tree_comparable"] for r in rows) else first
        picked={"rank1":first,"hanlp":hanlp,"oracle":max(rows,key=lambda r:r["gold_bracket_f1"])}
        scores={}
        for name,model in models.items():
            result=select(rows,model)
            scores[name]=result
            picked[name]=next(r for r in rows if r["reading_sha256"]==result["suggested_reading_sha256"])
        for name,r in picked.items():
            sums[name]+=r["gold_bracket_f1"]
            counts[name+"_exact_brackets"]+=r["gold_bracket_f1"]==1
            changes[name+"_changed"]+=r["reading_sha256"]!=first["reading_sha256"]
            changes[name+"_better"]+=r["gold_bracket_f1"]>first["gold_bracket_f1"]
            changes[name+"_worse"]+=r["gold_bracket_f1"]<first["gold_bracket_f1"]
        full.append({"id":c["id"],"source_sha256":c["source_sha256"],"scores":scores,
                     "gold_bracket_f1":{k:v["gold_bracket_f1"] for k,v in picked.items()}})
    n=len(data)
    names=["rank1","hanlp","oracle",*models]
    return {"counts":dict(counts),"mean_bracket_f1_all_cases":{k:sums[k]/n for k in names},
            "mean_bracket_f1_covered":{k:sums[k]/counts["covered"] if counts["covered"] else None for k in names},
            "changes":dict(changes)},full

def replay(packets,models,bridge,out):
    refs=read(packets/"reference.jsonl")
    ev=read(packets/"evidence.jsonl")
    if set(refs)!=set(ev) or set(refs)!={f"Q3-{i}" for i in range(1,1001)}: raise ValueError("Corpus drift")
    counts=Counter()
    with (out/"novel_suggestions.jsonl").open("w") as f:
        for cid,s in refs.items():
            check_source(s)
            e=ev[cid]
            if any(s[k]!=e[k] for k in ("source_sha256","target")): raise ValueError("Evidence drift")
            if s["source_sha256"] in models["full"]["training_source_hashes"]:
                raise ValueError("Training source overlap")
            provider,readings=replay_readings(e)
            rows=reading_features(s["target"],readings,e["syntax"],bridge)
            selections={k:select(rows,m) for k,m in models.items()}
            counts["cases"]+=1
            counts["covered"]+=bool(rows)
            for name,result in selections.items():
                if result and result["suggested_reading_sha256"]!=rows[0]["reading_sha256"]:
                    counts[name+"_changed"]+=1
            f.write(encode({"case_id":cid,"source_sha256":s["source_sha256"],"provider":provider,
                "first_reading_sha256":rows[0]["reading_sha256"] if rows else None,
                "selections":selections,"verdict":"unverified",
                "reason":"Every suggested reading requires independent whole-source review"})+"\n")
    return dict(counts)

def main():
    from seman_parser import Parser
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("ace","grammar","propbank","packets","out"): p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    for path,expected in ((a.ace,"4e3726a9e017d1e3eaa99fb89b873dfeaac3c0c0bd1989927cef6c42421f57ca"),
                          (a.grammar,"2968621bf88d50cffa9ec52c5edead7b16aabff573421f2f97c113e056ff5c82")):
        with path.open("rb") as f:
            if file_digest(f,"sha256").hexdigest()!=expected: raise ValueError("Native binary drift")
    a.out.mkdir(parents=True,exist_ok=True)
    sets=corpus()
    # Explicitly reject overlap with the literary evaluation before training.
    literary={r["source_sha256"] for r in read(a.packets/"reference.jsonl").values()}
    if any(c["source_sha256"] in literary for cs in sets.values() for c in cs): raise ValueError("Novel overlap")
    (a.out/"corpus.json").write_text(json.dumps(sets,ensure_ascii=False,indent=2)+"\n")
    bridge=LexicalBridge(propbank=PropBank(a.propbank))
    syntax=Syntax()
    start=perf_counter()
    with (a.out/"ace.stderr.log").open("w") as err,Parser(a.grammar,executable=a.ace,stderr=err) as parser:
        with (a.out/"training.jsonl").open("w") as out:
            train=produce(sets["train"],parser,syntax,bridge,out)
        models={k:fit(train,k) for k in ("without_lexicon","full")}
        for name,model in models.items():
            (a.out/(name+".json")).write_text(json.dumps(model,indent=2)+"\n")
        with (a.out/"test.jsonl").open("w") as out:
            test=produce(sets["test"],parser,syntax,bridge,out)
    evaluation,details=evaluate(test,models)
    (a.out/"independent_test.json").write_text(json.dumps(details,indent=2)+"\n")
    novel=replay(a.packets,models,bridge,a.out)
    summary={"training_cases":len(train),"independent_test_cases":len(test),
             "test":evaluation,"novel1000":novel,"seconds":perf_counter()-start,
             "providers":{"syntax":syntax.provenance,"lexical":bridge.provenance},
             "limitations":["Treebank sources reconstructed from annotated terminal tokens, not original documents.",
              "File-disjoint and exact-source-disjoint; upstream training overlap unknown.",
              "Gold bracket overlap is not whole-sentence grammatical accuracy.",
              "No Novel labels used. All suggested readings require re-review. No default rank change.",
              "Fixed Ridge models; independent test not used to select features or hyperparameters."]}
    (a.out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps(summary,indent=2),flush=True)
if __name__=="__main__": main()
