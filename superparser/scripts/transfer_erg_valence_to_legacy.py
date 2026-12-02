"""Offline transfer of explicitly mapped ERG valence to historical Seman2.

Run against an isolated pre-migration checkout. Does not import source phrases,
change grammar scores, substitute words or invoke ACE at runtime.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

ERG_COMMIT = "f017ef8e9237bf7261bd12f605c4fab3d363cc9b"
# These are exact lexical classes, not regex guesses from type names.
# Definitions in ERG letypes.tdl -> lextypes.tdl:
# unerg/unacc; np_trans (required or optional); ditrans; subj/obj equi.
MAPPING = {
    "v_-_le": ("intransitive",),
    "v_-_unacc_le": ("intransitive",),
    "v_np_le": ("transitive",),
    "v_np*_le": ("transitive", "intransitive"),
    "v_np-np_le": ("ditransitive",),
    "v_vp_seq_le": ("subject_control",),
    "v_np-vp_oeq_le": ("object_control",),
}
SINGLE = re.compile(
    r'(?m)^([\w*+/-]+)\s*:=\s*([^\s&]+)\s*&\s*\[\s*ORTH\s*<\s*"([a-z]+)"\s*>\s*,'
    r'\s*SYNSEM\s*\[\s*LKEYS\.KEYREL\.PRED\s*"(_[^"\n]+_rel)"\s*,'
    r'\s*PHON\.ONSET\s+(?:con|voc)\s*\]\s*\]\s*\.'
)


def evidence(text):
    """Only simple, unambiguous single-token lexical declarations.
    Ignore all entries with extra constraints; retain alternative lexical types.
    """
    text = re.sub(r"#\|[\s\S]*?\|#", "", text)
    text = re.sub(r'"""[\s\S]*?"""', "", text)
    text = re.sub(r"(?m)^[ \t]*;[^\n]*", "", text)
    out = defaultdict(lambda: defaultdict(list))
    for entry, typ, lemma, predicate in SINGLE.findall(text):
        if typ not in MAPPING or not predicate.startswith("_"+lemma+"_v_"):
            continue
        for valence in MAPPING[typ]:
            out[lemma][valence].append({"entry":entry,"type":typ,"predicate":predicate})
    return out


def run(data, wordnet_dir, grammar, out):
    from seman_parser.lexicon import load_lexicon
    from seman_parser.lexicon_from_wordnet import wordnet_entry
    from seman_parser.segmentation import _project_syntactic_features
    from seman_parser.wordnet import POS_VERB, shared_wordnet
    wn = shared_wordnet(wordnet_dir)
    lex = load_lexicon(data/"function_words.jsonl", wordnet_dict=wn,
        max_senses=8, supplemental_paths=(data/"syntax_lexicon.jsonl",data/"literary_lexicon.jsonl"))
    static = {entry.lemma.casefold() for entry in lex.entries}
    # No new lexical class that does not have a consumer in the historical grammar.
    consumes = set()
    for line in (data/"grammar.jsonl").read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        for item in json.loads(line)["rhs"]:
            value = item.get("features",{}).get("subcat")
            if isinstance(value,str):
                consumes.add(value)
            elif isinstance(value,list):
                consumes.update(value)
    raw = grammar.read_text(encoding="utf-8")
    inventory = evidence(raw)
    if len(inventory)<100:
        raise ValueError("Unexpected empty/truncated ERG lexical inventory")
    counts = Counter()
    rows = []
    diagnostics = []
    for lemma, frames in sorted(inventory.items()):
        if lemma in static:
            counts["existing_static_lemma_preserved"] += 1
            continue
        original = wordnet_entry(wn,lemma,POS_VERB,max_senses=8)
        if not original:
            counts["no_wordnet_morphology"] += 1
            continue
        known = set()
        for entry in lex.entries_for_lemma(lemma):
            for sense in entry.senses:
                if sense.category != "V":
                    continue
                value = _project_syntactic_features(sense).as_dict().get("subcat")
                known.update(value if isinstance(value,list) else [value] if value else [])
        new = sorted(set(frames)-known)
        senses = []
        for valence in new:
            if valence not in consumes:
                counts["no_historical_rule_consumer"] += 1
                continue
            for form in ("finite","base","ed","ing"):
                senses.append({"id":f"erg-{lemma}-{valence}-{form}","category":"V",
                    "features":{"subcat":valence,"vform":form},"score":0.65,
                    "provenance":{"source":"ERG","revision":ERG_COMMIT,
                        "evidence":frames[valence],"syntax_only":True}})
            counts["added_"+valence] += 1
        if senses:
            rows.append({"lemma":lemma,"surfaces":original["surfaces"],"morphology":original["morphology"],
                "senses":senses,"provenance":{"source":"erg-valence-transfer","merge_wordnet":True}})
            diagnostics.append({"lemma":lemma,"known":sorted(known),"new":new,"evidence":frames})
    out.mkdir(parents=True,exist_ok=True)
    (out/"supplement.jsonl").write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows))
    (out/"evidence.json").write_text(json.dumps(diagnostics,indent=2)+"\n")
    summary={"erg_commit":ERG_COMMIT,"lexicon_sha256":sha256(raw.encode()).hexdigest(),
        "mapped_lemmas":len(inventory),"new_lemmas":len(rows),"new_senses":sum(len(r["senses"]) for r in rows),
        "counts":dict(counts),"grammar_consumers":sorted(consumes),
        "caveat":"Lexical valence is candidate syntax, not sense alignment or semantic roles. WordNet morphology reused unchanged; no Novel corpus used in acquisition."}
    (out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps(summary,indent=2))
    return summary


def main():
    p=ArgumentParser(description=__doc__)
    for arg in ("data","wordnet","grammar","out"):
        p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args()
    run(a.data,a.wordnet,a.grammar,a.out)


if __name__=="__main__":
    main()
