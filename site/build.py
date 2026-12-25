#!/usr/bin/env python3
"""Génère le site des bancs de mesure (index.html, autonome) à partir des résultats bruts.

Lit   : campagne.json (textes, séries, réglages), les fichiers .jsonl de bench-spec.sh et le .json de qualite/.
Écrit : index.html, un seul fichier sans dépendance externe.

Usage : python3 build.py [--sortie chemin/index.html]
"""

import argparse
import csv
import html
import json
import re
import statistics
import sys
from pathlib import Path

ICI = Path(__file__).resolve().parent
MOTEURS = {"cuda": "CUDA", "rocm": "ROCm", "sycl": "SYCL", "vulkan": "Vulkan"}
sys.path.insert(0, str(ICI.parent / "qualite"))
from comparer import comparer


def lire_jsonl(chemin):
    lignes = (ICI / chemin).read_text(encoding="utf-8").splitlines()
    return {d["name"]: d for d in map(json.loads, filter(None, lignes)) if d.get("ok")}


def e(texte):
    """Échappe le HTML ; « % » et « : » restent collés au mot qui précède."""
    return html.escape(re.sub(r" (?=[%:;])", "\u00a0", str(texte)), quote=True)


def nombre(x, dec=0):
    """1234.5 -> « 1 235 » (espace fine insécable, virgule décimale)."""
    return f"{x:,.{dec}f}".replace(",", "\u202f").replace(".", ",").replace("-", "\u2212")


def pourcent(x, dec=0):
    x = round(x, dec) or 0  # ni « +0 % » ni « -0 % »
    return ("+" if x > 0 else "") + nombre(x, dec) + "\u00a0%"


def amplitude(d):
    v = [s["tg"] for s in d["short"]]
    return min(v), max(v)


def bulle(titre, lignes):
    """Attribut data-bulle : la valeur d'abord, le libellé ensuite (rendu par textContent)."""
    return e(json.dumps({"titre": titre, "lignes": lignes}, ensure_ascii=False))


def libelle_html(nom):
    """« Modèle, quantification » : la quantification passe sur une seconde ligne, plus discrète."""
    modele, _, reste = nom.partition(", ")
    return e(modele) + (f'<span class="sec">{e(reste)}</span>' if reste else "")


def barres(groupes, series, unite, dec=0):
    """Barres horizontales groupées. groupes : [(libellé, {série: (valeur, détails)})]."""
    maxi = max(v for _, vals in groupes for v, _ in vals.values())
    out = ['<div class="barres">']
    for libelle, vals in groupes:
        out.append(f'<div class="rang"><div class="nom">{libelle_html(libelle)}</div><div class="pistes">')
        for cle, nom, classe in series:
            if cle not in vals:
                continue
            v, details = vals[cle]
            info = bulle(f"{libelle} — {nom}", [[f"{nombre(v, dec)} {unite}", "mesure"]] + details)
            out.append(
                f'<div class="piste" tabindex="0" data-bulle="{info}">'
                f'<span class="barre {classe}" style="width:{v / maxi * 84:.2f}%"></span>'
                f'<span class="val">{nombre(v, dec)}</span></div>'
            )
        out.append("</div></div>")
    out.append("</div>")
    if len(series) > 1:
        out.insert(0, '<div class="legende">' + "".join(
            f'<span><i class="{c}"></i>{e(n)}</span>' for _, n, c in series) + "</div>")
    return "".join(out)


def ecarts(lignes):
    """Barres d'écart en % autour de zéro. lignes : [(libellé, pourcentage, détails)]."""
    bas = min(0, min(p for _, p, _ in lignes))
    haut = max(0, max(p for _, p, _ in lignes))
    etendue = (haut - bas) or 1
    # marges réservées aux valeurs écrites au bout des barres
    gauche, droite = (14 if bas < 0 else 0), 14
    ech = (100 - gauche - droite) / etendue
    zero = gauche - bas * ech
    out = ['<div class="barres ecarts">']
    for libelle, p, details in lignes:
        l = abs(p) * ech
        debut = zero if p >= 0 else zero - l
        sens = "pos" if p >= 0 else "neg"
        pos = f"left:calc({zero + l:.2f}% + 6px)" if p >= 0 else f"right:calc({100 - zero + l:.2f}% + 6px)"
        out.append(
            f'<div class="rang"><div class="nom">{libelle_html(libelle)}</div><div class="pistes">'
            f'<div class="piste ecart" tabindex="0" data-bulle="{bulle(libelle, [[pourcent(p, 1), "écart"]] + details)}">'
            f'<span class="zero" style="left:{zero:.2f}%"></span>'
            f'<span class="barre {sens}" style="left:{debut:.2f}%;width:{l:.2f}%"></span>'
            f'<span class="val" style="{pos}">{pourcent(p, 1)}</span></div></div></div>'
        )
    out.append("</div>")
    return "".join(out)


def tableau(entetes, lignes, num_des=1):
    t = "".join(f'<th{" class=n" if i >= num_des else ""}>{e(h)}</th>' for i, h in enumerate(entetes))
    c = "".join("<tr>" + "".join(
        f'<td{" class=n" if i >= num_des else ""}>{e(v)}</td>' for i, v in enumerate(l)) + "</tr>" for l in lignes)
    return f'<div class="defile"><table><thead><tr>{t}</tr></thead><tbody>{c}</tbody></table></div>'


def points(x):
    return ("+" if x > 0 else "") + nombre(x, 1)


def qualite(q):
    """Réussite de deux versions d'un modèle aux mêmes questions : barres, puis tableau des écarts."""
    modeles = json.loads((ICI / q["fichier"]).read_text(encoding="utf-8"))["modeles"]
    (ida, noma), (idb, nomb) = q["versions"]
    groupes, lignes = [], []
    for ep in q["epreuves"]:
        a, b = (modeles[i][ep["id"]] for i in (ida, idb))
        c = comparer(a["reussies"], b["reussies"])
        groupes.append((f"{ep['nom']}, {ep['source']}", {
            cle: (c[cle], [[f"{sum(d['reussies'].values())} sur {d['questions']}", "questions réussies"],
                           [nombre(d["tokens_generes"] / d["questions"]), "tokens par question"],
                           [f"{nombre(d['duree_s'] / 60)} min", "durée"]]) for cle, d in (("a", a), ("b", b))}))
        lignes.append([ep["nom"], str(c["n"]), nombre(c["a"], 1) + " %", nombre(c["b"], 1) + " %",
                       f"{points(c['ecart'])} ± {nombre(c['marge'], 1)}", str(c["a_seul"]), str(c["b_seul"])])
    return (barres(groupes, [("a", noma, "s-ref"), ("b", nomb, "s-1")], "%", 1),
            tableau(["Épreuve", "Questions", noma, nomb, f"Écart {nomb} (points)", f"Réussies par {noma} seul",
                     f"Réussies par {nomb} seul"], lignes))


