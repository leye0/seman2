"""Cross-check new ERG valence candidates against independent UD TRAIN evidence.

Only modifies newly acquired entries. An attested dependency configuration
corroborates a syntactic shape, not a lexical sense or control/raising
interpretation. No test text, Novel sentences or selected trees are used.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from evaluate_legacy_predicate_algebra import inventory

REV="491be069d36e378f67c29f183699eea88308ea42"

def evidence(raw):
    counts=defaultdict(Counter)
    for _,words in inventory(raw):
        children=defaultdict(list)
        for w in words.values():
            if w[6].isdigit():children[int(w[6])].append(w)
        for i,v in words.items():
            if v[3]!="VERB":continue
            ds=children[i]
            rels={w[7] for w in ds}
            if {"aux:pass","nsubj:pass"} & rels:continue
            lemma=v[2].casefold()
            obj="obj" in rels
            iobj="iobj" in rels
            xcs=[w for w in ds if w[7]=="xcomp"]
            ccs=[w for w in ds if w[7]=="ccomp" and w[3]=="VERB"]
            if obj and iobj and not xcs and not ccs:
                counts[lemma]["ditransitive"]+=1
            elif obj and not iobj and not xcs and not ccs:
                counts[lemma]["transitive"]+=1
            elif not obj and not iobj and not xcs and not ccs and "nsubj" in rels and not any(
                    w[7].split(":")[0] in {"obl","ccomp","xcomp","iobj"} for w in ds):
                counts[lemma]["intransitive"]+=1
            if ccs and not obj:counts[lemma]["clausal"]+=1
            for x in xcs:
                if x[3]=="ADJ" and not obj:counts[lemma]["linking"]+=1
                if x[3]!="VERB":continue
                mark=any(w[7]=="mark" and w[2].casefold()=="to" for w in children[int(x[0])])
                if mark:
                    counts[lemma]["object_control" if obj else "subject_control"]+=1
                    if not obj:counts[lemma]["raising"]+=1
                elif "VerbForm=Ger" in x[5] and not obj:
                    counts[lemma]["gerund_complement"]+=1
                elif "VerbForm=Inf" in x[5]:
                    counts[lemma]["bare_control" if obj else "bare_complement"]+=1
    return counts

def run(lexicon,train,out,min_count):
    raw=train.read_text()
    counts=evidence(raw)
    rows=[]
    report=Counter()
    retained=[]
    for line in lexicon.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            rows.append(line);continue
        entry=json.loads(line)
        if entry.get("provenance",{}).get("source")!="erg-valence-transfer":
            rows.append(line);continue
        lemma=entry["lemma"].casefold()
        keep=[]
        for sense in entry["senses"]:
            val=sense["features"]["subcat"]
            support=counts[lemma][val]
            if support<min_count:
                report["rejected_senses"]+=1;continue
            # Bounded prior for corroborated new readings only.
            # Do not modify historical WordNet or curated entries.
            sense["score"]=min(0.80,0.65+0.025*support)
            sense["provenance"]["ud_train_shape_count"]=support
            sense["provenance"]["ud_train_commit"]=REV
            keep.append(sense)
            report["retained_senses"]+=1
        if keep:
            entry["senses"]=keep
            rows.append(json.dumps(entry,ensure_ascii=False))
            retained.append({"lemma":lemma,"shapes":dict(counts[lemma])})
            report["retained_lemmas"]+=1
        else:report["rejected_lemmas"]+=1
    lexicon.write_text("\n".join(rows)+"\n")
    out.mkdir(parents=True,exist_ok=True)
    result={"train_sha256":sha256(train.read_bytes()).hexdigest(),"ud_commit":REV,
             "minimum_count":min_count,"counts":dict(report),
             "warning":"UD evidence only supports the shape; not the interpretation of raising/control or full valence."}
    (out/"summary.json").write_text(json.dumps(result,indent=2))
    (out/"retained.json").write_text(json.dumps(retained,indent=2))
    print(json.dumps(result,indent=2))

if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for a in ("lexicon","train","out"):p.add_argument("--"+a,type=Path,required=True)
    p.add_argument("--min-count",type=int,default=2)
    a=p.parse_args();run(a.lexicon,a.train,a.out,a.min_count)
