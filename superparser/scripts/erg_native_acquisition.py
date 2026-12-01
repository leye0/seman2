"""Conservative native ERG lexical acquisition and upstream WordNet port.

This is an offline grammar-building experiment. No benchmark IDs, sentences,
ranking override, or runtime Seman2 rules enter the acquisition process.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import zip_longest
import json
from pathlib import Path
import re

from scripts.erg_count_noun_enrichment import (
    ENTRY, ORTH, ONSET, digest, prepare as prepare_count
)

POS = {"n":"NOUN", "v":"VERB", "aj":"ADJ", "av":"ADV"}
PRED = re.compile(r'\bLKEYS\.KEYREL\.PRED\s+"?([^"\s,]+_rel)"?')
SIMPLE = re.compile(
    r'\s*&\s*\[\s*ORTH\s*<\s*"([a-z]+)"\s*>\s*,\s*'
    r'SYNSEM\s*\[\s*LKEYS\.KEYREL\.PRED\s*"(_[a-z0-9_+/-]+_rel)"\s*,'
    r'\s*PHON\.ONSET\s+(con|voc)\s*\]\s*\]\s*\.\s*',
    re.S,
)
ALIAS = re.compile(r"(?m)^[ \t]*([^\s:]+)[ \t]*:=[ \t\r\n]*([^\s.]+)[ \t\r\n]*\.[ \t]*$")
WORD = re.compile(r"[a-z]+")

def cleaned(text):
    text = re.sub(r"#\|[\s\S]*?\|#", "", text)
    text = re.sub(r'"""[\s\S]*?"""', "", text)
    return re.sub(r"(?m)^[ \t]*;[^\n]*", "", text)

def entries(path):
    for m in ENTRY.finditer(cleaned(path.read_text(encoding="utf-8"))):
        yield m.groups()

def read_training(paths):
    """Only train splits; both lemma and observed surface form are indexed."""
    lemmas, forms = defaultdict(Counter), defaultdict(Counter)
    for path in paths:
        if not path.name.endswith("-train.conllu"):
            raise ValueError("Only independent train splits are permitted")
        for line in path.read_text(encoding="utf-8").splitlines():
            t = line.split("\t")
            if len(t)!=10 or not t[0].isdigit():
                continue
            form, lemma, pos = t[1].lower(), t[2].lower(), t[3]
            if WORD.fullmatch(form):
                forms[form][pos] += 1
            if WORD.fullmatch(lemma):
                lemmas[lemma][pos] += 1
    if not lemmas:
        raise ValueError("No training observations")
    return lemmas, forms

def native_data(grammar):
    orths, type_sigs, ids, type_names = defaultdict(set), defaultdict(set), set(), set()
    smi = defaultdict(set)
    for line in (grammar/"etc/surface.smi").read_text().splitlines():
        m = re.fullmatch(r"\s*(_\S+)\s*:\s*(.*?)\.\s*", line)
        if m:
            smi[m[1]].add(m[2])
    for path in (grammar/x for x in ("lexicon.tdl","lexicon-rbst.tdl","ple.tdl","auxverbs.tdl")):
        for name, typ, body in entries(path):
            ids.add(name)
            type_names.add(typ)
            type_sigs[typ]  # a used native type can lack a surface SEM-I exemplar
            orth = ORTH.search(body)
            if orth:
                orths[orth[1].lower()].add(typ)
            pred = PRED.search(body)
            if pred and pred[1][:-4] in smi:
                type_sigs[typ].update(smi[pred[1][:-4]])
    parents = defaultdict(set)
    for file in ("letypes.tdl", "lextypes.tdl"):
        for child, parent in ALIAS.findall(cleaned((grammar/file).read_text())):
            if child in type_names:
                parents[parent].add(child)
    return orths, type_sigs, ids, smi, parents

def supported(lemma, pos, native_types, lemmas, forms, extra_forms=()):
    """Protect existing closed classes; demand corpus support for homographs.

    A wholly unattested, previously absent form can still be acquired from
    independent dictionaries. Evidence of another POS is not silently ignored.
    All thresholds are defined independently of Novel-1000.
    """
    broad = {t.split("_",1)[0] for t in native_types}
    if broad - POS.keys():
        return False, "existing_closed_or_other_class"
    lc = lemmas.get(lemma, Counter())
    fc = Counter()
    for form in {lemma,*extra_forms}:
        fc.update(forms.get(form, Counter()))
    if native_types:
        if lc[pos] < 2 or lc[pos]*4 < sum(lc.values()):
            return False, "native_homograph_insufficient_lemma_evidence"
    if fc and fc[pos]*4 < sum(fc.values()):
        return False, "surface_pos_conflict"
    if lc and lc[pos]*4 < sum(lc.values()):
        return False, "lemma_pos_conflict"
    return True, "accepted"

def guard_count(rows, orths, lemmas, forms):
    selected, reasons = [], Counter()
    for row in rows:
        word = row["lemma"]
        ok, why = supported(word,"NOUN",orths.get(word,set()),lemmas,forms,(row["plural"],))
        reasons[why]+=1
        if ok:
            selected.append({**row,"pos":"NOUN","type":"n_-_c_le",
                "signature":"ARG0 x { IND + }","train_lemma_pos":dict(lemmas.get(word,{})),
                "train_surface_pos":{x:dict(forms.get(x,{})) for x in (word,row["plural"])}})
    return selected, reasons

def upstream_rows(grammar, source, native, lemmas, forms):
    orths, type_sigs, ids, smi, parents = native
    aliases = {}
    for file in sorted(source.glob("letypes-wn-*.tdl")):
        for child,parent in ALIAS.findall(cleaned(file.read_text())):
            if child in aliases and aliases[child]!=parent:
                raise ValueError("Conflicting upstream lexical type")
            aliases[child]=parent
    if len(aliases)<100:
        raise ValueError("Missing upstream lexical type inventory")
    grouped, seen, reasons = defaultdict(list), Counter(), Counter()
    for name, typ, body in entries(source/"lex-new.tdl"):
        orth=ORTH.search(body)
        if orth:
            seen[orth[1].lower()]+=1
        match=SIMPLE.fullmatch(body)
        if not match:
            reasons["complex_or_non_single_word_entry"]+=1
            continue
        word, predicate, onset=match.groups()
        pos=POS.get(typ.split("_",1)[0])
        if not pos:
            reasons["non_open_class"]+=1
            continue
        # Reuse existing native lexical types, not a guessed valency or a
        # newly invented type. An upstream one-parent alias is compatible
        # only when it maps uniquely to a type already used by native ERG.
        if typ in type_sigs:
            base=typ
        else:
            matches=parents.get(aliases.get(typ),set())
            if len(matches)!=1:
                reasons["no_unique_native_type"]+=1
                continue
            base=next(iter(matches))
        if word in orths:
            reasons["existing_native_orthography"]+=1
            continue
        if name in ids or predicate[:-4] in smi:
            reasons["existing_identifier_or_predicate"]+=1
            continue
        ok,why=supported(word,pos,set(),lemmas,forms)
        if not ok:
            reasons[why]+=1
            continue
        # In this first parsing-only port, admit independent corpus-attested
        # entries. Do not infer a semantic interface signature from a lexical
        # type's heterogeneous legacy predicates. HPSG supplies native MRS.
        if not lemmas.get(word, Counter())[pos]:
            reasons["no_independent_attestation"]+=1
            continue
        grouped[word].append({"lemma":word,"entry":name,"predicate":predicate[:-4],
            "onset":onset,"pos":pos,"type":base,"upstream_type":typ,
            "signature":None, "semantic_interface_status":"not_extended_parse_only",
            "native_type_observed_signatures":sorted(type_sigs[base]),
            "train_lemma_pos":dict(lemmas.get(word,{})),
            "train_surface_pos":dict(forms.get(word,{}))})
    selected=[]
    for word, rows in sorted(grouped.items()):
        # Avoid arbitrarily choosing one of multiple upstream senses or POS.
        # Require exactly one single-word upstream entry, including excluded ones.
        if len(rows)!=1 or seen[word]!=1:
            reasons["multiple_upstream_entries"]+=len(rows)
            continue
        selected.append(rows[0])
        reasons["accepted"]+=1
    print(json.dumps({"upstream_decisions":dict(reasons)},indent=2))
    return selected,reasons

def emit(out, rows, reasons, provenance):
    out.mkdir(parents=True,exist_ok=True)
    names=[r["entry"] for r in rows]
    predicates=[r["predicate"] for r in rows]
    if len(set(names))!=len(names) or len(set(predicates))!=len(predicates):
        raise ValueError("Duplicate lexical identifier or predicate")
    tdl="".join('{entry} := {type} &\n  [ ORTH < "{lemma}" >,\n'
        '    SYNSEM [ LKEYS.KEYREL.PRED "{predicate}_rel", PHON.ONSET {onset} ] ].\n\n'.format(**r)
        for r in rows)
    smi="".join("  {predicate} : {signature}.\n".format(**r) for r in rows if r["signature"] is not None)
    (out/"extension.tdl").write_text(tdl)
    (out/"extension.smi").write_text(smi)
    result={"entries":rows,"added_entries":len(rows),"pos_counts":dict(Counter(r["pos"] for r in rows)),
            "decisions":dict(reasons),"provenance":provenance,
            "interpretation":"Native lexical inventory only, not grammatical accuracy."}
    (out/"inventory.json").write_text(json.dumps(result,indent=2,ensure_ascii=False)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k!="entries"},indent=2))

def apply(grammar, inventory):
    top=grammar/"english.tdl"
    text=top.read_text()
    marker=':include "lexicon".'
    if text.count(marker)!=1 or (grammar/"seman2-native-extension.tdl").exists():
        raise ValueError("Unexpected native grammar source state")
    (grammar/"seman2-native-extension.tdl").write_text((inventory/"extension.tdl").read_text())
    top.write_text(text.replace(marker,marker+'\n:include "seman2-native-extension".'))
    smi=(inventory/"extension.smi").read_text()
    if smi:
        with (grammar/"etc/surface.smi").open("a") as f:
            f.write("\n;;; Independent Seman2 lexical acquisition\n"+smi)

def prepare(grammar, data, source, out, variant):
    training=sorted((data/"train").glob("*.conllu"))
    lemmas,forms=read_training(training)
    native=native_data(grammar)
    if len(native[0])<10000:
        raise ValueError("Incomplete native orthography inventory")
    prepare_count(grammar,data,out/"original_count",False)
    count_rows=json.loads((out/"original_count/inventory.json").read_text())["entries"]
    provenance={"training_sha256":{x.name:digest(x) for x in training},
                "base_lexicon_sha256":digest(grammar/"lexicon.tdl")}
    rows,reasons=guard_count(count_rows,native[0],lemmas,forms)
    emit(out/"guarded",rows,reasons,{**provenance,"source":"independent WordNet/Wiktionary/CMUdict inventory"})
    rows,reasons=upstream_rows(grammar,source,native,lemmas,forms)
    emit(out/"upstream",rows,reasons,{**provenance,
        "source":"delph-in/erg lex-new.tdl and letypes-wn-*",
        "upstream_sha256":{p.name:digest(p) for p in [source/"lex-new.tdl",*sorted(source.glob("letypes-wn-*.tdl"))]}})
    if variant!="baseline":
        if not json.loads((out/variant/"inventory.json").read_text())["entries"]:
            raise ValueError("Selected native extension is empty")
        apply(grammar,out/variant)

def heldout_cases(data, inventory, limit=80):
    rows=json.loads((inventory/"inventory.json").read_text())["entries"]
    lookup={(r["lemma"],r["pos"]):r for r in rows}
    cases=[]
    for path in sorted(data.glob("*.conllu")):
        if path.name.endswith("-train.conllu"):
            raise ValueError("Training and heldout probes must be separate")
        for block in path.read_text().split("\n\n"):
            sent_id=next((l[12:] for l in block.splitlines() if l.startswith("# sent_id = ")),None)
            text=next((l[9:] for l in block.splitlines() if l.startswith("# text = ")),None)
            if not sent_id or not text or len(text)>350:
                continue
            tokens=[l.split("\t") for l in block.splitlines() if l and not l.startswith("#")]
            if any(len(t)!=10 or "-" in t[0] for t in tokens):
                continue
            cursor,targets,valid=0,[],True
            for t in tokens:
                if not t[0].isdigit():
                    continue
                cursor+=len(text[cursor:])-len(text[cursor:].lstrip())
                start=cursor
                if not text.startswith(t[1],cursor):
                    valid=False
                    break
                cursor+=len(t[1])
                row=lookup.get((t[2].lower(),t[3]))
                if row:
                    targets.append({"span":[start,cursor],"form":t[1],"lemma":t[2],
                                    "pos":t[3],"predicate":row["predicate"],"ud_features":t[5],"ud_deprel":t[7]})
            if valid and not text[cursor:].strip() and targets:
                cases.append({"text":text,"sent_id":sent_id,"split":path.name,"targets":targets})
    cases.sort(key=lambda c:sha256(("native-acquisition-heldout-v1:"+c["split"]+":"+c["sent_id"]).encode()).hexdigest())
    return cases[:limit]

def probe(ace, grammar, data, inventory, out):
    from delphin.codecs import simplemrs
    from seman_parser import Parser
    cases=heldout_cases(data,inventory)
    counts=Counter()
    with (out/"probe.jsonl").open("w") as f,(out/"probe.stderr.log").open("w") as err,Parser(grammar,executable=ace,stderr=err) as parser:
        for case in cases:
            native=parser.parse(case["text"])
            checks=[]
            for t in case["targets"]:
                ranks=[]
                pos_ranks=[]
                # Surface predicate POS is only a diagnostic, not a whole
                # grammatical judgement. Retain full tree and derivation.
                expected_pos={"NOUN":"n","VERB":"v","ADJ":"a","ADV":"a"}[t["pos"]]
                for reading in native["results"]:
                    if not reading.get("mrs"):
                        continue
                    mrs=simplemrs.decode(reading["mrs"])
                    preds=[ep.predicate.strip('"') for ep in mrs.rels
                           if ep.lnk and ep.lnk.type==1 and list(ep.lnk.data)==t["span"]]
                    if t["predicate"] in preds:
                        ranks.append(reading["native_rank"])
                    if any(re.search("_"+expected_pos+r"_[^_]+$",p) or
                           (expected_pos=="n" and re.search(r"/NNS?_u_unknown$",p)) or
                           (expected_pos=="v" and re.search(r"/VB[A-Z]*_u_unknown$",p))
                           for p in preds):
                        pos_ranks.append(reading["native_rank"])
                counts["tokens"]+=1
                counts["rank1_expected_predicate"]+=1 in ranks
                counts["any_expected_predicate"]+=bool(ranks)
                counts["rank1_surface_pos_diagnostic"]+=1 in pos_ranks
                checks.append({**t,"expected_predicate_ranks":ranks,"surface_pos_ranks":pos_ranks})
            f.write(json.dumps({**case,"native":native,"checks":checks},ensure_ascii=False,default=str)+"\n")
    (out/"probe-summary.json").write_text(json.dumps({"sentences":len(cases),"counts":dict(counts),
        "interpretation":"Predicate/span diagnostics, not full grammatical correctness; ADV and ADJ MRS predicate classes can overlap."},indent=2)+"\n")

def first(c):
    return (c["whole"]["results"] or [None])[0]

def reading_hash(r):
    if not r:
        return None
    return sha256(json.dumps([r[k] for k in ("tree","mrs","derivation")],ensure_ascii=False,separators=(",",":")).encode()).hexdigest()

def compare(base, other, out):
    out.mkdir(parents=True,exist_ok=True)
    counts=Counter()
    bm=json.loads((base/"native/summary.json").read_text())
    om=json.loads((other/"native/summary.json").read_text())
    if bm["manifest_sha256"]!=om["manifest_sha256"] or bm["ace_sha256"]!=om["ace_sha256"]:
        raise ValueError("Native corpus or ACE drift")
    seen=[]
    with (base/"native/cases.jsonl").open() as a,(other/"native/cases.jsonl").open() as b,(out/"comparison.jsonl").open("w") as f:
        for l,r in zip_longest(a,b):
            if not l or not r:
                raise ValueError("Corpus length mismatch")
            x,y=json.loads(l),json.loads(r)
            if (x["case_id"],x["source_text"],x["source_span"],x["whole"]["source_sha256"])!=(y["case_id"],y["source_text"],y["source_span"],y["whole"]["source_sha256"]):
                raise ValueError("Source drift")
            seen.append(x["case_id"])
            u,v=first(x),first(y)
            h1,h2=reading_hash(u),reading_hash(v)
            if u and v:
                label="same_tree_mrs" if all(u[k]==v[k] for k in ("tree","mrs")) else "changed_tree_or_mrs"
            elif v:
                label="recovered_native"
            elif u:
                label="lost_native"
            else:
                label="both_no_result"
            counts[label]+=1
            counts["same_exact_first"]+=bool(u and v and h1==h2)
            # Exact derivations may differ only by chart IDs; never transfer
            # grammatical verdicts merely from this structural diagnostic.
            f.write(json.dumps({"case_id":x["case_id"],"source_text":x["source_text"],
                "source_sha256":x["whole"]["source_sha256"],"transition":label,
                "baseline_reading_sha256":h1,"new_reading_sha256":h2,
                "baseline_rank1":u,"new_rank1":v},ensure_ascii=False,default=str)+"\n")
    if seen!=[f"Q3-{i}" for i in range(1,1001)]:
        raise ValueError("Frozen case identity drift")
    result={"cases":1000,"transitions":dict(counts),"baseline":bm,"variant":om,
            "interpretation":"Tree/MRS transitions only. Exact changed readings require human review."}
    (out/"summary.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))

def main():
    p=ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("prepare")
    for key in ("grammar","data","source","out"):
        a.add_argument("--"+key,type=Path,required=True)
    a.add_argument("--variant",choices=("baseline","guarded","upstream"),required=True)
    b=sub.add_parser("probe")
    for key in ("ace","grammar","data","inventory","out"):
        b.add_argument("--"+key,type=Path,required=True)
    c=sub.add_parser("compare")
    for key in ("base","other","out"):
        c.add_argument("--"+key,type=Path,required=True)
    args=p.parse_args()
    if args.cmd=="prepare":
        prepare(args.grammar,args.data,args.source,args.out,args.variant)
    elif args.cmd=="probe":
        probe(args.ace,args.grammar,args.data,args.inventory,args.out)
    else:
        compare(args.base,args.other,args.out)

if __name__=="__main__":
    main()
