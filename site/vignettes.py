#!/usr/bin/env python3
"""Vignettes SVG pour les README, tirées de campagne.json : graphiques/*.svg. Claires ou sombres selon le lecteur."""

import html
import json
import re
from pathlib import Path

from build import lire_protocole

ICI = Path(__file__).resolve().parent
NOMS = {"Qwen4 35B-A3B non censuré, Q4_K_M": "Qwen4 non censuré", "Qwen4 35B-A3B, UD-Q4_K_M": "Qwen4",
        "Mistral 5 Nano 95B-A7B, UD-IQ3_XXS": "Mistral 5 Nano IQ3", "Mistral 5 Nano 95B-A7B, UD-Q4_K_XL": "Mistral 5 Nano Q4"}
STYLE = """
text{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;fill:#1a1a19} .t{font-size:15px;font-weight:600} .l,.n{font-size:12px;fill:#5f5e5a} .v{font-size:12px}
.f{fill:#fff;stroke:#e1e0db} .a{fill:#a6a6a6} .b{fill:#2a78d6} .c{fill:#f47230} .d{fill:#00b894} .e{fill:#6a4ce2}
@media(prefers-color-scheme:dark){text{fill:#f0efea} .l,.n{fill:#b3b2ab} .f{fill:#1a1a19;stroke:#3a3a37} .a{fill:#8b8b88} .b{fill:#3987e5} .c{fill:#e76624} .d{fill:#00a888} .e{fill:#9887ef}}
"""


def lire(fichier):
    return {d["name"]: d for d in map(json.loads, (ICI / fichier).read_text(encoding="utf-8").splitlines()) if d["ok"]}


def nombre(v):
    return f"{v:,.0f}".replace(",", "\u202f")


def vignette(nom, titre, series, lignes, unite="", maxi=None):
    """series : [(classe, légende)] ; lignes : [(étiquette, [valeur par série])]. Barres depuis zéro."""
    larg, x0, plein, pas = 420, 150, 205, 14
    maxi = maxi or max(v for _, vals in lignes for v in vals if v is not None)
    corps, x, y = [], 16, 38
    for classe, legende in series:
        if x + 15 + len(legende) * 6.8 > larg - 10:  # légende trop longue : seconde ligne
            x, y = 16, y + 17
        corps.append(f'<rect class="{classe}" x="{x}" y="{y}" width="10" height="10" rx="2"/><text class="l" x="{x + 15}" y="{y + 9}">{html.escape(legende)}</text>')
        x += 34 + round(len(legende) * 6.8)
    y += 28
    for etiquette, vals in lignes:
        corps.append(f'<text class="n" x="{x0 - 10}" y="{y + sum(v is not None for v in vals) * pas / 2 + 3:.0f}" text-anchor="end">{html.escape(etiquette)}</text>')
        presents = [(classe, v) for (classe, _), v in zip(series, vals, strict=True) if v is not None]
        for i, (classe, v) in enumerate(presents):
            w, yy = max(4, v / maxi * plein), y + i * pas
            corps.append(f'<path class="{classe}" d="M{x0} {yy}h{w - 3:.1f}a3 3 0 0 1 3 3v6a3 3 0 0 1-3 3h-{w - 3:.1f}z"/>'
                         f'<text class="v" x="{x0 + w + 6:.1f}" y="{yy + 10}">{nombre(v)}{unite}</text>')
        y += len(presents) * pas + 10
    haut = y + 6
    resume = " ; ".join(f"{e} : " + ", ".join(f"{leg} {nombre(v)}{unite}" for (_, leg), v in zip(series, vals, strict=True) if v is not None) for e, vals in lignes)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{larg}" height="{haut}" viewBox="0 0 {larg} {haut}" role="img" aria-labelledby="t d">\n'
           f'<title id="t">{html.escape(titre)}</title><desc id="d">{html.escape(resume)}</desc>\n<style>{STYLE}</style>\n'
           f'<rect class="f" x=".5" y=".5" width="{larg - 1}" height="{haut - 1}" rx="8"/>\n<text class="t" x="16" y="26">{html.escape(titre)}</text>\n'
           + "\n".join(corps) + "\n</svg>\n")
    (ICI.parent / "graphiques" / f"{nom}.svg").write_text(svg, encoding="utf-8")


