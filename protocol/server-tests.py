#!/usr/bin/env python3
"""llama-server on a loaded machine: filled contexts, simultaneous requests, KV cache types, expert cache, batch size.

sudo ./server-tests.py --bin /path/llama.cpp/build/bin/llama-server --models-dir /path/models --output results \\
     [--device CUDA0] [--stages context,concurrent,kv,experts,batch] [--passes 1]
sudo ./server-tests.py ... --device ROCm0 --fits --stages context,concurrent,kv,batch,tuned,unified,reuse   # a card that holds the whole model

Every request goes through HTTP (/completion, streamed; the prompt is never reused, except in the reuse stage) and is recorded with:
  - tokens read and written, and the speed of both (timings of the server);
  - time to first token, seen by the client;
  - tokens drafted by MTP and tokens accepted;
  - energy of the card and of the processor while reading, then while writing (counters of NVML and RAPL; the power of an AMD card is added up
    twenty times per second);
  - highest card memory, and RAM taken since the start of the server.
Stages:
  context     Qwen4 35B-A3B, 131,072 tokens reserved, prompts of 1K, 16K, 32K, 64K, 96K and 120K tokens, without and with MTP
  concurrent  Qwen4 35B-A3B, eight slots, 1, 2, 4 and 8 requests at once, without and with MTP
  kv          Qwen3.8 27B and Qwen4 35B-A3B, KV cache in F16, Q8_0 and Q4_0, contexts of 32K and 64K, full to 1,024 tokens from the end
  experts     Qwen4 35B-A3B, expert cache: sizes set by hand, --moe-cache-fit with a smaller margin or with experts that are not pinned in RAM; without
              and with MTP. The size picked by --moe-cache-fit alone is the one of the stages above
  batch       Qwen4 35B-A3B, --ubatch-size from 512 to 8192, prompts of 4K, 16K and 32K tokens; for the size used in the context stage (8192, picked by
              --moe-cache-fit, or 2048 with --fits), only 4K is missing above
  tuned       Qwen4 35B-A3B, KV cache in F16 and the batch that suits the backend (1,024 with ROCm, 4,096 with Vulkan), 131,072 tokens reserved,
              prompts of 64K and 120K tokens, without and with MTP; AMD cards only
  corners     the two settings between the tuned stage and the context one, with MTP: F16 with a batch of 2,048, then Q8_0 with 4,096, to tell which of the
              two fills the card; made for Vulkan
  reuse       Qwen4 35B-A3B, prompt cache: a first request of 64K or 120K tokens, then requests that begin with the same text (next turn, with the whole
              answer or without its reasoning; another question), then another conversation of the same length and the return to the first one, kept in
              RAM (--cache-ram 16384); each backend with its best setting for a long context, without and with MTP; AMD cards only
  unified     Qwen4 35B-A3B, eight slots that share one KV cache (--kv-unified), 4 and 8 requests at once, without and with MTP; the server picks
              the slots, whereas the concurrent stage puts the requests of a group in slots that follow one another
The prompts are the documentation of llama.cpp at the version measured (docs/ then tools/, files sorted by path), cut to
the exact number of tokens, followed by a question. Before the first measurement (except in the experts stage), one request that is not
recorded contains every token of these prompts once: Qwen4 fetches its embeddings from the file, and would otherwise read the first
prompts more slowly. NVIDIA and AMD cards; the experts stage is for NVIDIA cards only. With --fits, for a card that holds the whole
model, Qwen4 runs with a batch of 2,048 instead of the expert cache. The processor is in performance mode during the measurement.
Nothing is measured twice: a configuration that is already in the results is skipped. Results: results.jsonl (one
line per start of the server, per request or per group of requests), sensors.csv (two readings per second), load-*.log
(start-up log of each configuration), env-<backend>.json.
"""

import argparse
import csv
import ctypes
import http.client
import json
import os
import re
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

PORT, WRITTEN = 18125, 512
SAMPLING = {"temperature": 0.6, "top_p": 0.95, "top_k": 20}
QWEN4 = ("--parallel {slots} -t 16 --cpu-range 0-15 --model {models}/qwen4-35b-a3b/Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf "
         "--mmproj {models}/qwen4-35b-a3b/mmproj-F16.gguf")
