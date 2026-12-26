#!/usr/bin/env python3
"""Builds the results page (index.html, self-contained) from the raw results.

Reads : campaign.json (texts, series, settings), the .jsonl files of ../protocol/results and the .json of ../quality.
Writes: index.html, a single file with no external dependency.

Usage: python3 build.py [--output path/index.html]
"""

import argparse
import csv
import html
import json
import re
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent / "protocol" / "results"
BACKENDS = {"cuda": "CUDA", "rocm": "ROCm", "sycl": "SYCL", "vulkan": "Vulkan"}
SPEED = "Tokens generated per second, mean of six short answers"
PROMPT = "Prompt tokens per second, prompt of about 11,000 tokens"
SETTINGS = {"": "", "ram": "partly in RAM", "asleep": "threads asleep", "awake": "threads kept awake", "cache": "expert cache", "tensor": "tensor split"}
# end of a configuration name in the lists: (setting, MTP)
ENDINGS = {"std": ("", False), "mtp": ("", True), "fit": ("", False), "fit-active": ("awake", False), "fit-awake": ("awake", False), "fit-mtp": ("awake", True),
           "moecache": ("cache", False), "moecache-active": ("cache", False), "moecache-mtp": ("cache", True), "tensor": ("tensor", False), "tensormtp": ("tensor", True)}
sys.path.insert(0, str(HERE.parent / "quality"))
from compare import compare


def read_lines(path):
    return [json.loads(li) for li in (RESULTS / path).read_text(encoding="utf-8").splitlines() if li.startswith("{")]


def read_server(files):
    """Successful llama-server configurations of several files; a later file replaces an earlier one."""
    return {d["name"]: d for f in files for d in read_lines(f) if d.get("ok")}