def cartes(q, ref):
    """Une autre machine face à la série de référence : mêmes modèles, mêmes réglages."""
    autre = lire_jsonl(q["fichier"])
    series = [("ref", q["nom_reference"], "s-ref")] + [(m["id"], m["nom"], m["classe"]) for m in q["moteurs"]]

    def groupes(valeur):
        res = []
        for m in q["modeles"]:
            mesures = {"ref": ref[m["reference"]], **{k: autre[n] for k, n in m["configs"].items() if n in autre}}
            res.append((m["nom"], {k: (valeur(d), [
                [f"{nombre(d['tg_mean'], 1)} tok/s", "génération"],
                [f"{nombre(d['long']['pp'])} tok/s", "lecture du prompt long"],
                [f"{nombre(int(d['vram_mib_at_max']) / 1024, 1)} Gio", "mémoire de la carte"]]) for k, d in mesures.items()}))
        return res

    lignes = []
    for ligne in (ICI / q["fichier"]).read_text(encoding="utf-8").splitlines():
        d = json.loads(ligne)
        nom, base = q["libelles"][d["name"]], ref[q["equivalents"][d["name"]]]
        if d["ok"]:
            lignes.append([nom, nombre(d["tg_mean"], 1), nombre(d["tg_mean"] / base["tg_mean"] * 100) + "\u00a0%",
                           nombre(d["long"]["pp"]), nombre(d["long"]["pp"] / base["long"]["pp"] * 100) + "\u00a0%",
                           nombre(int(d["vram_mib_at_max"]))])
        else:
            lignes.append([nom, "échec", "—", "—", "—", "—"])
    return ('<p class="titre-g">Tokens générés par seconde, moyenne de six réponses courtes</p>'
            + barres(groupes(lambda d: d["tg_mean"]), series, "tok/s")
            + '<p class="titre-g suite">Tokens lus par seconde, prompt d\'environ 10 000 tokens</p>'
            + barres(groupes(lambda d: d["long"]["pp"]), series, "tok/s"),
            tableau(["Configuration", "Génération (tok/s)", "Par rapport à la 4090", "Lecture, prompt long",
                     "Par rapport à la 4090", "Mémoire (Mio)"], lignes))


