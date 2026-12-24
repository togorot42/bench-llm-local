#!/usr/bin/env python3
"""Télécharge les modèles des bancs depuis Hugging Face, à la révision exacte qui a été mesurée.

telecharger.py --liste                       modèles disponibles et leur taille
telecharger.py /chemin/models qwen3.5 gemma  ceux dont le nom contient un de ces mots
telecharger.py /chemin/models --tout         tous

Reprend un téléchargement interrompu, puis vérifie l'empreinte SHA-256. Les fichiers prennent le nom utilisé dans les listes.
"""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

MODELES = json.loads((Path(__file__).resolve().parent / "modeles.json").read_text(encoding="utf-8"))


def lien(f, page="resolve"):
    return f"https://huggingface.co/{f['depot']}/{page}/{f['revision']}/{f['fichier_hf']}"


def go(octets):
    return f"{octets / 1e9:.1f}".replace(".", ",") + " Go"


def tableau():
    """Tableau Markdown : chaque fichier renvoie à sa révision sur Hugging Face."""
    lignes = ["| Modèle | Quantification | Dépôt Hugging Face | Fichiers, à la révision mesurée | Taille |", "|---|---|---|---|---:|"]
    for m in MODELES:
        depots = list(dict.fromkeys(f["depot"] for f in m["fichiers"]))
        lignes.append(f"| {m['nom']} | {m['quantification']} | " + "<br>".join(f"[{d}](https://huggingface.co/{d})" for d in depots) + " | "
                      + "<br>".join(f"[{f['fichier_hf'].split('/')[-1]}]({lien(f, 'blob')})" for f in m["fichiers"])
                      + f" | {go(sum(f['taille'] for f in m['fichiers']))} |")
    return "\n".join(lignes)


def empreinte(chemin):
    h = hashlib.sha256()
    with open(chemin, "rb") as g:
        while bloc := g.read(1 << 24):
            h.update(bloc)
    return h.hexdigest()


def main():
    if "--liste" in sys.argv:
        for m in MODELES:
            print(f"{m['nom']} {m['quantification']} : {go(sum(f['taille'] for f in m['fichiers']))}")
        return
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    dossier, mots = Path(sys.argv[1]), [x.lower() for x in sys.argv[2:]]
    choix = [m for m in MODELES if "--tout" in mots or any(x in f"{m['nom']} {m['quantification']}".lower() for x in mots)]
    if not choix:
        sys.exit("aucun modèle ne correspond ; voir --liste")
    for f in (f for m in choix for f in m["fichiers"]):
        cible = dossier / f["fichier"]
        cible.parent.mkdir(parents=True, exist_ok=True)
        if not cible.exists() or cible.stat().st_size != f["taille"]:
            print(f"{f['fichier']} ({go(f['taille'])})", flush=True)
            subprocess.run(["curl", "-fL", "-C", "-", "--retry", "5", "-o", str(cible), lien(f)], check=True)
        if empreinte(cible) != f["sha256"]:
            sys.exit(f"{cible} : empreinte différente, supprimer le fichier et recommencer")
        print(f"{f['fichier']} : vérifié", flush=True)


if __name__ == "__main__":
    main()
