"""Replay real provider observations without a model or paid calls."""
import argparse
from collections import Counter
import json
from pathlib import Path
from seman_parser.grammar_graph import project_grammar
from scripts.novel_openrouter import read,encode

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--syntax",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    rows=read(a.syntax/"syntax.jsonl")
    if set(rows)!={f"Q3-{i}" for i in range(1,1001)}: raise ValueError("Corpus drift")
    a.out.mkdir(parents=True,exist_ok=True)
    counts=Counter()
    with (a.out/"grammar_graphs.jsonl").open("w") as f:
        for cid,row in rows.items():
            obs=row["observation"]
            try:
                graph=project_grammar(obs)
            except ValueError as exc:
                graph={"status":"invalid_provider_structure","source_sha256":obs["source_sha256"],"error":str(exc)}
            counts[graph["status"]]+=1
            counts["tokens"]+=len(graph.get("tokens",[]))
            counts["constituents"]+=len(graph.get("constituents",[]))
            f.write(encode({"case_id":cid,"graph":graph})+"\n")
    summary={"cases":len(rows),"counts":dict(counts),"interpretation":"Structural projection only, not grammatical accuracy."}
    (a.out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps(summary,indent=2))
if __name__=="__main__":main()
