#!/usr/bin/env python3
"""Programme long sur la carte montée : au moins huit heures de mesures, sans intervention.

sudo ./nuit.py [--heures 8.5] [--etapes mtp,attente,vulkan] [--cartes 2] [--moteurs cuda]

Enchaîne le protocole commun s'il manque pour cette carte, puis : réglages du moteur Vulkan, llama-server, contexte
long, requêtes simultanées, réglages, limite de puissance, quantifications de gguf-bench.com, endurance, modèle plus
gros que la carte. Le temps restant sert à répéter le protocole. Une étape en échec n'arrête pas les suivantes ;
relancé, le programme reprend où il en était.
Avec --etapes, seules ces étapes sont faites, dans cet ordre, et plus aucun test ne commence après la durée prévue. Résultats : une ligne JSON par test dans nuit-<carte>.jsonl.
"""

import argparse
import importlib.util
import json
import os
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

ICI = Path(__file__).resolve().parent
BANC, MODELES = Path("/home/llm/bench"), Path("/home/llm/models")


def charger(nom, chemin):
    spec = importlib.util.spec_from_file_location(nom, chemin)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bc = charger("bench_carte", ICI / "bench-carte.py")
tl = charger("telecharger", ICI.parent / "telecharger.py")
CATALOGUE = {f"{m['nom']} {m['quantification']}": {"nom": f"{m['nom']} {m['quantification']}", "reference": m["protocole"] == "reference", **m["fichiers"][0]}
             for m in tl.MODELES if m["protocole"] != "non"}
VARIES = ["gpt-oss 20B MXFP4", "Qwen3.5 9B Q4_K_M", "Gemma 4 26B-A4B UD-Q4_K_M", "Qwen3.6 35B-A3B UD-Q4_K_M", "Qwen3.8 27B Q4_K_M"]


