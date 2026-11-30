"""Prepare all Novel-1000 cases for parallel independent grammar annotation.

Reference requests never contain any parser output or prior verdict. Evidence
packets preserve native readings separately, with full-output hashes. No model
calls, credentials, production changes or automatic correctness claims.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace
from scripts.novel_recovery import load
from scripts.novel_fallback_replay import by_case,read_rows
from scripts.novel_grammar_review import MANIFEST,reading_digest
from research.verbnet_lr.clean_novel_corpus import load_cleaned,read_manifest
from scripts.novel_sources import DIRECTORY,digest

REFERENCE_PROMPT = """You are annotating literary English for a grammatical reference corpus.
Analyze the target only; use the exact surrounding context for interpretation.
Preserve original wording, punctuation and dialect. Do not rewrite the text.
Return a JSON object containing case_id, source_sha256, and analyses (one or
more explicitly admissible complete grammatical readings). Each analysis
must contain source-anchored tokens with lemma/POS/morphology, constituents
and grammatical functions, clause hierarchy and coordination, subjects,
objects/complements, modifier attachment, tense/aspect/mood/voice,
control/ellipsis and quoted speech/incises/vocatives when applicable.
Use zero-based half-open character spans relative to target; distinguish
implicit/contextual arguments from explicit text. Do not invent missing
words or claim certainty for unresolved ambiguity. For ambiguous cases
explain admissible alternatives and unresolved issues. Output JSON only.
This is an independent reference proposal, not a certified gold annotation."""

AUDIT_PROMPT = """Independently inspect the exact literary target and context. Evaluate
each supplied whole candidate, not a union of fragments. Use its tree and
MRS together, and consult full native derivation when evidence is missing.
HanLP outputs are independent predictions, not ground truth. Distinguish
grammatical errors from legitimate ambiguity or differing notation.
Return JSON with case_id, source_sha256, and judgments: one per candidate
reading_sha256, verdict (perfect, imperfect, failure, unverified), explicit
errors (with target character spans), and note. Perfect requires checking
lexical categories, morphology, clause hierarchy, grammatical functions,
attachment, control/ellipsis, coordination and reported speech. If evidence
is insufficient use unverified. Return a proposed corrected complete
analysis separately if no candidate is acceptable. Never fabricate a
native ERG tree or MRS. Do not use prior verdicts or parser rank as gold."""

def dump(row):
    return json.dumps(row,ensure_ascii=False,separators=(",",":"))+"\n"

def context_packet(c,body):
    text=c["source_text"]
    a,b=c["source_span"]
    if not 0<=a<b<=len(body) or " ".join(body[a:b].split())!=text:
        raise ValueError("Pinned source span drift: "+c["case_id"])
    return {"case_id":c["case_id"],"source_sha256":c["whole"]["source_sha256"],
            "target":text,"book_id":c["book_id"],"book_span":[a,b],
            "context_before":body[max(0,a-600):a],
            "context_after":body[b:min(len(body),b+600)]}

def evidence_packet(ref,old,retry,yy,obs):
    h=ref["source_sha256"]
    if obs["source_sha256"]!=h or obs["source_text"]!=ref["target"]:
        raise ValueError("Syntax identity drift")
    if retry["source_sha256"]!=h or retry["source_text"]!=ref["target"]:
        raise ValueError("Retry identity drift")
    if yy and (yy["source_sha256"]!=h or yy["source_text"]!=ref["target"]):
        raise ValueError("YY identity drift")
    groups=[("original",old),("retry",retry)]
    if yy and not yy["invalid_offsets"]:
        groups.append(("augmented_yy",yy["native_yy_response"]))
    readings={}
    for provider,native in groups:
        for r in native["results"]:
            key=reading_digest(r)
            row=readings.setdefault(key,{"reading_sha256":key,"tree":r["tree"],"mrs":r["mrs"],
                "quality_flags":r["quality_flags"],"origins":[]})
            row["origins"].append({"provider":provider,"native_rank":r["native_rank"]})
    # Stable content-hash order, rather than showing preferred candidates first.
    return {**ref,"syntax":obs,"candidates":[readings[k] for k in sorted(readings)],
            "full_derivation_lookup":"Original, retry and augmented YY artifacts; use origin and exact reading_sha256."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("baseline","retry","yy","syntax","out"):
        p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    for directory in (a.retry,a.yy,a.syntax):
        if json.loads((directory/"summary.json").read_text())["manifest_sha256"]!=MANIFEST:
            raise ValueError("Artifact manifest drift")
    manifest=json.loads((DIRECTORY/"source-manifest.json").read_text())
    if digest(manifest)!=MANIFEST:
        raise ValueError("Source manifest drift")
    bodies={}
    for record in read_manifest()["books"]:
        book=record["ebook_id"]
        body,meta=load_cleaned(SimpleNamespace(ebook_id=book,role="reference"))
        expected=[r["sha256"] for r in manifest["editions"] if r["book_id"]==book]
        if expected!=[meta["sha256"]]:
            raise ValueError("Book edition drift")
        bodies[book]=body
    syn=by_case(a.syntax/"syntax.jsonl")
    yy=by_case(a.yy/"observations.jsonl")
    if len(syn)!=1000 or len(yy)!=107:
        raise ValueError("Artifact cardinality drift")
    a.out.mkdir(parents=True,exist_ok=True)
    counts=Counter()
    with (a.out/"reference.jsonl").open("w") as refs,(a.out/"evidence.jsonl").open("w") as ev:
        for c,r in zip(load(a.baseline),read_rows(a.retry/"cases.jsonl"),strict=True):
            cid=c["case_id"]
            if r["case_id"]!=cid or r["source_sha256"]!=c["whole"]["source_sha256"]:
                raise ValueError("Retry case identity drift")
            ref=context_packet(c,bodies[c["book_id"]])
            evidence=evidence_packet(ref,c["whole"],r["report"]["whole"],yy.get(cid),syn[cid]["observation"])
            refs.write(dump(ref))
            ev.write(dump(evidence))
            counts["cases"]+=1
            counts["whole_candidates"]+=len(evidence["candidates"])
            counts["cases_without_native_candidate"]+=not evidence["candidates"]
    if counts["cases"]!=1000:
        raise ValueError("Incomplete corpus")
    (a.out/"reference_prompt.txt").write_text(REFERENCE_PROMPT+"\n")
    (a.out/"audit_prompt.txt").write_text(AUDIT_PROMPT+"\n")
    summary={"manifest_sha256":MANIFEST,"counts":dict(counts),
             "artifacts":{"baseline":15343551188,"retry":15412979204,"augmented_yy":15412904289,"syntax":15414310651},
             "interpretation":"Parallel-ready independent reference and candidate evidence; no annotations generated or correctness claimed."}
    (a.out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps(summary,indent=2))

if __name__=="__main__":
    main()
