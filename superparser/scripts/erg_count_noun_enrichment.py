"""Build and evaluate a source-backed ERG count-noun lexicon extension.

Research only: no changes to production parser, tokenization, native rank or
benchmark. Inputs are independent dictionaries, never Novel-1000 cases.
"""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
from itertools import zip_longest
from zipfile import ZipFile

WORD = re.compile(r"[a-z]+")
ENTRY = re.compile(r"(?ms)^[ \t]*([^\s;:]+)[ \t]*:=[ \t\r\n]*([^\s&.]+)(.*?)(?=^[ \t]*[^\s;:]+[ \t]*:=|\Z)")
ORTH = re.compile(r'\bORTH\s*<\s*"([a-zA-Z]+)"\s*>')
ONSET = re.compile(r"\bPHON\.ONSET\s+(con|voc)\b")

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def native_index(paths):
    nouns, onsets, identifiers = set(), defaultdict(set), set()
    for path in paths:
        for m in ENTRY.finditer(path.read_text()):
            name, typ, body = m.groups()
            identifiers.add(name)
            orth = ORTH.search(body)
            if not orth:
                continue
            word = orth.group(1).lower()
            if typ.startswith("n_"):
                nouns.add(word)
            onset = ONSET.search(body)
            if onset:
                onsets[word].add(onset.group(1))
    return nouns, onsets, identifiers

def wordnet_nouns(path):
    out = defaultdict(set)
    with ZipFile(path) as z:
        with z.open("wordnet/data.noun") as f:
            for raw in f:
                fields = raw.decode("utf-8").split("|", 1)[0].split()
                if not fields or not fields[0].isdigit() or len(fields[0]) != 8:
                    continue
                offset, lexname, pos, size = fields[:4]
                if pos != "n":
                    raise ValueError("Unexpected WordNet POS")
                for i in range(int(size, 16)):
                    lemma = fields[4 + i * 2]
                    if WORD.fullmatch(lemma):
                        out[lemma].add((offset, lexname))
    if len(out) < 20000:
        raise ValueError("Incomplete WordNet noun inventory")
    return out

def countable_plurals(path):
    out = defaultdict(set)
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.reader(f):
            if len(row) >= 2 and WORD.fullmatch(row[0]):
                out[row[0]].update(x for x in row[1:] if WORD.fullmatch(x))
    if len(out) < 10000:
        raise ValueError("Incomplete Wiktionary noun inventory")
    return out

def cmu_onsets(path):
    out = defaultdict(set)
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.startswith((";;;", "#")):
                continue
            fields = line.split()
            if len(fields) < 2:
                continue
            word = re.sub(r"\(\d+\)$", "", fields[0]).lower()
            if not WORD.fullmatch(word):
                continue
            # CMU ARPABET vowels have a lexical stress digit. Consonants do not.
            out[word].add("voc" if fields[1][-1:] in {"0", "1", "2"} else "con")
    if len(out) < 50000:
        raise ValueError("Incomplete CMU pronunciation inventory")
    return out

def candidates(wn, plurals, cmu, native_nouns, native_onsets, identifiers, smi):
    rows, skipped = [], Counter()
    for lemma in sorted(wn.keys() & plurals.keys()):
        if lemma in native_nouns:
            skipped["already_native_noun"] += 1
            continue
        # Only the existing regular ERG count-noun paradigm. Do not invent
        # irregular inflections or promote a mass-only sense to a count noun.
        plural = lemma + "s"
        if plurals[lemma] != {plural}:
            skipped["non_simple_plural_or_multiple_forms"] += 1
            continue
        # A directly recorded pronunciation of the lemma or its regular plural
        # supplies onset. Adding a plural suffix does not change onset.
        sources = {"cmu_lemma": cmu.get(lemma, set()),
                   "cmu_plural": cmu.get(plural, set()),
                   "native_same_orthography": native_onsets.get(lemma, set())}
        onset = set().union(*sources.values())
        if len(onset) != 1:
            skipped["no_unambiguous_onset"] += 1
            continue
        name = "seman2_wn_count_" + lemma
        pred = "_" + lemma + "_n_1"
        if name in identifiers or pred in smi:
            skipped["existing_identifier_or_predicate"] += 1
            continue
        rows.append({"lemma": lemma, "plural": plural, "entry": name,
                     "predicate": pred, "onset": next(iter(onset)),
                     "wordnet_synsets": sorted(wn[lemma]),
                     "onset_sources": {k: sorted(v) for k,v in sources.items() if v}})
    return rows, dict(skipped)