class Nuit:
    def __init__(self, heures, choix=(), sans=""):
        self.choix, self.sans = choix, sans
        self.debut, self.fin = time.time(), time.time() + heures * 3600
        lignes = subprocess.run([str(ICI / "mesurer.sh"), "--essai"], capture_output=True, text=True, check=True).stdout.split("\n")
        self.moteurs = []
        for li in lignes:
            if li.startswith("./bench-carte.py") and "--temoin" not in li:
                mots = shlex.split(li)[1:]
                a = SimpleNamespace(device=None, repetitions=3, temoin=False, **{k[2:].replace("-", "_"): v for k, v in zip(mots[::2], mots[1::2], strict=True) if k != "--device"})
                a.device = mots[mots.index("--device") + 1] if "--device" in mots else None
                a.llama = bc.llama_cpp(a)
                self.moteurs.append(a)
        if not self.moteurs:
            sys.exit("aucun moteur utilisable : " + " / ".join(lignes))
        self.principal, self.carte, self.pci = self.moteurs[0], self.moteurs[0].carte, self.moteurs[0].pci
        self.sortie = BANC / f"nuit-{self.carte}"
        self.sortie.mkdir(exist_ok=True)
        self.resultats, self.journal = self.sortie / f"nuit-{self.carte}.jsonl", self.sortie / "journal.log"
        self.faits = {self.cle(d) for d in map(json.loads, filter(None, bc.lire(self.resultats).split("\n")))}
        self.puissance, self.etape, self.pannes = None, "", {}

    @staticmethod
    def cle(d):
        return d["etape"], d["moteur"], d["modele"], d["test"], d["passe"]

    def dire(self, texte):
        with open(self.journal, "a", encoding="utf-8") as f:
            f.write(time.strftime("[nuit %H:%M:%S] ") + texte + "\n")

    def suivre(self, *lignes):
        (BANC / "courante").write_text("\n".join(str(x) for x in lignes) + "\n", encoding="utf-8")

    def ecrire(self, d):
        with open(self.resultats, "a", encoding="utf-8") as f:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
        self.faits.add(self.cle(d))

    def test(self, a, modele, nom, options, passe=1, prefixe="", repetitions=3, delai=900):
        """Un lancement de llama-bench, sauté s'il est déjà fait ou si le moteur ne répond plus."""
        if (self.etape, a.moteur, modele["nom"], nom, passe) in self.faits or self.pannes.get(a.moteur, 0) >= 4 or (self.choix and time.time() >= self.fin):
            return None
        self.dire(f"début | {modele['nom']} | {a.moteur} | {nom}")
        b = SimpleNamespace(**{**vars(a), "bin": prefixe + a.bin, "repetitions": repetitions})
        r = {"etape": self.etape, "reglage": prefixe.strip(), **bc.mesurer(b, self.puissance, modele, MODELES / modele["fichier"], nom, options, passe, delai)}
        self.ecrire(r)
        self.pannes[a.moteur] = self.pannes.get(a.moteur, 0) + 1 if not r["ok"] and "délai" in r["erreur"] else 0
        self.dire(f"résultat | {modele['nom']} | {a.moteur} | {nom} | " + (f"{r['moyenne']:.1f} | {r['watts'] or 0:.0f}" if r["ok"] else "échec : " + r["erreur"]))
        return r

    # étapes

    def protocole(self):
        """Protocole commun, avec son propre journal et son tableau de bord."""
        termine = list(BANC.glob(f"protocole-{self.carte}/carte-{self.carte}-{self.moteurs[-1].moteur}-*-temoin-*.jsonl"))  # le dernier fichier écrit
        if termine or (self.carte == "arc-pro-b70"):
            return
        subprocess.run([str(ICI / "mesurer.sh")], check=False)

    def vulkan(self):
        """Ce que coûtent ou rapportent les chemins accélérés du moteur Vulkan sur cette carte."""
        for a in (m for m in self.moteurs if m.moteur == "vulkan"):
            for nom in ("Llama 2 7B Q4_0", "Qwen3.5 9B Q4_K_M", "gpt-oss 20B MXFP4", "Qwen3.8 27B Q4_K_M"):
                for titre, prefixe in (("par défaut", ""), ("sans coopmat", "env GGML_VK_DISABLE_COOPMAT=1 "), ("sans produit entier", "env GGML_VK_DISABLE_INTEGER_DOT_PRODUCT=1 "),
                                       ("sans les deux", "env GGML_VK_DISABLE_COOPMAT=1 GGML_VK_DISABLE_INTEGER_DOT_PRODUCT=1 ")):
                    self.test(a, CATALOGUE[nom], f"pp512, {titre}", "-p 512 -n 0 -fa 1", prefixe=prefixe)
                    self.test(a, CATALOGUE[nom], f"pp4096, {titre}", "-p 4096 -n 0 -fa 1 -ub 2048", prefixe=prefixe)

    def serveur(self):
        """llama-server avec les réglages d'usage : les deux listes de la B70, même version de llama.cpp (b13665), moteur de cette carte."""
        for liste, ctx in (("liste-2026-12-24-arc-b70-autres.txt", 65536), ("liste-2026-12-24-arc-b70.txt", 131072)):
            sortie = self.sortie / ("serveur-" + ("autres" if "autres" in liste else "moe"))
            if (sortie / "fini").exists():
                continue
            lignes, vk = [], next((m for m in self.moteurs if m.moteur == "vulkan"), None)
            for li in (ICI.parent / liste).read_text(encoding="utf-8").split("\n"):
                if not li.strip() or li.startswith("#"):
                    continue
                nom, binaire, *reste = (x.strip() for x in li.split(" | "))
                a = vk if "-vulkan-" in nom else self.principal
                if a is None or (self.sans and re.search(self.sans, nom)):
                    continue
                if a.moteur != "sycl":
                    binaire = "/home/llm/llama.cpp/build/bin/llama-server"
                reste[1] = re.sub(r"--device \S+ ?", "", reste[1]) + (f" --device {a.device.replace('/', ',')}" if a.device else "")
                lignes.append(" | ".join([nom.replace("-sycl-", f"-{a.moteur}-"), binaire, *reste]))
            self.bench_spec(sortie, lignes, ctx)

    def bench_spec(self, sortie, lignes, ctx):
        """Lance bench-spec.sh sur ces configurations ; « fini » évite de les refaire à la reprise."""
        if not lignes:  # toutes laissées de côté par --sans
            return
        sortie.mkdir(exist_ok=True)
        (sortie / "liste.txt").write_text("\n".join(lignes) + "\n", encoding="utf-8")
        self.suivre(sortie / "journal.log", sortie / "liste.txt", sortie)
        with open(sortie / "journal.log", "w", encoding="utf-8") as j:
            r = subprocess.run(["bash", str(BANC / "bench-spec.sh"), str(sortie / "liste.txt"), str(sortie)], env={**os.environ, "CTX_MESURE": str(ctx)},
                               stdout=j, stderr=subprocess.STDOUT, check=False, timeout=3 * 3600)
        if r.returncode == 0:
            (sortie / "fini").touch()
        self.suivre(self.journal, self.journal, self.sortie)

    def contexte(self):
        """Vitesse quand le contexte se remplit, jusqu'à 65 536 tokens."""
        for nom in VARIES:
            for a in self.moteurs:
                for d in (0, 4096, 8192, 32768, 65536):
                    self.test(a, CATALOGUE[nom], f"tg64@{d}", f"-p 0 -n 64 -fa 1 -ub 2048 -d {d}", delai=1500)
                    self.test(a, CATALOGUE[nom], f"pp2048@{d}", f"-p 2048 -n 0 -fa 1 -ub 2048 -d {d}", delai=1500)

    def simultanees(self):
        """Débit total avec 1 à 32 requêtes en même temps : 512 tokens lus, 128 écrits par requête."""
        for nom in VARIES:
            for a in self.moteurs:
                m, test = CATALOGUE[nom], "simultanées 1 à 32, à chaud"
                if (self.etape, a.moteur, nom, test, 1) in self.faits or (self.choix and time.time() >= self.fin):
                    continue
                self.dire(f"début | {nom} | {a.moteur} | {test}")
                c = [*shlex.split(a.bin.replace("llama-bench", "llama-batched-bench")), "-m", str(MODELES / m["fichier"]), "-ngl", "99", "-c", "20480", "-b", "2048", "-ub", "512",
                     "-fa", "on", "-npp", "512", "-ntg", "128", "-npl", "1,2,4,8,16,32,1,2,4,8,16,32", "--output-format", "jsonl", *(["-dev", a.device.replace("/", ",")] if a.device else [])]  # llama-bench sépare les cartes par /, les autres programmes par une virgule
                try:
                    r = subprocess.run(c, capture_output=True, text=True, check=False, timeout=1200)
                    points = [json.loads(li) for li in r.stdout.split("\n") if li.startswith("{")][6:]  # premier tour : Vulkan compile ses programmes
                    erreur = "" if points else r.stderr[-300:]
                except subprocess.TimeoutExpired:
                    points, erreur = [], "délai dépassé"
                self.ecrire({"etape": self.etape, "carte": self.carte, "moteur": a.moteur, "llama_cpp": f"b{a.llama['build']}", "modele": nom, "fichier": m["fichier"], "test": test, "passe": 1,
                             "ok": bool(points), "points": points, "erreur": erreur})
                self.dire(f"résultat | {nom} | {a.moteur} | {test} | " + (f"{max(x['speed_tg'] for x in points):.1f} | 0" if points else "échec"))

    def partage(self):
        """Deux cartes : couches réparties l'une après l'autre (layer), ou chaque calcul partagé entre les deux (row, tensor)."""
        for a in (m for m in self.moteurs if m.device and "/" in m.device):
            for nom in VARIES:
                for sm in ("layer", "row", "tensor"):
                    self.test(a, CATALOGUE[nom], f"tg128, {sm}", f"-p 0 -n 128 -fa 1 -sm {sm}")
                    self.test(a, CATALOGUE[nom], f"pp4096, {sm}", f"-p 4096 -n 0 -fa 1 -ub 2048 -sm {sm}")
            nom, test = "gpt-oss 20B MXFP4", "une copie par carte, simultanées 1 à 16, à chaud"
            if (self.etape, a.moteur, nom, test, 1) in self.faits:
                continue
            self.dire(f"début | {nom} | {a.moteur} | {test}")
            npl, m = "1,2,4,8,16", CATALOGUE[nom]
            copies = [subprocess.Popen([*shlex.split(a.bin.replace("llama-bench", "llama-batched-bench")), "-m", str(MODELES / m["fichier"]), "-ngl", "99", "-c", "10240", "-b", "2048", "-ub", "512", "-fa", "on",
                                        "-npp", "512", "-ntg", "128", "-npl", f"{npl},{npl}", "--output-format", "jsonl", "-dev", d], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) for d in a.device.split("/")]
            points = [[json.loads(li) for li in p.communicate()[0].split("\n") if li.startswith("{")][5:] for p in copies]
            ok = all(points)
            self.ecrire({"etape": self.etape, "carte": self.carte, "moteur": a.moteur, "llama_cpp": f"b{a.llama['build']}", "modele": nom, "fichier": m["fichier"], "test": test, "passe": 1,
                         "ok": ok, "points": points, "erreur": "" if ok else "une des copies a échoué"})
            self.dire(f"résultat | {nom} | {a.moteur} | {test} | " + (f"{sum(max(x['speed_tg'] for x in p) for p in points):.1f} | 0" if ok else "échec"))

    def reglages(self):
        """Taille de lot en lecture, précision du cache de contexte en génération."""
        for nom in VARIES:
            for a in self.moteurs:
                for ub in (512, 1024, 2048, 4096):
                    self.test(a, CATALOGUE[nom], f"pp4096, ub {ub}", f"-p 4096 -n 0 -fa 1 -b 4096 -ub {ub}")
                for kv in ("f16", "q8_0"):
                    self.test(a, CATALOGUE[nom], f"tg128@4096, cache {kv}", f"-p 0 -n 128 -fa 1 -d 4096 -ctk {kv} -ctv {kv}")

    def plafonds(self):
        """(valeurs à essayer en W, fonction de réglage), de la limite d'usine jusqu'à 200 W ; jamais au-dessus, et rien d'utile en dessous pour ces cartes."""
        if self.puissance.nvidia:
            v = [float(x) for x in bc.cmd("nvidia-smi", "-i", self.pci, "--query-gpu=power.default_limit,power.min_limit", "--format=csv,noheader,nounits").split("\n")[0].split(",")]

            def regler(w):
                return subprocess.run(["nvidia-smi", "-i", self.pci, "-pl", str(int(w))], capture_output=True, check=False).returncode == 0
        else:
            f = self.puissance.hwmon / "power1_cap"
            v = [int(bc.lire(f)) / 1e6, int(bc.lire(self.puissance.hwmon / "power1_cap_min") or 0) / 1e6]

            def regler(w):
                try:
                    f.write_text(str(int(w * 1e6)))
                except OSError:
                    return False
                time.sleep(1)
                return abs(int(bc.lire(f)) / 1e6 - w) < 3
        return sorted({w for k in (1, 0.9, 0.8, 0.7, 0.6, 0.5) if (w := max(round(v[0] * k), int(v[1]))) >= 200 or k == 1}, reverse=True), regler

    def consommation(self):
        """Vitesse selon la limite de puissance de la carte, remise ensuite à sa valeur d'usine."""
        valeurs, regler = self.plafonds()
        try:
            for w in valeurs:
                if not regler(w):
                    self.dire(f"limite de {w} W refusée par la carte")
                    continue
                for nom in ("gpt-oss 20B MXFP4", "Gemma 4 26B-A4B UD-Q4_K_M", "Qwen3.6 35B-A3B UD-Q4_K_M", "Qwen3.8 27B Q4_K_M"):
                    for a in self.moteurs:
                        self.test(a, CATALOGUE[nom], f"tg128, limite {w} W", "-p 0 -n 128 -fa 1")
                        self.test(a, CATALOGUE[nom], f"pp4096, limite {w} W", "-p 4096 -n 0 -fa 1 -ub 2048")
        finally:
            regler(valeurs[0])

    def quantifications(self):
        """Vitesse des quantifications dont gguf-bench.com mesure la qualité : un modèle dense, un MoE."""
        connus = {f["sha256"]: MODELES / f["fichier"] for m in tl.MODELES for f in m["fichiers"]}
        limite, prets = time.time() + 5400, []
        for q in json.loads((ICI / "quantifications.json").read_text(encoding="utf-8")):
            if not q["modele"].startswith(("Qwen 3.5 9B", "Qwen 3.6 35B")) or q["taille"] > 30e9:  # ne tiendrait pas dans 32 Go
                continue
            nom = q["fichier_hf"].split("/")[-1]
            cible = MODELES / "quantifications" / nom
            cible.parent.mkdir(exist_ok=True)
            if not cible.exists() and q["sha256"] in connus and connus[q["sha256"]].exists():
                os.link(connus[q["sha256"]], cible)
            if not cible.exists() and time.time() < limite and shutil.disk_usage(MODELES).free > q["taille"] + 15e9:
                self.dire(f"téléchargement | {nom} | {q['taille'] / 1e9:.1f} Go")
                tmp = cible.with_suffix(".partiel")
                r = subprocess.run(["curl", "-sfL", "-C", "-", "--retry", "5", "--speed-limit", "1000000", "--speed-time", "30", "-o", str(tmp), tl.lien(q)], check=False)
                if r.returncode == 0 and tl.empreinte(tmp) == q["sha256"]:
                    tmp.rename(cible)
                else:
                    self.dire(f"téléchargement en échec : {nom}")
                    tmp.unlink(missing_ok=True)
            if cible.exists():
                prets.append({"nom": f"{q['modele'].split(' MTP')[0].replace(' Dense', '')} {q['quantification']}", "fichier": f"quantifications/{nom}", "depot": q["depot"], "revision": q["revision"]})
        time.sleep(30)
        for m in prets:
            for a in self.moteurs:
                for nom, o in bc.TESTS[:3]:
                    self.test(a, m, nom, o)

    def endurance(self):
        """Une heure de génération sans pause : la vitesse tient-elle quand la carte est chaude ?"""
        m = CATALOGUE["Qwen3.8 27B Q4_K_M"]
        essai = self.test(self.principal, m, "calibrage", "-p 0 -n 128 -fa 1")
        vitesse = essai["moyenne"] if essai and essai["ok"] else 25
        t0 = time.time()
        r = self.test(self.principal, m, "endurance 1 h", "-p 0 -n 128 -fa 1", repetitions=max(10, int(3600 * vitesse / 128)), delai=5400)
        if r:
            minutes = {}
            for t, w, c in self.puissance.entre(t0, time.time()):
                minutes.setdefault(int((t - t0) // 60), []).append((w, c))
            with open(self.sortie / "endurance.csv", "w", encoding="utf-8") as f:
                f.write("minute,watts,temp_max\n" + "".join(f"{k},{statistics.mean(x[0] for x in v):.1f},{max(x[1] for x in v):.0f}\n" for k, v in minutes.items()))

    def attente(self):
        """Mistral 5 Nano déborde sur la RAM : les mêmes configurations, avec des threads du processeur qui restent éveillés entre deux calculs.

        libgomp, la bibliothèque OpenMP de GCC, les endort trop tôt ; llama.cpp ne règle que celle d'Intel (KMP_BLOCKTIME).
        Le détail est donc mesuré sur un moteur compilé avec GCC : Vulkan pour une carte Intel, où SYCL utilise celle d'Intel.
        """
        moteur = next((m.moteur for m in self.moteurs if m.moteur != "sycl"), self.principal.moteur)
        sortie, moe = self.sortie / "serveur-attente", self.sortie / "serveur-moe"
        if not (moe / "liste.txt").exists():
            return
        sortie.mkdir(exist_ok=True)

        def enrober(nom, variable, binaire):
            f = sortie / f"{Path(binaire).name}-{nom}"
            f.write_text(f'#!/bin/sh\n{variable} exec {binaire} "$@"\n', encoding="utf-8")
            f.chmod(0o755)
            return str(f)

        attentes = {"actif": "OMP_WAIT_POLICY=active", "tours-3M": "GOMP_SPINCOUNT=3000000", "tours-30M": "GOMP_SPINCOUNT=30000000"}
        connu = any(f.parent.parent != self.sortie for f in BANC.glob("nuit-*/serveur-attente/repos.csv"))  # processeur déjà mesuré avec une autre carte
        if connu:
            del attentes["tours-30M"]
        faites = {d["name"] for f in moe.glob("spec-*.jsonl") for d in map(json.loads, filter(None, bc.lire(f).split("\n"))) if d["ok"]}
        base = {li.split(" | ")[0]: li.split(" | ")[1:] for li in (moe / "liste.txt").read_text(encoding="utf-8").split("\n") if li.split(" | ")[0] in faites}
        reference, lignes = f"nano-iq3-{moteur}-fit", []
        for nom, (binaire, *reste) in base.items():
            if "-sycl-" in nom:
                continue
            if nom.startswith("nano-") or nom == f"qwen4-{moteur}-fit":  # Qwen4, entier dans 32 Go, sert de témoin
                lignes += [" | ".join([f"{nom}-{k}", enrober(k, v, binaire), *reste]) for k, v in attentes.items() if k == "actif" or nom == reference]
        if reference in base and not connu:
            binaire, ctx, options, tirage = base[reference]
            seul = re.sub(r"--device \S+ ?", "", options) + " --device none -fit off -ngl 0"
            lignes.append(" | ".join(["nano-iq3-processeur-actif", enrober("actif", attentes["actif"], binaire), ctx, seul, tirage]))
        if not (sortie / "fini").exists():
            self.bench_spec(sortie, lignes, 131072)
        if reference in base and not connu:
            self.repos(sortie, {"par défaut": binaire, **{k: enrober(k, v, binaire) for k, v in attentes.items()}}, ctx, options)

    def mtp(self):
        """Tokens proposés d'avance (MTP) : les configurations de llama-server qui ont marché et dont le modèle a une couche MTP, threads éveillés."""
        sortie = self.sortie / "serveur-mtp"
        if (sortie / "fini").exists():
            return
        sortie.mkdir(exist_ok=True)
        couches = {"Qwen4-35B-A3B-Uncensored-Q4_K_M": "qwen4-35b-a3b-uncensored/mtp-Qwen4-35B-A3B-Uncensored-Q8_0.gguf",
                   "Qwen4-35B-A3B-UD-Q4_K_M": "qwen4-35b-a3b/mtp-Qwen4-35B-A3B-Q8_0.gguf", "NemoChonk-Nano": "mistral5-nano/mtp-NemoChonk-Nano-95B-A7B-Preview-Q8_0.gguf"}
        lignes = []
        for d in ("serveur-moe", "serveur-autres"):
            if not (self.sortie / d / "liste.txt").exists():
                continue
            faites = {x["name"] for f in (self.sortie / d).glob("spec-*.jsonl") for x in map(json.loads, filter(None, bc.lire(f).split("\n"))) if x["ok"]}
            for li in filter(None, (self.sortie / d / "liste.txt").read_text(encoding="utf-8").split("\n")):
                nom, binaire, ctx, options, *tirage = li.split(" | ")
                couche = next((f"-md {MODELES / f} " for k, f in couches.items() if k in options), None)
                if nom.startswith("qwen3.6-27b-"):  # la couche MTP est dans un autre fichier du même modèle
                    options, couche = options.replace("/qwen3.6-27b.gguf", "/qwen3.6-27b-mtp-udq4kxl.gguf"), ""
                if nom not in faites or couche is None:
                    continue
                f = sortie / f"{Path(binaire).name}-tours-3M"
                f.write_text(f'#!/bin/sh\nGOMP_SPINCOUNT=3000000 exec {binaire} "$@"\n', encoding="utf-8")
                f.chmod(0o755)
                lignes.append(" | ".join([nom.removesuffix("-std") + "-mtp", str(f), ctx, f"{options} {couche}--spec-type draft-mtp --spec-draft-n-max 3", *tirage]))
        if lignes:
            self.bench_spec(sortie, lignes, 131072)

    def repos(self, sortie, binaires, ctx, options):
        """Puissance du processeur après une réponse : des threads qui restent éveillés consomment aussi quand le serveur ne fait rien."""
        rapl = Path("/sys/class/powercap/intel-rapl:0")
        tour = int(bc.lire(rapl / "max_energy_range_uj"))  # le compteur repart de zéro

        def watts(duree):
            a, t = int(bc.lire(rapl / "energy_uj")), time.time()
            time.sleep(duree)
            return (int(bc.lire(rapl / "energy_uj")) - a) % tour / 1e6 / (time.time() - t)

        f = sortie / "repos.csv"
        faites = {li.split(",")[0] for li in bc.lire(f).split("\n")}
        if set(binaires) <= faites:
            return
        time.sleep(20)
        vide = watts(20)
        if not f.exists():
            f.write_text(f"attente,secondes,cpu_w\nsans serveur,0,{vide:.1f}\n", encoding="utf-8")
        for nom, binaire in ((n, b) for n, b in binaires.items() if n not in faites):
            lignes, journal = [], sortie / f"repos-{nom.replace(' ', '-')}.log"
            self.dire(f"début | repos | {nom}")
            with open(journal, "w", encoding="utf-8") as j, subprocess.Popen([binaire, *shlex.split(options), "--ctx-size", ctx, "--host", "127.0.0.1", "--port", "18099"], stdout=j, stderr=j) as serveur:
                try:
                    pret = subprocess.run(["curl", "-sf", "--retry", "150", "--retry-all-errors", "--retry-delay", "2", "-o", "/dev/null", "http://127.0.0.1:18099/health"], check=False).returncode == 0
                    corps = json.dumps({"prompt": "Raconte une histoire.", "n_predict": 128, "ignore_eos": True})
                    if pret and subprocess.run(["curl", "-sf", "-m", "120", "-o", "/dev/null", "-d", corps, "http://127.0.0.1:18099/completion"], check=False).returncode == 0:
                        t0, w = time.time(), None
                        while (passe := time.time() - t0) < 60 or (w > vide * 1.3 and passe < 600):
                            w = watts(5)
                            lignes.append(f"{nom},{time.time() - t0:.0f},{w:.1f}")
                finally:
                    serveur.terminate()
            self.dire(f"résultat | repos | {nom} | " + (lignes[-1] if lignes else "échec, voir " + journal.name))
            with open(f, "a", encoding="utf-8") as sortie_csv:
                sortie_csv.writelines(li + "\n" for li in lignes)

    def repetitions(self):
        """Le protocole de référence, repris jusqu'à la fin du temps prévu."""
        passe = 2
        while time.time() < self.fin:
            avant = len(self.faits)
            for a in self.moteurs:
                for m in CATALOGUE.values():
                    for nom, o in bc.TESTS_REFERENCE if m["reference"] else bc.TESTS:
                        if time.time() >= self.fin:
                            return
                        self.test(a, m, nom, o, passe=passe)
            passe += 1
            if len(self.faits) == avant and all(self.pannes.get(a.moteur, 0) >= 4 for a in self.moteurs):
                return

    def derouler(self):
        etapes = [(self.protocole, "protocole commun"), (self.vulkan, "réglages de Vulkan"), (self.serveur, "llama-server"), (self.contexte, "contexte long"),
                  (self.simultanees, "requêtes simultanées"), (self.partage, "partage entre deux cartes"),
                  (self.reglages, "taille de lot et cache"), (self.consommation, "limite de puissance"),
                  (self.quantifications, "quantifications"), (self.endurance, "endurance"), (self.attente, "modèle plus gros que la carte"),
                  (self.mtp, "tokens proposés d'avance"),
                  (self.repetitions, "répétitions du protocole")]
        if self.choix:
            etapes = etapes[:1] + [next(e for e in etapes if e[0].__name__ == c) for c in self.choix]
        gouverneurs = {f: bc.lire(f) for f in bc.CPU.glob("cpu[0-9]*/cpufreq/scaling_governor")}
        self.dire(f"programme | {self.carte} | {self.debut:.0f} | {self.fin:.0f}")
        self.puissance = bc.Puissance(self.pci)
        self.puissance.start()
        try:
            for i, (f, titre) in enumerate(etapes, 1):
                self.etape = f.__name__
                self.dire(f"étape | {i} | {len(etapes)} | {titre}")
                try:
                    if f == self.protocole:
                        f()
                        self.suivre(self.journal, self.journal, self.sortie)
                        for g in gouverneurs:
                            g.write_text("performance")
                        time.sleep(10)
                        for a in self.moteurs:
                            (self.sortie / f"env-{a.moteur}.json").write_text(json.dumps(bc.environnement(a), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
                    else:
                        f()
                except Exception as ex:  # noqa: BLE001 -- une étape en échec ne doit pas perdre la nuit
                    self.dire(f"étape en échec : {type(ex).__name__} {ex}")
                    self.suivre(self.journal, self.journal, self.sortie)
        finally:
            for g, v in gouverneurs.items():
                g.write_text(v)
        self.dire(f"terminé après {(time.time() - self.debut) / 3600:.1f} h, {len(self.faits)} tests")
        with open(self.journal, "a", encoding="utf-8") as f:
            f.write("FIN\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--heures", type=float, default=8.5)
    p.add_argument("--etapes", default="", help="étapes à faire, séparées par des virgules : vulkan, serveur, contexte, simultanees, reglages, consommation, quantifications, endurance, attente, mtp, partage, repetitions")
    p.add_argument("--sans", default="", help="expression régulière : configurations de llama-server à laisser de côté")
    p.add_argument("--cartes", default="1", help="nombre de cartes identiques sur lesquelles répartir chaque modèle")
    p.add_argument("--moteurs", default="", help="moteurs à mesurer, séparés par des virgules ; tous par défaut")
    o = p.parse_args()
    if os.geteuid() != 0:
        sys.exit("à lancer en root : gouverneur du processeur, capteurs et limite de puissance")
    os.environ.update(CARTES=o.cartes, CUDA_DEVICE_ORDER="PCI_BUS_ID", **({"MOTEURS": o.moteurs.replace(",", " ")} if o.moteurs else {}))  # lus par mesurer.sh
    Nuit(o.heures, [x for x in o.etapes.split(",") if x], o.sans).derouler()