def puissances(fichier):
    """Puissance médiane de la carte (W) par configuration, pendant la génération des réponses courtes."""
    lots = {}
    with open(ICI / fichier, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if 2 <= int(r["etape"]) <= 7 and r["tg"]:
                lots.setdefault(r["config"], []).append(float(r["carte_w"]))
    return {nom: statistics.median(v) for nom, v in lots.items()}


def deux_moteurs(q):
    """Les autres modèles sur une même carte : deux moteurs côte à côte, puis le détail."""
    d, w = lire_jsonl(q["fichier"]), puissances(q["capteurs"])
    series = [("sycl", "SYCL", "s-1"), ("vulkan", "Vulkan", "s-2")]
    lignes = [(nom, {k: d[cle.replace("*", k)] for k, _, _ in series}, {k: w[cle.replace("*", k)] for k, _, _ in series}) for cle, nom in q["modeles"].items()]

    def groupes(valeur):
        return [(nom, {k: (valeur(m[k]), [[f"{nombre(m[k]['tg_mean'], 1)} tok/s", "génération"], [f"{nombre(m[k]['long']['pp'])} tok/s", "lecture du prompt long"],
                                          [f"{nombre(p[k])} W", "carte, pendant la génération"],
                                          [f"{nombre(int(m[k]['vram_mib_at_max']) / 1024, 1)} Gio", "mémoire de la carte"]]) for k in m}) for nom, m, p in lignes]

    return ('<p class="titre-g">Tokens générés par seconde, moyenne de six réponses courtes</p>' + barres(groupes(lambda m: m["tg_mean"]), series, "tok/s")
            + '<p class="titre-g suite">Tokens lus par seconde, prompt long</p>' + barres(groupes(lambda m: m["long"]["pp"]), series, "tok/s"),
            tableau(["Modèle", "Génération, SYCL", "Génération, Vulkan", "Lecture, SYCL", "Lecture, Vulkan", "Carte, SYCL (W)", "Carte, Vulkan (W)", "Mémoire, SYCL (Mio)", "Contexte"],
                    [[nom, nombre(m["sycl"]["tg_mean"], 1), nombre(m["vulkan"]["tg_mean"], 1), nombre(m["sycl"]["long"]["pp"]), nombre(m["vulkan"]["long"]["pp"]),
                      nombre(p["sycl"]), nombre(p["vulkan"]), nombre(int(m["sycl"]["vram_mib_at_max"])), nombre(m["sycl"]["run_ctx"])] for nom, m, p in lignes]))


def lire_protocole(carte):
    """Première passe du protocole commun : {(moteur, témoin): {modèle: {test: mesure}}}."""
    res = {}
    for f in sorted((ICI.parent / "protocole" / "resultats" / carte).glob("carte-*.jsonl")):
        for d in map(json.loads, filter(None, f.read_text(encoding="utf-8").splitlines())):
            if d["ok"] and d["passe"] == 1:
                res.setdefault((d["moteur"], d["temoin"]), {}).setdefault(d["modele"], {})[d["test"]] = d
    return res


def protocole(q):
    """Toutes les cartes dans la même machine : graphiques avec les moteurs retenus, puis un tableau par carte."""
    mesures = {c["id"]: lire_protocole(c["id"]) for c in q["cartes"]}
    noms = {c["id"]: c["nom"] for c in q["cartes"]}
    series = [((x["carte"], x["moteur"]), f"{noms[x['carte']]}, {MOTEURS[x['moteur']]}", x["classe"]) for x in q["series"]]
    out = []
    for i, (test, titre) in enumerate((("tg128", "Tokens générés par seconde, contexte vide"), ("tg128@16k", "Tokens générés par seconde, 16 384 tokens déjà en contexte"),
                                       ("pp4096", "Tokens lus par seconde, prompt de 4 096 tokens"))):
        groupes = []
        for modele, nom in q["graphes"].items():
            vals = {}
            for cle, _, _ in series:
                d = mesures[cle[0]].get((cle[1], False), {}).get(modele, {}).get(test)
                if d:
                    vals[cle] = (d["moyenne"], [[f"± {nombre(d['ecart_type'], 1)}", "écart-type, trois mesures"], [f"{nombre(d['watts'])} W", "puissance de la carte"],
                                                    [f"{nombre(d['moyenne'] / d['watts'], 2 if d['moyenne'] < 1000 else 0)} tok/J", "rendement"]])
            if vals:
                groupes.append((nom, vals))
        out.append(f'<p class="titre-g{" suite" if i else ""}">{titre}</p>' + barres(groupes, series, "tok/s"))
    tests = ("pp512", "tg128", "pp4096", "tg128@16k")
    for c in q["cartes"]:
        m = mesures[c["id"]]
        lignes = [[modele, MOTEURS[moteur], *(nombre(t[x]["moyenne"], 1 if x.startswith("tg") else 0) if x in t else "—" for x in tests), nombre(t["tg128"]["watts"]) if "tg128" in t else "—"]
                  for modele in m.get((c["moteur"], False), {}) for moteur in (c["moteur"], "vulkan") if (t := m.get((moteur, False), {}).get(modele))]
        out.append(f"<details><summary>{e(c['nom'])} : toutes les mesures, llama.cpp b13704</summary>" + tableau(["Modèle", "Moteur", "Lecture 512", "Génération", "Lecture 4\u202f096", "Génération à 16\u202f384", "Carte (W)"], lignes, 2) + "</details>")
    lignes = []
    for c in q["cartes"]:
        m = mesures[c["id"]]
        for moteur in (c["moteur"], "vulkan"):
            for modele, t in m.get((moteur, True), {}).items():
                r = m[(moteur, False)][modele]
                lignes.append([f"{c['nom']}, {MOTEURS[moteur]}", modele, *(pourcent((r[x]["moyenne"] / t[x]["moyenne"] - 1) * 100) if x in t and x in r else "—" for x in tests)])
    out.append("<details><summary>Ce que change la version de llama.cpp : b13704 par rapport à b13665</summary>"
               + tableau(["Carte", "Modèle", "Lecture 512", "Génération", "Lecture 4\u202f096", "Génération à 16\u202f384"], lignes, 2) + "</details>")
    return "".join(out)


def serveur(q):
    """llama-server avec les réglages d'usage, sur deux cartes montées dans la même machine."""
    mesures = {c["id"]: {k: v for f in c["fichiers"] for k, v in lire_jsonl(f).items()} for c in q["cartes"]}
    for c in q["cartes"]:
        m, suffixe = mesures[c["id"]], c.get("suffixe")
        if suffixe:  # débordement sur la RAM : la mesure refaite avec le bon réglage remplace la première
            m |= {k.removesuffix(suffixe): v for k, v in m.items() if k.startswith("nano-") and k.endswith(suffixe)}
    noms = {c["id"]: c["nom"] for c in q["cartes"]}
    series = [((x["carte"], x["moteur"]), f"{noms[x['carte']]}, {MOTEURS[x['moteur']]}", x["classe"]) for x in q["series"]]

    def groupes(valeur):
        res = []
        for cle, nom in q["modeles"].items():
            vals = {s: (valeur(d), [[f"{nombre(d['tg_mean'], 1)} tok/s", "génération"], [f"{nombre(d['long']['pp'])} tok/s", "lecture du prompt long"],
                                    [f"{nombre(d['run_ctx'])} tokens", "contexte"]]) for s, _, _ in series if (d := mesures[s[0]].get(cle.replace("*", s[1])))}
            if vals:
                res.append((nom, vals))
        return res

    lignes = [[nom, *(nombre(d[k], 1) if k == "tg_mean" else nombre(d["long"]["pp"]) for k in ("tg_mean", "pp") for s, _, _ in series
                      if (d := mesures[s[0]].get(cle.replace("*", s[1])) or {"tg_mean": float("nan"), "long": {"pp": float("nan")}}))]
              for cle, nom in q["modeles"].items()]
    lignes = [["échec" if v == "nan" else v for v in li] for li in lignes]
    return ('<p class="titre-g">Tokens générés par seconde, moyenne de six réponses courtes</p>' + barres(groupes(lambda d: d["tg_mean"]), series, "tok/s")
            + "<details><summary>Toutes les mesures</summary>"
            + tableau(["Modèle", *(f"{t}, {n}" for t in ("Génération", "Lecture") for _, n, _ in series)], lignes) + "</details>")


def attente(q):
    """Un modèle qui déborde sur la RAM : threads du processeur endormis ou éveillés entre deux calculs, et ce que cela consomme."""
    d = {k: v for f in q["fichiers"] for k, v in lire_jsonl(f).items()}
    series = [("base", "Par défaut", "s-ref"), ("actif", "Threads éveillés", "s-1")]
    groupes = [(nom, {k: (x["tg_mean"], [[f"{nombre(x['long']['pp'])} tok/s", "lecture du prompt long"]]) for k, x in (("base", d[cle]), ("actif", d[cle + "-actif"]))})
               for cle, nom in q["modeles"].items()]
    variantes = [[nom, nombre(d[cle]["tg_mean"], 1), nombre(d[cle]["long"]["pp"])] for cle, nom in q["variantes"].items()]
    with open(ICI / q["repos"], encoding="utf-8") as f:
        repos = list(csv.DictReader(f))
    au_repos = []
    for cle, nom in q["attentes"].items():
        w = [(int(r["secondes"]), float(r["cpu_w"])) for r in repos if r["attente"] == cle]
        fin = next((s for s, x in w if x < q["seuil_repos"]), None)
        au_repos.append([nom, f"{nombre(w[0][1])} W", f"non atteint en {nombre(w[-1][0] / 60)} min" if fin is None else "moins de 5 s" if fin <= 5 else f"{nombre(fin / 60)} min"])
    return ('<p class="titre-g">Tokens générés par seconde, moyenne de six réponses courtes</p>' + barres(groupes, series, "tok/s")
            + f"<details><summary>{e(q['titre_variantes'])}</summary>" + tableau(["Réglage", "Génération (tok/s)", "Lecture (tok/s)"], variantes) + "</details>"
            + "<details><summary>Ce que consomment les threads après une réponse</summary>"
            + tableau(["Réglage", "Processeur, cinq premières secondes", "Retour au repos"], au_repos) + "</details>")


def mtp_carte(q):
    """Avec et sans tokens proposés d'avance (MTP), sur une carte : un graphique des configurations retenues, puis toutes dans un tableau."""
    d = {k: v for f in q["fichiers"] for k, v in lire_jsonl(f).items()}
    series = [("sans", "Sans MTP", "s-ref"), ("avec", "Avec MTP", "s-1")]
    groupes, lignes = [], []
    for nom, moteur, sans, avec, graphe in q["paires"]:
        a, b = d[sans], d[avec]
        accepte = f"{nombre(b['accept_rate'] * 100)}\u202f%"
        if graphe:
            groupes.append((f"{nom}, {moteur}", {"sans": (a["tg_mean"], []), "avec": (b["tg_mean"], [[accepte, "tokens acceptés"]])}))
        lignes.append([nom, moteur, nombre(a["tg_mean"], 1), nombre(b["tg_mean"], 1), pourcent((b["tg_mean"] / a["tg_mean"] - 1) * 100),
                       pourcent((b["long"]["tg"] / a["long"]["tg"] - 1) * 100), pourcent((b["long"]["pp"] / a["long"]["pp"] - 1) * 100), accepte])
    return ('<p class="titre-g">Tokens générés par seconde, moyenne de six réponses courtes</p>' + barres(groupes, series, "tok/s")
            + "<details><summary>Toutes les mesures</summary>"
            + tableau(["Modèle", "Moteur", "Sans MTP (tok/s)", "Avec MTP (tok/s)", "Écart", "Écart après un prompt long", "Écart en lecture", "Tokens acceptés"], lignes, 2) + "</details>")


def debordement(q):
    """Les modèles plus gros que la carte : threads endormis ou éveillés, cache d'experts, avec et sans MTP."""
    d = {k: v for f in q["fichiers"] for k, v in lire_jsonl(f).items()}
    series = [(k, nom, classe) for k, nom, classe in q["series"]]
    groupes = [(nom, {k: (d[cle]["tg_mean"], [[f"{nombre(d[cle]['long']['pp'])} tok/s", "lecture du prompt long"], [f"{nombre(d[cle]['ram_dispo_mib'] / 1024)} Gio", "RAM disponible"]])
                      for (k, _, _), cle in zip(series, cles, strict=True) if cle}) for nom, cles in q["modeles"].items()]
    lignes = [[nom.split(", ")[0] + (" IQ3" if "IQ3" in nom else " Q4" if "Mistral" in nom else ""), libelle, nombre(d[cle]["tg_mean"], 1), nombre(d[cle]["long"]["pp"]), nombre(d[cle]["ram_dispo_mib"] / 1024)]
              for nom, cles in q["modeles"].items() for (_, libelle, _), cle in zip(series, cles, strict=True) if cle]
    return ('<p class="titre-g">Tokens générés par seconde, moyenne de six réponses courtes</p>' + barres(groupes, series, "tok/s")
            + "<details><summary>Toutes les mesures</summary>" + tableau(["Modèle", "Réglage", "Génération (tok/s)", "Lecture (tok/s)", "RAM disponible (Gio)"], lignes, 2) + "</details>")


def meilleur(q):
    """Chaque carte avec le réglage qui génère le plus vite : moteur, MTP, cache d'experts, partage."""
    d = {c["id"]: {k: v for f in c["fichiers"] for k, v in lire_jsonl(f).items()} for c in q["cartes"]}
    series = [(c["id"], c["nom"], c["classe"]) for c in q["cartes"]]

    def reglage(nom):
        mots = nom.split("-")
        return ", ".join([MOTEURS[next(m for m in mots if m in MOTEURS)], *(t for m, t in q["reglages"].items() if m in mots)])

    groupes, lignes = [], []
    for debut, nom in q["modeles"].items():
        vals = {}
        for c, _, _ in series:
            k = max((k for k in d[c] if re.match(debut, k)), key=lambda k: d[c][k]["tg_mean"])
            x = d[c][k]
            vals[c] = (x["tg_mean"], [[reglage(k), "réglage"], [f"{nombre(x['long']['pp'])} tok/s", "lecture du prompt long"], [f"{nombre(x['run_ctx'])} tokens", "contexte"]])
        groupes.append((nom, vals))
        lignes.append([nom, *(f"{nombre(v, 1)} ({det[0][0]})" for v, det in vals.values())])
    return ('<p class="titre-g">Tokens générés par seconde, moyenne de six réponses courtes</p>' + barres(groupes, series, "tok/s")
            + "<details><summary>Le réglage retenu pour chaque carte</summary>" + tableau(["Modèle", *(n for _, n, _ in series)], lignes, 9) + "</details>")


def deux_cartes(q):
    """Un modèle réparti sur deux cartes identiques : partage, llama-server avec et sans MTP, requêtes simultanées, deux modèles à la fois."""
    d = [x for x in map(json.loads, filter(None, (ICI / q["nuit"]).read_text(encoding="utf-8").splitlines())) if x["ok"]]
    m = {(x["etape"], x["modele"], x["test"]): x for x in d}
    out = {}

    # partage : chaque carte ses couches, ou les deux cartes sur chaque couche
    series = [("layer", "layer (par défaut)", "s-ref"), ("tensor", "tensor", "s-1")]
    corps, lignes = "", []
    for i, (t, titre) in enumerate((("tg128", "Tokens générés par seconde, contexte vide"), ("pp4096", "Tokens lus par seconde, prompt de 4 096 tokens"))):
        groupes = [(nom, {k: (x["moyenne"], [[f"{nombre(x['watts'])} W", "les deux cartes"], [f"{nombre(x['moyenne'] / x['watts'], 2 if i == 0 else 0)} tok/J", "rendement"]])
                          for k, _, _ in series if (x := m.get(("partage", modele, f"{t}, {k}")))}) for modele, nom in q["modeles"].items()]
        corps += f'<p class="titre-g{" suite" if i else ""}">{titre}</p>' + barres(groupes, series, "tok/s")
    for modele, nom in q["modeles"].items():
        a, b, la, lb = (m["partage", modele, f"{t}, {k}"] for t in ("tg128", "pp4096") for k in ("layer", "tensor"))
        lignes.append([nom, nombre(a["moyenne"], 1), nombre(b["moyenne"], 1), pourcent((b["moyenne"] / a["moyenne"] - 1) * 100), f"{nombre(a['watts'])} → {nombre(b['watts'])}",
                       pourcent((b["moyenne"] / b["watts"] / (a["moyenne"] / a["watts"]) - 1) * 100), pourcent((lb["moyenne"] / la["moyenne"] - 1) * 100)])
    out["partage"] = (corps + "<details><summary>Toutes les mesures</summary>"
                      + tableau(["Modèle", "layer (tok/s)", "tensor (tok/s)", "Génération", "Puissance (W)", "Tokens par joule", "Lecture"], lignes) + "</details>")

    # llama-server : partage et MTP
    dd = {k: v for f in q["serveur"] for k, v in lire_jsonl(f).items()}
    une = {k: v for f in q["une_carte"] for k, v in lire_jsonl(f).items()}
    series = [("std", "layer", "s-ref"), ("mtp", "layer et MTP", "s-2"), ("tensor", "tensor", "s-1"), ("tensormtp", "tensor et MTP", "s-3")]
    groupes = [(nom, {k: (dd[cle]["tg_mean"], [[f"{nombre(dd[cle]['long']['pp'])} tok/s", "lecture du prompt long"], [f"{nombre(dd[cle]['run_ctx'])} tokens", "contexte"]])
                      for (k, _, _), cle in zip(series, cles, strict=True) if cle}) for nom, cles in q["graphe_serveur"].items()]
    lignes = [[nom, cartes, nombre(x["run_ctx"]), nombre(x["tg_mean"], 1), nombre(x["long"]["pp"]) if x["long"] else "—", nombre(int(x["vram_mib_at_max"]))]
              for source, cartes, noms in ((une, "une", q["noms_une"]), (dd, "deux", q["noms_deux"])) for cle, nom in noms.items() for x in [source[cle]]]
    out["serveur"] = ('<p class="titre-g">Tokens générés par seconde, moyenne de six réponses courtes</p>' + barres(groupes, series, "tok/s")
                      + "<details><summary>Toutes les mesures, une ou deux cartes</summary>"
                      + tableau(["Configuration", "Cartes", "Contexte", "Génération (tok/s)", "Lecture (tok/s)", "Mémoire (Mio)"], lignes, 2) + "</details>")

    # requêtes simultanées, puis deux modèles à la fois
    test, copie = q["simultanees"], q["copie"]
    clients = [p["pl"] for p in m["simultanees", next(iter(q["modeles"])), test]["points"]]
    lignes = [[f"{nom}, réparti", *(nombre(p["speed_tg"]) for p in m["simultanees", modele, test]["points"])] for modele, nom in q["modeles"].items()]
    par_carte = m["partage", copie, q["test_copie"]]["points"]
    total = {2 * p[0]["pl"]: sum(x["speed_tg"] for x in p) for p in zip(*par_carte, strict=True)}
    lignes.insert(1, [f"{q['modeles'][copie]}, une copie par carte", *(nombre(total[c]) if c in total else "—" for c in clients)])
    corps = ('<p class="titre-g">Tokens générés par seconde au total, selon le nombre de requêtes en même temps</p>' + tableau(["Modèle", *map(str, clients)], lignes))
    x = json.loads((ICI / q["deux_modeles"]).read_text(encoding="utf-8"))["series"]

    def vitesse(serie, nom, cle):
        par = {}
        for y in x[serie]["reponses"][nom]:
            if cle == "generation" or y["lus"] > 1000:
                par.setdefault(y["question"], []).append(y[cle])
        return statistics.mean(statistics.mean(v) for v in par.values())

    noms = [next(iter(x[k]["reponses"])) for k in ("premier seul", "second seul")]
    lignes = [[nom, *(nombre(vitesse(s, nom, cle), 1 if cle == "generation" else 0) for cle in ("generation", "lecture") for s in (seul, "ensemble"))]
              for nom, seul in zip(noms, ("premier seul", "second seul"), strict=True)]
    out["simultanees"] = (corps + '<p class="titre-g suite">Deux modèles différents, un par carte (tok/s)</p>'
                          + tableau(["Modèle", "Génération, seul", "Génération, à deux", "Lecture, seul", "Lecture, à deux"], lignes))
    return out


def nuit(q):
    """Les mesures longues d'une seule carte : puissance, contexte, requêtes simultanées, quantifications, réglages."""
    d = [x for x in map(json.loads, filter(None, (ICI / q["fichier"]).read_text(encoding="utf-8").splitlines())) if x["ok"]]
    m = {(x["etape"], x["modele"], x["moteur"], x["test"]): x for x in d if x["passe"] == 1}
    series = [(k, MOTEURS[k], c) for k, c in q["moteurs"].items()]
    modeles = q["modeles"]
    out = {}

    def paires(etape, test, valeur, details):
        res = [(nom, {k: (valeur(x), details(x)) for k, _, _ in series if (x := m.get((etape, modele, k, test)))}) for modele, nom in modeles.items()]
        return [g for g in res if g[1]]

    # limite de puissance : ce que l'on perd, ce que l'on économise
    haut, bas, moteur = q["limites"][0], q.get("limite_graphe", q["limites"][-1]), q["moteur_limites"]
    i = q["limites"].index(bas)
    lignes, detail = [], []
    for modele, nom in modeles.items():
        for k, _, _ in series:
            for test, titre in (("tg128", "génération"), ("pp4096", "lecture")):
                x = [m.get(("consommation", modele, k, f"{test}, limite {w} W")) for w in q["limites"]]
                if all(x):
                    rendement = [y["moyenne"] / y["watts"] for y in x]
                    detail.append([nom, MOTEURS[k], titre, *(nombre(y["moyenne"], 1 if test == "tg128" else 0) for y in x), pourcent((x[i]["moyenne"] / x[0]["moyenne"] - 1) * 100),
                                   pourcent((rendement[i] / rendement[0] - 1) * 100)])
                    if k == moteur:
                        infos = [[f"{nombre(y['moyenne'], 1)} tok/s, {nombre(y['watts'])} W", f"limite de {w} W"] for y, w in zip(x, q["limites"], strict=True)]
                        lignes.append((f"{nom.split(',')[0]}, {titre}", (x[i]["moyenne"] / x[0]["moyenne"] - 1) * 100, infos))
                        if test == "tg128":
                            lignes.append((f"{nom.split(',')[0]}, tokens générés par joule", (rendement[i] / rendement[0] - 1) * 100,
                                           [[f"{nombre(j, 2)} tok/J", f"limite de {w} W"] for j, w in zip(rendement, q["limites"], strict=True)]))
    lignes.sort(key=lambda li: ("lecture" in li[0], "joule" in li[0]))
    out["puissance"] = (f'<p class="titre-g">Ce que change une limite de {bas} W au lieu de {haut} W, {MOTEURS[moteur]}</p>' + ecarts(lignes)
                        + "<details><summary>Toutes les limites, en tok/s</summary>"
                        + tableau(["Modèle", "Moteur", "Test", *(f"{w} W" for w in q["limites"]), f"Vitesse à {bas} W", f"Tokens par joule à {bas} W"], detail, 3) + "</details>")

    # endurance : début, fin, dispersion, températures en régime établi
    x = next((x for x in d if x["test"] == "endurance 1 h"), None)
    if x:
        dixieme = len(x["ts"]) // 10
        debut, fin = (sum(v) / dixieme for v in (x["ts"][:dixieme], x["ts"][-dixieme:]))
        with open((ICI / q["fichier"]).parent / "endurance.csv", encoding="utf-8") as f:
            minutes = list(csv.DictReader(f))
        chaud = max(float(r["temp_max"]) for r in minutes)
        out["endurance"] = '<div class="tuiles serree">' + "".join(
            f'<div class="tuile"><div class="lib">{e(lib)}</div><div class="gros">{v}</div><div class="sous">{e(note)}</div></div>' for lib, v, note in (
                ("Six premières minutes", f"{nombre(debut, 1)} tok/s", f"{len(x['ts'])} mesures de 128 tokens en une heure"),
                ("Six dernières minutes", f"{nombre(fin, 1)} tok/s", f"mesure la plus lente : {nombre(min(x['ts']), 1)} tok/s"),
                ("Puissance de la carte", f"{nombre(x['watts'])} W", "la limite d'usine, tenue toute l'heure"),
                ("Point le plus chaud", f"{nombre(chaud)} °C", q["point_chaud"]))) + "</div>"

    # contexte long
    prof = q["contextes"]
    long = q.get("contexte_graphe", prof[-1])
    out["contexte"] = (f'<p class="titre-g">Tokens générés par seconde avec {nombre(long)} tokens déjà en contexte</p>'
                       + barres(paires("contexte", f"tg64@{long}", lambda x: x["moyenne"], lambda x: [[f"{nombre(x['watts'])} W", "puissance de la carte"]]), series, "tok/s")
                       + "<details><summary>Toutes les tailles de contexte, en tok/s</summary>"
                       + tableau(["Modèle", "Moteur", "Test", *(nombre(p) for p in prof)],
                                 [[nom, MOTEURS[k], titre, *(nombre(x["moyenne"], 1 if t == "tg64" else 0) if (x := m.get(("contexte", modele, k, f"{t}@{p}"))) else "—" for p in prof)]
                                  for modele, nom in modeles.items() for k, _, _ in series for t, titre in (("tg64", "génération"), ("pp2048", "lecture"))], 3) + "</details>")

    # requêtes simultanées
    test = q["simultanees"]
    clients = [p["pl"] for p in next(x for x in d if x["test"] == test)["points"]]
    partiels = []  # mémoire insuffisante pour toutes les requêtes : mesuré à part, avec moins de requêtes
    for nom, moteur, fichier in q.get("simultanees_partielles", ()):
        lignes = [json.loads(li) for li in (ICI / fichier).read_text(encoding="utf-8").splitlines() if li.startswith("{")]
        partiels.append((nom, moteur, [x["speed_tg"] for x in lignes[len(lignes) // 2:]]))
    out["simultanees"] = (f'<p class="titre-g">Tokens générés par seconde au total, {clients[-1]} requêtes en même temps</p>'
                          + barres(paires("simultanees", test, lambda x: x["points"][-1]["speed_tg"],
                                          lambda x: [[f"{nombre(p['speed_tg'])} tok/s", f"{p['pl']} requête{'s' if p['pl'] > 1 else ''}"] for p in x["points"]]), series, "tok/s")
                          + "<details><summary>De une à trente-deux requêtes, en tok/s au total</summary>"
                          + tableau(["Modèle", "Moteur", *map(str, clients)], [[nom, MOTEURS[k], *(nombre(p["speed_tg"]) for p in m[("simultanees", modele, k, test)]["points"])]
                                                                              for modele, nom in modeles.items() for k, _, _ in series if ("simultanees", modele, k, test) in m]
                                    + [[nom, moteur, *(nombre(v) for v in p), *["—"] * (len(clients) - len(p))] for nom, moteur, p in partiels], 2) + "</details>")

    if "quantifications" not in q.get("titres", ()):  # carte mesurée sans ces deux étapes
        return out

    # quantifications
    noms = list(dict.fromkeys(x["modele"] for x in d if x["etape"] == "quantifications"))
    quantifs = {n: {(k, t): m[("quantifications", n, k, t)] for k, _, _ in series for t in ("tg128", "pp4096")} for n in noms}
    corps = ""
    for i, (prefixe, titre) in enumerate(q["quantifications"].items()):
        groupes = [(f"{n[len(prefixe):].strip()}, {nombre(v[(series[0][0], 'tg128')]['taille'] / 1e9, 1)} Go",
                    {k: (v[(k, "tg128")]["moyenne"], [[f"{nombre(v[(k, 'pp4096')]['moyenne'])} tok/s", "lecture de 4 096 tokens"], [f"{nombre(v[(k, 'tg128')]['watts'])} W", "puissance de la carte"]])
                     for k, _, _ in series}) for n, v in quantifs.items() if n.startswith(prefixe)]
        corps += f"<details><summary>{e(titre)}</summary>{barres(groupes, series, 'tok/s')}</details>" if i else f'<p class="titre-g">{e(titre)}</p>{barres(groupes, series, "tok/s")}'
    out["quantifications"] = corps

    # réglages
    accel = q["acceleration"]
    lus = ("pp512", "pp4096")
    out["reglages"] = ('<p class="titre-g">Accélérations du moteur Vulkan : tokens lus par seconde</p>'
                       + tableau(["Modèle", "Prompt", *(t.capitalize() for t in accel)],
                                 [[modele, nombre(int(t[2:])), *(nombre(m[("vulkan", modele, "vulkan", f"{t}, {a}")]["moyenne"]) for a in accel)] for modele in dict.fromkeys(x["modele"] for x in d if x["etape"] == "vulkan") for t in lus], 2)
                       + '<p class="titre-g suite">Taille de lot (<code>--ubatch-size</code>) : tokens lus par seconde, prompt de 4 096 tokens. Cache du contexte : tokens générés par seconde</p>'
                       + tableau(["Modèle", "Moteur", *(f"Lot de {nombre(u)}" for u in q["lots"]), "Cache f16", "Cache q8_0"],
                                 [[nom, MOTEURS[k], *(nombre(m[("reglages", modele, k, f"pp4096, ub {u}")]["moyenne"]) for u in q["lots"]),
                                   *(nombre(m[("reglages", modele, k, f"tg128@4096, cache {c}")]["moyenne"], 1) for c in ("f16", "q8_0"))] for modele, nom in modeles.items() for k, _, _ in series], 2))
    return out


def section(ancre, titre, intro, corps):
    return (f'<section id="{ancre}"><h2>{e(titre)}</h2><p class="intro">{e(intro)}</p>'
            f'<div class="carte">{corps}</div></section>')


def modeles_hf():
    """Chaque fichier mesuré, relié à sa révision sur Hugging Face et au nom qu'il porte dans les listes."""
    lignes = []
    for m in json.loads((ICI.parent / "modeles.json").read_text(encoding="utf-8")):
        for i, f in enumerate(m["fichiers"]):
            base = f"https://huggingface.co/{f['depot']}"
            lignes.append(f"<tr><td>{e(m['nom']) if i == 0 else ''}</td><td>{e(m['quantification']) if i == 0 else ''}</td>"
                          f'<td><a href="{e(base)}">{e(f["depot"])}</a><br><a href="{e(base)}/blob/{f["revision"]}/{e(f["fichier_hf"])}">'
                          f'{e(f["fichier_hf"].split("/")[-1])}</a></td><td>{e(f["fichier"])}</td>'
                          f'<td class="n">{nombre(f["taille"] / 1e9, 1)}</td></tr>')
    return ('<div class="defile"><table><thead><tr><th>Modèle</th><th>Quantification</th><th>Dépôt et fichier sur Hugging Face</th>'
            f'<th>Nom dans les listes</th><th class="n">Taille (Go)</th></tr></thead><tbody>{"".join(lignes)}</tbody></table></div>')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n", maxsplit=1)[0])
    ap.add_argument("--sortie", default=str(ICI / "index.html"))
    args = ap.parse_args()

    c = json.loads((ICI / "campagne.json").read_text(encoding="utf-8"))
    series = {s["id"]: lire_jsonl(s["fichier"]) for s in c["series"]}
    ref = series[c["reference"]]
    avant = series[c["comparaison"]]
    modeles = c["modeles"]
    textes = c["textes"]

    def details(d):
        mini, maxi = amplitude(d)
        lg = d["long"]
        return [[f"{nombre(mini)} à {nombre(maxi)} tok/s", "selon la question"],
                [f"{nombre(lg['pp'])} tok/s", "lecture du prompt long"],
                [f"{nombre(int(d['vram_mib_at_max']) / 1024, 1)} Gio", "VRAM occupée"]]

    def groupes(valeur, reglages, avec_details=True):
        res = []
        for m in modeles:
            vals = {r: (valeur(ref[m["configs"][r]]), details(ref[m["configs"][r]]) if avec_details else [])
                    for r in reglages if m["configs"].get(r) in ref}
            if vals:
                res.append((m["nom"], vals))
        return res

    deux = [("standard", "Répartition standard", "s-ref"), ("cache", "Cache d'experts", "s-1")]
    corps = []

    # Chiffres clés
    tuiles = []
    for t in c["tuiles"]:
        if t["type"] == "valeur":
            v = f"{nombre(ref[t['config']]['tg_mean'])} tok/s"
        elif t["type"] == "gain":
            v = pourcent((ref[t["config"]]["tg_mean"] / ref[t["base"]]["tg_mean"] - 1) * 100)
        else:
            communs = [n for n in ref if n in avant]
            v = pourcent(sum(ref[n]["tg_mean"] / avant[n]["tg_mean"] - 1 for n in communs) / len(communs) * 100, 1)
        tuiles.append(f'<div class="tuile"><div class="lib">{e(t["libelle"])}</div>'
                      f'<div class="gros">{v}</div><div class="sous">{e(t["note"])}</div></div>')

    corps.append(section("generation", "Vitesse de génération", textes["generation"],
                         '<p class="titre-g">Tokens générés par seconde, moyenne de six réponses courtes</p>'
                         + barres(groupes(lambda d: d["tg_mean"], ["standard", "cache"]), deux, "tok/s")))
    corps.append(section("lecture", "Lecture d'un long prompt", textes["lecture"],
                         '<p class="titre-g">Tokens lus par seconde, prompt d\'environ 10 000 tokens</p>'
                         + barres(groupes(lambda d: d["long"]["pp"], ["standard", "cache"]), deux, "tok/s")))

    # Origine du gain : même modèle, trois réglages
    trois = [("prod", "En service (b13005, standard)", "s-ref"), ("standard", "llama.cpp b13554, standard", "s-2"),
             ("cache", "llama.cpp b13554, cache d'experts", "s-1")]
    origine = [g for g in groupes(lambda d: d["tg_mean"], ["prod", "standard", "cache"]) if "prod" in g[1]]
    if origine:
        corps.append(section("origine", "D'où vient le gain sur Qwen4", textes["origine"],
                             '<p class="titre-g">Tokens générés par seconde</p>' + barres(origine, trois, "tok/s")))

    noms = c["libelles"]
    lignes = [(noms[n], (ref[n]["tg_mean"] / avant[n]["tg_mean"] - 1) * 100,
               [[f"{nombre(avant[n]['tg_mean'], 1)} tok/s", "avec ECC"], [f"{nombre(ref[n]['tg_mean'], 1)} tok/s", "sans ECC"]])
              for n in noms if n in ref and n in avant]
    corps.append(section("ecc", "Couper l'ECC de la carte", textes["ecc"],
                         '<p class="titre-g">Écart de vitesse de génération sans ECC, par rapport à avec ECC</p>' + ecarts(lignes)))

    lignes = []
    for m in modeles:
        for r, nom in (("standard", "standard"), ("cache", "cache")):
            base, mtp = m["configs"].get(r), m["configs"].get(r + "-mtp")
            if base in ref and mtp in ref:
                lignes.append((f"{m['nom']}, {nom}", (ref[mtp]["tg_mean"] / ref[base]["tg_mean"] - 1) * 100,
                               [[f"{nombre(ref[base]['tg_mean'], 1)} tok/s", "sans MTP"],
                                [f"{nombre(ref[mtp]['tg_mean'], 1)} tok/s", "avec MTP"],
                                [pourcent(ref[mtp]["accept_rate"] * 100).lstrip("+"), "tokens acceptés"]]))
    if lignes:
        corps.append(section("mtp", "Décodage spéculatif (MTP)", textes["mtp"],
                             '<p class="titre-g">Écart de vitesse de génération avec MTP, par rapport à sans MTP</p>' + ecarts(lignes)))

    if all("ram_dispo_mib" in d for d in ref.values()):
        corps.append(section("ram", "Le prix du cache : la RAM", textes["ram"],
                             '<p class="titre-g">RAM encore disponible sur la machine, en Gio (62 au total)</p>'
                             + barres(groupes(lambda d: d["ram_dispo_mib"] / 1024, ["standard", "cache"], False), deux, "Gio")))

    if c.get("protocole"):
        corps.insert(0, section("protocole", c["protocole"]["titre"], textes["protocole"], protocole(c["protocole"])))

    if c.get("serveur"):
        corps.insert(1, section("serveur", c["serveur"]["titre"], textes["serveur"], serveur(c["serveur"])))
        corps.insert(2, section("attente", c["attente"]["titre"], textes["attente"], attente(c["attente"])))

    if c.get("mtp_carte"):
        corps.insert(3, section("mtp-r9700", c["mtp_carte"]["titre"], textes["mtp-r9700"], mtp_carte(c["mtp_carte"])))

    if c.get("cartes_5060"):
        n = deux_cartes(c["cartes_5060"])
        corps[1:1] = [section("meilleur", c["meilleur"]["titre"], textes["meilleur"], meilleur(c["meilleur"])),
                      *(section(f"rtx5060ti-{k}", titre, textes[f"rtx5060ti-{k}"], n[k]) for k, titre in c["cartes_5060"]["titres"].items())]

    if c.get("rtx4090"):
        q = c["rtx4090"]
        n = {"mtp": mtp_carte(q["mtp"]), "ram": debordement(q["ram"]), **nuit(q["nuit"])}
        corps[2:2] = [section(f"rtx4090-{k}", titre, textes[f"rtx4090-{k}"], n[k]) for k, titre in q["titres"].items()]

    ajout = []
    if c.get("nuit"):
        n = nuit(c["nuit"])
        ajout += [section(f"nuit-{k}", titre, textes[f"nuit-{k}"], n[k]) for k, titre in c["nuit"]["titres"].items() if k in n]
    if c.get("mtp_b70"):
        ajout.append(section("mtp-b70", c["mtp_b70"]["titre"], textes["mtp-b70"], mtp_carte(c["mtp_b70"])))
    if c.get("nuit_b70"):
        n = nuit(c["nuit_b70"])
        ajout += [section(f"b70-{k}", titre, textes[f"b70-{k}"], n[k]) for k, titre in c["nuit_b70"]["titres"].items()]
    place = (8 if c.get("cartes_5060") else 4) + len(c.get("rtx4090", {}).get("titres", ()))
    corps[place:place] = ajout

    if c.get("cartes"):
        graphes, table = cartes(c["cartes"], ref)
        corps.append(section("cartes", c["cartes"]["titre"], textes["cartes"], graphes + f'<div class="suite">{table}</div>'))

    if c.get("autres"):
        graphes, table = deux_moteurs(c["autres"])
        corps.append(section("autres", c["autres"]["titre"], textes["autres"], graphes + f'<div class="suite">{table}</div>'))

    if c.get("qualite"):
        graphe, table = qualite(c["qualite"])
        corps.append(section("qualite", c["qualite"]["titre"], textes["qualite"],
                             '<p class="titre-g">Questions réussies, en %</p>' + graphe
                             + f'<div class="suite">{table}</div>'))

    # Tableau complet : détails de la série de référence, rappel de l'autre série
    lignes = []
    for n in noms:
        if n not in ref:
            continue
        d = ref[n]
        mini, maxi = amplitude(d)
        lignes.append([noms[n], nombre(d["tg_mean"], 1), f"{nombre(mini)} – {nombre(maxi)}",
                       nombre(avant[n]["tg_mean"], 1) if n in avant else "—",
                       nombre(d["long"]["pp"]), nombre(d["long"]["tg"], 1),
                       nombre(d["accept_rate"] * 100) + "\u00a0%" if d["accept_rate"] else "—",
                       nombre(int(d["vram_mib_at_max"]))])
    complet = tableau(["Configuration", "Génération (tok/s)", "Min – max", "Avec ECC (tok/s)", "Lecture, prompt long",
                       "Génération, prompt long", "MTP accepté", "VRAM (Mio)"], lignes)
    corps.append(section("donnees", "Toutes les mesures", textes["donnees"], complet))

    corps.append(section("modeles", "Modèles et liens Hugging Face", textes["modeles"], modeles_hf()))

    # Reproductibilité
    fiche = tableau(["Élément", "Valeur"], c["fiche"], 2)
    commandes = "".join(f"<h3>{e(b['titre'])}</h3><pre><code>{html.escape(chr(10).join(b['lignes']))}</code></pre>" for b in c["refaire"])
    t = c["tables_materiel"]
    corps.append(section("materiel", "Matériel", textes["materiel"], "".join(f"<h3>{titre}</h3>" + tableau(t[k][0], t[k][1:], 9) for k, titre in (("cartes", "Cartes"), ("machines", "Machines")))))
    corps.append(section("refaire", "Refaire la mesure", textes["refaire"], fiche + commandes))

    if c.get("historique"):
        lignes = []
        for h in c["historique"]:
            for n, d in lire_jsonl(h["fichier"]).items():
                lignes.append([h["date"], n, nombre(d["run_ctx"]), nombre(d["tg_mean"], 1),
                               nombre(d["long"]["pp"]) if d.get("long") else "—",
                               nombre(d["accept_rate"] * 100) + "\u00a0%" if d.get("accept_rate") else "—"])
        corps.append(section("historique", "Campagnes précédentes", textes["historique"],
                             tableau(["Date", "Configuration", "Contexte", "Génération (tok/s)", "Lecture, prompt long", "MTP accepté"], lignes, 2)))

    page = (ICI / "modele.html").read_text(encoding="utf-8")
    for cle, val in {"TITRE": e(c["titre"]), "CHAPEAU": e(c["chapeau"]), "DATE": e(c["date"]), "MATERIEL": e(c["materiel"]),
                     "TUILES": "".join(tuiles), "CORPS": "".join(corps), "CREDITS": c["credits_html"]}.items():
        page = page.replace("{{" + cle + "}}", val)
    Path(args.sortie).write_text(page, encoding="utf-8")
    print(f"{args.sortie} : {len(page.encode()) // 1024} Kio, {sum(len(s) for s in series.values())} mesures")


if __name__ == "__main__":
    main()