CACHE, FITS = " --moe-cache-fit", " -b 2048 -ub 2048"
QWEN4_MTP = " -md {models}/qwen4-35b-a3b/mtp-Qwen4-35B-A3B-Q8_0.gguf --spec-type draft-mtp --spec-draft-n-max 3"
QWEN38 = "--parallel {slots} -ngl 99 --model {models}/qwen3.8-27b-q4km.gguf"
# same choices as --moe-cache-fit (large batch, experts pinned in RAM) for every size set by hand, except one: with MTP, -ub also applies to the
# MTP model and takes 2.2 GiB more on the card. --moe-cache-fit keeps it at 512, as --spec-draft-n-ubatch 512 would
BY_HAND = " -cmoe --moe-cache-mib {size} -lm none -ub 8192 -b 8192"
EXPERTS = (*((f"{n}-mib", BY_HAND.replace("{size}", str(n))) for n in (2048, 4096, 8192, 12288)), ("fit-margin-256", CACHE + " --fit-target 256"), ("fit-mmap", CACHE + " -lm mmap"))
# with MTP, --moe-cache-fit picks 12,380 MiB: a cache of 12,288 MiB would be the same measurement
EXPERTS_MTP = ("2048-mib", "4096-mib", "8192-mib", "fit-margin-256")
FILLED = (1024, 16384, 32768, 65536, 98304, 122880)
CLIENTS = (1, 2, 4, 8)
TUNED = {"rocm": 1024, "vulkan": 4096}  # from the batch stage
# best setting with 120K tokens, without then with MTP: KV cache and batch, from the context, tuned and corners stages
LONG = {"rocm": (("f16", 1024), ("f16", 1024)), "vulkan": (("f16", 4096), ("q8_0", 2048))}
LONG_QUESTION = "\n\nUsing only the documentation above, write a detailed guide to the settings that matter most for speed, with a command line for each one."
SHORT_QUESTIONS = ("\n\nExplain the extract above to a beginner, step by step, with a concrete example.",
                   "\n\nWrite a Python script that puts the extract above into practice, with comments and unit tests.",
                   "\n\nTurn the extract above into a list of ten questions with their answers.",
                   "\n\nReview the extract above: what is unclear, what is missing, and how would you rewrite it?") * 2


def read(p):
    try:
        return Path(p).read_text(errors="replace").strip()
    except OSError:
        return ""


def cmd(*a):
    return subprocess.run(a, capture_output=True, text=True, check=False).stdout.strip()


class Memory(ctypes.Structure):
    _fields_ = [("version", ctypes.c_uint), *((k, ctypes.c_ulonglong) for k in ("total", "reserved", "free", "used"))]


class Nvidia:
    """First NVIDIA card, through NVML."""

    def __init__(self):
        self.nvml, self.card = ctypes.CDLL("libnvidia-ml.so.1"), ctypes.c_void_p()
        if self.nvml.nvmlInit_v2() or self.nvml.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(self.card)):
            sys.exit("no NVIDIA card")

    def value(self, function, kind, *arguments):
        v = kind()
        return None if getattr(self.nvml, function)(self.card, *arguments, ctypes.byref(v)) else v

    def energy(self):
        return self.value("nvmlDeviceGetTotalEnergyConsumption", ctypes.c_ulonglong).value / 1000

    def memory(self):
        """Memory in use, in MiB, as shown by nvidia-smi."""
        m = Memory(version=ctypes.sizeof(Memory) | 2 << 24)
        return None if self.nvml.nvmlDeviceGetMemoryInfo_v2(self.card, ctypes.byref(m)) else m.used / 2**20

    def temperature(self):
        return self.value("nvmlDeviceGetTemperature", ctypes.c_uint, 0).value

    def load(self):
        return self.value("nvmlDeviceGetUtilizationRates", ctypes.c_uint * 2)[0]

    @staticmethod
    def about():
        return cmd("nvidia-smi", "--query-gpu=name,driver_version,vbios_version,ecc.mode.current,power.limit,memory.total,pcie.link.gen.max,pcie.link.width.current", "--format=csv,noheader")


