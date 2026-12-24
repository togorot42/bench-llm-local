#!/usr/bin/env python3
"""Programme long sur la carte montée : au moins huit heures de mesures, sans intervention.

sudo ./nuit.py [--heures 8.5]

Enchaîne le protocole commun s'il manque pour cette carte, puis : réglages du moteur Vulkan, llama-server, contexte
long, requêtes simultanées, réglages, limite de puissance, quantifications de gguf-bench.com, endurance. Le temps
restant sert à répéter le protocole. Une étape en échec n'arrête pas les suivantes ; relancé, le programme reprend où
il en était. Résultats : une ligne JSON par test dans nuit-<carte>.jsonl.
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
    def __init__(self, heures):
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
        if (self.etape, a.moteur, modele["nom"], nom, passe) in self.faits or self.pannes.get(a.moteur, 0) >= 4:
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
        termine = [f for f in BANC.glob("protocole-*/carte-*vulkan-b13665-temoin*.jsonl") if f.name.startswith(f"carte-{self.carte}-")]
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
                if a is None:
                    continue
                if a.moteur != "sycl":
                    binaire = "/home/llm/llama.cpp/build/bin/llama-server"
                reste[1] = re.sub(r"--device \S+ ?", "", reste[1]) + (f" --device {a.device}" if a.device else "")
                lignes.append(" | ".join([nom.replace("-sycl-", f"-{a.moteur}-"), binaire, *reste]))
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
                m, test = CATALOGUE[nom], "simultanées 1 à 32"
                if (self.etape, a.moteur, nom, test, 1) in self.faits:
                    continue
                self.dire(f"début | {nom} | {a.moteur} | {test}")
                c = [*shlex.split(a.bin.replace("llama-bench", "llama-batched-bench")), "-m", str(MODELES / m["fichier"]), "-ngl", "99", "-c", "20480", "-b", "2048", "-ub", "512",
                     "-fa", "on", "-npp", "512", "-ntg", "128", "-npl", "1,2,4,8,16,32", "--output-format", "jsonl", *(["-dev", a.device] if a.device else [])]
                try:
                    r = subprocess.run(c, capture_output=True, text=True, check=False, timeout=1200)
                    points = [json.loads(li) for li in r.stdout.split("\n") if li.startswith("{")]
                    erreur = "" if points else r.stderr[-300:]
                except subprocess.TimeoutExpired:
                    points, erreur = [], "délai dépassé"
                self.ecrire({"etape": self.etape, "carte": self.carte, "moteur": a.moteur, "llama_cpp": f"b{a.llama['build']}", "modele": nom, "fichier": m["fichier"], "test": test, "passe": 1,
                             "ok": bool(points), "points": points, "erreur": erreur})
                self.dire(f"résultat | {nom} | {a.moteur} | {test} | " + (f"{max(x['speed_tg'] for x in points):.1f} | 0" if points else "échec"))

    def reglages(self):
        """Taille de lot en lecture, précision du cache de contexte en génération."""
        for nom in VARIES:
            for a in self.moteurs:
                for ub in (512, 1024, 2048, 4096):
                    self.test(a, CATALOGUE[nom], f"pp4096, ub {ub}", f"-p 4096 -n 0 -fa 1 -b 4096 -ub {ub}")
                for kv in ("f16", "q8_0"):
                    self.test(a, CATALOGUE[nom], f"tg128@4096, cache {kv}", f"-p 0 -n 128 -fa 1 -d 4096 -ctk {kv} -ctv {kv}")

    def plafonds(self):
        """(valeurs à essayer en W, fonction de réglage), de la limite d'usine vers le bas ; jamais au-dessus."""
        if self.puissance.nvidia:
            v = [float(x) for x in bc.cmd("nvidia-smi", "-i", self.pci, "--query-gpu=power.default_limit,power.min_limit", "--format=csv,noheader,nounits").split(",")]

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
        return sorted({max(round(v[0] * k), int(v[1])) for k in (1, 0.9, 0.8, 0.7, 0.6, 0.5)}, reverse=True), regler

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
                  (self.simultanees, "requêtes simultanées"), (self.reglages, "taille de lot et cache"), (self.consommation, "limite de puissance"),
                  (self.quantifications, "quantifications"), (self.endurance, "endurance"), (self.repetitions, "répétitions du protocole")]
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
                except Exception as ex:  # une étape en échec ne doit pas perdre la nuit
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
    o = p.parse_args()
    if os.geteuid() != 0:
        sys.exit("à lancer en root : gouverneur du processeur, capteurs et limite de puissance")
    Nuit(o.heures).derouler()
