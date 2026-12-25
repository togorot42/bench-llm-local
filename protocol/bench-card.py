#!/usr/bin/env python3
"""Common protocol for every card: llama-bench, repeated, with the power draw.

sudo ./bench-card.py --card arc-b70 --backend sycl --pci 0000:03:00.0 --bin /path/llama-bench \\
     --build-dir /path/llama.cpp/build --models-dir /path/models --output results [--device Vulkan1] [--control]

llama.cpp version: every card is measured with the one in version.json; the script refuses any other. With --control,
it accepts another version and runs the four control models only: the difference between two versions is then measured
on each card, instead of being credited to the card. The version number is in the file name and in every result, the
build options are in env-*.json.
Models: those marked for the protocol in ../models.json (../download.py fetches them).
Each test runs alone and is repeated three times. --passes 2 runs the whole series again in reverse order, to spot a drift.
The script refuses to measure if the machine is not idle, switches the processor to performance mode and restores its
setting afterwards, checks the checksum of the models and reads the power of the card ten times per second.
Results: one JSON line per test and per pass, plus an env-*.json file that describes the machine.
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
# (name, options): the first set is the one of the public llama.cpp tables, the second mimics real use
REFERENCE_TESTS = [("pp512", "-p 512 -n 0 -fa 0"), ("tg128", "-p 0 -n 128 -fa 0"), ("pp512-fa", "-p 512 -n 0 -fa 1"), ("tg128-fa", "-p 0 -n 128 -fa 1")]
TESTS = [("pp512", "-p 512 -n 0 -fa 1"), ("tg128", "-p 0 -n 128 -fa 1"), ("pp4096", "-p 4096 -n 0 -fa 1 -ub 2048"),
         ("tg128@16k", "-p 0 -n 128 -fa 1 -d 16384")]


def read(p):
    try:
        return Path(p).read_text(errors="replace").strip()
    except (OSError, TypeError):
        return ""


def cmd(*a):
    try:
        return subprocess.run(a, capture_output=True, text=True, check=False, timeout=60).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def log(m):
    print(time.strftime("[protocol %H:%M:%S]"), m, flush=True)


class Power(threading.Thread):
    """Power of the card in W, with the time of each reading. NVIDIA: nvidia-smi. Intel and AMD: hwmon."""

    def __init__(self, pci):
        super().__init__(daemon=True)
        self.readings, self.pci, self.cards = [], pci, len(pci.split(","))  # several cards: total power, highest temperature
        self.nvidia = read(f"/sys/bus/pci/devices/{pci.split(',')[0]}/vendor") == "0x10de"
        self.hwmon = next(Path(f"/sys/bus/pci/devices/{pci}/hwmon").glob("hwmon*"), None) if not self.nvidia else None

    def run(self):
        if self.nvidia:
            with subprocess.Popen(["nvidia-smi", "-i", self.pci, "--query-gpu=power.draw.instant,temperature.gpu",
                                   "--format=csv,noheader,nounits", "-lms", "100"], stdout=subprocess.PIPE, text=True) as p:
                batch = []
                for li in p.stdout:  # one line per card for each reading
                    batch.append([float(x) for x in li.split(",")])
                    if len(batch) == self.cards:
                        self.readings.append((time.time(), sum(x[0] for x in batch), max(x[1] for x in batch)))
                        batch = []
            return
        before = None
        while self.hwmon:
            t, uj, uw = time.time(), read(self.hwmon / "energy1_input"), read(self.hwmon / "power1_average") or read(self.hwmon / "power1_input")
            temp = max((int(v) for v in (read(f) for f in self.hwmon.glob("temp*_input")) if v.isdigit()), default=0) / 1000
            if uj.isdigit():
                if before and int(uj) >= before[1]:
                    self.readings.append((t, (int(uj) - before[1]) / 1e6 / (t - before[0]), temp))
                before = (t, int(uj))
            elif uw.isdigit():
                self.readings.append((t, int(uw) / 1e6, temp))
            time.sleep(0.1)

    def between(self, start, end):
        return [r for r in list(self.readings) if start <= r[0] <= end]


def llama_cpp(a):
    """Version reported by the binary, build options and state of the sources."""
    v = subprocess.run([*shlex.split(a.bin), "--version"], capture_output=True, text=True, check=False)
    m = re.search(r"build (\d+), commit (\w+)|version: (\d+) \((\w+)\)", v.stdout + v.stderr)
    if not m:
        sys.exit(f"cannot read the llama.cpp version: {a.bin}")
    compiler = re.search(r"built with (.+)", v.stdout + v.stderr)
    cache = re.findall(r"^((?:GGML_\w+|CMAKE_BUILD_TYPE|CMAKE_(?:C|CXX|CUDA)_(?:COMPILER|FLAGS)|CMAKE_CUDA_ARCHITECTURES|AMDGPU_TARGETS)):\w+=(.+)$",
                       read(Path(a.build_dir) / "CMakeCache.txt"), re.MULTILINE)
    if not cache:
        sys.exit(f"{a.build_dir}: no CMakeCache.txt")
    git = ("git", "-c", "safe.directory=*", "-C", a.build_dir)
    return {"build": int(m[1] or m[3]), "commit": m[2] or m[4], "compiler": compiler[1] if compiler else "",
            "options": {k: v for k, v in cache if v not in ("OFF", "")}, "sources": cmd(*git, "rev-parse", "HEAD"),
            "sources_diff": cmd(*git, "diff", "HEAD")}


def environment(a):
    pci = a.pci.split(",")
    d = Path(f"/sys/bus/pci/devices/{pci[0]}")
    folders = [Path(f"/sys/bus/pci/devices/{q}").resolve() for q in pci]
    links = [f"{read(p / 'current_link_speed')} x{read(p / 'current_link_width')}" for r in folders for p in (r, *list(r.parents)[:3])
             if read(p / "current_link_width")]
    return {
        "date": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "card": a.card, "backend": a.backend, "device": a.device,
        "pci": "\n".join(cmd("lspci", "-nn", "-s", q) for q in pci), "vendor": " / ".join(re.findall(r"Subsystem: (.+)", "\n".join(cmd("lspci", "-nnv", "-s", q) for q in pci))),
        "vbios": read(d / "vbios_version"), "memory_vendor": read(d / "mem_info_vram_vendor"), "pcie_links": links, "kernel": os.uname().release,
        "cpu": next((li.split(":")[1].strip() for li in read("/proc/cpuinfo").split("\n") if li.startswith("model name")), ""),
        "memory": re.findall(r"^\s(?:Size|Part Number|Configured Memory Speed): (?!No Module|Unknown)(.+)$", cmd("dmidecode", "-t", "memory"), re.MULTILINE),
        "rebar": re.findall(r"BAR \d: current size: \S+", "\n".join(cmd("lspci", "-vv", "-s", q) for q in pci)),
        "drivers": cmd("dpkg-query", "-W", "-f", "${Package} ${Version}\n", "mesa-vulkan-drivers", "intel-opencl-icd", "libze-intel-gpu1", "libze1",
                       "firmware-amd-graphics", "amdrocm-core10.2-gfx1201", "nvidia-driver").split("\n"),
        "nvidia": cmd("nvidia-smi", "-i", a.pci, "--query-gpu=name,driver_version,vbios_version,ecc.mode.current,power.limit,memory.total", "--format=csv,noheader")
        if read(d / "vendor") == "0x10de" else "",
        "limit_w": [int(read(f)) / 1e6 for f in d.glob("hwmon/hwmon*/power1_cap") if read(f).isdigit()],
        "llama_cpp": a.llama, "llama_bench": a.bin,
    }


def check_idle(wait=180):
    """The machine must be idle: no model server, processor more than 98% free."""
    for name in ("llama-server", "llama-bench", "ollama", "vllm"):
        if cmd("pgrep", "-x", name):
            sys.exit(f"{name} is already running: refusing to measure")
    end = time.time() + wait
    while time.time() < end:
        x = [int(v) for v in read("/proc/stat").split("\n")[0].split()[1:9]]
        time.sleep(3)
        y = [int(v) for v in read("/proc/stat").split("\n")[0].split()[1:9]]
        busy = 1 - (y[3] - x[3]) / (sum(y) - sum(x))
        if busy < 0.02:
            return
    sys.exit(f"processor {busy * 100:.0f}% busy: refusing to measure")


def checksum(f):
    h = hashlib.sha256()
    with open(f, "rb") as g:
        while block := g.read(1 << 24):
            h.update(block)
    return h.hexdigest()


def measure(a, power, model, file, name, options, run, timeout=1800):
    c = [*shlex.split(a.bin), "-m", str(file), "-ngl", "99", "-r", str(a.repetitions), "-o", "json", *shlex.split(options)]
    if a.device:
        c += ["-dev", a.device]
    start = time.time()
    try:
        r = subprocess.run(c, capture_output=True, text=True, check=False, timeout=timeout)
    except subprocess.TimeoutExpired:
        r = subprocess.CompletedProcess(c, 1, "", f"error: timeout of {timeout} s exceeded")
    end = time.time()
    base = {"card": a.card, "backend": a.backend, "llama_cpp": f"b{a.llama['build']}", "control": a.control, "model": model["name"], "file": model["file"], "repo": model["repo"], "revision": model["revision"],
            "test": name, "pass": run,
            "command": " ".join(["llama-bench", "-m", model["file"], *c[c.index(str(file)) + 1:]])}
    try:
        d = json.loads(r.stdout[r.stdout.index("["):])[0]
    except (ValueError, IndexError):
        errors = [li for li in r.stderr.split("\n") if re.search("error|failed|unable|out of memory", li, re.IGNORECASE)]
        return {**base, "ok": False, "error": " / ".join(errors[-2:])[:300] or f"code {r.returncode}"}
    useful = sum(d["samples_ns"]) / 1e9  # the repetitions are at the end of the process, just before it closes
    batch = power.between(max(start, end - 0.5 - useful), end - 0.5)
    if name.startswith("pp"):  # prompt processing: too short to be located from the end; window of the same length, the busiest of the process
        every = power.between(start, end)
        batch = max(([y for y in every if x[0] <= y[0] <= x[0] + max(useful, 0.3)] for x in every if x[0] <= end - max(useful, 0.3)),
                    key=lambda f: statistics.mean(y[1] for y in f), default=[])
    w = statistics.median(x[1] for x in batch) if len(batch) >= 3 else None
    return {**base, "ok": True, "ts": d["samples_ts"], "mean": d["avg_ts"], "stdev": d["stddev_ts"], "watts": w,
            "temp_max": max((x[2] for x in batch), default=None), "duration_s": useful, "build": d["build_number"], "commit": d["build_commit"],
            "gpu_info": d["gpu_info"], "backends": d["backends"], "n_ubatch": d["n_ubatch"], "type": d["model_type"], "size": d["model_size"]}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for o in ("card", "backend", "pci", "bin", "build-dir", "models-dir", "output"):
        p.add_argument("--" + o, required=True)
    p.add_argument("--device")
    p.add_argument("--control", action="store_true", help="another llama.cpp version, control models only")
    p.add_argument("--repetitions", type=int, default=3)
    p.add_argument("--passes", type=int, default=1)
    p.add_argument("--only", help="regular expression on the model name")
    a = p.parse_args()
    if os.geteuid() != 0:
        sys.exit("run as root: processor governor and sensors")
    here = Path(__file__).resolve().parent
    version = json.loads((here / "version.json").read_text(encoding="utf-8"))
    a.llama = llama_cpp(a)
    matches = a.llama["build"] == version["reference"]["build"] and a.llama["commit"].startswith(version["reference"]["commit"][:7])
    if matches == a.control:
        sys.exit(f"llama.cpp b{a.llama['build']} ({a.llama['commit']}): " + ("this is the reference version, remove --control" if matches else
                 f"the reference is b{version['reference']['build']}; add --control to measure the difference between versions"))
    output = Path(a.output)
    output.mkdir(parents=True, exist_ok=True)
    tag = f"{a.card}-{a.backend}-b{a.llama['build']}{'-control' if a.control else ''}-{time.strftime('%Y%m%d-%H%M')}"
    models = [{"name": f"{m['name']} {m['quantization']}", "reference": m["protocol"] == "reference", **m["files"][0]}
              for m in json.loads(here.with_name("models.json").read_text(encoding="utf-8")) if m["protocol"] != "no" and (not a.control or m["name"] in version["control"])]
    models = [m for m in models if not a.only or re.search(a.only, m["name"])]

    check_idle()
    for m in models:
        f = Path(a.models_dir) / m["file"]
        marker = output / f".verified-{m['sha256'][:16]}"  # checksum already verified for this file, size and date
        state = f"{f} {f.stat().st_size} {f.stat().st_mtime_ns}"
        if read(marker) != state:
            log(f"checksum of {m['file']}")
            if checksum(f) != m["sha256"]:
                sys.exit(f"{f}: the checksum is not the one of the protocol")
            marker.write_text(state, encoding="utf-8")

    governors = {f: read(f) for f in CPU.glob("cpu[0-9]*/cpufreq/scaling_governor")}
    power = Power(a.pci)
    power.start()
    try:
        for f in governors:
            f.write_text("performance")
        time.sleep(10)
        env = environment(a)
        env["idle_w"] = round(statistics.median([x[1] for x in power.between(time.time() - 8, time.time())] or [0]), 1)
        (output / f"env-{tag}.json").write_text(json.dumps(env, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        plan = [(m, n, o) for m in models for n, o in (REFERENCE_TESTS if m["reference"] else TESTS)]
        log(f"campaign {a.backend} b{a.llama['build']}{' control' if a.control else ''}")
        with open(output / f"card-{tag}.jsonl", "w", encoding="utf-8") as res:
            for run in range(1, a.passes + 1):
                for m, n, o in plan if run % 2 else reversed(plan):
                    log(f"start | {m['name']} | {n} | pass {run} of {a.passes}")
                    r = measure(a, power, m, Path(a.models_dir) / m["file"], n, o, run)
                    res.write(json.dumps(r, ensure_ascii=False) + "\n")
                    res.flush()
                    log(f"pass {run} {m['name']} {n}: " + (f"{r['mean']:.1f} ± {r['stdev']:.1f} tok/s, {r['watts'] or 0:.0f} W, "
                                                           f"{r['temp_max']} °C" if r["ok"] else "FAILED " + r["error"]))
    finally:
        for f, v in governors.items():
            f.write_text(v)
    log(f"done: card-{tag}.jsonl")


if __name__ == "__main__":
    main()
