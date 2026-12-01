"""Source-anchored grammar graph projected from existing native HanLP tasks.

No grammar rules, label translations, inferred roles or native MRS edits.
Retain the independent token, dependency and constituency analyses in a
directly traversable representation. Technical completeness is not correctness.
"""
from hashlib import sha256
from .srl import align


def project_grammar(observation):
    from nltk import Tree
    text=observation["source_text"]
    digest=sha256(text.encode()).hexdigest()
    if digest!=observation["source_sha256"]:
        raise ValueError("Source hash mismatch")
    native=observation["native_tasks"]
    keys=observation["task_keys"]
    words=native[keys["tok"]]
    lemmas=native[keys["lem"]]
    pos=native[keys["pos"]]
    deps=native[keys["dep"]]
    spans=align(text,words)
    if spans is None or spans!=observation["token_spans"]:
        return {"status":"unmapped_source","source_sha256":digest,
                "provider":observation["provider"]}
    n=len(words)
    if not n or any(len(x)!=n for x in (lemmas,pos,deps)):
        raise ValueError("Token annotation cardinality mismatch")
    tokens=[]
    roots=[]
    for i,(word,span,lemma,tag,dep) in enumerate(zip(words,spans,lemmas,pos,deps,strict=True),1):
        head,relation=dep
        if type(head)!=int or not 0<=head<=n or head==i or not isinstance(relation,str) or not relation:
            raise ValueError("Invalid native dependency")
        if head==0: roots.append(i)
        tokens.append({"id":i,"source_span":span,"text":word,"lemma":lemma,"pos":tag,
                       "head":head or None,"relation":relation})
    if len(roots)!=1: raise ValueError("Expected exactly one native dependency root")
    # Structural check only. Do not guess missing heads or repair provider predictions.
    for t in tokens:
        seen=set()
        head=t["id"]
        while head is not None:
            if head in seen: raise ValueError("Native dependency cycle")
            seen.add(head)
            head=tokens[head-1]["head"]
    tree_data=native[keys["con"]]
    tree=Tree.fromstring(tree_data["native_tree"])
    if list(tree.leaves())!=words or tree_data["leaves"]!=words:
        raise ValueError("Constituency token alignment mismatch")
    nodes=[]
    cursor=0
    def visit(node,parent=None):
        nonlocal cursor
        idx=len(nodes)
        start=cursor
        row={"id":idx,"parent":parent,"label":node.label(),"children":[]}
        nodes.append(row)
        for child in node:
            if isinstance(child,Tree):
                row["children"].append({"constituent":visit(child,idx)})
            else:
                if cursor>=n or child!=words[cursor]: raise ValueError("Native leaf mismatch")
                cursor+=1
                row["children"].append({"token":cursor})
        if start==cursor: raise ValueError("Empty native constituent")
        row["token_span"]=[start+1,cursor+1]
        row["source_span"]=[spans[start][0],spans[cursor-1][1]]
        return idx
    visit(tree)
    if cursor!=n: raise ValueError("Incomplete constituent projection")
    return {"status":"projected","source_sha256":digest,"provider":observation["provider"],
            "token_id_convention":"1-based; null head is native root",
            "constituent_token_span_convention":"1-based half-open",
            "root_token":roots[0],"tokens":tokens,"constituents":nodes,
            "interpretation":"Independent native HanLP grammatical structure; not a certified analysis or replacement native ERG MRS."}
