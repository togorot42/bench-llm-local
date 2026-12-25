#!/usr/bin/env python3
"""Deux modèles différents en même temps, un par carte : chacun garde-t-il sa vitesse ?

Usage : deux-modeles.py <dossier de sortie>   (deux cartes NVIDIA, en root pour le journal du tableau de bord)
Deux llama-server, un par carte. Les mêmes questions sont posées au premier seul, au second seul, puis aux deux ensemble.
Seules comptent les réponses données pendant que l'autre serveur travaillait aussi.
"""

import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

BIN = os.environ.get("BIN", "/home/llm/llama.cpp/build/bin/llama-server")
MODELES = Path(os.environ.get("MODELES", "/home/llm/models"))
COMMUN = ["--host", "127.0.0.1", "-ngl", "99", "--flash-attn", "on", "--parallel", "1", "--cache-type-k", "q8_0", "--cache-type-v", "q8_0"]
SERVEURS = [
    ("gpt-oss 20B", 18131, ["-c", "65536", "-m", str(MODELES / "gpt-oss-20b-fresh.gguf")]),
    ("Qwen3.8 27B Q3, MTP", 18132, ["-c", "32768", "-m", str(MODELES / "qwen3.8-27b-unsloth-udq3kxl.gguf"), "-md", str(MODELES / "mtp-Qwen3.8-27B-Q4_0.gguf"),
                                    "--spec-type", "draft-mtp", "--spec-draft-n-max", "3"]),
]
LONG = "Voici un journal de production à résumer.\n" + "".join(f"Ligne {i} : le service {i % 17} a répondu en {i * 37 % 911} ms, file d'attente {i * 13 % 101}.\n" for i in range(220))
QUESTIONS = ["Explique en détail comment fonctionne un moteur de recherche.", "Écris en Python une classe de cache LRU avec ses tests unitaires.",
             "Raconte l'histoire de la construction du canal de Suez.", LONG + "\nRésume ce journal, puis propose des améliorations."]


def demander(port, question):
    corps = json.dumps({"prompt": question, "n_predict": 384, "temperature": 0, "ignore_eos": True, "cache_prompt": False}).encode()
    debut = time.time()
    with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/completion", corps, {"Content-Type": "application/json"}), timeout=300) as r:
        t = json.load(r)["timings"]
    return {"debut": debut, "fin": time.time(), "lus": t["prompt_n"], "lecture": t["prompt_per_second"], "ecrits": t["predicted_n"], "generation": t["predicted_per_second"]}


def puissances():
    r = subprocess.run(["nvidia-smi", "--query-gpu=power.draw.instant", "--format=csv,noheader,nounits"], capture_output=True, text=True, check=True, env={**os.environ, "CUDA_DEVICE_ORDER": "PCI_BUS_ID"})
    return [float(x) for x in r.stdout.split()]


def serie(actifs, tours=2):
    """Chaque serveur actif répond à toutes les questions, `tours` fois au moins et jusqu'à ce que tous aient fini."""
    rep, watts, finis = {i: [] for i in actifs}, [], set()

    def boucle(i):
        while len(finis) < len(actifs):
            for q in QUESTIONS:
                rep[i].append({**demander(SERVEURS[i][1], q), "question": QUESTIONS.index(q)})
            if len(rep[i]) >= tours * len(QUESTIONS):
                finis.add(i)

    fils = [threading.Thread(target=boucle, args=(i,)) for i in actifs]
    for f in fils:
        f.start()
    while any(f.is_alive() for f in fils):
        watts.append(puissances())
        time.sleep(1)
    commun = min(r[-1]["fin"] for r in rep.values())  # au-delà, un serveur travaille seul
    return {i: [x for x in r if x["fin"] <= commun + 0.01] for i, r in rep.items()}, [round(sum(w[c] for w in watts) / len(watts), 1) for c in range(len(watts[0]))]


def moyenne(reponses, cle):
    """Moyenne par question d'abord : chaque question compte autant, seule ou à deux."""
    par = {}
    for x in reponses:
        if cle == "generation" or x["lus"] > 1000:
            par.setdefault(x["question"], []).append(x[cle])
    return sum(sum(v) / len(v) for v in par.values()) / len(par) if par else 0


def main():
    sortie = Path(sys.argv[1])
    sortie.mkdir(parents=True, exist_ok=True)
    journal = open(sortie / "journal.log", "a", encoding="utf-8")

    def dire(quoi):
        print(f"[nuit {time.strftime('%H:%M:%S')}] {quoi}", file=journal, flush=True)

    dire(f"programme | deux-modeles | {time.time():.0f} | {time.time() + 300:.0f}")
    dire("étape | 1 | 1 | deux modèles en même temps, un par carte")
    procs = []
    try:
        for carte, (_, port, options) in enumerate(SERVEURS):
            env = {**os.environ, "CUDA_DEVICE_ORDER": "PCI_BUS_ID", "CUDA_VISIBLE_DEVICES": str(carte), "GGML_VK_VISIBLE_DEVICES": "", "GOMP_SPINCOUNT": "3000000"}
            procs.append(subprocess.Popen([BIN, "--port", str(port), *COMMUN, *options], env=env, stdout=subprocess.DEVNULL, stderr=open(sortie / f"serveur-{carte + 1}.log", "w", encoding="utf-8")))
        for (nom, port, _), p in zip(SERVEURS, procs, strict=True):
            for _ in range(120):
                if p.poll() is not None:
                    raise SystemExit(f"{nom} : le serveur s'est arrêté")
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2).close()
                    break
                except OSError:
                    time.sleep(1)
            demander(port, QUESTIONS[0])  # à chaud
        resultat = {"serveurs": [s[0] for s in SERVEURS], "options": [s[2] for s in SERVEURS], "series": {}}
        for cle, actifs in (("premier seul", [0]), ("second seul", [1]), ("ensemble", [0, 1])):
            for i in actifs:
                dire(f"début | {SERVEURS[i][0]} | cuda | {cle}")
            rep, watts = serie(actifs)
            resultat["series"][cle] = {"watts": watts, "reponses": {SERVEURS[i][0]: r for i, r in rep.items()}}
            for i, r in rep.items():
                dire(f"résultat | {SERVEURS[i][0]} | cuda | tg, {cle} | {moyenne(r, 'generation'):.1f} | {watts[i]:.0f}")
                dire(f"résultat | {SERVEURS[i][0]} | cuda | pp, {cle} | {moyenne(r, 'lecture'):.1f} | {watts[i]:.0f}")
        (sortie / "deux-modeles.json").write_text(json.dumps(resultat, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    finally:
        for p in procs:
            p.terminate()
        for p in procs:
            p.wait()
        print("FIN", file=journal, flush=True)


if __name__ == "__main__":
    main()
