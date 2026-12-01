"""Connect published lexical inventories to existing grammatical evidence.

Exact publisher spellings (case-insensitive, underscore/space separators)
are matched against contiguous HanLP surface tokens and provider lemmas.
No word lists, POS guesses, sense selection, inferred MRS equivalence,
benchmark rules or changes to any native reading.
"""
from collections import defaultdict
from functools import lru_cache
from hashlib import sha256

from .grammar_graph import project_grammar
from .native_graph import mrs_graph

def publisher_key(name):
    return tuple(name.replace("_"," ").casefold().split())

class LexicalBridge:
    def __init__(self, *, wordnet=None, propbank=None, knowledge=None):
        if wordnet is None:
            from nltk.corpus import wordnet
        self.wn=wordnet
        self.pb=propbank
        self.knowledge=knowledge
        self.entries=defaultdict(lambda: {"wordnet":set(),"propbank":set()})
        for name in self.wn.all_lemma_names():
            key=publisher_key(name)
            if key: self.entries[key]["wordnet"].add(name)
        if propbank:
            for alias,pos,roleset in propbank.aliases():
                key=publisher_key(alias)
                if key: self.entries[key]["propbank"].add((alias,pos,roleset))
        # Prefixes come exclusively from upstream inventory, no window heuristic.
        self.prefixes={key[:i] for key in self.entries for i in range(1,len(key)+1)}
        self.provenance={"wordnet":self.wn.get_version(),"propbank":propbank.provenance if propbank else None,
                         "knowledge":knowledge.provenance if knowledge else None,
                         "publisher_spellings":len(self.entries),
                         "multiword_spellings":sum(len(k)>1 for k in self.entries)}

    @lru_cache(maxsize=8192)
    def lookup(self,key):
        entry=self.entries[key]
        wn=[]
        for name in sorted(entry["wordnet"]):
            # NLTK's lookup may apply morphology; retain actual publisher lemmas
            # matching the indexed spelling rather than conflating inflections.
            for lemma in self.wn.lemmas(name):
                if publisher_key(lemma.name())!=key: continue
                syn=lemma.synset()
                wn.append({"lemma":lemma.name(),"lemma_key":lemma.key(),"synset":syn.name(),
                           "offset":syn.offset(),"pos":syn.pos(),"verb_frames":lemma.frame_strings()})
        wn=list({r["lemma_key"]:r for r in wn}.values())
        out={"wordnet":sorted(wn,key=lambda r:r["lemma_key"]),
             "propbank":[{"alias":a,"pos":p,"roleset":r} for a,p,r in sorted(entry["propbank"])]}
        if self.knowledge:
            # Query existing native adapters, preserving their complete inventories.
            keys=sorted({" ".join(key),"_".join(key)}|entry["wordnet"])
            out["external"]=[{"query":q,"verbnet":self.knowledge.verbnet(q),
                              "framenet":self.knowledge.framenet(q)} for q in keys]
        return out

    def inspect(self,observation,readings):
        text=observation["source_text"]
        h=sha256(text.encode()).hexdigest()
        if h!=observation["source_sha256"]: raise ValueError("Observation source drift")
        try:
            graph=project_grammar(observation)
        except ValueError as exc:
            return {"status":"invalid_provider_structure","source_sha256":h,"error":str(exc),"matches":[],"native_links":[]}
        if graph["status"]!="projected":
            return {"status":graph["status"],"source_sha256":h,"matches":[],"native_links":[]}
        tokens=graph["tokens"]
        found=defaultdict(set)
        for mode in ("text","lemma"):
            for i in range(len(tokens)):
                key=()
                for j in range(i,len(tokens)):
                    value=tokens[j][mode]
                    if not isinstance(value,str) or not value.strip(): break
                    # Native token boundaries and adjacency are retained. Do not
                    # remove punctuation or skip tokens to invent a phrase.
                    parts=tuple(value.casefold().split())
                    key+=parts
                    if key not in self.prefixes: break
                    if key in self.entries: found[(i,j+1,key)].add(mode)
        matches=[]
        for i,j,key in sorted(found):
            a,b=tokens[i]["source_span"][0],tokens[j-1]["source_span"][1]
            inventory=self.lookup(key)
            if not inventory["wordnet"] and not inventory["propbank"]: continue
            matches.append({"id":len(matches),"source_span":[a,b],"text":text[a:b],
                            "publisher_key":" ".join(key),"token_ids":[t["id"] for t in tokens[i:j]],
                            "matching_channels":sorted(found[(i,j,key)]),
                            "constituent_ids":[c["id"] for c in graph["constituents"] if c["source_span"]==[a,b]],
                            "inventory":inventory})
        links=[]
        from delphin.codecs import simplemrs
        for r in readings:
            identity={k:r[k] for k in ("reading_sha256","native_rank","origins") if k in r}
            raw=r.get("mrs")
            if not raw:
                links.append({**identity,"status":"missing_mrs","edges":[]})
                continue
            try:
                g=mrs_graph(simplemrs.decode(raw),len(text))
            except Exception as exc:
                links.append({**identity,"status":"decode_error","error":type(exc).__name__,"edges":[]})
                continue
            edges=[]
            for ep in g["eps"]:
                if ep["span_status"]!="anchored": continue
                x,y=ep["span"]
                for m in matches:
                    a,b=m["source_span"]
                    if max(a,x)>=min(b,y): continue
                    kind="exact" if (a,b)==(x,y) else ("lexical_contains_ep" if a<=x and y<=b else
                          "ep_contains_lexical" if x<=a and b<=y else "overlap")
                    edges.append({"lexical_id":m["id"],"ep_id":ep["id"],"predicate":ep["predicate"],
                                  "ep_span":[x,y],"span_relation":kind})
            links.append({**identity,"mrs_sha256":sha256(raw.encode()).hexdigest(),
                          "status":"linked","edges":edges,
                          "unanchored_eps":sum(e["span_status"]!="anchored" for e in g["eps"])})
        return {"status":"linked","source_sha256":h,"provenance":self.provenance,
                "matches":matches,"native_links":links,
                "interpretation":"Publisher lexical candidates linked by exact source positions or overlap only; no selected senses or equivalent roles."}
