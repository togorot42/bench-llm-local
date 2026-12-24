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
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent / "protocol" / "results"
BACKENDS = {"cuda": "CUDA", "rocm": "ROCm", "sycl": "SYCL", "vulkan": "Vulkan"}
SPEED = "Tokens generated per second, mean of six short answers"
sys.path.insert(0, str(HERE.parent / "quality"))
from compare import compare


def read_lines(path):
    return [json.loads(li) for li in (RESULTS / path).read_text(encoding="utf-8").splitlines() if li.startswith("{")]


def read_server(files):
    """Successful llama-server configurations of several files; a later file replaces an earlier one."""
    return {d["name"]: d for f in files for d in read_lines(f) if d.get("ok")}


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


def bars(groups, series, unit, dec=0):
    """Grouped horizontal bars. groups: [(label, {series: (value, details)})]."""
    top = max(v for _, vals in groups for v, _ in vals.values())
    out = ['<div class="bars">']
    for label, vals in groups:
        out.append(f'<div class="row"><div class="name">{label_html(label)}</div><div class="tracks">')
        for key, name, css in series:
            if key not in vals:
                continue
            v, details = vals[key]
            info = tip(f"{label} — {name}", [[f"{num(v, dec)} {unit}", "measured"]] + details)
            out.append(
                f'<div class="track" tabindex="0" data-tip="{info}">'
                f'<span class="bar {css}" style="width:{v / top * 84:.2f}%"></span>'
                f'<span class="val">{num(v, dec)}</span></div>'
            )
        out.append("</div></div>")
    out.append("</div>")
    if len(series) > 1:
        out.insert(0, '<div class="legend">' + "".join(
            f'<span><i class="{c}"></i>{e(n)}</span>' for _, n, c in series) + "</div>")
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


def server(q):
    """llama-server with everyday settings, one backend next to the other."""
    results = {c["id"]: read_server(c["files"]) for c in q["cards"]}
    names = {c["id"]: c["name"] for c in q["cards"]}
    series = [((x["card"], x["backend"]), f"{names[x['card']]}, {BACKENDS[x['backend']]}", x["class"]) for x in q["series"]]
    groups = []
    for key, name in q["models"].items():
        vals = {s: (d["tg_mean"], [[f"{num(d['tg_mean'], 1)} tok/s", "generation"], [f"{num(d['long']['pp'])} tok/s", "long prompt processing"],
                                   [f"{num(d['run_ctx'])} tokens", "context"]]) for s, _, _ in series if (d := results[s[0]].get(key.replace("*", s[1])))}
        if vals:
            groups.append((name, vals))
    lines = [[name, *((num(d["tg_mean"], 1) if k == "tg" else num(d["long"]["pp"])) if (d := results[s[0]].get(key.replace("*", s[1]))) else "failed"
                      for k in ("tg", "pp") for s, _, _ in series)] for key, name in q["models"].items()]
    return heading(SPEED) + bars(groups, series, "tok/s") + fold(
        "Every measurement", table(["Model", *(f"{t}, {n}" for t in ("Generation", "Prompt") for _, n, _ in series)], lines))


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
        "protocol": protocol(c["protocol"]),
        "server": server(c["server"]),
        "b70-others": two_backends(c["b70"]["others"]),
        "quality": quality(c["quality"]),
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
    if set(content) != set(c["sections"]):
        raise ValueError(f"sections without a text or a content: {set(content) ^ set(c['sections'])}")

    def section(anchor):
        title, intro = c["sections"][anchor]
        return f'<section id="{anchor}"><h2>{e(title)}</h2><p class="intro">{e(intro)}</p><div class="box">{content[anchor]}</div></section>'

    page = (HERE / "template.html").read_text(encoding="utf-8")
    for key, val in {"TITLE": e(c["title"]), "LEAD": e(c["lead"]), "DATE": e(c["date"]), "HARDWARE": e(c["machine"]),
                     "BODY": "".join(section(i) for i in c["sections"]), "CREDITS": c["credits_html"]}.items():
        page = page.replace("{{" + key + "}}", val)
    Path(args.output).write_text(page, encoding="utf-8")
    print(f"{args.output}: {len(page.encode()) // 1024} KiB, {len(content)} sections")


if __name__ == "__main__":
    main()