def read_sensors(file):
    """What the sensors showed during a llama-server series, one reading per second: {configuration: {power, memory}}.

    Steps of bench-spec.sh: 0 and 1, start; 2 to 7, six short answers; 8, long prompt. Step 2 is left out: the card is still speeding up, and some
    of its readings belong to the start of the next configuration. RAM: what the server takes compared with the moment when the card is empty,
    without the part of the model mapped from its file, which the system can take back.
    """
    sensors = file.with_name(file.name.replace("spec-", "sensors-")).with_suffix(".csv")
    if not sensors.exists():
        return {}
    readings = {}
    with open(sensors, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            readings.setdefault(r["config"], []).append(r)

    def values(rows, column, last):
        return [float(r[column]) for r in rows if r["step"].isdigit() and 3 <= int(r["step"]) <= last and r[column]]

    res = {}
    for name, rows in readings.items():
        card, processor, memory, ram = values(rows, "card_w", 7), values(rows, "cpu_w", 7), values(rows, "vram_mib", 8), values(rows, "ram_available_mib", 8)
        empty = [float(r["ram_available_mib"]) for r in rows if r["vram_mib"] and float(r["vram_mib"]) < 700 and r["ram_available_mib"]]
        if card and processor and memory and ram and empty:
            res[name] = {"card_w": statistics.mean(card), "cpu_w": statistics.mean(processor), "vram_gib": max(memory) / 1024, "ram_gib": (max(empty) - min(ram)) / 1024}
    return res


def read_settings(card):
    """llama-server on one card: {model: {(backend, setting): {MTP: measurement}}}, models named as in the lists."""
    runs = {}
    for f in card["server"]:
        file = f"{card['id']}/extended/{f}"
        sensors = read_sensors(RESULTS / file)
        runs |= {k: {"vram_gib": int(d["vram_mib_at_max"]) / 1024} | d | sensors.get(k, {}) for k, d in read_server([file]).items()}
    res = {}
    for name, d in runs.items():
        m = re.fullmatch(rf"(.+?)-({'|'.join(BACKENDS)})-(.+)", name)
        if not m or m[3] not in ENDINGS:
            continue  # variant tried once: another context, another way to keep the threads awake
        model, backend, end = m.groups()
        setting, mtp = ENDINGS[end]
        if end.startswith("fit"):
            awake = any(f"{model}-{backend}-fit-{x}" in runs for x in ("active", "awake"))
            if not model.startswith(tuple(card["overflow"])):  # the model fits on the card: the threads change nothing
                if end in ("fit-active", "fit-awake"):
                    continue
                setting = ""
            elif not awake:  # backend that does not need the thread setting, or that always had it
                setting = "ram"
            elif end == "fit":
                setting = "asleep"
        res.setdefault(model, {}).setdefault((backend, setting), {})[mtp] = d
    return res


def read_contexts(card):
    """Speed with a context already filled: {model: {backend: {"tg" or "pp": {tokens in context: tok/s}}}}. 16,384 tokens: common protocol."""
    res = {}
    for (backend, control), m in read_protocol(card).items():
        for model, t in m.items() if not control else ():
            if "tg128@16k" in t:
                res.setdefault(model, {})[backend] = {"tg": {0: t["tg128"]["mean"], 16384: t["tg128@16k"]["mean"]}, "pp": {}}
    file = Path(card) / "extended" / "extended.jsonl"
    for d in read_lines(file) if (RESULTS / file).exists() else ():
        if d["ok"] and d["pass"] == 1 and d["stage"] == "context":
            test, _, place = d["test"].partition("@")
            res[d["model"]][d["backend"]][test[:2]][int(place)] = d["mean"]
    return {model: {k: {t: dict(sorted(p.items())) for t, p in v.items()} for k, v in m.items()} for model, m in res.items()}


def read_requests(card, partial):
    """Several requests at once: {model: {backend: {requests: tokens generated per second in total}}}."""
    res = {}
    file = Path(card) / "extended" / "extended.jsonl"
    for d in read_lines(file) if (RESULTS / file).exists() else ():
        if d["ok"] and d["stage"] == "concurrent" and d["test"] == "concurrent 1 to 32, warm":
            res.setdefault(d["model"], {})[d["backend"]] = {p["pl"]: p["speed_tg"] for p in d["points"]}
    for model, backend, file in partial:  # not enough memory for 32 requests: measured apart
        res.setdefault(model, {}).setdefault(backend, {p["pl"]: p["speed_tg"] for p in read_lines(file)})
    return res


def read_tests(file):
    """Results of server-tests.py: {configuration: {"start": start of the server, "tests": {test: its passes}}}."""
    found = {}
    for d in read_lines(file):
        c = found.setdefault(d["config"], {"start": {"backend": "cuda", **d}, "tests": {}})  # the first series, on the RTX 4090, does not name its backend
        if d["kind"] != "load" and d["ok"]:
            c["tests"].setdefault(d["test"], []).append(d)
    return found


def with_reference(runs):
    """Adds to the stages "experts" and "batch" what other stages had already measured: nothing ran twice.

    Expert cache, the size that --moe-cache-fit picks: the requests sent one at a time (eight slots) and the prompt of 16K. Batch, the size of the
    long contexts (8,192 with the expert cache, 2,048 on a card that holds the model): the prompts of 16K and 32K; with the expert cache, without the
    first pass, slower since the text is then read for the first time.
    """
    for name, usual, context, first in (("qwen4", 8192, "qwen4-moecache", 1), *((f"qwen4-{k}", 2048, f"qwen4-{k}", 0) for k in ("rocm", "vulkan"))):
        if f"{name}-ubatch-{usual}" in runs:
            for size in ("16K", "32K"):
                runs[f"{name}-ubatch-{usual}"]["tests"][f"{size} read, ubatch {usual}"] = runs[f"{context}-context"]["tests"][f"{size} filled"][first:]
    for end in ("", "-mtp") if "qwen4-moecache-context" in runs else ():
        context, alone = runs[f"qwen4-moecache{end}-context"], runs[f"qwen4-moecache{end}-concurrent"]["tests"]["1 at once"]
        runs[f"qwen4-experts-fit{end}"] = {"start": {**context["start"], "stage": "experts"}, "tests": {
            "512 read": [{**d, **d["requests"][0], "kind": "request"} for d in alone], "16K filled": context["tests"]["16K filled"]}}
    return runs


def summary(passes):
    """All the passes of a test of server-tests.py: speeds, first token, tokens accepted, memory, power, tokens per joule.

    Power and tokens per joule: while the answer is written for a single request; from the first request sent to the last token for several
    requests at once, since their total speed also counts the reading of the prompts.
    """
    together = passes[0]["kind"] == "group"
    answers = [r for d in passes for r in (d["requests"] if together else [d])]
    written, drafted, accepted = (sum(r[k] or 0 for r in answers) for k in ("written_n", "drafted_n", "accepted_n"))
    seconds, card, processor = (sum(d["whole" if together else "writing"][k] for d in passes) for k in ("seconds", "card_j", "cpu_j"))
    speeds, waits = [r["written_tps"] for r in answers], [r["ttft_s"] for r in answers]
    prompt = (sum(r["prompt_n"] for r in answers) / sum(max(r["ttft_s"] for r in d["requests"]) for d in passes) if together
              else statistics.mean(r["prompt_tps"] for r in answers))
    # one request from end to end: seconds and joules (card and processor) to read the prompt, then for each token written
    phases = {} if "reading" not in passes[0] else {
        "read": (statistics.mean(d["reading"]["seconds"] for d in passes), statistics.mean(d["reading"]["card_j"] + d["reading"]["cpu_j"] for d in passes)),
        "token": (seconds / written, (card + processor) / written), "reused": statistics.mean(d.get("reused_n", 0) for d in passes), "new": statistics.mean(d["prompt_n"] for d in passes)}
    return {**phases, "each": statistics.mean(speeds), "lowest": min(speeds), "highest": max(speeds), "total": written / seconds, "prompt": prompt, "first": statistics.mean(waits), "last_first": max(waits),
            "accepted": accepted / drafted if drafted else None, "card_w": card / seconds, "cpu_w": processor / seconds, "joule": written / (card + processor),
            "card_gib": max(d["card_memory_mib"] for d in passes) / 1024, "ram_gib": max(d["ram_mib"] for d in passes) / 1024}


def stages(runs):
    """{stage: [(configuration, start of the server, {test: summary of its passes})]}, without the configurations that measured nothing."""
    found = {}
    for k, c in runs.items():
        if c["tests"]:
            found.setdefault(c["start"]["stage"], []).append((k, c["start"], {t: summary(p) for t, p in c["tests"].items()}))
    return found


def served(card):
    """Contexts really filled and requests at once through llama-server, for the explorer: {"contexts" or "requests": {model: {backend, MTP or not: points}}}."""
    res = {"contexts": {}, "requests": {}}
    for c in read_tests(f"{card['id']}/{card['tests']}").values() if "tests" in card else ():
        stage, model, backend = c["start"]["stage"], c["start"]["model"], c["start"]["backend"] + ("-mtp" if c["start"]["mtp"] else "")
        tests = {(d[0].get("filled") or d[0].get("clients")): summary(d) for d in c["tests"].values()}
        if stage == "context":
            values = {"tg": lambda d: d["each"], "pp": lambda d: d["prompt"], "first": lambda d: d["first"], "joule": lambda d: d["joule"],
                      "total": lambda d: sum(whole(d)["s"]), "kj": lambda d: sum(whole(d)["kj"])}
            res["contexts"].setdefault(model, {})[backend] = {name: [[x, round(value(d), 6)] for x, d in sorted(tests.items())] for name, value in values.items()}
        elif stage == "concurrent":
            res["requests"].setdefault(model, {})[backend] = [[x, *(round(d[k], 6) for k in ("total", "each", "first", "joule"))] for x, d in sorted(tests.items())]
    return res


def fastest(settings):
    """The setting that generates fastest, with or without MTP: ((backend, setting), {MTP: measurement})."""
    return max(settings.items(), key=lambda x: max(d["tg_mean"] for d in x[1].values()))


def e(text):
    return html.escape(str(text), quote=True)


def num(x, dec=0):
    return f"{x:,.{dec}f}".replace("-", "\u2212")


def percent(x, dec=0):
    x = round(x, dec) or 0  # neither "+0%" nor "-0%"
    return ("+" if x > 0 else "") + num(x, dec) + "%"


def points(x):
    return ("+" if x > 0 else "") + num(x, 1)


def tip(title, lines):
    """data-tip attribute: the value first, then its label (rendered through textContent)."""
    return e(json.dumps({"title": title, "lines": lines}, ensure_ascii=False))


def label_html(name):
    """"Model, quantization": the quantization goes on a second, more discreet line."""
    model, _, rest = name.partition(", ")
    return e(model) + (f'<span class="sec">{e(rest)}</span>' if rest else "")


def bars(groups, series, unit, dec=0, legend=None):
    """Grouped horizontal bars. groups: [(label, {series: (value, details)})]; legend: [(name, class)] if it is not simply the series.

    A value made of two parts, (first, second), is drawn as two segments: the second one is grey, and the number written is their sum.
    """
    top = max(sum(v) if isinstance(v, tuple) else v for _, vals in groups for v, _ in vals.values())
    out = ['<div class="bars">']
    for label, vals in groups:
        out.append(f'<div class="row"><div class="name">{label_html(label)}</div><div class="tracks">')
        for key, name, css in series:
            if key not in vals:
                continue
            v, details = vals[key]
            parts = v if isinstance(v, tuple) else (v,)
            info = tip(f"{label} — {name}", [[f"{num(sum(parts), dec)} {unit}", "in total" if len(parts) > 1 else "measured"]] + details)
            out.append(
                f'<div class="track" tabindex="0" data-tip="{info}">'
                + "".join(f'<span class="bar {css if i == 0 else "more"}" style="width:{x / top * 84:.2f}%"></span>' for i, x in enumerate(parts))
                + f'<span class="val">{num(sum(parts), dec)}</span></div>'
            )
        out.append("</div></div>")
    out.append("</div>")
    if len(series) > 1:
        out.insert(0, '<div class="legend">' + "".join(
            f'<span><i class="{c}"></i>{e(n)}</span>' for n, c in legend or [(n, c) for _, n, c in series]) + "</div>")
    return "".join(out)


def deltas(lines):
    """Bars of differences in % around zero. lines: [(label, percentage, details)]."""
    low = min(0, min(p for _, p, _ in lines))
    high = max(0, max(p for _, p, _ in lines))
    span = (high - low) or 1
    # room kept for the values written at the end of the bars
    left, right = (14 if low < 0 else 0), 14
    scale = (100 - left - right) / span
    zero = left - low * scale
    out = ['<div class="bars deltas">']
    for label, p, details in lines:
        width = abs(p) * scale
        start = zero if p >= 0 else zero - width
        sign = "pos" if p >= 0 else "neg"
        pos = f"left:calc({zero + width:.2f}% + 6px)" if p >= 0 else f"right:calc({100 - zero + width:.2f}% + 6px)"
        out.append(
            f'<div class="row"><div class="name">{label_html(label)}</div><div class="tracks">'
            f'<div class="track delta" tabindex="0" data-tip="{tip(label, [[percent(p, 1), "difference"]] + details)}">'
            f'<span class="zero" style="left:{zero:.2f}%"></span>'
            f'<span class="bar {sign}" style="left:{start:.2f}%;width:{width:.2f}%"></span>'
            f'<span class="val" style="{pos}">{percent(p, 1)}</span></div></div></div>'
        )
    out.append("</div>")
    return "".join(out)


def table(headers, lines, first_num=1):
    t = "".join(f'<th{" class=n" if i >= first_num else ""}>{e(h)}</th>' for i, h in enumerate(headers))
    c = "".join("<tr>" + "".join(
        f'<td{" class=n" if i >= first_num else ""}>{e(v)}</td>' for i, v in enumerate(li)) + "</tr>" for li in lines)
    return f'<div class="scroll"><table><thead><tr>{t}</tr></thead><tbody>{c}</tbody></table></div>'


def heading(text, more=False):
    return f'<p class="chart-title{" next" if more else ""}">{text}</p>'


def fold(title, body):
    return f"<details><summary>{e(title)}</summary>{body}</details>"


def quality(q):
    """Score of two versions of a model on the same questions: bars, then the table of differences."""
    models = json.loads((HERE.parent / "quality" / q["file"]).read_text(encoding="utf-8"))["models"]
    (ida, name_a), (idb, name_b) = q["versions"]
    groups, lines = [], []
    for ep in q["tests"]:
        a, b = (models[i][ep["id"]] for i in (ida, idb))
        c = compare(a["passed"], b["passed"])
        groups.append((f"{ep['name']}, {ep['source']}", {
            key: (c[key], [[f"{sum(d['passed'].values())} of {d['questions']}", "questions passed"],
                           [num(d["generated_tokens"] / d["questions"]), "tokens per question"]]) for key, d in (("a", a), ("b", b))}))
        lines.append([ep["name"], str(c["n"]), num(c["a"], 1) + "%", num(c["b"], 1) + "%",
                      f"{points(c['delta'])} ± {num(c['margin'], 1)}", str(c["a_only"]), str(c["b_only"])])
    return (heading("Questions passed, in %") + bars(groups, [("a", name_a, "s-ref"), ("b", name_b, "s-1")], "%", 1) + '<div class="next">'
            + table(["Test", "Questions", name_a, name_b, f"{name_b} difference (points)", f"Passed by {name_a} only",
                     f"Passed by {name_b} only"], lines) + "</div>")


def generation_power(file):
    """Median power of the card (W) for each configuration, while it generates the short answers."""
    batches = {}
    with open(RESULTS / file, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if 2 <= int(r["step"]) <= 7 and r["tg"]:
                batches.setdefault(r["config"], []).append(float(r["card_w"]))
    return {name: statistics.median(v) for name, v in batches.items()}


def two_backends(q):
    """The other models on one card: two backends side by side, then the detail."""
    d, w = read_server([q["file"]]), generation_power(q["sensors"])
    series = [("sycl", "SYCL", "s-1"), ("vulkan", "Vulkan", "s-2")]
    lines = [(name, {k: d[key.replace("*", k)] for k, _, _ in series}, {k: w[key.replace("*", k)] for k, _, _ in series}) for key, name in q["models"].items()]

    def groups(value):
        return [(name, {k: (value(m[k]), [[f"{num(m[k]['tg_mean'], 1)} tok/s", "generation"], [f"{num(m[k]['long']['pp'])} tok/s", "long prompt processing"],
                                          [f"{num(p[k])} W", "card, while generating"],
                                          [f"{num(int(m[k]['vram_mib_at_max']) / 1024, 1)} GiB", "card memory"]]) for k in m}) for name, m, p in lines]

    return (heading(SPEED) + bars(groups(lambda m: m["tg_mean"]), series, "tok/s")
            + heading("Prompt tokens per second, long prompt", True) + bars(groups(lambda m: m["long"]["pp"]), series, "tok/s") + '<div class="next">'
            + table(["Model", "Generation, SYCL", "Generation, Vulkan", "Prompt, SYCL", "Prompt, Vulkan", "Card, SYCL (W)", "Card, Vulkan (W)", "Memory, SYCL (MiB)", "Context"],
                    [[name, num(m["sycl"]["tg_mean"], 1), num(m["vulkan"]["tg_mean"], 1), num(m["sycl"]["long"]["pp"]), num(m["vulkan"]["long"]["pp"]),
                      num(p["sycl"]), num(p["vulkan"]), num(int(m["sycl"]["vram_mib_at_max"])), num(m["sycl"]["run_ctx"])] for name, m, p in lines]) + "</div>")


def read_protocol(card):
    """First pass of the common protocol: {(backend, control): {model: {test: measurement}}}."""
    res = {}
    for f in sorted((RESULTS / card).glob("card-*.jsonl")):
        for d in read_lines(f):
            if d["ok"] and d["pass"] == 1:
                res.setdefault((d["backend"], d["control"]), {}).setdefault(d["model"], {})[d["test"]] = d
    return res


def explorer(q, all_cards):
    """Data of the explorer, card by card: llama-server with and without MTP, the common protocol, long contexts, concurrent requests."""
    tests = {"pp512": "pp512", "pp4096": "pp4096", "tg128": "tg", "tg128@16k": "tg16k"}
    models, results, contexts, requests, cards = {}, {}, {}, {}, []
    versions, through_server = set(), {"contexts": {}, "requests": {}}
    for c in all_cards:
        found = {backend: m for (backend, control), m in read_protocol(c["id"]).items() if not control}
        cards.append({k: v for k, v in c.items() if k not in ("server", "overflow", "requests", "tests")})
        for kind, m in served(c).items():
            for name, points in m.items():
                through_server[kind].setdefault(name, {})[c["id"]] = points
        for backend, m in found.items():
            for name, t in m.items():
                if "tg128" not in t:
                    continue
                versions.add(t["tg128"]["llama_cpp"])
                model, _, quant = name.rpartition(" ")
                models[name] = [model, quant, t["tg128"]["size"] / 1e9]
                results.setdefault(name, {}).setdefault(c["id"], {})[backend] = {
                    key: [round(t[x]["mean"], 2), round(t[x]["stdev"], 2), round(t[x]["watts"])] for x, key in tests.items() if x in t}
        for name, m in read_contexts(c["id"]).items():
            contexts.setdefault(name, {})[c["id"]] = {k: {t: [[p, round(x, 6)] for p, x in v[t].items()] for t in v} for k, v in m.items()}
        for name, m in read_requests(c["id"], c.get("requests", ())).items():
            requests.setdefault(name, {})[c["id"]] = {k: [[n, round(x, 6)] for n, x in v.items()] for k, v in m.items()}
    if len(versions) != 1:
        raise ValueError(f"several llama.cpp versions: {versions}")
    shared = {n: m for n, m in results.items() if len(m) > 1}  # a model measured on a single card cannot be compared
    files = {f"{m['name']} {m['quantization']}": m for m in json.loads((HERE.parent / "models.json").read_text(encoding="utf-8"))}

    def measure(d):
        """Generation: mean, lowest and highest answer, after a long prompt; long prompt, short prompts, tokens accepted in %, context;
        power of the card and of the processor, card memory, RAM, tokens of the long prompt."""
        if d:
            speeds = [x["tg"] for x in d["short"]]
            accepted = None if d["accept_rate"] is None else round(d["accept_rate"] * 100)
            after, prompt = (round(d["long"][k], dec) if d["long"] else None for k, dec in (("tg", 1), ("pp", None)))
            sensors = [round(d[k], 3) if k in d else None for k in ("card_w", "cpu_w", "vram_gib", "ram_gib")]
            return [d["tg_mean"], round(min(speeds)), round(max(speeds)), after, prompt, round(d["pp_mean"]), accepted, d["run_ctx"], *sensors, d["long"]["prompt_n"] if d["long"] else None]

    real = {}
    for c in all_cards:
        for key, settings in read_settings(c).items():
            name = q["models"][key]
            real.setdefault(name, {})[c["id"]] = [[backend, setting, measure(pair.get(False)), measure(pair.get(True))] for (backend, setting), pair in settings.items()]
            if name not in models:
                size = sum(f["size"] for f in files[name]["files"] if "mmproj" not in f["file"] and "mtp-" not in f["file"])
                models[name] = [files[name]["name"], files[name]["quantization"], size / 1e9]
    order = sorted(shared.keys() | real.keys(), key=lambda n: models[n][2])
    data = {"versions": {**q["versions"], "bench": versions.pop()}, "start": q["start"], "settings": SETTINGS, "cards": cards, "models": {n: models[n] for n in order},
            "server": {n: real[n] for n in order if n in real}, "bench": {n: shared[n] for n in order if n in shared},
            "contexts": {n: contexts[n] for n in order if n in contexts}, "requests": {n: requests[n] for n in order if n in requests}, "served": through_server}
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def protocol(q):
    """Every card in the same machine: charts with the selected backends, then one table per card."""
    results = {c["id"]: read_protocol(c["id"]) for c in q["cards"]}
    names = {c["id"]: c["name"] for c in q["cards"]}
    series = [((x["card"], x["backend"]), f"{names[x['card']]}, {BACKENDS[x['backend']]}", x["class"]) for x in q["series"]]
    out = []
    for i, (test, title) in enumerate((("tg128", "Tokens generated per second, empty context"), ("tg128@16k", "Tokens generated per second, 16,384 tokens already in context"),
                                       ("pp4096", "Prompt tokens per second, prompt of 4,096 tokens"))):
        groups = []
        for model, name in q["charts"].items():
            vals = {}
            for key, _, _ in series:
                d = results[key[0]].get((key[1], False), {}).get(model, {}).get(test)
                if d:
                    vals[key] = (d["mean"], [[f"± {num(d['stdev'], 1)}", "standard deviation, three measurements"], [f"{num(d['watts'])} W", "card power"],
                                             [f"{num(d['mean'] / d['watts'], 2 if d['mean'] < 1000 else 0)} tok/J", "efficiency"]])
            if vals:
                groups.append((name, vals))
        out.append(heading(title, i > 0) + bars(groups, series, "tok/s"))
    tests = ("pp512", "tg128", "pp4096", "tg128@16k")
    for c in q["cards"]:
        m = results[c["id"]]
        lines = [[model, BACKENDS[backend], *(num(t[x]["mean"], 1 if x.startswith("tg") else 0) if x in t else "—" for x in tests), num(t["tg128"]["watts"]) if "tg128" in t else "—"]
                 for model in m.get((c["backend"], False), {}) for backend in (c["backend"], "vulkan") if (t := m.get((backend, False), {}).get(model))]
        out.append(fold(f"{c['name']}: every measurement, llama.cpp b13704", table(["Model", "Backend", "Prompt 512", "Generation", "Prompt 4,096", "Generation at 16,384", "Card (W)"], lines, 2)))
    lines = []
    for c in q["cards"]:
        m = results[c["id"]]
        for backend in (c["backend"], "vulkan"):
            for model, t in m.get((backend, True), {}).items():
                r = m[(backend, False)][model]
                lines.append([f"{c['name']}, {BACKENDS[backend]}", model, *(percent((r[x]["mean"] / t[x]["mean"] - 1) * 100) if x in t and x in r else "—" for x in tests)])
    out.append(fold("What the llama.cpp version changes: b13704 against b13665", table(["Card", "Model", "Prompt 512", "Generation", "Prompt 4,096", "Generation at 16,384"], lines, 2)))
    return "".join(out)


def servers(q, all_cards):
    """llama-server on several cards, without then with MTP: charts with the fastest setting of each card, then every backend."""
    cards = [next(c for c in all_cards if c["id"] == i) for i in q["cards"]]
    results = {c["id"]: read_settings(c) for c in cards}
    series = [((c["id"], mtp), c["name"] + (", with MTP" if mtp else ""), f"s-{c['class']}" + (" mtp" if mtp else "")) for c in cards for mtp in (False, True)]
    legend = [(f"{c['name']} {c['vram'].split(' × ')[-1]}", f"s-{c['class']}") for c in cards] + [("lighter bar: with MTP", "s-ref mtp")]
    chosen = {(key, c["id"]): fastest(results[c["id"]][key]) for key in q["models"] for c in cards}

    def label(backend, setting):
        return ", ".join(x for x in (BACKENDS[backend], SETTINGS[setting]) if x)

    def groups(value):
        return [(name, {(c["id"], mtp): (value(d), [[label(*setting) + (", MTP" if mtp else ""), "setting"], [f"{num(d['tg_mean'], 1)} tok/s", "generation"],
                                                    [f"{num(d['long']['pp'])} tok/s", "long prompt processing"], [f"{num(d['run_ctx'])} tokens", "context"]])
                        for c in cards for setting, pair in [chosen[key, c["id"]]] for mtp, d in sorted(pair.items())}) for key, name in q["models"].items()]

    out = heading(SPEED) + bars(groups(lambda d: d["tg_mean"]), series, "tok/s", legend=legend)
    out += heading(PROMPT, True) + bars(groups(lambda d: d["long"]["pp"]), series, "tok/s", legend=legend)

    # every backend with its fastest setting, without and with MTP
    if "every_backend" in q:
        for value, title in ((lambda d: num(d["tg_mean"], 1), "tokens generated per second"), (lambda d: num(d["long"]["pp"]), "prompt tokens per second")):
            lines = []
            for c in cards:
                for backend in dict.fromkeys(b for m in results[c["id"]].values() for b, _ in m):
                    line = [f"{c['name']}, {BACKENDS[backend]}"]
                    for key in q["every_backend"]:
                        options = {k: v for k, v in results[c["id"]].get(key, {}).items() if k[0] == backend}
                        pair = fastest(options)[1] if options else {}
                        line.append(" → ".join(value(pair[mtp]) if mtp in pair else "—" for mtp in (False, True)))
                    lines.append(line)
            out += heading(f"Every backend, without → with MTP: {title}", True) + table(["Card, backend", *q["every_backend"].values()], lines)

    # every setting
    def cells(pair, value):
        return [value(pair[mtp]) if mtp in pair else "—" for mtp in (False, True)]

    lines = []
    for key, name in q["models"].items():
        for c in cards:
            for (backend, setting), pair in sorted(results[c["id"]][key].items(), key=lambda x: -max(d["tg_mean"] for d in x[1].values())):
                gain = percent((pair[True]["tg_mean"] / pair[False]["tg_mean"] - 1) * 100) if len(pair) == 2 else "—"
                lines.append([name, f"{c['name']}, {BACKENDS[backend]}", SETTINGS[setting] or "—", *cells(pair, lambda d: num(d["tg_mean"], 1)), gain,
                              *cells(pair, lambda d: num(d["long"]["pp"]))])
    return out + fold("Every backend and every setting, in tok/s", table(
        ["Model", "Card, backend", "Setting", "Generation", "Generation with MTP", "MTP gain", "Prompt", "Prompt with MTP"], lines, 3))


MEMORY = ["Card memory (GiB)", "RAM (GiB)", "Card (W)", "Processor (W)", "Tokens per joule"]


def whole(d, written=512):
    """A request of server-tests.py from end to end, the reading then the writing of this many tokens, in seconds ("s") and in kilojoules ("kj").

    512 tokens were written; for another length, every token counts for the time and the energy measured.
    """
    return {"s": (d["read"][0], d["token"][0] * written), "kj": (d["read"][1] / 1000, d["token"][1] * written / 1000)}


def two_parts(pair, unit, dec=1):
    return [[f"{num(pair[0], dec)} {unit}", "reading of the prompt"], [f"{num(pair[1], dec)} {unit}", "writing of the answer"]]


READ_THEN_WRITE = ("grey: writing of the answer", "more")


def quickest(settings, written=512):
    """The answers to the long prompt of bench-spec.sh that finish first, whatever the setting: {MTP: ((seconds of reading, of writing), backend, setting)}."""
    found = {}
    for (backend, setting), pair in settings.items():
        for mtp, d in pair.items():
            parts = (d["long"]["prompt_n"] / d["long"]["pp"], written / d["long"]["tg"])
            if mtp not in found or sum(parts) < sum(found[mtp][0]):
                found[mtp] = (parts, backend, setting)
    return found


def response(q, all_cards):
    """How long a whole answer takes and the energy it costs, reading of the prompt included: every card on several models, then Qwen4 by length of the prompt."""
    cards = {c["id"]: c for c in all_cards}
    groups = []
    for key, name in q["models"].items():
        vals = {}
        for i in q["cards"]:
            for mtp, (parts, backend, setting) in quickest(read_settings(cards[i])[key]).items():
                vals[i, mtp] = (parts, [*two_parts(parts, "s"), [", ".join(x for x in (BACKENDS[backend], SETTINGS[setting], "MTP" if mtp else "") if x), "setting"]])
        groups.append((name, vals))
    series = [((i, mtp), cards[i]["name"] + (", with MTP" if mtp else ""), f"s-{cards[i]['class']}" + (" mtp" if mtp else "")) for i in q["cards"] for mtp in (False, True)]
    out = heading("Seconds until the last token: about 11,000 tokens read, 512 written") + bars(groups, series, "s", 1, [
        *((cards[i]["name"], f"s-{cards[i]['class']}") for i in q["cards"]), ("lighter: with MTP", "s-ref mtp"), READ_THEN_WRITE])

    # Qwen4 on the cards that went through server-tests.py: the same prompts, up to 120K tokens
    measures = {}
    for i in q["measured"]:
        for _, start, tests in stages(read_tests(f"{i}/{cards[i]['tests']}"))["context"]:
            for d, size in ((d, int(t.split("K")[0])) for t, d in tests.items()):
                measures[size, i, start["backend"], start["mtp"]] = d
    lines = [(i, k, cards[i]["name"].removeprefix("Radeon AI PRO ") + (f", {BACKENDS[k]}" if several else ""), f"s-{cards[i]['class']}" + (" striped" if k == "vulkan" else ""))
             for i, several in q["measured"].items() for k in dict.fromkeys(b for _, c, b, _ in measures if c == i)]
    series = [((i, k, mtp), name + (", with MTP" if mtp else ""), css + (" mtp" if mtp else "")) for i, k, name, css in lines for mtp in (False, True)]
    legend = [*((name, css) for _, _, name, css in lines), ("lighter: with MTP", "s-ref mtp"), READ_THEN_WRITE]
    for unit, title in (("s", "Qwen4, seconds until the last token, by length of the prompt, 512 tokens written"), ("kJ", "Qwen4, energy of the whole request, card and processor, in kJ")):
        out += heading(title, True) + bars([(f"{size}K tokens", {k: (whole(measures[size, *k])[unit.lower()], two_parts(whole(measures[size, *k])[unit.lower()], unit, 2 if unit == "kJ" else 1))
                                                                 for k, _, _ in series}) for size in q["prompts"]], series, unit, 1, legend)

    def from_length(size, i, k, unit):
        """Length of the answer from which MTP costs less than it saves."""
        (read, token), (read_mtp, token_mtp) = ((d["read"][unit], d["token"][unit]) for d in (measures[size, i, k, mtp] for mtp in (False, True)))
        return max(0, (read_mtp - read) / (token - token_mtp))

    def rounded(n):
        return "always" if n < 100 else num(round(n, -2))

    sizes = sorted({size for size, *_ in measures})
    out += heading("Length of the answer from which MTP pays off, in tokens", True) + table(
        ["Prompt", *(f"{name}: {what}" for _, _, name, _ in lines for what in ("time", "energy"))],
        [[f"{size}K", *(rounded(from_length(size, i, k, unit)) for i, k, _, _ in lines for unit in (0, 1))] for size in sizes])
    return out + fold("Every measurement on Qwen4", table(
        ["Prompt", "Card, backend", "MTP", "Reading (s)", "Writing (s)", "Total (s)", "Reading (kJ)", "Writing (kJ)", "Total (kJ)"],
        [[f"{size}K", name, "with" if mtp else "without", *(num(x, 1) for x in (*w["s"], sum(w["s"]))), *(num(x, 2) for x in (*w["kj"], sum(w["kj"])))]
         for size in sizes for i, k, name, _ in lines for mtp in (False, True) for w in [whole(measures[size, i, k, mtp])]], 3))


def used(d):
    return [num(d["card_gib"], 1), num(d["ram_gib"], 1), num(d["card_w"]), num(d["cpu_w"]), num(d["joule"], 2)]


def accepted(d):
    return "\u2014" if d["accepted"] is None else f"{num(d['accepted'] * 100)}%"


def about(d):
    return [[f"{num(d['first'], 2)} s", "time to first token"], [f"{num(d['prompt'])} tok/s", "prompt processing"], [f"{num(d['joule'], 2)} tok/J", "card and processor"],
            *([[accepted(d), "tokens accepted"]] if d["accepted"] is not None else [])]


def kv_types(found, several):
    """The KV cache in F16, Q8_0 and Q4_0 with a full context: size, speed, and power (one backend) or reading (several backends, named on every line)."""
    kinds, sizes, speeds, others, largest, lines = [("f16", "F16", "s-ref"), ("q8_0", "Q8_0", "s-1"), ("q4_0", "Q4_0", "s-3")], {}, {}, {}, {}, []
    expert_cache = any(start["expert_cache_mib"] for _, start, _ in found)
    for _, start, tests in found:
        d, name, kind = next(iter(tests.values())), f"{start['model'].split(' UD')[0].split(' Q4')[0]}, {start['ctx'] // 1024}K tokens", start["kv"]
        sizes.setdefault(name, {})[kind] = (start["kv_mib"] / 1024, about(d))
        setting = f"{name}, {BACKENDS[start['backend']]}" if several else name
        speeds.setdefault(setting, {})[kind] = (d["each"], about(d))
        others.setdefault(setting, {})[kind] = (d["prompt" if several else "card_w"], about(d))
        saved = largest.setdefault(setting, d["card_gib"]) - d["card_gib"]  # F16 comes first
        lines.append([name, *([BACKENDS[start["backend"]]] if several else []), kind.upper(), num(start["kv_mib"] / 1024, 2), "\u2014" if kind == "f16" else num(max(saved, 0), 1),
                      *([num(start["expert_cache_mib"] / 1024, 1) if start["expert_cache_mib"] else "\u2014"] if expert_cache else []),
                      num(d["each"], 1), num(d["prompt"]), num(d["first"], 1), *used(d)])
    return (heading("Size of the KV cache on the card, in GiB") + bars(list(sizes.items()), kinds, "GiB", 2)
            + heading("Tokens generated per second, context full", True) + bars(list(speeds.items()), kinds, "tok/s", 1)
            + heading("Prompt tokens per second" if several else "Card power while generating, in W", True) + bars(list(others.items()), kinds, "tok/s" if several else "W")
            + fold("Every measurement", table(["Model, context", *(["Backend"] if several else []), "KV cache", "Size (GiB)", "Saved on the card (GiB)", *(["Expert cache (GiB)"] if expert_cache else []),
                                               "Generation (tok/s)", "Prompt (tok/s)", "TTFT (s)", *MEMORY], lines, 3 if several else 2)))


def batch_sizes(found, several):
    """Reading of three prompts by --ubatch-size: one chart per backend."""
    charts, lines, places = {}, [], ("4K", "16K", "32K")
    expert_cache = any(start["expert_cache_mib"] for _, start, _ in found)
    for _, start, tests in found:
        n, backend = next(iter(tests)).rsplit(" ", 1)[1], BACKENDS[start["backend"]]
        d = {x: tests[f"{x} read, ubatch {n}"] for x in places}
        charts.setdefault(backend, []).append((f"Batch of {num(int(n))}", {x: (d[x]["prompt"], about(d[x])) for x in places}))
        lines.append([*([backend] if several else []), num(int(n)), *([num(start["expert_cache_mib"] / 1024, 1)] if expert_cache else []), num(start["compute_mib"] / 1024, 1),
                      *(num(d[x]["prompt"]) for x in places), *(num(d[x]["first"], 1) for x in places), num(d["16K"]["each"], 1), *used(d["32K"])])
    return ("".join(heading("Prompt tokens per second, by length of the prompt" + (f", {backend}" if several else ""), i > 0) + bars(groups, [(x, f"{x} tokens", f"s-{j}") for j, x in enumerate(places, 1)], "tok/s")
                    for i, (backend, groups) in enumerate(charts.items()))
            + fold("Every measurement", table([*(["Backend"] if several else []), "--ubatch-size", *(["Expert cache (GiB)"] if expert_cache else []), "Compute buffers (GiB)", *(f"Prompt of {x} (tok/s)" for x in places),
                                               *(f"TTFT, {x} (s)" for x in places), "Generation (tok/s)", *MEMORY], lines, 2 if several else 1)))


def under_load(runs, backends):
    """server-tests.py on one card: contexts really filled and requests at once, without and with MTP, KV cache types, batch size. backends: {backend: colour}."""
    found, several = stages(runs), len(backends) > 1
    series = ([(f"{k}{end}", BACKENDS[k] + text, css + end.replace("-", " ")) for k, css in backends.items() for end, text in (("", ""), ("-mtp", " with MTP"))] if several
              else [(f"{k}{end}", text, css) for k in backends for end, text, css in (("", "Without MTP", "s-ref"), ("-mtp", "With MTP", "s-1"))])

    def key(start):
        return start["backend"] + ("-mtp" if start["mtp"] else "")

    def groups(stage, value, label):
        """The same test with every backend, without and with MTP: [(label, {series: (value, details)})]."""
        res = {}
        for _, start, tests in found[stage]:
            for t, d in tests.items():
                res.setdefault(t, {})[key(start)] = (d[value], about(d))
        return [(label(t), {k: v[k] for k, _, _ in series if k in v}) for t, v in res.items()]

    def lines(stage, first, speeds):
        """One line per measurement, by growing prompt or number of requests, then in the order of the series."""
        order = [k for k, _, _ in series]
        rows = [(int(first(t).split(" ")[0].rstrip("K")), order.index(key(start)),
                 [first(t), *([BACKENDS[start["backend"]]] if several else []), "with" if start["mtp"] else "without", *speeds(d), *used(d), accepted(d)])
                for _, start, tests in found[stage] for t, d in tests.items()]
        return [row for *_, row in sorted(rows, key=lambda r: r[:2])]

    def against(stage, before, titles, charts, label, headers, speeds):
        """The tests of one stage next to the same tests in the stage before: a chart per value, then every measurement. titles: name of each setting."""
        tests = {}
        for i, name in enumerate((before, stage)):
            for _, start, found_tests in found[name]:
                for t, d in found_tests.items():
                    tests.setdefault((t, key(start)), {})[i] = (start, d)
        names, order = {k: text for k, text, _ in series}, [k for k, _, _ in series]
        both = sorted((k for k, v in tests.items() if len(v) == 2), key=lambda k: (int(k[0].split(" ")[0].rstrip("K")), order.index(k[1])))
        rows = [[label(t), BACKENDS[start["backend"]], "with" if start["mtp"] else "without", titles[i], *speeds(d), *used(d), accepted(d)] for t, k in both for i, (start, d) in sorted(tests[t, k].items())]
        return ("".join(heading(title, i > 0) + bars([(f"{label(t)}, {names[k]}", {i: (d[value], about(d)) for i, (_, d) in tests[t, k].items()}) for t, k in both],
                                                     [(0, titles[0], "s-ref"), (1, titles[1], "s-1")], unit, dec) for i, (title, value, unit, dec) in enumerate(charts))
                + fold("Every measurement", table([headers[0], "Backend", "MTP", "Setting", *headers[1:], *MEMORY, "Tokens accepted"], rows, 4)))

    def size(t):
        return t.split(" ")[0]

    def clients(t):
        return size(t) + (" request" if t.startswith("1 ") else " requests")

    settings = [*(["Backend"] if several else []), "MTP"]
    long = lines("context", size, lambda d: [num(d["each"], 1), num(d["prompt"]), num(d["first"], 1)])
    users = lines("concurrent", clients, lambda d: [num(d["total"]), num(d["each"], 1), num(d["prompt"]), num(d["first"], 2), num(d["last_first"], 2)])
    return {
        "long": heading("Tokens generated per second, by number of tokens in the prompt") + bars(groups("context", "each", lambda t: f"{size(t)} tokens"), series, "tok/s")
        + heading("Seconds before the first token, when the whole prompt has to be read", True) + bars(groups("context", "first", lambda t: f"{size(t)} tokens"), series, "s", 1)
        + fold("Every measurement", table(["Prompt", *settings, "Generation (tok/s)", "Prompt (tok/s)", "TTFT (s)", *MEMORY, "Tokens accepted"], long, 1 + len(settings))),
        "users": heading("Tokens generated per second in total, reading of the prompts included") + bars(groups("concurrent", "total", clients), series, "tok/s")
        + heading("Tokens generated per second for each request", True) + bars(groups("concurrent", "each", clients), series, "tok/s", 1)
        + fold("Every measurement", table(["Requests", *settings, "Total (tok/s)", "Each (tok/s)", "Prompts (tok/s)", "TTFT, mean (s)", "TTFT, longest (s)", *MEMORY, "Tokens accepted"], users, 1 + len(settings))),
        "kv": kv_types(found["kv"], several),
        "batch": batch_sizes(found["batch"], several),
        **({"tuned": against("tuned", "context", ("Q8_0, batch of 2,048", "F16, batch chosen for the backend"),
                             [("Tokens generated per second", "each", "tok/s", 1), ("Prompt tokens per second", "prompt", "tok/s", 0)], lambda t: f"{size(t)} tokens",
                             ["Prompt", "Generation (tok/s)", "Prompt (tok/s)", "TTFT (s)"], lambda d: [num(d["each"], 1), num(d["prompt"]), num(d["first"], 1)])} if "tuned" in found else {}),
        **({"unified": against("unified", "concurrent", ("One KV cache per slot, neighbouring slots", "--kv-unified, slots picked by the server"),
                               [("Tokens generated per second in total, reading of the prompts included", "total", "tok/s", 0)], clients,
                               ["Requests", "Total (tok/s)", "Each (tok/s)", "Prompts (tok/s)", "TTFT, mean (s)", "TTFT, longest (s)"],
                               lambda d: [num(d["total"]), num(d["each"], 1), num(d["prompt"]), num(d["first"], 2), num(d["last_first"], 2)])} if "unified" in found else {})}


def long_prompts(runs):
    """Qwen4 after a long prompt, one request at a time: {(thousands of tokens, backend, MTP): {(KV cache type, batch): measurement}}."""
    found, measures = stages(runs), {}
    for stage in ("context", "tuned", "corners"):
        for _, start, tests in found[stage]:
            batch = int(re.search(r" -ub (\d+)", start["command"])[1])
            for test, d in tests.items():
                measures.setdefault((int(test.split("K")[0]), start["backend"], start["mtp"]), {})[start["kv"], batch] = d
    return measures


def quickest_setting(found, written):
    """((KV cache type, batch), measurement) of the setting that finishes an answer of this length first."""
    return min(found.items(), key=lambda x: sum(whole(x[1], written)["s"]))


def long_answers(runs, backends, kinds=("f16", "q8_0")):
    """What the length of the answer changes after a long prompt, then which setting fills the card."""
    measures = long_prompts(runs)
    series = [((k, mtp), BACKENDS[k] + (" with MTP" if mtp else ""), css + (" mtp" if mtp else "")) for k, css in backends.items() for mtp in (False, True)]

    def setting(kind, batch):
        return f"{kind.upper()}, batch of {num(batch)}"

    out = ""
    for size in (64, 120):
        groups = []
        for written in (128, 512, 2048, 8192):
            vals = {}
            for (backend, mtp), _, _ in series:
                key, d = quickest_setting(measures[size, backend, mtp], written)
                w = whole(d, written)
                vals[backend, mtp] = (w["s"], [*two_parts(w["s"], "s"), [f"{num(sum(w['kj']), 1)} kJ", "card and processor"], [setting(*key), "KV cache, batch"]])
            groups.append((f"{num(written)} tokens written", vals))
        out += heading(f"Seconds until the last token after a prompt of {size}K tokens, by length of the answer", bool(out)) + bars(groups, series, "s", 1, [
            *((BACKENDS[k], css) for k, css in backends.items()), ("lighter: with MTP", "s-ref mtp"), READ_THEN_WRITE])

    # the four corners: KV cache type and batch, with Vulkan and MTP
    corners = [(setting(kind, batch), measures[120, "vulkan", True][kind, batch]) for kind in reversed(kinds) for batch in (2048, 4096)]
    out += heading("Vulkan with MTP and a prompt of 120K tokens: the KV cache type or the batch? Seconds until the last token, 512 tokens written", True) + bars(
        [(name, {0: (whole(d)["s"], [*two_parts(whole(d)["s"], "s"), [f"{num(d['each'], 1)} tok/s", "generation"], [f"{num(d['card_gib'], 1)} GiB", "card memory"]])}) for name, d in corners],
        [(0, "Vulkan with MTP", f"{backends['vulkan']} mtp")], "s", 1)
    lines = []
    for size, backend, mtp in sorted(measures, key=lambda k: (k[0], list(backends).index(k[1]), k[2])):
        if size in (64, 120):
            for (kind, batch), d in sorted(measures[size, backend, mtp].items(), key=lambda x: sum(whole(x[1])["s"])):
                w = whole(d)
                lines.append([f"{size}K", BACKENDS[backend], "with" if mtp else "without", setting(kind, batch), num(d["first"], 1), num(d["each"], 1), num(sum(w["s"]), 1), num(sum(w["kj"]), 1),
                              num(d["card_gib"], 1), num(d["ram_gib"], 1)])
    return out + fold("Every measurement", table(["Prompt", "Backend", "MTP", "KV cache, batch", "TTFT (s)", "Generation (tok/s)", "Total for 512 tokens (s)", "Energy for 512 tokens (kJ)", *MEMORY[:2]], lines, 4))


# stage "reuse" of server-tests.py: name on the page, then on the charts of the README
SCENARIOS = {"first request": ("First request, nothing in cache", "first request"), "next turn, whole answer": ("Next turn, whole answer kept", "next turn"),
             "next turn, without the reasoning": ("Next turn, reasoning removed", "reasoning removed"), "another question": ("Another question on the same text", "another question"),
             "back to the first conversation": ("Back after another conversation", "back to it later")}


def read_reuse(runs):
    """{(thousands of tokens, request, backend, MTP): measurement}."""
    return {(int(test.split("K")[0]), test.split(", ", 1)[1], start["backend"], start["mtp"]): d for _, start, tests in stages(runs)["reuse"] for test, d in tests.items()}


def prompt_cache(runs, backends):
    """Requests that begin like an earlier one: time to first token and tokens read again."""
    series = [((k, mtp), BACKENDS[k] + (" with MTP" if mtp else ""), css + (" mtp" if mtp else "")) for k, css in backends.items() for mtp in (False, True)]
    measures = read_reuse(runs)
    out, sizes = "", sorted({size for size, *_ in measures})
    for size in reversed(sizes):
        groups = [(name, {(k, mtp): (d["first"], [[num(d["reused"]), "tokens taken from the cache"], [num(d["new"]), "tokens read"], [f"{num(d['read'][1] / 1000, 2)} kJ", "reading"]])
                          for (k, mtp), _, _ in series if (d := measures.get((size, test, k, mtp)))}) for test, (name, _) in SCENARIOS.items()]
        out += heading(f"Seconds before the first token, conversation of {size}K tokens", bool(out)) + bars(groups, series, "s", 1)
    lines = [[f"{size}K", name, BACKENDS[k], "with" if mtp else "without", num(d["reused"]), num(d["new"]), num(d["first"], 2), num(d["read"][1] / 1000, 2), num(d["each"], 1), num(d["card_gib"], 1), num(d["ram_gib"], 1)]
             for size in sizes for test, (name, _) in SCENARIOS.items() for (k, mtp), _, _ in series if (d := measures.get((size, test, k, mtp)))]
    return out + fold("Every measurement", table(["Conversation", "Request", "Backend", "MTP", "Tokens from the cache", "Tokens read", "TTFT (s)", "Reading (kJ)", "Generation (tok/s)", *MEMORY[:2]], lines, 4))


def loaded(q):
    """server-tests.py on the RTX 4090: the same tests, then the size of the expert cache."""
    runs = with_reference(read_tests(q["file"]))
    out, found = under_load(runs, {"cuda": "s-ref"}), stages(runs)

    groups, places, lines = {}, {}, []
    rows = {(k.removeprefix("qwen4-experts-").removesuffix("-mtp"), start["mtp"]): (start, tests) for k, start, tests in found["experts"]}
    for mtp in (False, True):
        for key, name in q["settings"].items():
            if (key, mtp) not in rows:
                continue
            start, tests = rows[key, mtp]
            d, deep = tests["512 read"], tests.get("16K filled")
            if deep:  # a setting that runs out of memory on a long prompt has no bar
                groups.setdefault(name, {})["with" if mtp else "without"] = (d["each"], [[f"{num(start['expert_cache_mib'] / 1024, 1)} GiB", "expert cache"], *about(d)])
            if not mtp:
                places[name] = {k: (d[f"{k}_gib"], [[f"{num(d['each'])} tok/s", "generation"]]) for k in ("card", "ram")}
            lines.append([name, "with" if mtp else "without", num(start["expert_cache_mib"] / 1024, 1), num(d["each"], 1), num(d["prompt"]), num(d["first"], 2),
                          num(deep["each"], 1) if deep else "out of memory", *used(d), accepted(d)])
    out["experts"] = (heading("Tokens generated per second, mean of the answers to 512 tokens") + bars(list(groups.items()), [("without", "Without MTP", "s-ref"), ("with", "With MTP", "s-1")], "tok/s")
                      + heading("Memory taken without MTP, in GiB", True) + bars(list(places.items()), [("card", "Card", "s-1"), ("ram", "RAM", "s-ref")], "GiB", 1)
                      + fold("Every measurement", table(["Setting", "MTP", "Expert cache (GiB)", "Generation (tok/s)", "Prompt of 512 (tok/s)", "TTFT (s)", "Generation after 16K (tok/s)", *MEMORY, "Tokens accepted"], lines, 2)))
    return out


def spin(q):
    """A model that overflows into RAM: processor threads asleep or awake between two computations, and what this draws."""
    d = read_server(q["files"])
    series = [("base", "Default", "s-ref"), ("active", "Threads kept awake", "s-1")]
    groups = [(name, {k: (x["tg_mean"], [[f"{num(x['long']['pp'])} tok/s", "long prompt processing"]]) for k, x in (("base", d[key]), ("active", d[key + "-active"]))})
              for key, name in q["models"].items()]
    variants = [[name, num(d[key]["tg_mean"], 1), num(d[key]["long"]["pp"])] for key, name in q["variants"].items()]
    with open(RESULTS / q["idle"], encoding="utf-8") as f:
        idle = list(csv.DictReader(f))
    after = []
    for key, name in q["waits"].items():
        w = [(int(r["seconds"]), float(r["cpu_w"])) for r in idle if r["wait"] == key]
        end = next((s for s, x in w if x < q["idle_threshold"]), None)
        after.append([name, f"{num(w[0][1])} W", f"not reached in {num(w[-1][0] / 60)} min" if end is None else "less than 5 s" if end <= 5 else f"{num(end / 60)} min"])
    return (heading(SPEED) + bars(groups, series, "tok/s")
            + fold(q["variants_title"], table(["Setting", "Generation (tok/s)", "Prompt (tok/s)"], variants))
            + fold("What the threads draw after an answer", table(["Setting", "Processor, first five seconds", "Back to idle"], after)))


def mtp(q):
    """With and without speculative decoding (MTP) on one card: a chart of the selected configurations, then all of them in a table."""
    d = read_server(q["files"])
    series = [("without", "Without MTP", "s-ref"), ("with", "With MTP", "s-1")]
    groups, lines = [], []
    for name, backend, without, using, charted in q["pairs"]:
        a, b = d[without], d[using]
        accepted = f"{num(b['accept_rate'] * 100)}%"
        if charted:
            groups.append((f"{name}, {backend}", {"without": (a["tg_mean"], []), "with": (b["tg_mean"], [[accepted, "tokens accepted"]])}))
        lines.append([name, backend, num(a["tg_mean"], 1), num(b["tg_mean"], 1), percent((b["tg_mean"] / a["tg_mean"] - 1) * 100),
                      percent((b["long"]["tg"] / a["long"]["tg"] - 1) * 100), percent((b["long"]["pp"] / a["long"]["pp"] - 1) * 100), accepted])
    return heading(SPEED) + bars(groups, series, "tok/s") + fold("Every measurement", table(
        ["Model", "Backend", "Without MTP (tok/s)", "With MTP (tok/s)", "Difference", "Difference after a long prompt", "Difference in prompt processing", "Tokens accepted"], lines, 2))


def overflow(q):
    """Models larger than the card: threads asleep or awake, expert cache, with and without MTP."""
    d = read_server(q["files"])
    groups = [(name, {k: (d[key]["tg_mean"], [[f"{num(d[key]['long']['pp'])} tok/s", "long prompt processing"], [f"{num(d[key]['ram_available_mib'] / 1024)} GiB", "RAM available"]])
                      for (k, _, _), key in zip(q["series"], keys, strict=True) if key}) for name, keys in q["models"].items()]
    lines = [[name.split(", ")[0] + (" IQ3" if "IQ3" in name else " Q4" if "Mistral" in name else ""), label, num(d[key]["tg_mean"], 1), num(d[key]["long"]["pp"]), num(d[key]["ram_available_mib"] / 1024)]
             for name, keys in q["models"].items() for (_, label, _), key in zip(q["series"], keys, strict=True) if key]
    return heading(SPEED) + bars(groups, q["series"], "tok/s") + fold(
        "Every measurement", table(["Model", "Setting", "Generation (tok/s)", "Prompt (tok/s)", "RAM available (GiB)"], lines, 2))


def two_cards(q):
    """A model split across two identical cards: split mode, llama-server with and without MTP, concurrent requests, two models at once."""
    m = {(x["stage"], x["model"], x["test"]): x for x in read_lines(q["extended"]) if x["ok"]}
    out = {}

    # split: each card has its own layers, or both cards work on every layer
    series = [("layer", "layer (default)", "s-ref"), ("tensor", "tensor", "s-1")]
    body, lines = "", []
    for i, (t, title) in enumerate((("tg128", "Tokens generated per second, empty context"), ("pp4096", "Prompt tokens per second, prompt of 4,096 tokens"))):
        groups = [(name, {k: (x["mean"], [[f"{num(x['watts'])} W", "both cards"], [f"{num(x['mean'] / x['watts'], 2 if i == 0 else 0)} tok/J", "efficiency"]])
                          for k, _, _ in series if (x := m.get(("split", model, f"{t}, {k}")))}) for model, name in q["models"].items()]
        body += heading(title, i > 0) + bars(groups, series, "tok/s")
    for model, name in q["models"].items():
        a, b, la, lb = (m["split", model, f"{t}, {k}"] for t in ("tg128", "pp4096") for k in ("layer", "tensor"))
        lines.append([name, num(a["mean"], 1), num(b["mean"], 1), percent((b["mean"] / a["mean"] - 1) * 100), f"{num(a['watts'])} → {num(b['watts'])}",
                      percent((b["mean"] / b["watts"] / (a["mean"] / a["watts"]) - 1) * 100), percent((lb["mean"] / la["mean"] - 1) * 100)])
    out["split"] = body + fold("Every measurement", table(["Model", "layer (tok/s)", "tensor (tok/s)", "Generation", "Power (W)", "Tokens per joule", "Prompt processing"], lines))

    # llama-server: split mode and MTP
    dd, one = read_server(q["server"]), read_server(q["one_card"])
    series = [("std", "layer", "s-ref"), ("mtp", "layer and MTP", "s-2"), ("tensor", "tensor", "s-1"), ("tensormtp", "tensor and MTP", "s-3")]
    groups = [(name, {k: (dd[key]["tg_mean"], [[f"{num(dd[key]['long']['pp'])} tok/s", "long prompt processing"], [f"{num(dd[key]['run_ctx'])} tokens", "context"]])
                      for (k, _, _), key in zip(series, keys, strict=True) if key}) for name, keys in q["server_chart"].items()]
    lines = [[name, cards, num(x["run_ctx"]), num(x["tg_mean"], 1), num(x["long"]["pp"]) if x["long"] else "—", num(int(x["vram_mib_at_max"]))]
             for source, cards, names in ((one, "one", q["names_one"]), (dd, "two", q["names_two"])) for key, name in names.items() for x in [source[key]]]
    out["server"] = heading(SPEED) + bars(groups, series, "tok/s") + fold(
        "Every measurement, one or two cards", table(["Configuration", "Cards", "Context", "Generation (tok/s)", "Prompt (tok/s)", "Memory (MiB)"], lines, 2))

    # concurrent requests, then two models at once
    test, copy = q["concurrent"], q["copy"]
    clients = [p["pl"] for p in m["concurrent", next(iter(q["models"])), test]["points"]]
    lines = [[f"{name}, split", *(num(p["speed_tg"]) for p in m["concurrent", model, test]["points"])] for model, name in q["models"].items()]
    total = {2 * p[0]["pl"]: sum(x["speed_tg"] for x in p) for p in zip(*m["split", copy, q["copy_test"]]["points"], strict=True)}
    lines.insert(1, [f"{q['models'][copy]}, one copy per card", *(num(total[c]) if c in total else "—" for c in clients)])
    body = heading("Tokens generated per second in total, by number of requests at once") + table(["Model", *map(str, clients)], lines)
    x = json.loads((RESULTS / q["two_models"]).read_text(encoding="utf-8"))["series"]

    def speed(serie, name, key):
        per = {}
        for y in x[serie]["answers"][name]:
            if key == "generation_speed" or y["prompt_tokens"] > 1000:
                per.setdefault(y["question"], []).append(y[key])
        return statistics.mean(statistics.mean(v) for v in per.values())

    alone = [(next(iter(x[k]["answers"])), k) for k in ("first alone", "second alone")]
    lines = [[name, *(num(speed(s, name, key), 1 if key == "generation_speed" else 0) for key in ("generation_speed", "prompt_speed") for s in (k, "together"))] for name, k in alone]
    out["concurrent"] = body + heading("Two different models, one per card (tok/s)", True) + table(["Model", "Generation, alone", "Generation, together", "Prompt, alone", "Prompt, together"], lines)
    return out


def settings_lines(file, backends, batches, models, card=""):
    """Stage "settings" of extended.py: speed on a prompt of 4,096 tokens by batch size, then generation with 4,096 tokens in context by type of KV cache."""
    found = {(x["model"], x["backend"], x["test"]): x for x in read_lines(file) if x["stage"] == "settings"}

    def cell(model, k, test, dec=0):
        x = found.get((model, k, test))
        return "\u2014" if x is None else num(x["mean"], dec) if x["ok"] else "out of memory"

    return [[name, card + BACKENDS[k], *(cell(model, k, f"pp4096, ub {u}") for u in batches), *(cell(model, k, f"tg128@4096, cache {c}", 1) for c in ("f16", "q8_0"))]
            for model, name in models.items() for k in backends]


def extended(q):
    """The long measurements of a single card: power, context, concurrent requests, quantizations, settings."""
    d = [x for x in read_lines(q["file"]) if x["ok"]]
    m = {(x["stage"], x["model"], x["backend"], x["test"]): x for x in d if x["pass"] == 1}
    series = [(k, BACKENDS[k], c) for k, c in q["backends"].items()]
    models = q["models"]
    out = {}

    def pairs(stage, test, value, details):
        res = [(name, {k: (value(x), details(x)) for k, _, _ in series if (x := m.get((stage, model, k, test)))}) for model, name in models.items()]
        return [g for g in res if g[1]]

    # power limit: what is lost, what is saved
    high, low, chosen = q["limits"][0], q.get("chart_limit", q["limits"][-1]), q["limits_backend"]
    i = q["limits"].index(low)
    lines, detail = [], []
    for model, name in models.items():
        for k, _, _ in series:
            for test, title in (("tg128", "generation"), ("pp4096", "prompt processing")):
                x = [m.get(("power", model, k, f"{test}, limit {w} W")) for w in q["limits"]]
                if all(x):
                    eff = [y["mean"] / y["watts"] for y in x]
                    detail.append([name, BACKENDS[k], title, *(num(y["mean"], 1 if test == "tg128" else 0) for y in x), percent((x[i]["mean"] / x[0]["mean"] - 1) * 100),
                                   percent((eff[i] / eff[0] - 1) * 100)])
                    if k == chosen:
                        info = [[f"{num(y['mean'], 1)} tok/s, {num(y['watts'])} W", f"limit of {w} W"] for y, w in zip(x, q["limits"], strict=True)]
                        lines.append((f"{name.split(',')[0]}, {title}", (x[i]["mean"] / x[0]["mean"] - 1) * 100, info))
                        if test == "tg128":
                            lines.append((f"{name.split(',')[0]}, tokens generated per joule", (eff[i] / eff[0] - 1) * 100,
                                          [[f"{num(j, 2)} tok/J", f"limit of {w} W"] for j, w in zip(eff, q["limits"], strict=True)]))
    lines.sort(key=lambda li: ("prompt" in li[0], "joule" in li[0]))
    out["power"] = heading(f"What a limit of {low} W changes compared with {high} W, {BACKENDS[chosen]}") + deltas(lines) + fold(
        "Every limit, in tok/s", table(["Model", "Backend", "Test", *(f"{w} W" for w in q["limits"]), f"Speed at {low} W", f"Tokens per joule at {low} W"], detail, 3))

    # endurance: start, end, spread, temperatures once the card is hot
    x = next((x for x in d if x["test"] == "endurance 1 h"), None)
    if x:
        tenth = len(x["ts"]) // 10
        start, end = (sum(v) / tenth for v in (x["ts"][:tenth], x["ts"][-tenth:]))
        with open((RESULTS / q["file"]).parent / "endurance.csv", encoding="utf-8") as f:
            hot = max(float(r["temp_max"]) for r in csv.DictReader(f))
        out["endurance"] = '<div class="tiles">' + "".join(
            f'<div class="tile"><div class="label">{e(label)}</div><div class="big">{v}</div><div class="sub">{e(note)}</div></div>' for label, v, note in (
                ("First six minutes", f"{num(start, 1)} tok/s", f"{len(x['ts'])} measurements of 128 tokens in one hour"),
                ("Last six minutes", f"{num(end, 1)} tok/s", f"slowest measurement: {num(min(x['ts']), 1)} tok/s"),
                ("Card power", f"{num(x['watts'])} W", "the factory limit, held for the whole hour"),
                ("Hottest point", f"{num(hot)} °C", q["hot_point"]))) + "</div>"

    # long context
    depths = q["contexts"]
    long = q.get("chart_context", depths[-1])
    out["context"] = heading(f"Tokens generated per second with {num(long)} tokens already in context") + bars(
        pairs("context", f"tg64@{long}", lambda x: x["mean"], lambda x: [[f"{num(x['watts'])} W", "card power"]]), series, "tok/s") + fold(
        "Every context size, in tok/s", table(["Model", "Backend", "Test", *(num(p) for p in depths)],
                                              [[name, BACKENDS[k], title, *(num(x["mean"], 1 if t == "tg64" else 0) if (x := m.get(("context", model, k, f"{t}@{p}"))) else "—" for p in depths)]
                                               for model, name in models.items() for k, _, _ in series for t, title in (("tg64", "generation"), ("pp2048", "prompt processing"))], 3))

    # concurrent requests
    test = q["concurrent"]
    clients = [p["pl"] for p in next(x for x in d if x["test"] == test)["points"]]
    partial = []  # not enough memory for all the requests: measured apart, with fewer requests
    for name, backend, file in q.get("partial_concurrent", ()):
        rows = read_lines(file)
        partial.append((name, backend, [x["speed_tg"] for x in rows[len(rows) // 2:]]))
    out["concurrent"] = heading(f"Tokens generated per second in total, {clients[-1]} requests at once") + bars(
        pairs("concurrent", test, lambda x: x["points"][-1]["speed_tg"],
              lambda x: [[f"{num(p['speed_tg'])} tok/s", f"{p['pl']} request{'s' if p['pl'] > 1 else ''}"] for p in x["points"]]), series, "tok/s") + fold(
        "From one to thirty-two requests, in tok/s in total",
        table(["Model", "Backend", *map(str, clients)], [[name, BACKENDS[k], *(num(p["speed_tg"]) for p in m[("concurrent", model, k, test)]["points"])]
                                                         for model, name in models.items() for k, _, _ in series if ("concurrent", model, k, test) in m]
              + [[name, backend, *(num(v) for v in p), *["—"] * (len(clients) - len(p))] for name, backend, p in partial], 2))

    # batch size and type of the KV cache
    if "batches" in q:
        def by(tests, dec):
            """tests: {series: (backend, test)}."""
            return [(name, {t: (x["mean"], [[f"{num(x['stdev'], dec)} tok/s", "standard deviation, three measurements"], [f"{num(x['watts'])} W", "card power"]])
                            for t, (k, test) in tests.items() if (x := m.get(("settings", model, k, test)))}) for model, name in models.items()]

        sizes = [(u, f"Batch of {num(u)}", f"s-{i}") for i, u in enumerate(q["batches"], 1)]
        kinds = ([(("f16", k), f"{b}, F16", css) for k, b, css in series] + [(("q8_0", k), f"{b}, Q8_0", f"{css} mtp") for k, b, css in series] if len(series) > 1
                 else [(("f16", chosen), "F16", "s-ref"), (("q8_0", chosen), "Q8_0", "s-1")])
        kinds.sort(key=lambda x: list(q["backends"]).index(x[0][1]))  # the two types of a backend side by side
        cards = [(q["name"], q["file"], q["backends"]), *([q["compared"]] if "compared" in q else [])]
        lines = [li for model, name in models.items() for card, file, backends in cards for li in settings_lines(file, backends, q["batches"], {model: name}, f"{card}, ")]
        out["settings"] = ("".join(heading("Prompt tokens per second by batch size (<code>--ubatch-size</code>), prompt of 4,096 tokens" + (f", {b}" if len(series) > 1 else ""), i > 0)
                                   + bars(by({u: (k, f"pp4096, ub {u}") for u in q["batches"]}, 0), sizes, "tok/s") for i, (k, b, _) in enumerate(series))
                           + heading("Tokens generated per second by type of KV cache, 4,096 tokens in context", True)
                           + bars(by({(c, k): (k, f"tg128@4096, cache {c}") for (c, k), _, _ in kinds}, 1), kinds, "tok/s", 1)
                           + fold("Every measurement" + (f", next to the {q['compared'][0]}" if "compared" in q else ""),
                                  table(["Model", "Card, backend", *(t for _, t, _ in sizes), "Cache F16", "Cache Q8_0"], lines, 2)))

    if "quantizations" not in q:  # card measured without these two stages
        return out

    # quantizations
    names = list(dict.fromkeys(x["model"] for x in d if x["stage"] == "quantizations"))
    quants = {n: {(k, t): m[("quantizations", n, k, t)] for k, _, _ in series for t in ("tg128", "pp4096")} for n in names}
    body = ""
    for i, (prefix, title) in enumerate(q["quantizations"].items()):
        groups = [(f"{n[len(prefix):].strip()}, {num(v[(series[0][0], 'tg128')]['size'] / 1e9, 1)} GB",
                   {k: (v[(k, "tg128")]["mean"], [[f"{num(v[(k, 'pp4096')]['mean'])} tok/s", "prompt of 4,096 tokens"], [f"{num(v[(k, 'tg128')]['watts'])} W", "card power"]])
                    for k, _, _ in series}) for n, v in quants.items() if n.startswith(prefix)]
        chart = bars(groups, series, "tok/s")
        body += fold(title, chart) if i else heading(e(title)) + chart
    out["quantizations"] = body

    # accelerations of the Vulkan backend
    accel = q["acceleration"]
    out["vulkan"] = heading("Prompt tokens per second") + table(
        ["Model", "Prompt", *(t.capitalize() for t in accel)],
        [[model, num(int(t[2:])), *(num(m[("vulkan", model, "vulkan", f"{t}, {a}")]["mean"]) for a in accel)]
         for model in dict.fromkeys(x["model"] for x in d if x["stage"] == "vulkan") for t in ("pp512", "pp4096")], 2)
    return out


def models_table():
    """Each measured file, linked to its revision on Hugging Face and to its name in the lists."""
    lines = []
    for m in json.loads((HERE.parent / "models.json").read_text(encoding="utf-8")):
        for i, f in enumerate(m["files"]):
            base = f"https://huggingface.co/{f['repo']}"
            lines.append(f"<tr><td>{e(m['name']) if i == 0 else ''}</td><td>{e(m['quantization']) if i == 0 else ''}</td>"
                         f'<td><a href="{e(base)}">{e(f["repo"])}</a><br><a href="{e(base)}/blob/{f["revision"]}/{e(f["hf_file"])}">'
                         f'{e(f["hf_file"].split("/")[-1])}</a></td><td>{e(f["file"])}</td>'
                         f'<td class="n">{num(f["size"] / 1e9, 1)}</td></tr>')
    return ('<div class="scroll"><table><thead><tr><th>Model</th><th>Quantization</th><th>Repository and file on Hugging Face</th>'
            f'<th>Name in the lists</th><th class="n">Size (GB)</th></tr></thead><tbody>{"".join(lines)}</tbody></table></div>')


def bodies(c):
    """Content of every section, by identifier."""
    return {
        "best": servers(c["best"], c["cards"]),
        "response": response(c["response"], c["cards"]),
        "protocol": protocol(c["protocol"]),
        "server": servers(c["server"], c["cards"]),
        "rtx4090-mtp": mtp(c["rtx4090"]["mtp"]),
        "rtx4090-ram": overflow(c["rtx4090"]["ram"]),
        **{f"rtx4090-{k}": v for k, v in extended(c["rtx4090"]["extended"]).items()},
        **{f"rtx4090-{k}": v for k, v in loaded(c["rtx4090"]["tests"]).items()},
        **{f"rtx5060ti-{k}": v for k, v in two_cards(c["rtx5060ti"]).items()},
        "r9700-mtp": mtp(c["r9700"]["mtp"]),
        "r9700-spin": spin(c["r9700"]["spin"]),
        **{f"r9700-{k}": v for k, v in extended(c["r9700"]["extended"]).items()},
        **{f"r9700-{k}": v for k, v in under_load(with_reference(read_tests(c["r9700"]["tests"])), c["r9700"]["extended"]["backends"]).items()},
        "r9700-answers": long_answers(read_tests(c["r9700"]["tests"]), c["r9700"]["extended"]["backends"]),
        "r9700-reuse": prompt_cache(read_tests(c["r9700"]["tests"]), c["r9700"]["extended"]["backends"]),
        "b70-mtp": mtp(c["b70"]["mtp"]),
        **{f"b70-{k}": v for k, v in extended(c["b70"]["extended"]).items()},
        "b70-others": two_backends(c["b70"]["others"]),
        "quality": quality(c["quality"]),
        "hardware": "".join(f"<h3>{title}</h3>" + table(rows[0], rows[1:], 9) for title, rows in c["hardware"].items()),
        "models": models_table(),
        "reproduce": table(["Item", "Value"], c["setup"], 2)
        + "".join(f"<h3>{e(b['title'])}</h3><pre><code>{html.escape(chr(10).join(b['lines']))}</code></pre>" for b in c["reproduce"]),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n", maxsplit=1)[0])
    ap.add_argument("--output", default=str(HERE / "index.html"))
    args = ap.parse_args()

    c = json.loads((HERE / "campaign.json").read_text(encoding="utf-8"))
    content = bodies(c)
    placed = [i for _, ids in c["groups"] for i in ids]
    if not sorted(placed) == sorted(content) == sorted(c["sections"]):
        raise ValueError(f"sections without a group, a text or a content: {set(placed) ^ set(content) | set(content) ^ set(c['sections'])}")

    def section(anchor):
        title, intro = c["sections"][anchor]
        return f'<section id="{anchor}"><h2>{e(title)}</h2><p class="intro">{e(intro)}</p><div class="box">{content[anchor]}</div></section>'

    body = "".join(f'<div class="group" data-name="{e(name)}">' + "".join(section(i) for i in ids) + "</div>" for name, ids in c["groups"])
    page = (HERE / "template.html").read_text(encoding="utf-8")
    for key, val in {"TITLE": e(c["title"]), "LEAD": e(c["lead"]), "DATE": e(c["date"]), "HARDWARE": e(c["machine"]),
                     "DETAILS": e(c["explorer"]["details"]), "BODY": body, "CREDITS": c["credits_html"], "EXPLORER": explorer(c["explorer"], c["cards"])}.items():
        page = page.replace("{{" + key + "}}", val)
    Path(args.output).write_text(page, encoding="utf-8")
    print(f"{args.output}: {len(page.encode()) // 1024} KiB, {len(content)} sections")


if __name__ == "__main__":
    main()
