"""Join the labelled methods (hria-sdp-methodlevel-codebert CSVs) to the Joern functions.

A CSV method (filepath, method_name = Class.method, start_line, end_line) matches the Joern
function (output/<project>-<version>/metrics.csv row) with the same filepath and qualname and
  1. the same start line, or else
  2. a Joern line_start inside the CSV method's span (Joern starts after decorators); the
     closest one wins.
About 99% of Django methods match; the rest (mostly properties and redefined names that Joern
does not export) get no graph features.

graph_matrix() returns, for one version, a matrix aligned with the CSV rows: the Joern feature
vector (output/<project>-<version>/features.npy, see src/codegraphs/features.py) plus a last
column `matched` (1/0); unmatched rows are all zero.
"""
from pathlib import Path

import numpy as np
import pandas as pd


def match(csv: pd.DataFrame, joern: pd.DataFrame) -> np.ndarray:
    """Index into `joern` rows for every `csv` row, -1 if none."""
    c = csv[["filepath", "method_name", "start_line", "end_line"]].reset_index(drop=True)
    c["row"] = np.arange(len(c))
    j = joern[["filepath", "qualname", "line_start"]].reset_index(drop=True)
    j["jidx"] = np.arange(len(j))
    m = c.merge(j, left_on=["filepath", "method_name"], right_on=["filepath", "qualname"])
    m = m[(m.line_start >= m.start_line) & (m.line_start <= m.end_line)].copy()
    m["dist"] = m.line_start - m.start_line          # 0 = same start line
    m = m.sort_values(["row", "dist"]).drop_duplicates("row")
    out = np.full(len(c), -1, dtype=np.int64)
    out[m.row.values] = m.jidx.values
    return out


def graph_matrix(csv: pd.DataFrame, output_dir: Path, project: str, version: str) -> np.ndarray:
    d = Path(output_dir) / f"{project}-{version}"
    joern = pd.read_csv(d / "metrics.csv", usecols=["filepath", "qualname", "line_start"])
    feats = np.load(d / "features.npy")
    idx = match(csv, joern)
    X = np.zeros((len(csv), feats.shape[1] + 1), np.float32)
    ok = idx >= 0
    X[ok, :-1] = feats[idx[ok]]
    X[ok, -1] = 1
    return X