class Amd(threading.Thread):
    """AMD card with the most memory, through sysfs. Its power is added up twenty times per second to get an energy."""

    def __init__(self):
        super().__init__(daemon=True)
        self.device = max(Path("/sys/class/drm").glob("card[0-9]/device"), key=lambda d: int(read(d / "mem_info_vram_total") or 0))
        self.hwmon = next((self.device / "hwmon").glob("hwmon*"))
        self.joules, self.last, self.lock = 0.0, (time.perf_counter(), self.power()), threading.Lock()
        self.start()

    def power(self):
        return int(read(self.hwmon / "power1_average")) / 1e6

    def energy(self):
        with self.lock:
            now = time.perf_counter(), self.power()
            self.joules += (now[0] - self.last[0]) * (now[1] + self.last[1]) / 2
            self.last = now
            return self.joules

    def run(self):
        while True:
            self.energy()
            time.sleep(0.05)

    def memory(self):
        return int(read(self.device / "mem_info_vram_used")) / 2**20

    def temperature(self):
        return int(read(self.hwmon / "temp1_input")) // 1000

    def load(self):
        return int(read(self.device / "gpu_busy_percent") or 0)

    def about(self):
        pci = self.device.resolve().name
        return {"pci": cmd("lspci", "-nn", "-s", pci), "vbios": read(self.device / "vbios_version"), "limit_w": int(read(self.hwmon / "power1_cap")) / 1e6,
                "memory_mib": int(read(self.device / "mem_info_vram_total")) // 2**20, "pcie": f"{read(self.device / 'current_link_speed')} x{read(self.device / 'current_link_width')}",
                "drivers": cmd("dpkg-query", "-W", "-f", "${Package} ${Version}\n", "mesa-vulkan-drivers", "firmware-amd-graphics", "amdrocm-core10.2-gfx1201").split("\n")}


class Meter(threading.Thread):
    """Energy counters read on demand; power, memory and temperature written twice per second."""

    def __init__(self, output, card):
        super().__init__(daemon=True)
        self.card = card
        self.rapl = Path("/sys/class/powercap/intel-rapl:0")  # also the name of the AMD counter
        self.range = int(read(self.rapl / "max_energy_range_uj")) / 1e6
        self.last, self.turns = 0.0, 0
        self.label, self.lock, self.readings = ("", ""), threading.Lock(), []
        self.file = open(output / "sensors.csv", "a", newline="", encoding="utf-8")  # noqa: SIM115 -- open for the whole run
        self.csv = csv.writer(self.file, lineterminator="\n")
        if self.file.tell() == 0:
            self.csv.writerow(["t", "config", "test", "card_w", "cpu_w", "gpu_c", "gpu_load", "card_memory_mib", "ram_available_mib"])

    def energy(self):
        """(time, joules of the card, joules of the processor)"""
        with self.lock:
            card, cpu = self.card.energy(), int(read(self.rapl / "energy_uj")) / 1e6
            self.turns += cpu < self.last  # the counter goes back to zero every ten minutes or so
            self.last = cpu
            return time.perf_counter(), card, cpu + self.turns * self.range

    @staticmethod
    def ram_available():
        return int(re.search(r"MemAvailable:\s+(\d+)", read("/proc/meminfo"))[1]) / 1024

    def run(self):
        before = self.energy()
        while True:
            time.sleep(0.5)
            now = self.energy()
            seconds = now[0] - before[0]
            r = (now[0], (now[1] - before[1]) / seconds, (now[2] - before[2]) / seconds, self.card.temperature(), self.card.load(), self.card.memory(), self.ram_available())
            self.readings.append(r)
            if self.label[0]:
                self.csv.writerow([f"{time.time():.1f}", *self.label, f"{r[1]:.1f}", f"{r[2]:.1f}", r[3], r[4], f"{r[5]:.0f}", f"{r[6]:.0f}"])
                self.file.flush()
            before = now

    def since(self, start):
        """Highest card memory and temperature, lowest RAM available since this time."""
        r = [x for x in list(self.readings) if x[0] >= start] or self.readings[-1:]
        return max(x[5] for x in r), max(x[3] for x in r), min(x[6] for x in r)


def spent(a, b):
    """Seconds and joules between two readings of the counters."""
    return {"seconds": round(b[0] - a[0], 4), "card_j": round(b[1] - a[1], 1), "cpu_j": round(b[2] - a[2], 1)}


