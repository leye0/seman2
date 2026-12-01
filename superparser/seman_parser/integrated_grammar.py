"""Explicit grammatical output, interconnecting existing provider representations.

HanLP provides the dependency and constituency structure; spaCy contributes
its native morphological observations at identical spans. Lexical matches
remain alternatives. ERG readings are retained separately, never rewritten.
No fabricated control, ellipsis, word-sense selection or grammatical rules.
"""
from hashlib import sha256
from .grammar_graph import project_grammar

class Morphology:
    def __init__(self,nlp=None):
        if nlp is None:
            import spacy
            nlp=spacy.load("en_core_web_sm")
        self.nlp=nlp
        self.provenance={"engine":"spaCy","model":nlp.meta.get("name"),
                         "version":nlp.meta.get("version")}
    def inspect_many(self,texts):
        texts=list(texts)
        for text,doc in zip(texts,self.nlp.pipe(texts,batch_size=32),strict=True):
            rows=[]
            for t in doc:
                a,b=t.idx,t.idx+len(t.text)
                if text[a:b]!=t.text: raise ValueError("Morphology source drift")
                rows.append({"span":[a,b],"text":t.text,"lemma":t.lemma_,
                             "pos":t.pos_,"tag":t.tag_,"features":t.morph.to_dict()})
            yield {"source_sha256":sha256(text.encode()).hexdigest(),
                   "provider":self.provenance,"tokens":rows}

def native_primary(reading):
    return {"format":"native_erg","tree":reading["tree"],"mrs":reading["mrs"]} if reading else None

def compose(observation,morphology,reading=None,lexical=None):
    h=observation["source_sha256"]
    if morphology["source_sha256"]!=h: raise ValueError("Morphology source drift")
    text=observation["source_text"]
    if sha256(text.encode()).hexdigest()!=h: raise ValueError("Source drift")
    index={}
    for t in morphology["tokens"]:
        a,b=t["span"]
        if not 0<=a<b<=len(text) or text[a:b]!=t["text"] or (a,b) in index:
            raise ValueError("Invalid morphology anchor")
        index[(a,b)]=t
    try: graph=project_grammar(observation)
    except ValueError as exc:
        return {"source_sha256":h,"primary":native_primary(reading),
                "status":"native_fallback" if reading else "no_analysis",
                "reason":"Unusable HanLP structure: "+str(exc)}
    if graph["status"]!="projected":
        return {"source_sha256":h,"primary":native_primary(reading),
                "status":"native_fallback" if reading else "no_analysis","reason":graph["status"]}
    tokens=[]
    for t in graph["tokens"]:
        m=index.get(tuple(t["source_span"]))
        # A match is a native morphological prediction, not a claim of consensus.
        # Preserve both POS/lemmas when they differ. Never guess missing features.
        tokens.append([t["id"],*t["source_span"],t["lemma"],t["pos"],t["head"],t["relation"],
                       [m["lemma"],m["pos"],m["tag"],m["features"]] if m else None])
    constituents=[[c["id"],c["parent"],c["label"],*c["source_span"],
                   c["token_span"],[["c",x["constituent"]] if "constituent" in x else ["t",x["token"]]
                                    for x in c["children"]]] for c in graph["constituents"]]
    primary={"format":"anchored_grammar_v1",
             "token_columns":["id","start","end","lemma","pos","head","dependency",
                              "morphology_observation"],
             "morphology_columns":["lemma","upos","tag","features"],
             "tokens":tokens,"root_token":graph["root_token"],
             "constituent_columns":["id","parent","label","start","end","token_span","children"],
             "constituents":constituents}
    # Inventory matches are evidence, not asserted word senses. Store separate
    # span+publisher IDs; the full lexical bridge stays on the caller's unit.
    candidates=[]
    if lexical:
        if lexical["source_sha256"]!=h: raise ValueError("Lexical source drift")
        for m in lexical["matches"]:
            candidates.append({"span":m["source_span"],"token_ids":m["token_ids"],
                "spelling":m["publisher_key"],"wordnet":[r["synset"] for r in m["inventory"]["wordnet"]],
                "propbank":[r["roleset"] for r in m["inventory"]["propbank"]]})
    return {"source_sha256":h,"status":"integrated","primary":primary,
            "providers":{"syntax":graph["provider"],"morphology":morphology["provider"],
                         "lexical":lexical.get("provenance") if lexical else None},
            "lexical_candidates":candidates,
            "native_semantic_evidence":native_primary(reading),
            "interpretation":"Primary syntax is native HanLP; exact-span morphology is native spaCy; lexical and ERG evidence are not selected senses or asserted equivalent relations. Missing grammatical phenomena remain missing."}
