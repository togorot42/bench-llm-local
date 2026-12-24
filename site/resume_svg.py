#!/usr/bin/env python3
"""Vignette graphiques/resume.svg : génération des deux cartes, tirée de campagne.json. Claire ou sombre selon le lecteur."""

import html
import json
from pathlib import Path

ICI = Path(__file__).resolve().parent
NOMS = {"Qwen4 35B-A3B non censuré, Q4_K_M": "Qwen4 non censuré", "Qwen4 35B-A3B, UD-Q4_K_M": "Qwen4",
        "Mistral 5 Nano 95B-A7B, UD-IQ3_XXS": "Mistral 5 Nano IQ3", "Mistral 5 Nano 95B-A7B, UD-Q4_K_XL": "Mistral 5 Nano Q4"}


def lire(fichier):
    return {d["name"]: d for d in map(json.loads, (ICI / fichier).read_text(encoding="utf-8").splitlines()) if d["ok"]}


def main():
    c = json.loads((ICI / "campagne.json").read_text(encoding="utf-8"))
    q = c["cartes"]
    ref, autre = lire(next(s["fichier"] for s in c["series"] if s["id"] == c["reference"])), lire(q["fichier"])
    larg, x0, plein = 420, 150, 215
    lignes, y = [], 66
    maxi = max(ref[m["reference"]]["tg_mean"] for m in q["modeles"])
    for m in q["modeles"]:
        lignes.append(f'<text class="n" x="{x0 - 10}" y="{y + 17}" text-anchor="end">{html.escape(NOMS[m["nom"]])}</text>')
        for i, (classe, v) in enumerate((("a", ref[m["reference"]]["tg_mean"]), ("b", autre[m["configs"]["sycl"]]["tg_mean"]))):
            w, yy = v / maxi * plein, y + i * 14
            lignes.append(f'<path class="{classe}" d="M{x0} {yy}h{w - 3:.1f}a3 3 0 0 1 3 3v6a3 3 0 0 1-3 3h-{w - 3:.1f}z"/>'
                          f'<text class="v" x="{x0 + w + 6:.1f}" y="{yy + 10}">{v:.0f}</text>')
        y += 38
    haut = y + 8
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{larg}" height="{haut}" viewBox="0 0 {larg} {haut}" role="img" aria-labelledby="t">
<title id="t">Tokens générés par seconde : RTX 4090 et Arc Pro B70, quatre modèles</title>
<style>
text{{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;fill:#1a1a19}} .t{{font-size:15px;font-weight:600}} .l,.n{{font-size:12px;fill:#5f5e5a}} .v{{font-size:12px}}
.f{{fill:#fff;stroke:#e1e0db}} .a{{fill:#a6a6a6}} .b{{fill:#2a78d6}}
@media(prefers-color-scheme:dark){{text{{fill:#f0efea}} .l,.n{{fill:#b3b2ab}} .f{{fill:#1a1a19;stroke:#3a3a37}} .a{{fill:#8b8b88}} .b{{fill:#3987e5}}}}
</style>
<rect class="f" x=".5" y=".5" width="{larg - 1}" height="{haut - 1}" rx="8"/>
<text class="t" x="16" y="26">Tokens générés par seconde</text>
<rect class="a" x="16" y="38" width="10" height="10" rx="2"/><text class="l" x="31" y="47">RTX 4090 24 Go</text>
<rect class="b" x="135" y="38" width="10" height="10" rx="2"/><text class="l" x="150" y="47">Arc Pro B70 32 Go, SYCL</text>
{"".join(lignes)}
</svg>
'''
    sortie = ICI.parent / "graphiques/resume.svg"
    sortie.parent.mkdir(exist_ok=True)
    sortie.write_text(svg, encoding="utf-8")
    print(sortie)


if __name__ == "__main__":
    main()
