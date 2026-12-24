#!/usr/bin/env python3
"""Compares two models question by question, from the JSON written by export.py.

Usage: compare.py <results.json> <model A> <model B>
"""

import json
import math
import sys
from pathlib import Path


def compare(a, b):
    """a, b: {question: 0 or 1}. Difference B - A and 95% margin in points, exact McNemar test."""
    if set(a) != set(b):
        raise ValueError("the two models did not answer the same questions")
    n = len(a)
    lost = sum(a[q] > b[q] for q in a)
    won = sum(a[q] < b[q] for q in a)
    m = lost + won
    delta = (won - lost) / n
    margin = 1.96 * math.sqrt((m / n - delta**2) / n)
    p = min(1.0, 2 * sum(math.comb(m, k) for k in range(min(lost, won) + 1)) / 2**m)
    return {
        "n": n, "a": sum(a.values()) / n * 100, "b": sum(b.values()) / n * 100,
        "delta": delta * 100, "margin": margin * 100, "a_only": lost, "b_only": won, "p": p,
    }


if __name__ == "__main__":
    models = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["models"]
    ma, mb = sys.argv[2:4]
    for test, d in models[ma].items():
        r = compare(d["passed"], models[mb][test]["passed"])
        print(f"{test}: n={r['n']}, {ma} {r['a']:.1f}%, {mb} {r['b']:.1f}%, "
              f"difference {r['delta']:+.1f} ± {r['margin']:.1f} points, "
              f"passed by one only {r['a_only']} / {r['b_only']}, p={r['p']:.2f}")
