#!/usr/bin/env python3
"""Compare deux modèles question par question, à partir du JSON d'exporter.py.

Usage : comparer.py <resultats.json> <modèle A> <modèle B>
"""

import json
import math
import sys
from pathlib import Path


def comparer(a, b):
    """a, b : {question: 0 ou 1}. Écart B - A et marge à 95 % en points, test de McNemar exact."""
    if set(a) != set(b):
        raise ValueError("les deux modèles n'ont pas répondu aux mêmes questions")
    n = len(a)
    perdues = sum(a[q] > b[q] for q in a)
    gagnees = sum(a[q] < b[q] for q in a)
    m = perdues + gagnees
    ecart = (gagnees - perdues) / n
    marge = 1.96 * math.sqrt((m / n - ecart**2) / n)
    p = min(1.0, 2 * sum(math.comb(m, k) for k in range(min(perdues, gagnees) + 1)) / 2**m)
    return {
        "n": n, "a": sum(a.values()) / n * 100, "b": sum(b.values()) / n * 100,
        "ecart": ecart * 100, "marge": marge * 100, "a_seul": perdues, "b_seul": gagnees, "p": p,
    }


if __name__ == "__main__":
    modeles = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["modeles"]
    ma, mb = sys.argv[2:4]
    for epreuve, d in modeles[ma].items():
        r = comparer(d["reussies"], modeles[mb][epreuve]["reussies"])
        print(f"{epreuve} : n={r['n']}, {ma} {r['a']:.1f} %, {mb} {r['b']:.1f} %, "
              f"écart {r['ecart']:+.1f} ± {r['marge']:.1f} points, "
              f"réussies par un seul {r['a_seul']} / {r['b_seul']}, p={r['p']:.2f}")
