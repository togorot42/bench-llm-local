#!/usr/bin/env python3
"""Protocole commun à toutes les cartes : llama-bench, répété, avec la consommation.

sudo ./bench-carte.py --carte arc-b70 --moteur sycl --pci 0000:03:00.0 --bin /chemin/llama-bench \\
     --compilation /chemin/llama.cpp/build --dossier-modeles /chemin/models --sortie resultats [--device Vulkan1] [--temoin]

Version de llama.cpp : toutes les cartes sont mesurées avec celle de version.json ; le script refuse les autres. Avec
--temoin, il accepte une autre version et ne passe que les quatre modèles témoins : l'écart entre deux versions est
ainsi mesuré sur chaque carte, au lieu d'être attribué à la carte. Le numéro de version figure dans le nom du fichier
et dans chaque résultat, les options de compilation dans env-*.json.
Modèles : ceux de ../modeles.json marqués pour le protocole (../telecharger.py les récupère).
Chaque test est lancé seul et répété trois fois. --passes 2 refait toute la série dans l'ordre inverse, pour repérer une dérive.
Le script refuse de mesurer si la machine n'est pas au repos, passe le processeur en mode performance puis rétablit
son réglage, vérifie l'empreinte des modèles et relève la puissance de la carte dix fois par seconde.
Résultats : une ligne JSON par test et par passe, plus un fichier env-*.json qui décrit la machine.
"""

import argparse
import hashlib
import json
import os
import re
import shlex
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

CPU = Path("/sys/devices/system/cpu")
# (nom, options) : le premier est celui des tableaux publics de llama.cpp, les autres imitent l'usage réel
TESTS_REFERENCE = [("pp512", "-p 512 -n 0 -fa 0"), ("tg128", "-p 0 -n 128 -fa 0"), ("pp512-fa", "-p 512 -n 0 -fa 1"), ("tg128-fa", "-p 0 -n 128 -fa 1")]
TESTS = [("pp512", "-p 512 -n 0 -fa 1"), ("tg128", "-p 0 -n 128 -fa 1"), ("pp4096", "-p 4096 -n 0 -fa 1 -ub 2048"),
         ("tg128@16k", "-p 0 -n 128 -fa 1 -d 16384")]


def lire(p):
    try:
        return Path(p).read_text(errors="replace").strip()
    except (OSError, TypeError):
        return ""


def cmd(*a):
    try:
        return subprocess.run(a, capture_output=True, text=True, check=False, timeout=60).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def journal(m):
    print(time.strftime("[protocole %H:%M:%S]"), m, flush=True)


class Puissance(threading.Thread):
    """Puissance de la carte en W, avec l'heure de chaque relevé. NVIDIA : nvidia-smi. Intel et AMD : hwmon."""

    def __init__(self, pci):
        super().__init__(daemon=True)
        self.releves, self.pci, self.cartes = [], pci, len(pci.split(","))  # plusieurs cartes : puissance totale, température la plus haute
        self.nvidia = lire(f"/sys/bus/pci/devices/{pci.split(',')[0]}/vendor") == "0x10de"
        self.hwmon = next(Path(f"/sys/bus/pci/devices/{pci}/hwmon").glob("hwmon*"), None) if not self.nvidia else None

    def run(self):
        if self.nvidia:
            with subprocess.Popen(["nvidia-smi", "-i", self.pci, "--query-gpu=power.draw.instant,temperature.gpu",
                                   "--format=csv,noheader,nounits", "-lms", "100"], stdout=subprocess.PIPE, text=True) as p:
                lot = []
                for li in p.stdout:  # une ligne par carte à chaque relevé
                    lot.append([float(x) for x in li.split(",")])
                    if len(lot) == self.cartes:
                        self.releves.append((time.time(), sum(x[0] for x in lot), max(x[1] for x in lot)))
                        lot = []
            return
        avant = None
        while self.hwmon:
            t, uj, uw = time.time(), lire(self.hwmon / "energy1_input"), lire(self.hwmon / "power1_average") or lire(self.hwmon / "power1_input")
            temp = max((int(v) for v in (lire(f) for f in self.hwmon.glob("temp*_input")) if v.isdigit()), default=0) / 1000
            if uj.isdigit():
                if avant and int(uj) >= avant[1]:
                    self.releves.append((t, (int(uj) - avant[1]) / 1e6 / (t - avant[0]), temp))
                avant = (t, int(uj))
            elif uw.isdigit():
                self.releves.append((t, int(uw) / 1e6, temp))
            time.sleep(0.1)

    def entre(self, debut, fin):
        return [r for r in list(self.releves) if debut <= r[0] <= fin]


