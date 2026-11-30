"""Independent HanLP grammatical observations and transparent bracket agreement.

No grammar, label mapping, candidate filtering or source rewriting. Native
HanLP output is retained; rank suggestions are evidence, not decisions.
"""
from collections.abc import Mapping
from hashlib import sha256
import json
import re
import unicodedata

from .srl import SRL, align

TASKS=("tok","lem","pos","dep","con")
# HanLP uses dep for the UD decoder, despite UDEP in checkpoint name.
# See hanlp/pretrained/mtl.py at upstream 6962907e37dfa467fa6dee164b5b1d0a904b24db.


def serialize(value):
    if hasattr(value,"pformat") and hasattr(value,"leaves"):
        return {"native_tree":value.pformat(margin=1000000),"leaves":list(value.leaves())}
    if isinstance(value,Mapping):
        return {k:serialize(v) for k,v in value.items()}
    if isinstance(value,(tuple,list)):
        return [serialize(v) for v in value]
    if value is None or isinstance(value,(str,int,float,bool)):
        return value
    raise TypeError("Unsupported native value "+str(type(value)))


class Syntax:
    """Reuse an existing HanLP model or initialize the same pinned checkpoint."""
    def __init__(self, *, srl=None):
        self.model=SRL() if srl is None else srl
        self.provenance={**self.model.provenance,"tasks":list(TASKS),
                         "interpretation":"Independent native grammatical observations"}

    def inspect_many(self,texts):
        texts=list(texts)
        if not texts:
            return []
        if any(not isinstance(t,str) or not t.strip() for t in texts):
            raise ValueError("Expected nonempty source strings")
        native=self.model.backend(texts,tasks=list(TASKS))
        keys=list(native)
        selected={}
        for task in TASKS:
            found=[k for k in keys if k==task or k.startswith(task+"/")]
            if len(found)!=1:
                raise ValueError("Unexpected native task names for "+task+": "+repr(keys))
            selected[task]=found[0]
        if any(len(v)!=len(texts) for v in native.values()):
            raise ValueError("Native batch cardinality drift")
        out=[]
        for i,text in enumerate(texts):
            tokens=list(native[selected["tok"]][i])
            spans=align(text,tokens)
            row={k:serialize(v[i]) for k,v in native.items()}
            for task in ("lem","pos","dep"):
                if len(row[selected[task]])!=len(tokens):
                    raise ValueError("Native "+task+" cardinality mismatch")
            tree=row[selected["con"]]
            if not isinstance(tree,dict) or tree.get("leaves")!=tokens:
                raise ValueError("Native constituency/token alignment mismatch")
            out.append({"source_text":text,"source_sha256":sha256(text.encode()).hexdigest(),
                        "provider":self.provenance,"task_keys":selected,
                        "token_spans":spans,"alignment":"exact" if spans is not None else "unmapped_native_tokens",
                        "native_tasks":row})
        return out

    def inspect(self,text):
        return self.inspect_many([text])[0]


_QUOTED=re.compile(r'\s*(\(|\)|"(?:\\.|[^"\\])*")')


def erg_tree(raw):
    """Read ACE's quoted S-expression tree, not a linguistic parser."""
    stack=[]
    root=None
    at=0
    while at<len(raw):
        match=_QUOTED.match(raw,at)
        if not match:
            if not raw[at:].strip():
                break
            raise ValueError("Invalid quoted tree")
        token=match[1]
        at=match.end()
        if token=="(":
            stack.append([])
        elif token==")":
            if not stack:
                raise ValueError("Unbalanced tree")
            node=stack.pop()
            if not node or not isinstance(node[0],str) or any(not isinstance(c,list) for c in node[1:]):
                raise ValueError("Unexpected tree shape")
            if stack:
                stack[-1].append(node)
            elif root is None:
                root=node
            else:
                raise ValueError("Multiple roots")
        else:
            if not stack:
                raise ValueError("Unanchored tree token")
            stack[-1].append(json.loads(token))
    if stack or root is None:
        raise ValueError("Incomplete tree")
    return root


def hanlp_tree(raw):
    from nltk import Tree
    def convert(tree):
        if isinstance(tree,str):
            return [tree]
        return [tree.label(),*(convert(c) for c in tree)]
    return convert(Tree.fromstring(raw))


def content(text):
    """Comparison-only normalization: ignore whitespace and Unicode punctuation.

    Casefold to accommodate ACE's lowercased terminals. Never use normalized
    text as parser input. A content mismatch is an explicit abstention.
    """
    return "".join(c.casefold() for c in text
                   if not c.isspace() and not unicodedata.category(c).startswith("P"))


# Publisher's Penn Treebank escaped bracket tokens. Only representation
# aliases for comparison, no linguistic normalization or source mutation.
_PTB={"-LRB-":"(","-RRB-":")","-LSB-":"[","-RSB-":"]","-LCB-":"{","-RCB-":"}"}


def brackets(tree,source,*,ptb=False):
    pieces=[]
    spans=set()
    labels=set()
    pos=0
    def walk(node):
        nonlocal pos
        if len(node)==1:
            token=_PTB.get(node[0],node[0]) if ptb else node[0]
            chunk=content(token)
            pieces.append(chunk)
            pos+=len(chunk)
            return int(bool(chunk))
        begin=pos
        n=sum(walk(c) for c in node[1:])
        if n>=2 and pos>begin:
            spans.add((begin,pos))
            labels.add((begin,pos,node[0]))
        return n
    walk(tree)
    target=content(source)
    if "".join(pieces)!=target:
        return None
    # Whole-sentence bracket carries no information about internal structure.
    spans.discard((0,len(target)))
    labels={x for x in labels if x[:2]!=(0,len(target))}
    return {"spans":spans,"labels":labels}


def agreement(a,b):
    if not a and not b:
        return 1.0
    return 2*len(a&b)/(len(a)+len(b))


def syntax_agreement(native,observation):
    text=native["source_text"]
    if observation["source_text"]!=text or observation["source_sha256"]!=native["source_sha256"] or sha256(text.encode()).hexdigest()!=native["source_sha256"]:
        raise ValueError("Source identity drift")
    provider=observation["native_tasks"][observation["task_keys"]["con"]]
    reference=brackets(hanlp_tree(provider["native_tree"]),text,ptb=True)
    scores=[]
    for reading in native["results"]:
        candidate=brackets(erg_tree(reading["tree"]),text)
        row={"native_rank":reading["native_rank"],"unlabeled_f1":None,"exact_label_f1":None,
             "status":"unmapped_content" if candidate is None or reference is None else "compared"}
        if row["status"]=="compared":
            row.update(unlabeled_f1=agreement(candidate["spans"],reference["spans"]),
                       exact_label_f1=agreement(candidate["labels"],reference["labels"]),
                       native_brackets=sorted(candidate["spans"]),
                       native_labeled_brackets=sorted(candidate["labels"]))
        scores.append(row)
    # Never choose among partially comparable readings; retain all scores.
    eligible=bool(scores) and all(s["status"]=="compared" for s in scores)
    best=[]
    if eligible:
        maximum=max(s["unlabeled_f1"] for s in scores)
        best=[s["native_rank"] for s in scores if s["unlabeled_f1"]==maximum]
    return {"source_sha256":native["source_sha256"],"scores":scores,
            "reference_brackets":sorted(reference["spans"]) if reference else None,
            "reference_labeled_brackets":sorted(reference["labels"]) if reference else None,
            "best_agreement_ranks":best,
            "suggested_rank":min(best) if best else None,
            "interpretation":"Unlabeled bracket overlap with independent parser; native rank tie-break; not correctness or a production decision."}