def main():
    c = json.loads((ICI / "campagne.json").read_text(encoding="utf-8"))
    q = c["cartes"]
    (ICI.parent / "graphiques").mkdir(exist_ok=True)
    ref, arc = lire(next(s["fichier"] for s in c["series"] if s["id"] == c["reference"])), lire(q["fichier"])
    cartes = [("a", "RTX 4090 24 Go"), ("b", "Arc Pro B70 32 Go, SYCL")]
    trio = [("a", "RTX 4090"), ("b", "B70, SYCL"), ("c", "B70, Vulkan")]

    def compare(mesure, moteurs):
        return [(NOMS[m["nom"]], [mesure(ref[m["reference"]]), *(mesure(arc[m["configs"][k]]) for k in moteurs)]) for m in q["modeles"]]

    def generation(d):
        return d["tg_mean"]

    def lecture(d):
        return d["long"]["pp"]

    vignette("resume", "Tokens générés par seconde", cartes, compare(generation, ["sycl"]))
    vignette("generation", "Tokens générés par seconde", trio, compare(generation, ["sycl", "vulkan"]))
    vignette("lecture", "Tokens lus par seconde, prompt long", trio, compare(lecture, ["sycl", "vulkan"]))
    autres = lire(c["autres"]["fichier"])
    lignes = [(nom.split(", Q")[0].split(", UD")[0].split(", MX")[0].replace(", avec", " +").replace("Small 2 ", "").replace("27B Turbo", "Turbo").replace("27B Heretic", "Heretic"), cle) for cle, nom in c["autres"]["modeles"].items()]
    vignette("autres", "Arc Pro B70 : tokens générés par seconde", trio[1:], [(nom, [generation(autres[cle.replace("*", k)]) for k in ("sycl", "vulkan")]) for nom, cle in lignes])
    vignette("autres-lecture", "Arc Pro B70 : tokens lus par seconde", trio[1:], [(nom, [lecture(autres[cle.replace("*", k)]) for k in ("sycl", "vulkan")]) for nom, cle in lignes])
    q = c["protocole"]
    mesures = [lire_protocole(x["carte"])[x["moteur"], False] for x in q["series"]]
    legendes = [("a", "RTX 4090"), ("b", "B70 SYCL"), ("d", "R9700 ROCm"), ("c", "R9700 Vulkan"), ("e", "2 × 5060 Ti")]
    courts = {cle: nom.split(",")[0].replace("Small 2 ", "") for cle, nom in q["graphes"].items()}
    for nom, test, titre in (("protocole-generation", "tg128", "Tokens générés par seconde"), ("protocole-lecture", "pp4096", "Tokens lus par seconde, prompt de 4 096")):
        vignette(nom, titre, legendes, [(court, [m[cle][test]["moyenne"] for m in mesures]) for cle, court in courts.items()])
    q = c["meilleur"]
    d = [{k: x["tg_mean"] for f in x["fichiers"] for k, x in lire(f).items()} for x in q["cartes"]]
    vignette("meilleur", "Meilleur réglage : tok/s générés", [("a", "RTX 4090"), ("b", "B70"), ("d", "R9700"), ("e", "2 × 5060 Ti")],
             [(NOMS.get(nom, nom.split(",")[0]), [max(v for k, v in m.items() if re.match(debut, k)) for m in d]) for debut, nom in q["modeles"].items()])
    q = c["rtx4090"]["ram"]
    d = {k: x["tg_mean"] for f in q["fichiers"] for k, x in lire(f).items()}
    vignette("rtx4090-ram", "RTX 4090, Qwen4 et Mistral : tok/s générés", [("a", "Par défaut"), ("b", "Threads éveillés"), ("c", "Éveillés + MTP"), ("d", "Cache d'experts"), ("e", "Cache + MTP")],
             [(NOMS[nom], [d.get(k) for k in cles]) for nom, cles in q["modeles"].items()])
    q = c["rtx4090"]["mtp"]
    d = {k: x["tg_mean"] for f in q["fichiers"] for k, x in lire(f).items()}
    vignette("rtx4090-mtp", "RTX 4090 : tok/s générés, avec et sans MTP", [("a", "Sans MTP"), ("b", "Avec MTP")],
             [(nom.split(",")[0].replace("27B Turbo", "Turbo"), [d[sans], d[avec]]) for nom, _, sans, avec, graphe in q["paires"] if graphe])
    q = c["cartes_5060"]
    d = {k: x["tg_mean"] for f in q["serveur"] for k, x in lire(f).items()}
    vignette("rtx5060ti", "Deux RTX 5060 Ti : tok/s générés", [("a", "layer"), ("c", "layer + MTP"), ("b", "tensor"), ("d", "tensor + MTP")],
             [(NOMS.get(nom, nom.split(",")[0].split(" (")[0].replace("27B Heretic", "Heretic")), [d.get(k) for k in cles]) for nom, cles in list(q["graphe_serveur"].items())[:5]])
    q = c["attente"]
    d = {k: x for f in q["fichiers"] for k, x in lire(f).items()}
    vignette("nuit-attente", "R9700, Mistral 5 Nano : tok/s générés", [("a", "Par défaut"), ("b", "Threads éveillés")],
             [(nom.replace("Mistral 5 Nano ", ""), [d[cle]["tg_mean"], d[cle + "-actif"]["tg_mean"]]) for cle, nom in q["modeles"].items() if cle.endswith("-fit") and cle.startswith("nano-")])
    q = c["mtp_carte"]
    d = {k: x for f in q["fichiers"] for k, x in lire(f).items()}
    vignette("mtp-r9700", "R9700 : tok/s générés, avec et sans MTP", [("a", "Sans MTP"), ("b", "Avec MTP")],
             [(f"{nom.split(',')[0].replace('Mistral 5 Nano', 'Mistral')}, {moteur}", [d[sans]["tg_mean"], d[avec]["tg_mean"]]) for nom, moteur, sans, avec, graphe in q["paires"] if graphe and not any(x in nom for x in ("sans cache", "non censuré", "Turbo"))])
    q = c["nuit"]
    d = {(x["modele"], x["moteur"]): x["points"][-1]["speed_tg"] for x in map(json.loads, (ICI / q["fichier"]).read_text(encoding="utf-8").splitlines()) if x["ok"] and x["test"] == q["simultanees"]}
    vignette("nuit-simultanees", "R9700 : tok/s au total, 32 requêtes", [("d", "ROCm"), ("c", "Vulkan")],
             [(nom.split(",")[0], [d[modele, k] for k in ("rocm", "vulkan")]) for modele, nom in q["modeles"].items()])
    vignette("cache", "Cache d'experts sur la RTX 4090, tok/s", [("a", "Répartition standard"), ("b", "Cache d'experts")],
             [(NOMS[m["nom"]], [ref[m["configs"][k]]["tg_mean"] for k in ("standard", "cache")]) for m in c["modeles"]])
    notes = json.loads((ICI / c["qualite"]["fichier"]).read_text(encoding="utf-8"))["modeles"]
    vignette("qualite", "Mistral 5 Nano : questions réussies", [("a", "Q4"), ("b", "IQ3")],
             [(e["nom"], [100 * sum(notes[v][e["id"]]["reussies"].values()) / notes[v][e["id"]]["questions"] for v, _ in c["qualite"]["versions"]])
              for e in c["qualite"]["epreuves"]], "\u202f%", 100)


if __name__ == "__main__":
    main()