def llama_cpp(a):
    """Version annoncée par le binaire, options de compilation et état des sources."""
    v = subprocess.run([*shlex.split(a.bin), "--version"], capture_output=True, text=True, check=False)
    m = re.search(r"build (\d+), commit (\w+)|version: (\d+) \((\w+)\)", v.stdout + v.stderr)
    if not m:
        sys.exit(f"version de llama.cpp illisible : {a.bin}")
    compilateur = re.search(r"built with (.+)", v.stdout + v.stderr)
    cache = re.findall(r"^((?:GGML_\w+|CMAKE_BUILD_TYPE|CMAKE_(?:C|CXX|CUDA)_(?:COMPILER|FLAGS)|CMAKE_CUDA_ARCHITECTURES|AMDGPU_TARGETS)):\w+=(.+)$",
                       lire(Path(a.compilation) / "CMakeCache.txt"), re.MULTILINE)
    if not cache:
        sys.exit(f"{a.compilation} : pas de CMakeCache.txt")
    git = ("git", "-c", "safe.directory=*", "-C", a.compilation)
    return {"build": int(m[1] or m[3]), "commit": m[2] or m[4], "compilateur": compilateur[1] if compilateur else "",
            "options": {k: v for k, v in cache if v not in ("OFF", "")}, "sources": cmd(*git, "rev-parse", "HEAD"),
            "sources_modifiees": cmd(*git, "diff", "HEAD")}


def environnement(a):
    pci = a.pci.split(",")
    d = Path(f"/sys/bus/pci/devices/{pci[0]}")
    dossiers = [Path(f"/sys/bus/pci/devices/{q}").resolve() for q in pci]
    liens = [f"{lire(p / 'current_link_speed')} x{lire(p / 'current_link_width')}" for r in dossiers for p in (r, *list(r.parents)[:3])
             if lire(p / "current_link_width")]
    return {
        "date": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "carte": a.carte, "moteur": a.moteur, "device": a.device,
        "pci": "\n".join(cmd("lspci", "-nn", "-s", q) for q in pci), "fabricant": " / ".join(re.findall(r"Subsystem: (.+)", "\n".join(cmd("lspci", "-nnv", "-s", q) for q in pci))),
        "vbios": lire(d / "vbios_version"), "marque_memoire": lire(d / "mem_info_vram_vendor"), "liens_pcie": liens, "noyau": os.uname().release,
        "processeur": next((li.split(":")[1].strip() for li in lire("/proc/cpuinfo").split("\n") if li.startswith("model name")), ""),
        "memoire": re.findall(r"^\s(?:Size|Part Number|Configured Memory Speed): (?!No Module|Unknown)(.+)$", cmd("dmidecode", "-t", "memory"), re.MULTILINE),
        "rebar": re.findall(r"BAR \d: current size: \S+", "\n".join(cmd("lspci", "-vv", "-s", q) for q in pci)),
        "pilotes": cmd("dpkg-query", "-W", "-f", "${Package} ${Version}\n", "mesa-vulkan-drivers", "intel-opencl-icd", "libze-intel-gpu1", "libze1",
                       "firmware-amd-graphics", "amdrocm-core10.2-gfx1201", "nvidia-driver").split("\n"),
        "nvidia": cmd("nvidia-smi", "-i", a.pci, "--query-gpu=name,driver_version,vbios_version,ecc.mode.current,power.limit,memory.total", "--format=csv,noheader")
        if lire(d / "vendor") == "0x10de" else "",
        "limite_w": [int(lire(f)) / 1e6 for f in d.glob("hwmon/hwmon*/power1_cap") if lire(f).isdigit()],
        "llama_cpp": a.llama, "llama_bench": a.bin,
    }