def prepare(grammar, data, out, apply):
    out.mkdir(parents=True, exist_ok=True)
    paths = [grammar / x for x in ("lexicon.tdl", "lexicon-rbst.tdl", "ple.tdl")]
    nouns, onsets, identifiers = native_index(paths)
    if len(nouns) < 5000:
        raise ValueError("Native lexical inventory extraction incomplete")
    surface = grammar / "etc/surface.smi"
    smi = set(re.findall(r"(?m)^\s*(\S+)\s*:", surface.read_text()))
    wn = wordnet_nouns(data / "wordnet.zip")
    plurals = countable_plurals(data / "noun.csv")
    cmu = cmu_onsets(data / "cmudict.dict")
    rows, skipped = candidates(wn, plurals, cmu, nouns, onsets, identifiers, smi)
    if not rows:
        raise ValueError("No source-backed additions")
    tdl = "".join(
        '{entry} := n_-_c_le &\n  [ ORTH < "{lemma}" >,\n'
        '    SYNSEM [ LKEYS.KEYREL.PRED "{predicate}_rel",\n'
        '             PHON.ONSET {onset} ] ].\n\n'.format(**row)
        for row in rows)
    sem = "".join("  {predicate} : ARG0 x {{ IND + }}.\n".format(**row) for row in rows)
    (out / "extension.tdl").write_text(tdl)
    (out / "extension.smi").write_text(sem)
    manifest = {
        "source_inputs_sha256": {x: digest(data / x) for x in ("wordnet.zip","noun.csv","cmudict.dict")},
        "original_native_sha256": {str(x.relative_to(grammar)):digest(x) for x in paths+[surface,grammar/"english.tdl"]},
        "native_noun_orthographies":len(nouns), "wordnet_nouns":len(wn),
        "wiktionary_count_nouns":len(plurals), "added_entries":len(rows),
        "excluded":skipped, "entries":rows,
        "interpretation":"Proposed native lexical inventory, not grammatical correctness."
    }
    (out / "inventory.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+"\n")
    if apply:
        top = grammar / "english.tdl"
        original = top.read_text()
        marker = ':include "lexicon".'
        if original.count(marker) != 1:
            raise ValueError("Unexpected native lexicon load configuration")
        (grammar / "seman2-count-nouns.tdl").write_text(tdl)
        top.write_text(original.replace(marker, marker+'\n:include "seman2-count-nouns".'))
        with surface.open("a") as f:
            f.write("\n;;; Seman2 independent count-noun extension\n"+sem)
    print(json.dumps({k:v for k,v in manifest.items() if k!="entries"},indent=2))

def annotated_examples(paths, rows, limit=60):
    """Independent UD noun occurrences; no benchmark-derived selection."""
    lookup = {r["lemma"]:r for r in rows}
    examples = []
    for path in paths:
        for block in path.read_text().split("\n\n"):
            sent_id = next((s[12:] for s in block.splitlines() if s.startswith("# sent_id = ")), None)
            text = next((s[9:] for s in block.splitlines() if s.startswith("# text = ")), None)
            if not sent_id or not text or len(text) > 350:
                continue
            tokens = [s.split("\t") for s in block.splitlines() if not s.startswith("#") and s]
            # No fabricated token alignment: skip multiword contractions and
            # require all surface token forms to match the original in order.
            if any(len(t)!=10 or "-" in t[0] for t in tokens):
                continue
            cursor, targets, valid = 0, [], True
            for token in tokens:
                if not token[0].isdigit():
                    continue
                cursor += len(text[cursor:]) - len(text[cursor:].lstrip())
                start = cursor
                if not text.startswith(token[1], start):
                    valid=False
                    break
                cursor += len(token[1])
                if token[3]=="NOUN" and token[2] in lookup:
                    row=lookup[token[2]]
                    targets.append({"token":token[1],"lemma":token[2],"span":[start,cursor],
                                    "predicate":row["predicate"],"ud_features":token[5],"ud_deprel":token[7]})
            if valid and not text[cursor:].strip() and targets:
                examples.append({"sent_id":sent_id,"text":text,"targets":targets,"split":path.name})
    examples.sort(key=lambda x:sha256(("erg-independent-nouns-v1:"+x["sent_id"]).encode()).hexdigest())
    return examples[:limit]

def probe(ace, grammar, data, out):
    from seman_parser import Parser
    from delphin.codecs import simplemrs
    rows=json.loads((out/"inventory.json").read_text())["entries"]
    cases=annotated_examples(sorted(data.glob("*.conllu")),rows)
    counts=Counter()
    with (out/"probe.jsonl").open("w") as f, (out/"probe.stderr.log").open("w") as err, Parser(grammar,executable=ace,stderr=err) as parser:
        for case in cases:
            native=parser.parse(case["text"])
            checks=[]
            for target in case["targets"]:
                def found(reading):
                    mrs=simplemrs.decode(reading["mrs"])
                    return any(ep.predicate.strip('"')==target["predicate"] and
                               [ep.lnk.data[0],ep.lnk.data[1]]==target["span"]
                               for ep in mrs.rels if ep.lnk and ep.lnk.type==1)
                ranks=[r["native_rank"] for r in native["results"] if r.get("mrs") and found(r)]
                checks.append({**target,"candidate_ranks":ranks})
                counts["noun_tokens"]+=1
                counts["rank1_expected_noun"]+=1 in ranks
                counts["any_expected_noun"]+=bool(ranks)
            f.write(json.dumps({**case,"native":native,"checks":checks},ensure_ascii=False,default=str)+"\n")
    (out/"probe-summary.json").write_text(json.dumps({"sentences":len(cases),"counts":dict(counts),
        "interpretation":"Independent UD noun-category evidence, not full grammatical correctness."},indent=2)+"\n")

def compare(base, enriched, out):
    out.mkdir(parents=True,exist_ok=True)
    def first(case):
        readings=case["whole"]["results"]
        if not readings:
            return None
        r=readings[0]
        return sha256(json.dumps([r[k] for k in ("tree","mrs","derivation")],ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
    counts=Counter()
    with (base/"native/cases.jsonl").open() as a, (enriched/"native/cases.jsonl").open() as b, (out/"comparison.jsonl").open("w") as f:
        for l,r in zip_longest(a,b):
            if l is None or r is None:
                raise ValueError("Corpus length mismatch")
            x,y=json.loads(l),json.loads(r)
            if (x["case_id"],x["source_text"],x["source_span"],x["whole"]["source_sha256"]) != (y["case_id"],y["source_text"],y["source_span"],y["whole"]["source_sha256"]):
                raise ValueError("Frozen source drift")
            h1,h2=first(x),first(y)
            k=("same_exact_first" if h1==h2 else "recovered_native" if h1 is None else "lost_native" if h2 is None else "changed_first")
            counts[k]+=1
            counts["cases"]+=1
            if h1 and h2:
                counts["same_tree_and_mrs"]+=all(x["whole"]["results"][0][key]==y["whole"]["results"][0][key] for key in ("tree","mrs"))
            f.write(json.dumps({"case_id":x["case_id"],"source_text":x["source_text"],
                "baseline_reading_sha256":h1,"enriched_reading_sha256":h2,"transition":k,
                "baseline_rank1":x["whole"]["results"][:1],"enriched_rank1":y["whole"]["results"][:1]},
                ensure_ascii=False,default=str)+"\n")
    if counts["cases"]!=1000:
        raise ValueError("Incomplete frozen benchmark")
    result={"transitions":dict(counts),"baseline_ud":json.loads((base/"probe-summary.json").read_text()),
            "enriched_ud":json.loads((enriched/"probe-summary.json").read_text()),
            "interpretation":"Exact native differences only; changed whole readings are unverified until developer review."}
    (out/"comparison-summary.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("prepare")
    a.add_argument("--grammar",type=Path,required=True)
    a.add_argument("--data",type=Path,required=True)
    a.add_argument("--out",type=Path,required=True)
    a.add_argument("--apply",action="store_true")
    b=sub.add_parser("probe")
    for key in ("ace","grammar","data","out"):
        b.add_argument("--"+key,type=Path,required=True)
    c=sub.add_parser("compare")
    for key in ("base","enriched","out"):
        c.add_argument("--"+key,type=Path,required=True)
    args=p.parse_args()
    if args.cmd=="prepare":
        prepare(args.grammar,args.data,args.out,args.apply)
    elif args.cmd=="probe":
        probe(args.ace,args.grammar,args.data,args.out)
    else:
        compare(args.base,args.enriched,args.out)

if __name__=="__main__":
    main()
