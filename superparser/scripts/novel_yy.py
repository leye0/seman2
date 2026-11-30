"""Research-only native YY replay with original source and separate hypotheses."""
import argparse
from collections import Counter
from hashlib import file_digest,sha256
import json
from pathlib import Path
from time import perf_counter
import resource
from seman_parser import Parser
from scripts.novel_recovery import load,choose
from scripts.novel_grammar_review import MANIFEST,GRAMMAR,ACE,LEDGER,reading_digest
from scripts.novel_retry_verdicts import RECOVERY,index_reviews

class YYParser(Parser):
    @property
    def options(self):
        return super().options+["-y"]

def exact_tokens(text,doc):
    tokens=[]
    cursor=0
    for t in doc:
        start,end=t.idx,t.idx+len(t.text)
        if not 0<=cursor<=start<end<=len(text) or text[cursor:start].strip() or text[start:end]!=t.text:
            raise ValueError("spaCy source alignment mismatch")
        cursor=end
        if not t.is_space:
            if not t.tag_:
                raise ValueError("Missing native POS tag")
            tokens.append({"span":[start,end],"text":t.text,"tag":t.tag_})
    if text[cursor:].strip() or not tokens:
        raise ValueError("Incomplete source token coverage")
    return tokens

def quote(s):
    return json.dumps(s,ensure_ascii=False)

def spacy_lattice(tokens):
    from delphin.tokens import YYTokenLattice
    parts=[]
    for i,t in enumerate(tokens):
        a,b=t["span"]
        parts.append(f'({i+1}, {i}, {i+1}, <{a}:{b}>, 1, {quote(t["text"])}, 0, "null", {quote(t["tag"])} 1.0)')
    lattice=" ".join(parts)
    if len(YYTokenLattice.from_string(lattice).tokens)!=len(tokens):
        raise ValueError("YY serialization failed")
    return lattice

def native_lattice(native,text,tokens,*,augment=False):
    from delphin.tokens import YYTokenLattice
    raw=native["native_response"]["tokens"]["initial"]
    lattice=YYTokenLattice.from_string(raw)
    if len(lattice.tokens)!=native["native_response"]["ninputs"]:
        raise ValueError("Native YY decoding drift")
    if not augment:
        return raw,0
    by_span={tuple(t["span"]):t["tag"] for t in tokens}
    changed=0
    for i,t in enumerate(lattice.tokens):
        a,b=t.lnk.data
        if not 0<=a<b<=len(text):
            raise ValueError("Native YY span drift")
        tag=by_span.get((a,b))
        if tag and t.pos and tag not in {p[0] for p in t.pos}:
            # Equal total mass to native and independent tag observations.
            total=sum(p for _,p in t.pos)
            if total<=0:
                raise ValueError("Invalid native tag weights")
            pos=[(label,.5*p/total) for label,p in t.pos]+[(tag,.5)]
            lattice.tokens[i]=t._replace(pos=pos)
            changed+=1
    serialized=str(lattice)
    if len(YYTokenLattice.from_string(serialized).tokens)!=len(lattice.tokens):
        raise ValueError("Augmented YY roundtrip drift")
    return serialized,changed

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode",choices=("native","augmented","spacy"),required=True)
    for name in ("baseline","ace","grammar","out"):
        p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    for path,expected in ((a.ace,ACE),(a.grammar,GRAMMAR)):
        with path.open("rb") as f:
            if file_digest(f,"sha256").hexdigest()!=expected:
                raise ValueError("Native version drift")
    import spacy
    from delphin.codecs import simplemrs
    nlp=spacy.load("en_core_web_sm")
    ledger=json.loads(LEDGER.read_text())
    known=index_reviews(ledger,json.loads(RECOVERY.read_text()))
    cases=choose(load(a.baseline),ledger)
    a.out.mkdir(parents=True,exist_ok=True)
    stats={}
    start=perf_counter()
    with (a.out/"observations.jsonl").open("w") as out,(a.out/"ace.stderr.log").open("w") as err,YYParser(a.grammar,executable=a.ace,stderr=err) as parser:
        options=parser.options
        for cid,(c,group) in cases.items():
            old=c["whole"]
            text=c["source_text"]
            tokens=exact_tokens(text,nlp(text))
            if a.mode=="spacy":
                lattice=spacy_lattice(tokens)
                changed=None
            else:
                lattice,changed=native_lattice(old,text,tokens,augment=a.mode=="augmented")
            native=parser.parse(lattice)
            if native["status"] in ("interface_error","incomplete_native_output"):
                raise ValueError("YY interface failure "+cid)
            bad=[]
            for r in native["results"]:
                m=simplemrs.decode(r["mrs"])
                for ep in m.rels:
                    if ep.cfrom>=0 and not 0<=ep.cfrom<=ep.cto<=len(text):
                        bad.append([r["native_rank"],ep.predicate,ep.cfrom,ep.cto])
            h=old["source_sha256"]
            if sha256(text.encode()).hexdigest()!=h:
                raise ValueError("Source digest drift")
            k=known.get((cid,h),{})
            b=bool(old["results"])
            n=bool(native["results"]) and not bad
            cstats=stats.setdefault(group,Counter())
            cstats["cases"]+=1
            cstats["native_covered"]+=b
            cstats["yy_covered_with_valid_offsets"]+=n
            cstats["recovered"]+=not b and n
            cstats["lost_coverage"]+=b and not n
            cstats["invalid_offset_cases"]+=bool(bad)
            cstats["known_perfect_first"]+=bool(n and k.get(reading_digest(native["results"][0]))=="perfect")
            cstats["known_perfect_any"]+=bool(n and any(k.get(reading_digest(r))=="perfect" for r in native["results"]))
            out.write(json.dumps({"case_id":cid,"group":group,"source_text":text,"source_sha256":h,
                "external_tokens":tokens,"yy_input":lattice,"augmented_tokens":changed,
                "native_yy_response":native,"invalid_offsets":bad},ensure_ascii=False)+"\n")
            out.flush()
            print(a.mode,cid,group,len(old["results"]),len(native["results"]),changed,flush=True)
    summary={"manifest_sha256":MANIFEST,"mode":a.mode,"options":options,"cases":len(cases),
             "groups":stats,"seconds":perf_counter()-start,
             "spacy_version":spacy.__version__,"spacy_model":nlp.meta["version"],
             "child_peak_rss_kib":resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
             "interpretation":"Separate experimental native YY analyses. Coverage/valid offsets not correctness. Gold never used in lattice construction. No production changes."}
    (a.out/"summary.json").write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=2))

if __name__=="__main__":
    main()
