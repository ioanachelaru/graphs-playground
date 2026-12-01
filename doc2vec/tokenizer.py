"""Doc2Vec tokenizer shared by embed_pairwise.py and embedding_analysis/doc2vec_analysis.py.

Same as doc2vec-experiments utils.tokenize_code: identifiers, lowercased, length > 1.
"""
import re
import sys

TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z_0-9]*")


def tokenize_code(code: str) -> list[str]:
    return [sys.intern(t.lower()) for t in TOKEN_RE.findall(code) if len(t) > 1]
