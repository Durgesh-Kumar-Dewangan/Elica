"""Deterministic engines: graph, drift, impact. No LLM involved."""
import networkx as nx
EXPECTED = {"db_host", "log_level", "replicas"}            # env-specific, not errors
SECURITY = {"auth_enabled", "tls_enabled", "mfa_required"}
ACTIONS = {"SECURITY_DIFF": "Treat as incident: restore the secure value or document an approved exception.",
           "MISSING_KEY": "Add the missing key to the target environment or confirm it was removed on purpose.",
           "EXTRA_KEY": "Confirm the extra key is intended and add it to the baseline.",
           "TYPE_MISMATCH": "Fix the value type; consumers may mis-parse it.",
           "LARGE_NUMERIC_CHANGE": "Review change ticket; validate with load/failure tests.",
           "VERSION_MISMATCH": "Align component versions or record the planned rollout.",
           "VALUE_DIFF": "Confirm the difference is intended."}

def build_graph(comps, edges):
    """Edge a->b means 'a depends on b'. TRIGGERS(src,dst) => dst depends on src."""
    g = nx.DiGraph()
    for c in comps:
        g.add_node(c.id, name=c.name, kind=c.kind, crit=c.criticality or 1, process=c.process or "")
    for e in edges:
        a, b = (e.dst, e.src) if e.rel == "TRIGGERS" else (e.src, e.dst)
        g.add_edge(a, b, rel=e.rel)
    return g

def dependents(g, cid):
    """{component: distance} of everything that (transitively) depends on cid."""
    if cid not in g: return {}
    d = nx.single_source_shortest_path_length(g.reverse(copy=False), cid); d.pop(cid, None); return d

def dependencies(g, cid):
    if cid not in g: return {}
    d = nx.single_source_shortest_path_length(g, cid); d.pop(cid, None); return d

def cycles(g): return [c for c in nx.simple_cycles(g)]

def impact(g, cid):
    d = dependents(g, cid)
    n = g.nodes
    score = n[cid]["crit"] + sum(n[x]["crit"] / k for x, k in d.items())   # crit weighted by 1/distance
    return {"label": "potential impact (no runtime evidence)", "score": round(score, 1),
            "direct": sorted(x for x, k in d.items() if k == 1), "downstream": sorted(x for x, k in d.items() if k > 1),
            "critical": sorted(x for x in d if n[x]["crit"] >= 4),
            "processes": sorted({n[x]["process"] for x in [cid, *d] if n[x]["process"]}),
            "why": [f"{x} depends on {cid} via {k} hop(s)" for x, k in sorted(d.items())]}

def compare(base, tgt, expected=None, security=None):
    expected = EXPECTED if expected is None else expected; security = SECURITY if security is None else security
    out = []
    for k in sorted(set(base) | set(tgt)):
        e, a = base.get(k), tgt.get(k)
        if e == a or k in expected: continue
        if k not in tgt: sev, rule = "high", "MISSING_KEY"
        elif k not in base: sev, rule = "low", "EXTRA_KEY"
        elif k == "__version__": sev, rule = "medium", "VERSION_MISMATCH"
        elif type(e) is not type(a): sev, rule = "medium", "TYPE_MISMATCH"
        elif k in security: sev, rule = "critical", "SECURITY_DIFF"
        elif isinstance(e, (int, float)) and not isinstance(e, bool) and e and abs(a - e) / abs(e) >= .5:
            sev, rule = "high", "LARGE_NUMERIC_CHANGE"
        else: sev, rule = "medium", "VALUE_DIFF"
        out.append({"key": k, "expected": e, "actual": a, "severity": sev, "rule": rule, "action": ACTIONS[rule]})
    return out
