"""Fixed-length feature vector per function, from the Joern graphs (for defect prediction).

For each built version, writes output/<project>-<version>/features.npy: float32, one row per
function in the order of graphs.jsonl.gz / metrics.csv, columns as listed in
output/features_<project>_columns.txt (shared by all versions of the project).

Columns (raw counts; transform, e.g. log1p, when using them):
  metrics.csv     loc, cfg_nodes, cfg_edges, cyclomatic, dfg_edges, n_dfg_vars, n_params,
                  n_calls, n_return, n_if ... n_continue
  graph shape     n_nodes, n_ast_edges, n_cdg_edges, ast_depth (deepest AST path among the
                  exported nodes), cdg_depth (deepest control-dependence nesting),
                  cfg_max_out, cfg_max_in, dfg_max_out (largest fan-out of one definition)
  calls           n_external_calls (CALL nodes that are not operators), n_distinct_callees
  node kinds      kind_<KIND> for every node kind seen in the project
  operators       op_<name> for operators seen >= MIN_OP times in the project, op_other for the rest

Usage
  python -m codegraphs.features --project django            (PYTHONPATH=src)
"""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from codegraphs.graphio import read_jsonl_gz
from codegraphs.projects import get_project

METRIC_COLS = ["loc", "cfg_nodes", "cfg_edges", "cyclomatic", "dfg_edges", "n_dfg_vars", "n_params",
               "n_calls", "n_return", "n_if", "n_while", "n_do", "n_for", "n_switch", "n_try",
               "n_catch", "n_finally", "n_throw", "n_break", "n_continue"]
SHAPE_COLS = ["n_nodes", "n_ast_edges", "n_cdg_edges", "ast_depth", "cdg_depth", "cfg_max_out",
              "cfg_max_in", "dfg_max_out", "n_external_calls", "n_distinct_callees"]
MIN_OP = 100


def op_name(name):
    """'<operator>.assignment' / '<operators>.assignmentOr' -> 'assignment' / 'assignmentOr'."""
    return name.split(">.", 1)[1] if name.startswith("<operator") else None


def depth(edges, n):
    """Longest path (in nodes) from a root, following edges; cycles are cut (each node once per path)."""
    out = defaultdict(list)
    has_in = set()
    for a, b, *_ in edges:
        if a != b:
            out[a].append(b)
            has_in.add(b)
    roots = [i for i in range(n) if i in out and i not in has_in] or list(out)
    best = 0
    for r in roots:
        stack, seen = [(r, 1)], {r}
        while stack:
            node, d = stack.pop()
            best = max(best, d)
            for c in out[node]:
                if c not in seen:
                    seen.add(c)
                    stack.append((c, d + 1))
    return best


def graph_features(g):
    n = len(g["nodes"])
    deg = lambda edges, k: max(Counter(e[k] for e in edges).values(), default=0)
    callees = [x["name"] for x in g["nodes"] if x["kind"] == "CALL" and x.get("name") and not op_name(x["name"])]
    shape = [n, len(g.get("ast_edges", [])), len(g.get("cdg_edges", [])),
             depth(g.get("ast_edges", []), n), depth(g.get("cdg_edges", []), n),
             deg(g["cfg_edges"], 0), deg(g["cfg_edges"], 1), deg(g["dfg_edges"], 0),
             len(callees), len(set(callees))]
    kinds = Counter(x["kind"] for x in g["nodes"])
    ops = Counter(op_name(x["name"]) for x in g["nodes"] if x.get("name") and op_name(x["name"]))
    return shape, kinds, ops


def build(project, output_dir, write_dir=None):
    out = Path(output_dir)
    wout = Path(write_dir) if write_dir else out
    versions = [v for v in project.versions if (out / f"{project.name}-{v}" / "graphs.jsonl.gz").exists()]
    per_version, kind_total, op_total = {}, Counter(), Counter()
    for v in versions:
        d = out / f"{project.name}-{v}"
        rows = [graph_features(g) for g in read_jsonl_gz(d / "graphs.jsonl.gz")]
        for _, k, o in rows:
            kind_total.update(k)
            op_total.update(o)
        per_version[v] = rows
    kinds = sorted(kind_total)
    ops = sorted(o for o, c in op_total.items() if c >= MIN_OP)
    columns = METRIC_COLS + SHAPE_COLS + [f"kind_{k}" for k in kinds] + [f"op_{o}" for o in ops] + ["op_other"]
    wout.mkdir(parents=True, exist_ok=True)
    (wout / f"features_{project.name}_columns.txt").write_text("\n".join(columns) + "\n", encoding="utf8")
    import csv
    for v, rows in per_version.items():
        d = out / f"{project.name}-{v}"
        with open(d / "metrics.csv", newline="", encoding="utf8") as fh:
            metrics = list(csv.DictReader(fh))
        assert len(metrics) == len(rows), f"{v}: metrics.csv and graphs.jsonl.gz differ in length"
        X = np.zeros((len(rows), len(columns)), np.float32)
        for i, (m, (shape, k, o)) in enumerate(zip(metrics, rows)):
            other = sum(c for name, c in o.items() if name not in ops)
            X[i] = ([float(m[c]) for c in METRIC_COLS] + shape + [k.get(x, 0) for x in kinds]
                    + [o.get(x, 0) for x in ops] + [other])
        w = wout / f"{project.name}-{v}"
        w.mkdir(parents=True, exist_ok=True)
        np.save(w / "features.npy", X)
        print(f"[done] {w / 'features.npy'} {X.shape}", flush=True)
    return columns


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", default="django")
    ap.add_argument("--output-dir", default=str(Path(__file__).resolve().parents[2] / "output"))
    ap.add_argument("--write-dir", help="where to write (default: --output-dir)")
    args = ap.parse_args()
    build(get_project(args.project), args.output_dir, args.write_dir)


if __name__ == "__main__":
    main()