def verifier_repos(attente=180):
    """La machine doit être au repos : aucun serveur de modèles, processeur libre à plus de 98 %."""
    for nom in ("llama-server", "llama-bench", "ollama", "vllm"):
        if cmd("pgrep", "-x", nom):
            sys.exit(f"{nom} tourne déjà : mesure refusée")
    fin = time.time() + attente
    while time.time() < fin:
        x = [int(v) for v in lire("/proc/stat").split("\n")[0].split()[1:9]]
        time.sleep(3)
        y = [int(v) for v in lire("/proc/stat").split("\n")[0].split()[1:9]]
        occupe = 1 - (y[3] - x[3]) / (sum(y) - sum(x))
        if occupe < 0.02:
            return
    sys.exit(f"processeur occupé à {occupe * 100:.0f} % : mesure refusée")


def empreinte(f):
    h = hashlib.sha256()
    with open(f, "rb") as g:
        while bloc := g.read(1 << 24):
            h.update(bloc)
    return h.hexdigest()


def mesurer(a, puissance, modele, fichier, nom, options, passe, delai=1800):
    c = [*shlex.split(a.bin), "-m", str(fichier), "-ngl", "99", "-r", str(a.repetitions), "-o", "json", *shlex.split(options)]
    if a.device:
        c += ["-dev", a.device]
    debut = time.time()
    try:
        r = subprocess.run(c, capture_output=True, text=True, check=False, timeout=delai)
    except subprocess.TimeoutExpired:
        r = subprocess.CompletedProcess(c, 1, "", f"error: délai de {delai} s dépassé")
    fin = time.time()
    base = {"carte": a.carte, "moteur": a.moteur, "llama_cpp": f"b{a.llama['build']}", "temoin": a.temoin, "modele": modele["nom"], "fichier": modele["fichier"], "depot": modele["depot"], "revision": modele["revision"],
            "test": nom, "passe": passe,
            "commande": " ".join(["llama-bench", "-m", modele["fichier"], *c[c.index(str(fichier)) + 1:]])}
    try:
        d = json.loads(r.stdout[r.stdout.index("["):])[0]
    except (ValueError, IndexError):
        erreurs = [li for li in r.stderr.split("\n") if re.search("error|failed|unable|out of memory", li, re.IGNORECASE)]
        return {**base, "ok": False, "erreur": " / ".join(erreurs[-2:])[:300] or f"code {r.returncode}"}
    utile = sum(d["samples_ns"]) / 1e9  # les répétitions occupent la fin du processus, juste avant sa fermeture
    lot = puissance.entre(max(debut, fin - 0.5 - utile), fin - 0.5)
    if nom.startswith("pp"):  # lecture : trop brève pour être située par la fin ; fenêtre de même durée, la plus chargée du processus
        tous = puissance.entre(debut, fin)
        lot = max(([y for y in tous if x[0] <= y[0] <= x[0] + max(utile, 0.3)] for x in tous if x[0] <= fin - max(utile, 0.3)),
                  key=lambda f: statistics.mean(y[1] for y in f), default=[])
    w = statistics.median(x[1] for x in lot) if len(lot) >= 3 else None
    return {**base, "ok": True, "ts": d["samples_ts"], "moyenne": d["avg_ts"], "ecart_type": d["stddev_ts"], "watts": w,
            "temp_max": max((x[2] for x in lot), default=None), "duree_s": utile, "build": d["build_number"], "commit": d["build_commit"],
            "gpu_info": d["gpu_info"], "backends": d["backends"], "n_ubatch": d["n_ubatch"], "type": d["model_type"], "taille": d["model_size"]}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for o in ("carte", "moteur", "pci", "bin", "compilation", "dossier-modeles", "sortie"):
        p.add_argument("--" + o, required=True)
    p.add_argument("--device")
    p.add_argument("--temoin", action="store_true", help="autre version de llama.cpp, modèles témoins seulement")
    p.add_argument("--repetitions", type=int, default=3)
    p.add_argument("--passes", type=int, default=1)
    p.add_argument("--seulement", help="expression régulière sur le nom du modèle")
    a = p.parse_args()
    if os.geteuid() != 0:
        sys.exit("à lancer en root : gouverneur du processeur et capteurs")
    ici = Path(__file__).resolve().parent
    version = json.loads((ici / "version.json").read_text(encoding="utf-8"))
    a.llama = llama_cpp(a)
    conforme = a.llama["build"] == version["reference"]["build"] and a.llama["commit"].startswith(version["reference"]["commit"][:7])
    if conforme == a.temoin:
        sys.exit(f"llama.cpp b{a.llama['build']} ({a.llama['commit']}) : " + ("version de référence, retirer --temoin" if conforme else
                 f"la référence est b{version['reference']['build']} ; ajouter --temoin pour mesurer l'écart entre versions"))
    sortie = Path(a.sortie)
    sortie.mkdir(parents=True, exist_ok=True)
    marque = f"{a.carte}-{a.moteur}-b{a.llama['build']}{'-temoin' if a.temoin else ''}-{time.strftime('%Y%m%d-%H%M')}"
    modeles = [{"nom": f"{m['nom']} {m['quantification']}", "reference": m["protocole"] == "reference", **m["fichiers"][0]}
               for m in json.loads(ici.with_name("modeles.json").read_text(encoding="utf-8")) if m["protocole"] != "non" and (not a.temoin or m["nom"] in version["temoin"])]
    modeles = [m for m in modeles if not a.seulement or re.search(a.seulement, m["nom"])]

    verifier_repos()
    for m in modeles:
        f = Path(a.dossier_modeles) / m["fichier"]
        temoin = sortie / f".verifie-{m['sha256'][:16]}"  # empreinte déjà contrôlée pour ce fichier, cette taille et cette date
        etat = f"{f} {f.stat().st_size} {f.stat().st_mtime_ns}"
        if lire(temoin) != etat:
            journal(f"empreinte de {m['fichier']}")
            if empreinte(f) != m["sha256"]:
                sys.exit(f"{f} : empreinte différente de celle du protocole")
            temoin.write_text(etat, encoding="utf-8")

    gouverneurs = {f: lire(f) for f in CPU.glob("cpu[0-9]*/cpufreq/scaling_governor")}
    puissance = Puissance(a.pci)
    puissance.start()
    try:
        for f in gouverneurs:
            f.write_text("performance")
        time.sleep(10)
        env = environnement(a)
        env["repos_w"] = round(statistics.median([x[1] for x in puissance.entre(time.time() - 8, time.time())] or [0]), 1)
        (sortie / f"env-{marque}.json").write_text(json.dumps(env, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        plan = [(m, n, o) for m in modeles for n, o in (TESTS_REFERENCE if m["reference"] else TESTS)]
        journal(f"campagne {a.moteur} b{a.llama['build']}{' témoin' if a.temoin else ''}")
        with open(sortie / f"carte-{marque}.jsonl", "w", encoding="utf-8") as res:
            for passe in range(1, a.passes + 1):
                for m, n, o in plan if passe % 2 else reversed(plan):
                    journal(f"début | {m['nom']} | {n} | passe {passe} sur {a.passes}")
                    r = mesurer(a, puissance, m, Path(a.dossier_modeles) / m["fichier"], n, o, passe)
                    res.write(json.dumps(r, ensure_ascii=False) + "\n")
                    res.flush()
                    journal(f"passe {passe} {m['nom']} {n} : " + (f"{r['moyenne']:.1f} ± {r['ecart_type']:.1f} tok/s, {r['watts'] or 0:.0f} W, "
                                                                 f"{r['temp_max']} °C" if r["ok"] else "ÉCHEC " + r["erreur"]))
    finally:
        for f, v in gouverneurs.items():
            f.write_text(v)
    journal(f"terminé : carte-{marque}.jsonl")


if __name__ == "__main__":
    main()