class Bench:
    def __init__(self, a):
        self.a, self.output = a, Path(a.output)
        self.output.mkdir(parents=True, exist_ok=True)
        self.backend = a.device.rstrip("0123456789").lower()
        self.card = Nvidia() if self.backend == "cuda" else Amd()
        self.meter = Meter(self.output, self.card)
        self.idle = self.card.memory()
        self.meter.start()
        self.server, self.config = None, {}
        root = Path(a.bin).resolve().parents[2]
        self.text = "\n\n".join(read(f) for d in ("docs", "tools") for f in sorted((root / d).rglob("*.md")))
        self.version = re.search(r"build (\d+), commit (\w+)", cmd("bash", "-c", f"{a.bin} --version 2>&1"))
        self.tokens = {}
        self.done = {d["config"] for d in map(json.loads, filter(None, read(self.output / "results.jsonl").split("\n"))) if d["kind"] != "load" and d["ok"]}

    @staticmethod
    def say(text):
        print(time.strftime("[server-tests %H:%M:%S] ") + text, flush=True)

    def write(self, d):
        with open(self.output / "results.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({**self.config, **d}, ensure_ascii=False) + "\n")

    @staticmethod
    def call(path, data=None):
        c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=60)
        c.request("POST" if data else "GET", path, json.dumps(data) if data else None, {"Content-Type": "application/json"})
        r = c.getresponse()
        return json.load(r) if r.status == 200 else None

    def start(self, stage, name, model, arguments, ctx, kv, slots=1, cache_ram=0):
        """Starts the server; False if it does not hold in memory, or if this configuration is already in the results."""
        if name in self.done:
            self.say(f"already measured: {name}")
            return False
        self.config = {"stage": stage, "config": name, "model": model, "backend": self.backend, "mtp": "draft-mtp" in arguments, "kv": kv, "ctx": ctx, "slots": slots}
        words = (f"--ctx-size {ctx} --flash-attn on --cache-type-k {kv} --cache-type-v {kv} --cache-ram {cache_ram} " + arguments.format(models=self.a.models_dir, slots=slots) + f" --device {self.a.device}").split()
        self.say(f"start | {name} | {self.backend} | loading, {ctx:,} tokens")
        time.sleep(3)
        self.meter.label, self.free = (name, "load"), self.meter.ram_available()
        begin, log = time.perf_counter(), self.output / f"load-{name}.log"
        with open(log, "w", encoding="utf-8") as f:
            self.server = subprocess.Popen([self.a.bin, "--host", "127.0.0.1", "--port", str(PORT), "-lv", "4", *words], stdout=f, stderr=subprocess.STDOUT,
                                           env={**os.environ, "GOMP_SPINCOUNT": "3000000", "LLAMA_SERVER_SLOTS_DEBUG": "1"})
        (self.output / "tmp-srv.log").unlink(missing_ok=True)
        (self.output / "tmp-srv.log").symlink_to(log.name)
        ready = False
        while not ready and self.server.poll() is None and time.perf_counter() - begin < 600:
            time.sleep(0.5)
            try:
                ready = self.call("/health") is not None
            except OSError:
                pass
        text = read(log)
        sizes = {k: round(sum(map(float, re.findall(p, text))), 1) for k, p in (
            ("kv_mib", r"llama_kv_cache:\s+(?:CUDA|ROCm|Vulkan)\d KV buffer size =\s*([\d.]+)"), ("state_mib", r"(?:CUDA|ROCm|Vulkan)\d RS buffer size =\s*([\d.]+)"),
            ("weights_mib", r"(?:CUDA|ROCm|Vulkan)\d model buffer size =\s*([\d.]+)"), ("pinned_mib", r"(?:CUDA|ROCm|Vulkan)_Host model buffer size =\s*([\d.]+)"),
            ("mapped_mib", r"CPU_Mapped model buffer size =\s*([\d.]+)"), ("expert_cache_mib", r"CUDA\d MoE cache size =\s*([\d.]+)"))}
        # the server sizes the buffers of a context several times: only the first one of each context counts
        found = (re.search(r"sched_reserve:\s+(?:CUDA|ROCm|Vulkan)\d compute buffer size =\s*([\d.]+)", part) for part in text.split("constructing llama_context")[1:])
        sizes["compute_mib"] = round(sum(float(m[1]) for m in found if m), 1)
        errors = [li for li in text.split("\n") if re.search(r"error|failed|out of memory", li, re.IGNORECASE)]
        self.write({"kind": "load", "ok": ready, "llama_cpp": f"b{self.version[1]}", "command": " ".join(["GOMP_SPINCOUNT=3000000 llama-server", *words]), "load_s": round(time.perf_counter() - begin, 1),
                    **sizes, "card_memory_mib": round(self.card.memory()), **({} if ready else {"error": " / ".join(errors[-3:])[:400]})})
        if not ready:
            self.say(f"result | {name} | {self.backend} | loading, {ctx:,} tokens | failed: " + (errors[-1][:120] if errors else "no answer"))
            self.stop()
            return False
        if model not in self.tokens:
            question, answer = {"role": "user", "content": "@@@"}, {"role": "assistant", "content": "###"}
            head, tail = self.call("/apply-template", {"messages": [question]})["prompt"].split("@@@")
            past, turn = self.call("/apply-template", {"messages": [question, answer, question]})["prompt"].split("@@@")[1].split("###")  # around an earlier answer
            self.tokens[model] = {k: self.call("/tokenize", {"content": v, "add_special": False, "parse_special": k in ("head", "tail", "past", "turn")})["tokens"]
                                  for k, v in (("head", head), ("tail", tail), ("past", past), ("turn", turn), ("text", self.text), *((q, q) for q in {LONG_QUESTION, *SHORT_QUESTIONS}))}
        self.request(self.prompt(256, SHORT_QUESTIONS[0]), 1, 32)  # not recorded: the first request also pays for the start-up
        return True

    def fetch(self, *prompts):
        """One request with every token of these prompts once, not recorded: their embeddings are then in RAM."""
        self.meter.label = (self.config["config"], "embeddings")
        self.request(list(dict.fromkeys(t for p in prompts for t in p)), 1, 32)

    def stop(self):
        self.meter.label = ("", "")
        if self.server:
            self.server.terminate()
            try:
                self.server.wait(60)
            except subprocess.TimeoutExpired:
                self.server.kill()
                self.server.wait()
        self.server = None
        end = time.time() + 30
        while self.card.memory() > self.idle + 100 and time.time() < end:
            time.sleep(0.5)

    def prompt(self, size, question, share=0.0):
        """Exactly this number of tokens: template, documentation taken from this share of the text, question."""
        t = self.tokens[self.config["model"]]
        length = size - len(t["head"]) - len(t["tail"]) - len(t[question])
        begin = int(share * (len(t["text"]) - length))
        return t["head"] + t["text"][begin:begin + length] + t[question] + t["tail"]

    def request(self, prompt, seed, written=WRITTEN, barrier=None, slot=0, reuse=False):
        body = json.dumps({"prompt": prompt, "n_predict": written, "seed": seed, "id_slot": slot, "cache_prompt": reuse, "return_tokens": reuse, "stream": True, **SAMPLING})
        c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=900)
        c.connect()
        if barrier:
            barrier.wait()
        sent, first, last, parts = self.meter.energy(), None, {}, []
        c.request("POST", "/completion", body, {"Content-Type": "application/json"})
        for line in c.getresponse():
            if line.startswith(b"data: "):
                first = first or self.meter.energy()
                last = line
                if reuse:
                    parts.append(line)
        end, d = self.meter.energy(), json.loads(last[6:])
        t = d["timings"]
        if t.get("cache_n") and not reuse:
            sys.exit("prompt reused: the reading speed would be wrong")
        return {"prompt_n": t["prompt_n"], "prompt_tps": round(t["prompt_per_second"], 2), "written_n": t["predicted_n"], "written_tps": round(t["predicted_per_second"], 2),
                "slot": d.get("id_slot"), "ttft_s": round(first[0] - sent[0], 4), "server_prompt_s": round(t["prompt_ms"] / 1000, 4), "drafted_n": t.get("draft_n"), "accepted_n": t.get("draft_n_accepted"),
                **({"reused_n": t.get("cache_n", 0), "answer": [n for p in parts for n in json.loads(p[6:]).get("tokens", ())]} if reuse else {}), "marks": (sent, first, end)}

    def single(self, test, size, question, run, share=0.0, written=WRITTEN, prompt=None, **more):
        """One request alone on the server. With a prompt already made, the server may reuse what it has in cache; the tokens of the answer are returned."""
        name = self.config["config"]
        self.say(f"start | {name} | {self.backend} | {test}, pass {run}")
        self.meter.label = (name, test)
        try:
            r = self.request(prompt or self.prompt(size, question, share), run, written, reuse=prompt is not None)
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as ex:
            time.sleep(3)  # a server that stops writes its error first
            errors = re.findall(r"^\S+ E (.*(?:error|failed).*)$", read(self.output / f"load-{name}.log"), re.MULTILINE)
            error = errors[-1][:300] if errors else f"{type(ex).__name__} {ex}"[:300]
            self.write({"kind": "request", "test": test, "pass": run, "ok": False, "error": error})
            self.say(f"result | {name} | {self.backend} | {test} | failed: {error[:120]}")
            return None
        (sent, first, end), answer = r.pop("marks"), r.pop("answer", None)
        reading, writing = spent(sent, first), spent(first, end)
        memory, temperature, ram = self.meter.since(sent[0])
        self.write({"kind": "request", "test": test, "pass": run, "ok": True, **more, **r, "reading": reading, "writing": writing, "card_memory_mib": round(memory),
                    "ram_mib": round(self.free - ram), "temperature_c": temperature})
        self.say(f"result | {name} | {self.backend} | {test} | {r['written_tps']:.1f} | {writing['card_j'] / writing['seconds']:.0f}")
        return r if answer is None else answer

    def together(self, clients, run, pick=False):
        """The same eight requests, sent by groups of this size: each group starts when the previous one has finished.

        The requests of a group are in slots that follow one another: llama.cpp does not compute the others together (src/llama-batch.cpp, split_equal).
        With pick, the server chooses the slots.
        """
        name, test = self.config["config"], f"{clients} at once"
        self.say(f"start | {name} | {self.backend} | {test}, pass {run}")
        self.meter.label = (name, test)
        groups = []
        for g in range(0, len(SHORT_QUESTIONS), clients):
            answers, barrier = [None] * clients, threading.Barrier(clients)

            def client(i, g=g, answers=answers, barrier=barrier):
                n = g + i
                answers[i] = self.request(self.prompt(512, SHORT_QUESTIONS[n], n / len(SHORT_QUESTIONS)), 100 * run + n, barrier=barrier, slot=-1 if pick else n)

            threads = [threading.Thread(target=client, args=(i,)) for i in range(clients)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            if None in answers:
                self.write({"kind": "group", "test": test, "clients": clients, "pass": run, "ok": False, "error": "a request failed"})
                self.say(f"result | {name} | {self.backend} | {test} | failed")
                return
            marks = [r.pop("marks") for r in answers]
            begin, first, end = min(m[0] for m in marks), min(m[1] for m in marks), max(m[2] for m in marks)
            memory, temperature, ram = self.meter.since(begin[0])
            groups.append({"kind": "group", "test": test, "clients": clients, "pass": run, "group": g // clients, "ok": True, "requests": answers, "whole": spent(begin, end),
                           "writing": spent(first, end), "card_memory_mib": round(memory), "ram_mib": round(self.free - ram), "temperature_c": temperature})
        for g in groups:
            self.write(g)
        total = sum(r["written_n"] for g in groups for r in g["requests"]) / sum(g["whole"]["seconds"] for g in groups)
        self.say(f"result | {name} | {self.backend} | {test} | {total:.1f} | {statistics.mean(g['whole']['card_j'] / g['whole']['seconds'] for g in groups):.0f}")

    # stages

    def qwen4(self):
        """Qwen4 on this card: (start of the configuration name, server options)."""
        return (f"qwen4-{self.backend}", FITS) if self.a.fits else ("qwen4-moecache", CACHE)

    def variants(self, stage):
        """Qwen4 without, then with MTP: (configuration, server options)."""
        name, extra = self.qwen4()
        return (f"{name}-{stage}", extra), (f"{name}-mtp-{stage}", extra + QWEN4_MTP)

    def context(self):
        for name, extra in self.variants("context"):
            if self.start("context", name, "Qwen4 35B-A3B UD-Q4_K_M", QWEN4 + extra, 131072, "q8_0"):
                self.fetch(self.prompt(FILLED[-1], LONG_QUESTION))
                for run in range(1, self.a.passes + 1):
                    for size in FILLED:
                        self.single(f"{size // 1024}K filled", size, LONG_QUESTION, run, filled=size)
            self.stop()

    def concurrent(self):
        for name, extra in self.variants("concurrent"):
            if self.start("concurrent", name, "Qwen4 35B-A3B UD-Q4_K_M", QWEN4 + extra, 131072, "q8_0", len(SHORT_QUESTIONS)):
                self.fetch(*(self.prompt(512, q, n / len(SHORT_QUESTIONS)) for n, q in enumerate(SHORT_QUESTIONS)))
                for run in range(1, self.a.passes + 1):
                    for clients in CLIENTS:
                        self.together(clients, run)
            self.stop()

    def kv(self):
        qwen4, extra = self.qwen4()
        qwen38 = f"qwen3.8-27b-{self.backend}" if self.a.fits else "qwen3.8-27b"
        for name, model, arguments in ((qwen38, "Qwen3.8 27B Q4_K_M", QWEN38), (qwen4, "Qwen4 35B-A3B UD-Q4_K_M", QWEN4 + extra)):
            for ctx in (32768, 65536):
                for kind in ("f16", "q8_0", "q4_0"):
                    if self.start("kv", f"{name}-kv-{kind}-{ctx // 1024}k", model, arguments, ctx, kind):
                        self.fetch(self.prompt(ctx - 1024, LONG_QUESTION))
                        for run in range(1, self.a.passes + 1):
                            if self.single(f"{ctx // 1024}K reserved, {kind}", ctx - 1024, LONG_QUESTION, run, filled=ctx - 1024) is None:
                                break
                    self.stop()

    def experts(self):
        model = "Qwen4 35B-A3B UD-Q4_K_M"
        for extra, choice in (("", [n for n, _ in EXPERTS]), ("-mtp", EXPERTS_MTP)):
            for title in choice:
                if self.start("experts", f"qwen4-experts-{title}{extra}", model, QWEN4 + dict(EXPERTS)[title] + (QWEN4_MTP if extra else ""), 131072, "q8_0"):
                    for n, question in enumerate(SHORT_QUESTIONS):
                        self.single("512 read", 512, question, n + 1, n / len(SHORT_QUESTIONS), filled=512)
                    self.single("16K filled", 16384, LONG_QUESTION, 1, filled=16384)
                self.stop()

    def batch(self):
        name, extra, usual = (f"qwen4-{self.backend}", "", 2048) if self.a.fits else ("qwen4", CACHE, 8192)
        for n in (512, 1024, 2048, 4096, 8192):
            sizes = (4096,) if n == usual else (4096, 16384, 32768)
            if self.start("batch", f"{name}-ubatch-{n}", "Qwen4 35B-A3B UD-Q4_K_M", QWEN4 + extra + f" -ub {n} -b {max(n, 2048)}", 131072, "q8_0"):
                self.fetch(self.prompt(sizes[-1], LONG_QUESTION))
                for run in range(1, self.a.passes + 1):
                    for size in sizes:
                        self.single(f"{size // 1024}K read, ubatch {n}", size, LONG_QUESTION, run, written=128, filled=size, ubatch=n)
            self.stop()

    def tuned(self):
        n = TUNED[self.backend]
        for name, extra in ((f"qwen4-{self.backend}-tuned", ""), (f"qwen4-{self.backend}-mtp-tuned", QWEN4_MTP)):
            if self.start("tuned", name, "Qwen4 35B-A3B UD-Q4_K_M", QWEN4 + f" -b {max(n, 2048)} -ub {n}" + extra, 131072, "f16"):
                self.fetch(self.prompt(FILLED[-1], LONG_QUESTION))
                for run in range(1, self.a.passes + 1):
                    for size in (65536, 122880):
                        self.single(f"{size // 1024}K filled", size, LONG_QUESTION, run, filled=size, ubatch=n)
            self.stop()

    def corners(self):
        for kind, n in (("f16", 2048), ("q8_0", 4096)):
            if self.start("corners", f"qwen4-{self.backend}-mtp-{kind}-{n}", "Qwen4 35B-A3B UD-Q4_K_M", QWEN4 + f" -b {n} -ub {n}" + QWEN4_MTP, 131072, kind):
                self.fetch(self.prompt(FILLED[-1], LONG_QUESTION))
                for run in range(1, self.a.passes + 1):
                    for size in (65536, 122880):
                        self.single(f"{size // 1024}K filled", size, LONG_QUESTION, run, filled=size, ubatch=n)
            self.stop()

    def reuse(self):
        for (kind, n), end, extra in zip(LONG[self.backend], ("", "-mtp"), ("", QWEN4_MTP), strict=True):
            if self.start("reuse", f"qwen4-{self.backend}{end}-reuse", "Qwen4 35B-A3B UD-Q4_K_M", QWEN4 + f" -b {max(n, 2048)} -ub {n}" + extra, 131072, kind, cache_ram=16384):
                t = self.tokens[self.config["model"]]
                # texts that do not begin at the same place: nothing is reused between two sizes or two conversations
                plan = ((65536, 0.0, 0.3), (122880, 1.0, 0.5))
                self.fetch(*(self.prompt(size, LONG_QUESTION, share) for size, *shares in plan for share in shares), *(t[q] for q in SHORT_QUESTIONS))

                def turn(before, question, t=t):
                    return before + t["turn"] + t[question] + t["tail"]

                for run in range(1, self.a.passes + 1):
                    for size, share, elsewhere in plan:
                        def ask(test, prompt, written=WRITTEN, size=size, run=run, n=n):
                            return self.single(f"{size // 1024}K, {test}", size, None, run, written=written, prompt=prompt, filled=len(prompt), ubatch=n)

                        first = self.prompt(size, LONG_QUESTION, share)
                        answer = ask("first request", first)
                        ask("next turn, whole answer", turn(first + (answer or []), SHORT_QUESTIONS[0]))
                        visible = t["text"][:256]  # stands for the answer without its reasoning, which most programs remove from the earlier turns
                        ask("next turn, without the reasoning", turn(first[:-len(t["tail"])] + t["past"] + visible, SHORT_QUESTIONS[1]))
                        other = first[:-len(t["tail"]) - len(t[LONG_QUESTION])] + t[SHORT_QUESTIONS[2]] + t["tail"]
                        answer = ask("another question", other)
                        ask("another conversation", self.prompt(size, LONG_QUESTION, elsewhere), 32)
                        ask("back to the first conversation", turn(other + (answer or []), SHORT_QUESTIONS[3]))
            self.stop()

    def unified(self):
        for name, extra in self.variants("unified"):
            if self.start("unified", name, "Qwen4 35B-A3B UD-Q4_K_M", QWEN4 + " --kv-unified" + extra, 131072, "q8_0", len(SHORT_QUESTIONS)):
                self.fetch(*(self.prompt(512, q, n / len(SHORT_QUESTIONS)) for n, q in enumerate(SHORT_QUESTIONS)))
                for run in range(1, self.a.passes + 1):
                    for clients in (4, 8):
                        self.together(clients, run, pick=True)
            self.stop()

    def go(self):
        stages = {"context": "filled contexts", "concurrent": "simultaneous requests", "kv": "KV cache types", "experts": "expert cache", "batch": "batch size",
                  "tuned": "F16 and best batch", "corners": "KV cache type or batch", "reuse": "prompt cache", "unified": "unified KV cache"}
        governors = {f: read(f) for f in Path("/sys/devices/system/cpu").glob("cpu[0-9]*/cpufreq/scaling_governor")}
        begin = time.time()
        (self.output / f"env-{self.backend}.json").write_text(json.dumps({
            "date": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "kernel": os.uname().release, "cpu": re.search(r"model name\s*: (.+)", read("/proc/cpuinfo"))[1],
            "memory": re.findall(r"^\s(?:Size|Part Number|Configured Memory Speed): (?!No Module|Unknown)(.+)$", cmd("dmidecode", "-t", "memory"), re.MULTILINE),
            "card": self.card.about(), "device": self.a.device,
            "llama_cpp": {"build": int(self.version[1]), "commit": self.version[2]}, "governor": "performance", "text_characters": len(self.text), "written": WRITTEN, "sampling": SAMPLING,
        }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        self.say(f"program | server | {begin:.0f} | {begin + self.a.minutes * 60:.0f}")
        try:
            for g in governors:
                g.write_text("performance")
            choice = self.a.stages.split(",")
            for i, s in enumerate(choice, 1):
                self.say(f"stage | {i} | {len(choice)} | {stages[s]}")
                getattr(self, s)()
        finally:
            self.stop()
            (self.output / "tmp-srv.log").unlink(missing_ok=True)
            for g, v in governors.items():
                g.write_text(v)
        self.say(f"finished after {(time.time() - begin) / 60:.0f} min")
        print("END", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--bin", required=True)
    p.add_argument("--models-dir", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--device", default="CUDA0", help="CUDA0, ROCm0 or Vulkan0, as named by llama-server --list-devices")
    p.add_argument("--fits", action="store_true", help="the card holds the whole model: batch of 2,048 instead of the expert cache")
    p.add_argument("--stages", default="context,concurrent,kv,experts,batch")
    p.add_argument("--passes", type=int, default=1, help="same requests, other random draws")
    p.add_argument("--minutes", type=int, default=50, help="planned duration, only shown in the log")
    Bench(p.parse_args()).go()
