"""Lossless native MRS observations, separated by native reading.

No linguistic role assignment, new parse, rank selection or MRS mutation.
"""
from collections import defaultdict
from hashlib import sha256


def mrs_graph(mrs, source_length):
    """Retain native EP order, labels, arguments, links and constraints."""
    nodes = []
    for i, ep in enumerate(mrs.rels):
        span = [ep.cfrom, ep.cto]
        nodes.append({"id": i, "predicate": ep.predicate, "label": ep.label,
                      "span": span, "span_status": "anchored" if 0 <= span[0] < span[1] <= source_length else "unanchored",
                      "intrinsic_variable": ep.iv, "args": dict(ep.args)})
    hcons = [{"hi": h.hi, "relation": h.relation, "lo": h.lo} for h in mrs.hcons]
    icons = [{"left": i.left, "relation": i.relation, "right": i.right} for i in mrs.icons]
    return {"top": mrs.top, "index": mrs.index, "variables": {k:dict(v) for k,v in mrs.variables.items()},
            "eps": nodes, "hcons": hcons, "icons": icons}


def native_graphs(analysis):
    """Inspect one existing native response without modifying it."""
    from delphin.codecs import simplemrs
    text = analysis["source_text"]
    if sha256(text.encode()).hexdigest() != analysis["source_sha256"]:
        raise ValueError("Native source digest mismatch")
    readings = []
    for result in analysis["results"]:
        row = {"native_rank": result["native_rank"], "quality_flags": list(result["quality_flags"]),
               "graph": None}
        raw = result.get("mrs")
        if raw:
            row["mrs_sha256"] = sha256(raw.encode()).hexdigest()
            try:
                decoded = simplemrs.decode(raw)
            except Exception as exc:
                row.update(status="decode_error", error=repr(exc))
            else:
                row.update(status="decoded", graph=mrs_graph(decoded, len(text)))
        else:
            row["status"] = "missing_mrs"
        readings.append(row)
    return {"source_text": text, "source_sha256": analysis["source_sha256"],
            "native_status": analysis["status"], "readings": readings,
            "interpretation": "Independent native readings; no role equivalence or reranking."}


def native_edges(graph):
    """Typed links derived only by exact native variable/label identity.

    Scope endpoints are constraints, not assertions that an argument fills a role.
    Preserve every possible endpoint, including shared labels and variables.
    """
    ivs, labels, constraints = defaultdict(list), defaultdict(list), defaultdict(list)
    for ep in graph["eps"]:
        if ep["intrinsic_variable"] is not None:
            ivs[ep["intrinsic_variable"]].append(ep["id"])
        labels[ep["label"]].append(ep["id"])
    for h in graph["hcons"]:
        constraints[h["hi"]].append(h)
    edges = []
    for ep in graph["eps"]:
        for name, value in ep["args"].items():
            if name in ("ARG0", "CARG"):
                continue
            for kind, endpoints in (("variable", ivs.get(value, [])), ("label", labels.get(value, []))):
                for endpoint in endpoints:
                    if endpoint != ep["id"]:
                        edges.append({"from": ep["id"], "to": endpoint, "kind": kind,
                                      "argument": name, "value": value})
            for h in constraints.get(value, []):
                for endpoint in labels.get(h["lo"], []):
                    if endpoint != ep["id"]:
                        edges.append({"from": ep["id"], "to": endpoint, "kind": "hcons",
                                      "argument": name, "value": value, "constraint": dict(h)})
    return edges


def native_paths(graph, max_edges=2):
    """Enumerate directed simple paths of one or two typed edges, no cycles.

    Two-edge paths are structural reachability only, not inferred semantic roles.
    """
    if max_edges not in (1, 2):
        raise ValueError("Supported structural observation depths: 1 or 2")
    edges = native_edges(graph)
    outgoing = defaultdict(list)
    for edge in edges:
        outgoing[edge["from"]].append(edge)
    for edge in edges:
        yield [edge]
        if max_edges == 2:
            for next_edge in outgoing[edge["to"]]:
                if next_edge["to"] != edge["from"]:
                    yield [edge, next_edge]
