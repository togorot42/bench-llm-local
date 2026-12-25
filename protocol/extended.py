#!/usr/bin/env python3
"""Extended programme on the mounted card: at least eight hours of measurements, unattended.

sudo ./extended.py [--hours 8.5] [--stages mtp,spin,vulkan] [--cards 2] [--backends cuda]

Runs the common protocol if it is missing for this card, then: Vulkan backend settings, llama-server, long context,
concurrent requests, settings, power limit, quantizations, endurance, model larger than the card. The remaining time is
used to repeat the protocol. A failed stage does not stop the next ones; started again, the programme resumes where it
stopped.
With --stages, only these stages run, in this order, and no test starts after the planned time. Results: one JSON line
per test in extended-<card>.jsonl.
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

HERE = Path(__file__).resolve().parent
BENCH, MODELS = Path("/home/llm/bench"), Path("/home/llm/models")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bc = load("bench_card", HERE / "bench-card.py")
dl = load("download", HERE.parent / "download.py")
CATALOGUE = {f"{m['name']} {m['quantization']}": {"name": f"{m['name']} {m['quantization']}", "reference": m["protocol"] == "reference", **m["files"][0]}
             for m in dl.MODELS if m["protocol"] != "no"}
VARIED = ["gpt-oss 20B MXFP4", "Qwen3.5 9B Q4_K_M", "Gemma 4 26B-A4B UD-Q4_K_M", "Qwen3.6 35B-A3B UD-Q4_K_M", "Qwen3.8 27B Q4_K_M"]


class Extended:
    def __init__(self, hours, choice=(), skip=""):
        self.choice, self.skip = choice, skip
        self.start, self.end = time.time(), time.time() + hours * 3600
        lines = subprocess.run([str(HERE / "measure.sh"), "--dry-run"], capture_output=True, text=True, check=True).stdout.split("\n")
        self.backends = []
        for li in lines:
            if li.startswith("./bench-card.py") and "--control" not in li:
                words = shlex.split(li)[1:]
                a = SimpleNamespace(device=None, repetitions=3, control=False, **{k[2:].replace("-", "_"): v for k, v in zip(words[::2], words[1::2], strict=True) if k != "--device"})
                a.device = words[words.index("--device") + 1] if "--device" in words else None
                a.llama = bc.llama_cpp(a)
                self.backends.append(a)
        if not self.backends:
            sys.exit("no usable backend: " + " / ".join(lines))
        self.main, self.card, self.pci = self.backends[0], self.backends[0].card, self.backends[0].pci
        self.output = BENCH / f"extended-{self.card}"
        self.output.mkdir(exist_ok=True)
        self.results, self.log = self.output / f"extended-{self.card}.jsonl", self.output / "run.log"
        self.done = {self.key(d) for d in map(json.loads, filter(None, bc.read(self.results).split("\n")))}
        self.power_meter, self.stage, self.failures = None, "", {}

    @staticmethod
    def key(d):
        return d["stage"], d["backend"], d["model"], d["test"], d["pass"]

    def say(self, text):
        with open(self.log, "a", encoding="utf-8") as f:
            f.write(time.strftime("[extended %H:%M:%S] ") + text + "\n")

    def follow(self, *lines):
        (BENCH / "current").write_text("\n".join(str(x) for x in lines) + "\n", encoding="utf-8")

    def write(self, d):
        with open(self.results, "a", encoding="utf-8") as f:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
        self.done.add(self.key(d))

    def test(self, a, model, name, options, run=1, prefix="", repetitions=3, timeout=900):
        """One llama-bench run, skipped if already done or if the backend no longer answers."""
        if (self.stage, a.backend, model["name"], name, run) in self.done or self.failures.get(a.backend, 0) >= 4 or (self.choice and time.time() >= self.end):
            return None
        self.say(f"start | {model['name']} | {a.backend} | {name}")
        b = SimpleNamespace(**{**vars(a), "bin": prefix + a.bin, "repetitions": repetitions})
        r = {"stage": self.stage, "setting": prefix.strip(), **bc.measure(b, self.power_meter, model, MODELS / model["file"], name, options, run, timeout)}
        self.write(r)
        self.failures[a.backend] = self.failures.get(a.backend, 0) + 1 if not r["ok"] and "timeout" in r["error"] else 0
        self.say(f"result | {model['name']} | {a.backend} | {name} | " + (f"{r['mean']:.1f} | {r['watts'] or 0:.0f}" if r["ok"] else "failed: " + r["error"]))
        return r

    # stages

    def protocol(self):
        """Common protocol, with its own log."""
        finished = list(BENCH.glob(f"protocol-{self.card}/card-{self.card}-{self.backends[-1].backend}-*-control-*.jsonl"))  # the last file written
        if finished:
            return
        subprocess.run([str(HERE / "measure.sh")], check=False)

    def vulkan(self):
        """What the accelerated paths of the Vulkan backend cost or bring on this card."""
        for a in (m for m in self.backends if m.backend == "vulkan"):
            for name in ("Llama 2 7B Q4_0", "Qwen3.5 9B Q4_K_M", "gpt-oss 20B MXFP4", "Qwen3.8 27B Q4_K_M"):
                for title, prefix in (("default", ""), ("no coopmat", "env GGML_VK_DISABLE_COOPMAT=1 "), ("no integer dot product", "env GGML_VK_DISABLE_INTEGER_DOT_PRODUCT=1 "),
                                      ("neither", "env GGML_VK_DISABLE_COOPMAT=1 GGML_VK_DISABLE_INTEGER_DOT_PRODUCT=1 ")):
                    self.test(a, CATALOGUE[name], f"pp512, {title}", "-p 512 -n 0 -fa 1", prefix=prefix)
                    self.test(a, CATALOGUE[name], f"pp4096, {title}", "-p 4096 -n 0 -fa 1 -ub 2048", prefix=prefix)

    def server(self):
        """llama-server with everyday settings: the two lists of the B70, same llama.cpp version (b13665), backend of this card."""
        for name_list, ctx in (("server-others.txt", 65536), ("server-moe.txt", 131072)):
            output = self.output / ("server-" + ("others" if "others" in name_list else "moe"))
            if (output / "done").exists():
                continue
            lines, vk = [], next((m for m in self.backends if m.backend == "vulkan"), None)
            for li in (HERE.parent / "lists" / name_list).read_text(encoding="utf-8").split("\n"):
                if not li.strip() or li.startswith("#"):
                    continue
                name, binary, *rest = (x.strip() for x in li.split(" | "))
                a = vk if "-vulkan-" in name else self.main
                if a is None or (self.skip and re.search(self.skip, name)):
                    continue
                if a.backend != "sycl":
                    binary = "/home/llm/llama.cpp/build/bin/llama-server"
                rest[1] = re.sub(r"--device \S+ ?", "", rest[1]) + (f" --device {a.device.replace('/', ',')}" if a.device else "")
                lines.append(" | ".join([name.replace("-sycl-", f"-{a.backend}-"), binary, *rest]))
            self.bench_spec(output, lines, ctx)

    def bench_spec(self, output, lines, ctx):
        """Runs bench-spec.sh on these configurations; "done" avoids running them again when resuming."""
        if not lines:  # all left out by --skip
            return
        output.mkdir(exist_ok=True)
        (output / "list.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.follow(output / "run.log", output / "list.txt", output)
        with open(output / "run.log", "w", encoding="utf-8") as j:
            r = subprocess.run(["bash", str(HERE.parent / "bench-spec.sh"), str(output / "list.txt"), str(output)], env={**os.environ, "CTX_MEASURE": str(ctx)},
                               stdout=j, stderr=subprocess.STDOUT, check=False, timeout=3 * 3600)
        if r.returncode == 0:
            (output / "done").touch()
        self.follow(self.log, self.log, self.output)

    def context(self):
        """Speed as the context fills up, up to 65,536 tokens."""
        for name in VARIED:
            for a in self.backends:
                for d in (0, 4096, 8192, 32768, 65536):
                    self.test(a, CATALOGUE[name], f"tg64@{d}", f"-p 0 -n 64 -fa 1 -ub 2048 -d {d}", timeout=1500)
                    self.test(a, CATALOGUE[name], f"pp2048@{d}", f"-p 2048 -n 0 -fa 1 -ub 2048 -d {d}", timeout=1500)

    def concurrent(self):
        """Total throughput with 1 to 32 requests at once: 512 tokens read, 128 written per request."""
        for name in VARIED:
            for a in self.backends:
                m, test = CATALOGUE[name], "concurrent 1 to 32, warm"
                if (self.stage, a.backend, name, test, 1) in self.done or (self.choice and time.time() >= self.end):
                    continue
                self.say(f"start | {name} | {a.backend} | {test}")
                c = [*shlex.split(a.bin.replace("llama-bench", "llama-batched-bench")), "-m", str(MODELS / m["file"]), "-ngl", "99", "-c", "20480", "-b", "2048", "-ub", "512",
                     "-fa", "on", "-npp", "512", "-ntg", "128", "-npl", "1,2,4,8,16,32,1,2,4,8,16,32", "--output-format", "jsonl", *(["-dev", a.device.replace("/", ",")] if a.device else [])]  # llama-bench separates cards with /, the other programs with a comma
                try:
                    r = subprocess.run(c, capture_output=True, text=True, check=False, timeout=1200)
                    points = [json.loads(li) for li in r.stdout.split("\n") if li.startswith("{")][6:]  # first round: Vulkan compiles its programs
                    error = "" if points else r.stderr[-300:]
                except subprocess.TimeoutExpired:
                    points, error = [], "timeout exceeded"
                self.write({"stage": self.stage, "card": self.card, "backend": a.backend, "llama_cpp": f"b{a.llama['build']}", "model": name, "file": m["file"], "test": test, "pass": 1,
                            "ok": bool(points), "points": points, "error": error})
                self.say(f"result | {name} | {a.backend} | {test} | " + (f"{max(x['speed_tg'] for x in points):.1f} | 0" if points else "failed"))

    def split(self):
        """Two cards: layers placed one after the other (layer), or every computation shared by both (row, tensor)."""
        for a in (m for m in self.backends if m.device and "/" in m.device):
            for name in VARIED:
                for sm in ("layer", "row", "tensor"):
                    self.test(a, CATALOGUE[name], f"tg128, {sm}", f"-p 0 -n 128 -fa 1 -sm {sm}")
                    self.test(a, CATALOGUE[name], f"pp4096, {sm}", f"-p 4096 -n 0 -fa 1 -ub 2048 -sm {sm}")
            name, test = "gpt-oss 20B MXFP4", "one copy per card, concurrent 1 to 16, warm"
            if (self.stage, a.backend, name, test, 1) in self.done:
                continue
            self.say(f"start | {name} | {a.backend} | {test}")
            npl, m = "1,2,4,8,16", CATALOGUE[name]
            copies = [subprocess.Popen([*shlex.split(a.bin.replace("llama-bench", "llama-batched-bench")), "-m", str(MODELS / m["file"]), "-ngl", "99", "-c", "10240", "-b", "2048", "-ub", "512", "-fa", "on",
                                        "-npp", "512", "-ntg", "128", "-npl", f"{npl},{npl}", "--output-format", "jsonl", "-dev", d], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) for d in a.device.split("/")]
            points = [[json.loads(li) for li in p.communicate()[0].split("\n") if li.startswith("{")][5:] for p in copies]
            ok = all(points)
            self.write({"stage": self.stage, "card": self.card, "backend": a.backend, "llama_cpp": f"b{a.llama['build']}", "model": name, "file": m["file"], "test": test, "pass": 1,
                        "ok": ok, "points": points, "error": "" if ok else "one of the copies failed"})
            self.say(f"result | {name} | {a.backend} | {test} | " + (f"{sum(max(x['speed_tg'] for x in p) for p in points):.1f} | 0" if ok else "failed"))

    def settings(self):
        """Batch size for prompt processing, precision of the context cache for generation."""
        for name in VARIED:
            for a in self.backends:
                for ub in (512, 1024, 2048, 4096):
                    self.test(a, CATALOGUE[name], f"pp4096, ub {ub}", f"-p 4096 -n 0 -fa 1 -b 4096 -ub {ub}")
                for kv in ("f16", "q8_0"):
                    self.test(a, CATALOGUE[name], f"tg128@4096, cache {kv}", f"-p 0 -n 128 -fa 1 -d 4096 -ctk {kv} -ctv {kv}")

    def limits(self):
        """(values to try in W, function that sets them), from the factory limit down to 200 W; never above, and nothing useful below for these cards."""
        if self.power_meter.nvidia:
            v = [float(x) for x in bc.cmd("nvidia-smi", "-i", self.pci, "--query-gpu=power.default_limit,power.min_limit", "--format=csv,noheader,nounits").split("\n")[0].split(",")]

            def set_limit(w):
                return subprocess.run(["nvidia-smi", "-i", self.pci, "-pl", str(int(w))], capture_output=True, check=False).returncode == 0
        else:
            f = self.power_meter.hwmon / "power1_cap"
            v = [int(bc.read(f)) / 1e6, int(bc.read(self.power_meter.hwmon / "power1_cap_min") or 0) / 1e6]

            def set_limit(w):
                try:
                    f.write_text(str(int(w * 1e6)))
                except OSError:
                    return False
                time.sleep(1)
                return abs(int(bc.read(f)) / 1e6 - w) < 3
        return sorted({w for k in (1, 0.9, 0.8, 0.7, 0.6, 0.5) if (w := max(round(v[0] * k), int(v[1]))) >= 200 or k == 1}, reverse=True), set_limit

    def power(self):
        """Speed for each power limit of the card, then back to its factory value."""
        values, set_limit = self.limits()
        try:
            for w in values:
                if not set_limit(w):
                    self.say(f"limit of {w} W refused by the card")
                    continue
                for name in ("gpt-oss 20B MXFP4", "Gemma 4 26B-A4B UD-Q4_K_M", "Qwen3.6 35B-A3B UD-Q4_K_M", "Qwen3.8 27B Q4_K_M"):
                    for a in self.backends:
                        self.test(a, CATALOGUE[name], f"tg128, limit {w} W", "-p 0 -n 128 -fa 1")
                        self.test(a, CATALOGUE[name], f"pp4096, limit {w} W", "-p 4096 -n 0 -fa 1 -ub 2048")
        finally:
            set_limit(values[0])

    def quantizations(self):
        """Speed for each quantization: one dense model, one MoE."""
        known = {f["sha256"]: MODELS / f["file"] for m in dl.MODELS for f in m["files"]}
        limit, ready = time.time() + 5400, []
        for q in json.loads((HERE / "quantizations.json").read_text(encoding="utf-8")):
            if not q["model"].startswith(("Qwen 3.5 9B", "Qwen 3.6 35B")) or q["size"] > 30e9:  # would not fit in 32 GB
                continue
            name = q["hf_file"].split("/")[-1]
            target = MODELS / "quantizations" / name
            target.parent.mkdir(exist_ok=True)
            if not target.exists() and q["sha256"] in known and known[q["sha256"]].exists():
                os.link(known[q["sha256"]], target)
            if not target.exists() and time.time() < limit and shutil.disk_usage(MODELS).free > q["size"] + 15e9:
                self.say(f"download | {name} | {q['size'] / 1e9:.1f} GB")
                tmp = target.with_suffix(".part")
                r = subprocess.run(["curl", "-sfL", "-C", "-", "--retry", "5", "--speed-limit", "1000000", "--speed-time", "30", "-o", str(tmp), dl.link(q)], check=False)
                if r.returncode == 0 and dl.checksum(tmp) == q["sha256"]:
                    tmp.rename(target)
                else:
                    self.say(f"download failed: {name}")
                    tmp.unlink(missing_ok=True)
            if target.exists():
                ready.append({"name": f"{q['model'].split(' MTP')[0].replace(' Dense', '')} {q['quantization']}", "file": f"quantizations/{name}", "repo": q["repo"], "revision": q["revision"]})
        time.sleep(30)
        for m in ready:
            for a in self.backends:
                for name, o in bc.TESTS[:3]:
                    self.test(a, m, name, o)

    def endurance(self):
        """One hour of generation without a pause: does the speed hold once the card is hot?"""
        m = CATALOGUE["Qwen3.8 27B Q4_K_M"]
        trial = self.test(self.main, m, "calibration", "-p 0 -n 128 -fa 1")
        speed = trial["mean"] if trial and trial["ok"] else 25
        t0 = time.time()
        r = self.test(self.main, m, "endurance 1 h", "-p 0 -n 128 -fa 1", repetitions=max(10, int(3600 * speed / 128)), timeout=5400)
        if r:
            minutes = {}
            for t, w, c in self.power_meter.between(t0, time.time()):
                minutes.setdefault(int((t - t0) // 60), []).append((w, c))
            with open(self.output / "endurance.csv", "w", encoding="utf-8") as f:
                f.write("minute,watts,temp_max\n" + "".join(f"{k},{statistics.mean(x[0] for x in v):.1f},{max(x[1] for x in v):.0f}\n" for k, v in minutes.items()))

    def spin(self):
        """Mistral 5 Nano overflows into RAM: the same configurations, with processor threads that stay awake between two computations.

        libgomp, the OpenMP library of GCC, puts them to sleep too early; llama.cpp only tunes the one from Intel (KMP_BLOCKTIME).
        The detail is therefore measured on a backend built with GCC: Vulkan for an Intel card, where SYCL uses the Intel library.
        """
        backend = next((m.backend for m in self.backends if m.backend != "sycl"), self.main.backend)
        output, moe = self.output / "server-spin", self.output / "server-moe"
        if not (moe / "list.txt").exists():
            return
        output.mkdir(exist_ok=True)

        def wrap(name, variable, binary):
            f = output / f"{Path(binary).name}-{name}"
            f.write_text(f'#!/bin/sh\n{variable} exec {binary} "$@"\n', encoding="utf-8")
            f.chmod(0o755)
            return str(f)

        waits = {"active": "OMP_WAIT_POLICY=active", "spin-3M": "GOMP_SPINCOUNT=3000000", "spin-30M": "GOMP_SPINCOUNT=30000000"}
        known = any(f.parent.parent != self.output for f in BENCH.glob("extended-*/server-spin/idle.csv"))  # processor already measured with another card
        if known:
            del waits["spin-30M"]
        succeeded = {d["name"] for f in moe.glob("spec-*.jsonl") for d in map(json.loads, filter(None, bc.read(f).split("\n"))) if d["ok"]}
        base = {li.split(" | ")[0]: li.split(" | ")[1:] for li in (moe / "list.txt").read_text(encoding="utf-8").split("\n") if li.split(" | ")[0] in succeeded}
        reference, lines = f"nano-iq3-{backend}-fit", []
        for name, (binary, *rest) in base.items():
            if "-sycl-" in name:
                continue
            if name.startswith("nano-") or name == f"qwen4-{backend}-fit":  # Qwen4, which fits in 32 GB, is the control
                lines += [" | ".join([f"{name}-{k}", wrap(k, v, binary), *rest]) for k, v in waits.items() if k == "active" or name == reference]
        if reference in base and not known:
            binary, ctx, options, sampling = base[reference]
            alone = re.sub(r"--device \S+ ?", "", options) + " --device none -fit off -ngl 0"
            lines.append(" | ".join(["nano-iq3-cpu-active", wrap("active", waits["active"], binary), ctx, alone, sampling]))
        if not (output / "done").exists():
            self.bench_spec(output, lines, 131072)
        if reference in base and not known:
            self.idle(output, {"default": binary, **{k: wrap(k, v, binary) for k, v in waits.items()}}, ctx, options)

    def mtp(self):
        """Speculative decoding (MTP): the llama-server configurations that worked and whose model has an MTP layer, threads kept awake."""
        output = self.output / "server-mtp"
        if (output / "done").exists():
            return
        output.mkdir(exist_ok=True)
        layers = {"Qwen4-35B-A3B-Uncensored-Q4_K_M": "qwen4-35b-a3b-uncensored/mtp-Qwen4-35B-A3B-Uncensored-Q8_0.gguf",
                  "Qwen4-35B-A3B-UD-Q4_K_M": "qwen4-35b-a3b/mtp-Qwen4-35B-A3B-Q8_0.gguf", "NemoChonk-Nano": "mistral5-nano/mtp-NemoChonk-Nano-95B-A7B-Preview-Q8_0.gguf"}
        lines = []
        for d in ("server-moe", "server-others"):
            if not (self.output / d / "list.txt").exists():
                continue
            succeeded = {x["name"] for f in (self.output / d).glob("spec-*.jsonl") for x in map(json.loads, filter(None, bc.read(f).split("\n"))) if x["ok"]}
            for li in filter(None, (self.output / d / "list.txt").read_text(encoding="utf-8").split("\n")):
                name, binary, ctx, options, *sampling = li.split(" | ")
                layer = next((f"-md {MODELS / f} " for k, f in layers.items() if k in options), None)
                if name.startswith("qwen3.6-27b-"):  # the MTP layer is in another file of the same model
                    options, layer = options.replace("/qwen3.6-27b.gguf", "/qwen3.6-27b-mtp-udq4kxl.gguf"), ""
                if name not in succeeded or layer is None:
                    continue
                f = output / f"{Path(binary).name}-spin-3M"
                f.write_text(f'#!/bin/sh\nGOMP_SPINCOUNT=3000000 exec {binary} "$@"\n', encoding="utf-8")
                f.chmod(0o755)
                lines.append(" | ".join([name.removesuffix("-std") + "-mtp", str(f), ctx, f"{options} {layer}--spec-type draft-mtp --spec-draft-n-max 3", *sampling]))
        if lines:
            self.bench_spec(output, lines, 131072)

    def idle(self, output, binaries, ctx, options):
        """Power of the processor after an answer: threads that stay awake also draw power when the server does nothing."""
        rapl = Path("/sys/class/powercap/intel-rapl:0")
        wrap = int(bc.read(rapl / "max_energy_range_uj"))  # the counter wraps around

        def watts(duration):
            a, t = int(bc.read(rapl / "energy_uj")), time.time()
            time.sleep(duration)
            return (int(bc.read(rapl / "energy_uj")) - a) % wrap / 1e6 / (time.time() - t)

        f = output / "idle.csv"
        finished = {li.split(",")[0] for li in bc.read(f).split("\n")}
        if set(binaries) <= finished:
            return
        time.sleep(20)
        empty = watts(20)
        if not f.exists():
            f.write_text(f"wait,seconds,cpu_w\nno server,0,{empty:.1f}\n", encoding="utf-8")
        for name, binary in ((n, b) for n, b in binaries.items() if n not in finished):
            lines, log = [], output / f"idle-{name.replace(' ', '-')}.log"
            self.say(f"start | idle | {name}")
            with open(log, "w", encoding="utf-8") as j, subprocess.Popen([binary, *shlex.split(options), "--ctx-size", ctx, "--host", "127.0.0.1", "--port", "18099"], stdout=j, stderr=j) as server:
                try:
                    ready = subprocess.run(["curl", "-sf", "--retry", "150", "--retry-all-errors", "--retry-delay", "2", "-o", "/dev/null", "http://127.0.0.1:18099/health"], check=False).returncode == 0
                    body = json.dumps({"prompt": "Tell a story.", "n_predict": 128, "ignore_eos": True})
                    if ready and subprocess.run(["curl", "-sf", "-m", "120", "-o", "/dev/null", "-d", body, "http://127.0.0.1:18099/completion"], check=False).returncode == 0:
                        t0, w = time.time(), None
                        while (elapsed := time.time() - t0) < 60 or (w > empty * 1.3 and elapsed < 600):
                            w = watts(5)
                            lines.append(f"{name},{time.time() - t0:.0f},{w:.1f}")
                finally:
                    server.terminate()
            self.say(f"result | idle | {name} | " + (lines[-1] if lines else "failed, see " + log.name))
            with open(f, "a", encoding="utf-8") as csv_file:
                csv_file.writelines(li + "\n" for li in lines)

    def repeats(self):
        """The reference protocol, repeated until the end of the planned time."""
        run = 2
        while time.time() < self.end:
            before = len(self.done)
            for a in self.backends:
                for m in CATALOGUE.values():
                    for name, o in bc.REFERENCE_TESTS if m["reference"] else bc.TESTS:
                        if time.time() >= self.end:
                            return
                        self.test(a, m, name, o, run=run)
            run += 1
            if len(self.done) == before and all(self.failures.get(a.backend, 0) >= 4 for a in self.backends):
                return

    def go(self):
        stages = [(self.protocol, "common protocol"), (self.vulkan, "Vulkan settings"), (self.server, "llama-server"), (self.context, "long context"),
                  (self.concurrent, "concurrent requests"), (self.split, "split across two cards"),
                  (self.settings, "batch size and cache"), (self.power, "power limit"),
                  (self.quantizations, "quantizations"), (self.endurance, "endurance"), (self.spin, "model larger than the card"),
                  (self.mtp, "speculative decoding (MTP)"),
                  (self.repeats, "protocol repeats")]
        if self.choice:
            stages = stages[:1] + [next(e for e in stages if e[0].__name__ == c) for c in self.choice]
        governors = {f: bc.read(f) for f in bc.CPU.glob("cpu[0-9]*/cpufreq/scaling_governor")}
        self.say(f"program | {self.card} | {self.start:.0f} | {self.end:.0f}")
        self.power_meter = bc.Power(self.pci)
        self.power_meter.start()
        try:
            for i, (f, title) in enumerate(stages, 1):
                self.stage = f.__name__
                self.say(f"stage | {i} | {len(stages)} | {title}")
                try:
                    if f == self.protocol:
                        f()
                        self.follow(self.log, self.log, self.output)
                        for g in governors:
                            g.write_text("performance")
                        time.sleep(10)
                        for a in self.backends:
                            (self.output / f"env-{a.backend}.json").write_text(json.dumps(bc.environment(a), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
                    else:
                        f()
                except Exception as ex:  # noqa: BLE001 -- a failed stage must not lose the whole run
                    self.say(f"stage failed: {type(ex).__name__} {ex}")
                    self.follow(self.log, self.log, self.output)
        finally:
            for g, v in governors.items():
                g.write_text(v)
        self.say(f"finished after {(time.time() - self.start) / 3600:.1f} h, {len(self.done)} tests")
        with open(self.log, "a", encoding="utf-8") as f:
            f.write("END\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--hours", type=float, default=8.5)
    p.add_argument("--stages", default="", help="stages to run, separated by commas: vulkan, server, context, concurrent, settings, power, quantizations, endurance, spin, mtp, split, repeats")
    p.add_argument("--skip", default="", help="regular expression: llama-server configurations to leave out")
    p.add_argument("--cards", default="1", help="number of identical cards over which each model is split")
    p.add_argument("--backends", default="", help="backends to measure, separated by commas; all by default")
    o = p.parse_args()
    if os.geteuid() != 0:
        sys.exit("run as root: processor governor, sensors and power limit")
    os.environ.update(CARDS=o.cards, CUDA_DEVICE_ORDER="PCI_BUS_ID", **({"BACKENDS": o.backends.replace(",", " ")} if o.backends else {}))  # read by measure.sh
    Extended(o.hours, [x for x in o.stages.split(",") if x], o.skip).go()
