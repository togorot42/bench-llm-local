#!/usr/bin/env python3
"""Two different models at the same time, one per card: does each keep its speed?

Usage: two-models.py <output folder>   (two NVIDIA cards)
Two llama-server, one per card. The same questions go to the first alone, to the second alone, then to both together.
Only the answers given while the other server was also working count.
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
MODELS = Path(os.environ.get("MODELS", "/home/llm/models"))
COMMON = ["--host", "127.0.0.1", "-ngl", "99", "--flash-attn", "on", "--parallel", "1", "--cache-type-k", "q8_0", "--cache-type-v", "q8_0"]
SERVERS = [
    ("gpt-oss 20B", 18131, ["-c", "65536", "-m", str(MODELS / "gpt-oss-20b-fresh.gguf")]),
    ("Qwen3.8 27B Q3, MTP", 18132, ["-c", "32768", "-m", str(MODELS / "qwen3.8-27b-unsloth-udq3kxl.gguf"), "-md", str(MODELS / "mtp-Qwen3.8-27B-Q4_0.gguf"),
                                    "--spec-type", "draft-mtp", "--spec-draft-n-max", "3"]),
]
# The published results were measured with the same questions in French.
LONG = "Here is a production log to summarize.\n" + "".join(f"Line {i}: service {i % 17} answered in {i * 37 % 911} ms, queue length {i * 13 % 101}.\n" for i in range(220))
QUESTIONS = ["Explain in detail how a search engine works.", "Write an LRU cache class in Python with its unit tests.",
             "Tell the story of the construction of the Suez Canal.", LONG + "\nSummarize this log, then suggest improvements."]


def ask(port, question):
    body = json.dumps({"prompt": question, "n_predict": 384, "temperature": 0, "ignore_eos": True, "cache_prompt": False}).encode()
    start = time.time()
    with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/completion", body, {"Content-Type": "application/json"}), timeout=300) as r:
        t = json.load(r)["timings"]
    return {"start": start, "end": time.time(), "prompt_tokens": t["prompt_n"], "prompt_speed": t["prompt_per_second"], "generated_tokens": t["predicted_n"], "generation_speed": t["predicted_per_second"]}


def power():
    r = subprocess.run(["nvidia-smi", "--query-gpu=power.draw.instant", "--format=csv,noheader,nounits"], capture_output=True, text=True, check=True, env={**os.environ, "CUDA_DEVICE_ORDER": "PCI_BUS_ID"})
    return [float(x) for x in r.stdout.split()]


def series(active, rounds=2):
    """Each active server answers every question, at least `rounds` times and until all of them are done."""
    rep, watts, finished = {i: [] for i in active}, [], set()

    def loop(i):
        while len(finished) < len(active):
            for q in QUESTIONS:
                rep[i].append({**ask(SERVERS[i][1], q), "question": QUESTIONS.index(q)})
            if len(rep[i]) >= rounds * len(QUESTIONS):
                finished.add(i)

    threads = [threading.Thread(target=loop, args=(i,)) for i in active]
    for f in threads:
        f.start()
    while any(f.is_alive() for f in threads):
        watts.append(power())
        time.sleep(1)
    shared = min(r[-1]["end"] for r in rep.values())  # beyond this point, one server works alone
    return {i: [x for x in r if x["end"] <= shared + 0.01] for i, r in rep.items()}, [round(sum(w[c] for w in watts) / len(watts), 1) for c in range(len(watts[0]))]


def mean(answers, key):
    """Mean per question first: each question weighs the same, alone or together."""
    per = {}
    for x in answers:
        if key == "generation_speed" or x["prompt_tokens"] > 1000:
            per.setdefault(x["question"], []).append(x[key])
    return sum(sum(v) / len(v) for v in per.values()) / len(per) if per else 0


def main():
    output = Path(sys.argv[1])
    output.mkdir(parents=True, exist_ok=True)
    log = open(output / "run.log", "a", encoding="utf-8")

    def say(what):
        print(f"[extended {time.strftime('%H:%M:%S')}] {what}", file=log, flush=True)

    say(f"program | two-models | {time.time():.0f} | {time.time() + 300:.0f}")
    say("stage | 1 | 1 | two models at once, one per card")
    procs = []
    try:
        for card, (_, port, options) in enumerate(SERVERS):
            env = {**os.environ, "CUDA_DEVICE_ORDER": "PCI_BUS_ID", "CUDA_VISIBLE_DEVICES": str(card), "GGML_VK_VISIBLE_DEVICES": "", "GOMP_SPINCOUNT": "3000000"}
            procs.append(subprocess.Popen([BIN, "--port", str(port), *COMMON, *options], env=env, stdout=subprocess.DEVNULL, stderr=open(output / f"server-{card + 1}.log", "w", encoding="utf-8")))
        for (name, port, _), p in zip(SERVERS, procs, strict=True):
            for _ in range(120):
                if p.poll() is not None:
                    raise SystemExit(f"{name}: the server stopped")
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2).close()
                    break
                except OSError:
                    time.sleep(1)
            ask(port, QUESTIONS[0])  # warm-up
        result = {"servers": [s[0] for s in SERVERS], "options": [s[2] for s in SERVERS], "series": {}}
        for key, active in (("first alone", [0]), ("second alone", [1]), ("together", [0, 1])):
            for i in active:
                say(f"start | {SERVERS[i][0]} | cuda | {key}")
            rep, watts = series(active)
            result["series"][key] = {"watts": watts, "answers": {SERVERS[i][0]: r for i, r in rep.items()}}
            for i, r in rep.items():
                say(f"result | {SERVERS[i][0]} | cuda | tg, {key} | {mean(r, 'generation_speed'):.1f} | {watts[i]:.0f}")
                say(f"result | {SERVERS[i][0]} | cuda | pp, {key} | {mean(r, 'prompt_speed'):.1f} | {watts[i]:.0f}")
        (output / "two-models.json").write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    finally:
        for p in procs:
            p.terminate()
        for p in procs:
            p.wait()
        print("END", file=log, flush=True)


if __name__ == "__main__":
    main()
