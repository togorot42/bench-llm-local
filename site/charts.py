#!/usr/bin/env python3
"""SVG charts for the README files, drawn from campaign.json: ../charts/*.svg. Light or dark depending on the reader."""

import html
import json
from pathlib import Path

from build import (
    BACKENDS,
    SCENARIOS,
    fastest,
    long_prompts,
    quickest,
    quickest_setting,
    read_contexts,
    read_lines,
    read_protocol,
    read_requests,
    read_reuse,
    read_server,
    read_settings,
    read_tests,
    stages,
    summary,
    whole,
    with_reference,
)

HERE = Path(__file__).resolve().parent
NAMES = {"Qwen4 35B-A3B uncensored, Q4_K_M": "Qwen4 uncensored", "Qwen4 35B-A3B, UD-Q4_K_M": "Qwen4",
         "Mistral 5 Nano 95B-A7B, UD-IQ3_XXS": "Mistral 5 Nano IQ3", "Mistral 5 Nano 95B-A7B, UD-Q4_K_XL": "Mistral 5 Nano Q4"}
CARDS = {"geforce-rtx-4090": ("d", "RTX 4090"), "arc-b70": ("b", "B70"), "radeon-ai-pro-r9700": ("c", "R9700"), "2-x-geforce-rtx-5060-ti": ("e", "2 × 5060 Ti")}
# colour on a light background, then on a dark one; class "m": lighter shade, with MTP; class "s": stripes, Vulkan
COLORS = {"a": ("#a6a6a6", "#8b8b88"), "b": ("#2a78d6", "#3987e5"), "c": ("#f47230", "#e76624"), "d": ("#00b894", "#00a888"), "e": ("#6a4ce2", "#9887ef")}


def tint(color):
    return "#" + "".join(f"{round(int(color[i:i + 2], 16) * 0.48 + 255 * 0.52):02x}" for i in (1, 3, 5))


def fills(theme):
    return " ".join(f".{k}{{fill:{v[theme]}}} .{k}.m{{fill:{tint(v[theme])}}}" for k, v in COLORS.items())


STYLE = f"""
text{{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;fill:#1a1a19}} .t{{font-size:15px;font-weight:600}} .l,.n{{font-size:12px;fill:#5f5e5a}} .v{{font-size:12px}}
.f{{fill:#fff;stroke:#e1e0db}} .h{{fill:#fff;fill-opacity:.6}} .s{{fill:url(#stripes)}} {fills(0)}
@media(prefers-color-scheme:dark){{text{{fill:#f0efea}} .l,.n{{fill:#b3b2ab}} .f{{fill:#1a1a19;stroke:#3a3a37}} .h{{fill:#1a1a19}} {fills(1)}}}
"""
STRIPES = '<defs><pattern id="stripes" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect class="h" width="2.5" height="6"/></pattern></defs>\n'


def chart(name, title, legend, lines, unit="", top=None, step=14, digits=0):
    """legend: [(class, text)]; lines: [(label, [(class, name, value)])], without a bar when the value is None, a text when it is one,
    two segments when it is a pair: the second one is grey and their sum is written. Bars start from zero."""
    width, x0, full = 420, 150, 205
    lines = [(label, [b for b in bars if b[2] is not None]) for label, bars in lines]

    def total(v):
        return sum(v) if isinstance(v, tuple) else v

    top = top or max(total(v) for _, bars in lines for _, _, v in bars if not isinstance(v, str))

    def written(v):
        return v if isinstance(v, str) else f"{total(v):,.{digits}f}{unit}"

    def segments(css, v, x, y):
        """The shapes of one bar, rounded at its end only, and where it ends."""
        if isinstance(v, str):
            v = 4 * top / full
        parts, shapes = v if isinstance(v, tuple) else (v,), []
        for i, part in enumerate(parts):
            w, last = max(4, part / top * full), i == len(parts) - 1
            start = f"M{x:.1f}".removesuffix(".0")
            shapes.append(bar("a" if i else css, f"{start} {y}h{w - 3:.1f}a3 3 0 0 1 3 3v{step - 8}a3 3 0 0 1-3 3h-{w - 3:.1f}z" if last else f"{start} {y}h{w - 2:.1f}v{step - 2}h-{w - 2:.1f}z"))
            x += w
        return "".join(shapes), x

    def bar(css, shape):
        return f'<path class="{css.replace("s", "").strip()}" d="{shape}"/>' + (f'<path class="s" d="{shape}"/>' if "s" in css else "")

    body, x, y = [], 16, 38
    for css, text in legend:
        if x + 15 + len(text) * 6.8 > width - 10:  # legend too long: second line
            x, y = 16, y + 17
        body.append(bar(css, f"M{x} {y}h10v10h-10z") + f'<text class="l" x="{x + 15}" y="{y + 9}">{html.escape(text)}</text>')
        x += 34 + round(len(text) * 6.8)
    y += 28
    for label, bars in lines:
        body.append(f'<text class="n" x="{x0 - 10}" y="{y + len(bars) * step / 2 + 3:.0f}" text-anchor="end">{html.escape(label)}</text>')
        for i, (css, _, v) in enumerate(bars):
            yy = y + i * step
            shapes, end = segments(css, v, x0, yy)
            body.append(shapes + f'<text class="{"l" if isinstance(v, str) else "v"}" x="{end + 6:.1f}" y="{yy + step / 2 + 3:.0f}">{written(v)}</text>')
        y += len(bars) * step + 10
    height = y + 6
    summary = "; ".join(f"{label}: " + ", ".join(f"{what} {written(v)}" for _, what, v in bars) for label, bars in lines)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="t d">\n'
           f'<title id="t">{html.escape(title)}</title><desc id="d">{html.escape(summary)}</desc>\n<style>{STYLE}</style>\n'
           + (STRIPES if 'class="s"' in "".join(body) else "")
           + f'<rect class="f" x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="8"/>\n<text class="t" x="16" y="26">{html.escape(title)}</text>\n'
           + "\n".join(body) + "\n</svg>\n")
    (HERE.parent / "charts" / f"{name}.svg").write_text(svg, encoding="utf-8")


def compare(name, title, series, lines, unit="", top=None):
    """The same bars on every line. series: [(class, name)]; lines: [(label, [value for each series])]."""
    chart(name, title, series, [(label, [(css, text, v) for (css, text), v in zip(series, vals, strict=True)]) for label, vals in lines], unit, top)


def with_mtp(css, name, pair, value):
    """Two bars for the same setting: without MTP, then with it."""
    return [(css, f"{name} without MTP", value(pair[False]) if False in pair else None), (f"{css} m", f"{name} with MTP", value(pair[True]) if True in pair else None)]


def main():
    c = json.loads((HERE / "campaign.json").read_text(encoding="utf-8"))
    (HERE.parent / "charts").mkdir(exist_ok=True)

    def generation(files):
        return {k: x["tg_mean"] for k, x in read_server(files).items()}

    # every card: its fastest setting for each model, then every backend on Qwen4
    settings = {x["id"]: read_settings(x) for x in c["cards"] if x["id"] in CARDS}
    measures = (("", "tok/s generated", lambda d: d["tg_mean"]), ("-prompt", "prompt tok/s, 11k tokens", lambda d: d["long"]["pp"]))
    lighter = ("a m", "lighter: with MTP")
    for end, title, value in measures:
        chart(f"best{end}", f"Best setting: {title}", [*CARDS.values(), lighter],
              [(NAMES.get(name, name.split(",")[0]), [b for i, (css, card) in CARDS.items() for b in with_mtp(css, card, fastest(settings[i][key])[1], value)])
               for key, name in c["best"]["models"].items()], step=12)
    for model, key in (("Qwen4", "qwen4"), ("Qwen4 uncensored", "qwen4-uncensored")):
        rows = []
        for i, (css, card) in CARDS.items():
            for backend in dict.fromkeys(b for b, _ in settings[i][key]):
                pair = fastest({k: v for k, v in settings[i][key].items() if k[0] == backend})[1]
                rows.append((f"{card}, {BACKENDS[backend]}", css + (" s" if backend == "vulkan" else ""), pair))
        rows.sort(key=lambda r: -max(d["tg_mean"] for d in r[2].values()))
        for end, title, value in measures:
            chart(key + (end or "-generation"), f"{model}: {title}", [("a", "without MTP"), ("a m", "with MTP"), ("a s", "stripes: Vulkan")],
                  [(label, with_mtp(css, label, pair, value)) for label, css, pair in rows])

    # a whole request: reading of the prompt, then writing of the answer; the settings are the ones that finish first
    writing = ("a", "grey: writing")
    chart("response", "Seconds for 11K tokens read, 512 written", [*CARDS.values(), lighter, writing],
          [(NAMES.get(name, name.split(",")[0]), [(css + (" m" if mtp else ""), f"{card} {'with' if mtp else 'without'} MTP", found[mtp][0]) for i, (css, card) in CARDS.items()
                                                  for found in [quickest(settings[i][key])] for mtp in (False, True) if mtp in found])
           for key, name in c["response"]["models"].items()], step=12, digits=1)

    # energy and memory, with the same settings
    q = c["resources"]
    for name, title, digits, value in (("energy", "Tokens per joule, card + processor", 2, lambda d: d["tg_mean"] / (d["card_w"] + d["cpu_w"]) if "card_w" in d else None),
                                       ("power", "Card + processor while generating, in W", 0, lambda d: d["card_w"] + d["cpu_w"] if "card_w" in d else None),
                                       ("memory", "Card memory used, in GiB", 1, lambda d: d["vram_gib"]), ("ram", "RAM taken by llama-server, in GiB", 1, lambda d: d.get("ram_gib"))):
        chart(name, title, [*CARDS.values(), lighter],
              [(NAMES.get(label, label.split(",")[0]), [b for i, (css, card) in CARDS.items() for b in with_mtp(css, card, fastest(settings[i][model])[1], value)])
               for model, label in ((m, c["best"]["models"][m]) for m in q["models"])], step=12, digits=digits)

    # context already filled, then requests at once: one backend per card
    cards = {x["id"]: x for x in c["cards"] if x["id"] in CARDS}
    failed = {(i, d["stage"], d["model"], d["backend"]) for i in CARDS for d in read_lines(f"{i}/extended/extended.jsonl") if not d["ok"]}
    speeds = {"context": {i: read_contexts(i) for i in CARDS}, "concurrent": {i: read_requests(i, x.get("requests", ())) for i, x in cards.items()}}
    for stage, end, title in (("context", "context", "{}: tok/s as the context fills"), ("concurrent", "requests", "{}, 1 to 32 requests: total tok/s")):
        series = [(i, k, css + (" s" if k == "vulkan" else ""), f"{card} {BACKENDS[k]}") for (i, (css, card)), k in zip(CARDS.items(), q[end]["backends"], strict=True)]
        for model, (label, file) in q[end]["models"].items():
            def measured(i, k, x, stage=stage, model=model):
                points = speeds[stage][i][model][k]
                return (points["tg"] if stage == "context" else points).get(x) or ("not enough memory" if (i, stage, model, k) in failed else "not measured")

            compare(f"{end}-{file}", title.format(label), [(css, name) for _, _, css, name in series],
                    [(text, [measured(i, k, int(x)) for i, k, _, _ in series]) for x, text in q[end]["points"].items()])

    q = c["protocol"]
    shown = [x for x in q["series"] if x["backend"] != "vulkan" or x["card"] == "radeon-ai-pro-r9700"]
    results = [read_protocol(x["card"])[x["backend"], False] for x in shown]
    legends = [("d", "RTX 4090"), ("b", "B70 SYCL"), ("c", "R9700 ROCm"), ("c s", "R9700 Vulkan"), ("e", "2 × 5060 Ti")]
    short = {key: name.split(",")[0].replace("Small 2 ", "") for key, name in q["charts"].items()}
    for name, test, title in (("protocol-generation", "tg128", "Tokens generated per second"), ("protocol-prompt", "pp4096", "Prompt tokens per second, prompt of 4,096")):
        compare(name, title, legends, [(label, [m[key][test]["mean"] for m in results]) for key, label in short.items()])

    q = c["rtx4090"]["ram"]
    d = generation(q["files"])
    compare("rtx4090-ram", "RTX 4090, Qwen4 and Mistral: tok/s", [("a", "Default"), ("b", "Threads awake"), ("b m", "Awake + MTP"), ("d", "Expert cache"), ("d m", "Cache + MTP")],
          [(NAMES[name], [d.get(k) for k in keys]) for name, keys in q["models"].items()])
    q = c["rtx4090"]["mtp"]
    d = generation(q["files"])
    compare("rtx4090-mtp", "RTX 4090: tok/s with and without MTP", [("d", "without MTP"), ("d m", "with MTP")],
          [(name.split(",")[0].replace("27B Turbo", "Turbo").replace("27B Heretic", "Heretic"), [d[without], d[using]]) for name, _, without, using, charted in q["pairs"] if charted])

    # server-tests.py: contexts really filled and requests at once, each card with one backend; then, on the RTX 4090, KV cache types, size of the expert cache, batch size
    q = c["rtx4090"]["tests"]
    tests = with_reference(read_tests(q["file"]))
    loads = [("d", "RTX 4090", "cuda", stages(tests)), ("c", "R9700", c["r9700"]["load_backend"], stages(read_tests(c["r9700"]["tests"])))]

    def under_load(stage, value, label):
        rows = {}
        for css, card, backend, found in loads:
            for mtp, end, text in ((False, "", "without MTP"), (True, " m", "with MTP")):
                for _, start, measured in found[stage]:
                    for t, d in measured.items() if (start["backend"], start["mtp"]) == (backend, mtp) else ():
                        rows.setdefault(label(t), []).append((css + end, f"{card} {text}", value(d) if callable(value) else d[value]))
        return list(rows.items())

    cards_shown = [*((css, f"{card} {BACKENDS[backend]}") for css, card, backend, _ in loads), ("a m", "lighter: with MTP")]
    for name, title, stage, value, digits in (("qwen4-context", "tok/s by prompt length", "context", "each", 0), ("qwen4-ttft", "seconds to first token", "context", "first", 1),
                                              ("qwen4-total", "seconds to the last of 512 tokens", "context", lambda d: whole(d)["s"], 1), ("qwen4-energy", "kJ for a whole request", "context", lambda d: whole(d)["kj"], 1),
                                              ("qwen4-requests", "total tok/s, 1 to 8 requests", "concurrent", "total", 0), ("qwen4-requests-each", "tok/s for each request", "concurrent", "each", 0)):
        chart(name, f"Qwen4: {title}", [*cards_shown, *([writing] if callable(value) else [])], under_load(stage, value, lambda t: t.replace(" filled", " tokens").replace(" at once", " request" if t.startswith("1 ") else " requests")), step=12, digits=digits)
    runs = [(k, x["start"], {t: summary(p) for t, p in x["tests"].items()}) for k, x in tests.items()]
    duo = [("d", "without MTP"), ("d m", "with MTP")]
    kinds = {"f16": ("a", "F16"), "q8_0": ("b", "Q8_0"), "q4_0": ("d", "Q4_0")}
    sizes, power = {}, {}
    for _, start, tests in runs:
        if start["stage"] == "kv":
            name = f"{start['model'].split(' 35B')[0].split(' Q4')[0]}, {start['ctx'] // 1024}K"
            sizes.setdefault(name, []).append((*kinds[start["kv"]], start["kv_mib"] / 1024 if tests else "not enough memory"))
            power.setdefault(name, []).append((*kinds[start["kv"]], next(iter(tests.values()))["card_w"] if tests else "not enough memory"))
    chart("kv-cache", "RTX 4090: size of the KV cache, in GiB", list(kinds.values()), list(sizes.items()), digits=1)
    chart("kv-cache-power", "RTX 4090: card power while generating, in W", list(kinds.values()), list(power.items()))
    found = {(k.removeprefix("qwen4-experts-").removesuffix("-mtp"), start["mtp"]): tests for k, start, tests in runs if start["stage"] == "experts"}
    chart("expert-cache", "RTX 4090, Qwen4: tok/s by expert cache", duo,
          [(name, [(css, text, (found[key, mtp]["512 read"]["each"] if "16K filled" in found[key, mtp] else "out of memory at 16K") if (key, mtp) in found
                    else "picked by --moe-cache-fit" if key == "12288-mib" else "not measured") for mtp, (css, text) in enumerate(duo)]) for key, name in q["short"].items()])
    chart("expert-cache-memory", "RTX 4090, Qwen4: GiB taken, without MTP", [("d", "card"), ("a", "RAM")],
          [(name, [("d", "card", found[key, False]["512 read"]["card_gib"]), ("a", "RAM", found[key, False]["512 read"]["ram_gib"])]) for key, name in q["short"].items()], digits=1)
    chart("ubatch", "RTX 4090, Qwen4: prompt tok/s by batch", [("a", "4K tokens"), ("b", "16K tokens"), ("d", "32K tokens")],
          [("ubatch " + next(iter(tests)).rsplit(" ", 1)[1], [(css, t.split(" ")[0], d["prompt"]) for css, (t, d) in zip("abd", tests.items(), strict=True)]) for _, start, tests in runs if start["stage"] == "batch" and tests])

    # the same question for models that fit on the card: stage "settings" of extended.py
    for name, title, card, backend in (("ubatch-models", "RTX 4090: prompt tok/s by batch, 4K tokens", "rtx4090", "cuda"), ("r9700-ubatch", "R9700, ROCm: prompt tok/s by batch", "r9700", "rocm")):
        q = c[card]["extended"]
        d = {(x["model"], x["test"]): x["mean"] if x["ok"] else "out of memory" for x in read_lines(q["file"]) if x["stage"] == "settings" and x["backend"] == backend}
        compare(name, title, [(css, f"{'ubatch ' if css == 'a' else ''}{u:,}") for css, u in zip("abcd", q["batches"], strict=True)],
                [(model.split(",")[0], [d[key, f"pp4096, ub {u}"] for u in q["batches"]]) for key, model in q["models"].items()])

    q = c["rtx5060ti"]
    d = generation(q["server"])
    compare("rtx5060ti", "Two RTX 5060 Ti: tok/s generated", [("a", "layer"), ("a m", "layer + MTP"), ("e", "tensor"), ("e m", "tensor + MTP")],
          [(NAMES.get(name, name.split(",")[0].split(" (")[0].replace("27B Heretic", "Heretic")), [d.get(k) for k in keys]) for name, keys in list(q["server_chart"].items())[:5]])

    q = c["r9700"]["spin"]
    d = generation(q["files"])
    compare("r9700-threads", "R9700, Mistral 5 Nano: tok/s generated", [("a", "Default"), ("b", "Threads kept awake")],
          [(name.replace("Mistral 5 Nano ", ""), [d[key], d[key + "-active"]]) for key, name in q["models"].items() if key.endswith("-fit") and key.startswith("nano-")])
    q = c["r9700"]["mtp"]
    d = generation(q["files"])
    chart("r9700-mtp", "R9700: tok/s with and without MTP", [("c", "without MTP"), ("c m", "with MTP"), ("c s", "stripes: Vulkan")],
          [(f"{name.split(',')[0].replace('Mistral 5 Nano', 'Mistral')}, {backend}",
            with_mtp("c s" if backend == "Vulkan" else "c", f"{name}, {backend}", {False: d[without], True: d[using]}, float))
           for name, backend, without, using, charted in q["pairs"] if charted and not any(x in name for x in ("no cache", "uncensored", "Turbo"))])
    found = stages(with_reference(read_tests(c["r9700"]["tests"])))
    speeds, reading = {}, {}
    for _, start, tests in found["kv"]:
        name = f"{start['model'].split(' 35B')[0].split(' 27B')[0]}, {start['ctx'] // 1024}K, {BACKENDS[start['backend']]}"
        speeds.setdefault(name, []).append((*kinds[start["kv"]], next(iter(tests.values()))["each"]))
    chart("r9700-kv-cache", "R9700: tok/s by KV cache, context full", list(kinds.values()), sorted(speeds.items(), key=lambda x: (x[0].split(", ")[0] != "Qwen4", x[0].split(", ")[1])))
    for _, start, tests in found["batch"]:
        n = next(iter(tests)).rsplit(" ", 1)[1]
        reading.setdefault(f"ubatch {n}", {})[start["backend"]] = tests[f"32K read, ubatch {n}"]["prompt"]
    compare("r9700-ubatch-qwen4", "R9700, Qwen4: prompt tok/s, 32K tokens", [("c", "ROCm"), ("c s", "Vulkan")], [(name, [v[k] for k in ("rocm", "vulkan")]) for name, v in reading.items()])
    # Qwen4 after a long prompt: the length of the answer, then requests that begin like an earlier one
    both = [(css, k, mtp) for css, k in (("c", "rocm"), ("c s", "vulkan")) for mtp in (False, True)]
    measured = long_prompts(read_tests(c["r9700"]["tests"]))
    chart("r9700-answers", "R9700, Qwen4: seconds, 120K tokens read", [("c", "ROCm"), ("c s", "Vulkan"), lighter, writing],
          [(f"{written:,} written", [(css + (" m" if mtp else ""), f"{BACKENDS[k]} {'with' if mtp else 'without'} MTP", whole(quickest_setting(measured[120, k, mtp], written)[1], written)["s"]) for css, k, mtp in both])
           for written in (128, 512, 2048, 8192)], step=12, digits=1)
    measured = read_reuse(read_tests(c["r9700"]["tests"]))
    chart("r9700-prompt-cache", "R9700, Qwen4, 120K: seconds to first token", [("c", "ROCm"), ("c s", "Vulkan"), lighter],
          [(short, [(css + (" m" if mtp else ""), f"{BACKENDS[k]} {'with' if mtp else 'without'} MTP", measured[120, test, k, mtp]["first"]) for css, k, mtp in both if (120, test, k, mtp) in measured])
           for test, (_, short) in SCENARIOS.items()], step=12, digits=1)
    q = c["r9700"]["extended"]
    d = {(x["model"], x["backend"]): x["points"][-1]["speed_tg"] for x in read_lines(q["file"]) if x["ok"] and x["test"] == q["concurrent"]}
    compare("r9700-concurrent", "R9700: total tok/s, 32 requests at once", [("c", "ROCm"), ("c s", "Vulkan")],
          [(name.split(",")[0], [d[model, k] for k in ("rocm", "vulkan")]) for model, name in q["models"].items()])

    q = c["b70"]["others"]
    d = read_server([q["file"]])
    lines = [(name.split(", Q")[0].split(", UD")[0].split(", MX")[0].replace(", with", " +").replace("Small 2 ", "").replace("27B Turbo", "Turbo").replace("27B Heretic", "Heretic"), key) for key, name in q["models"].items()]
    duo = [("b", "B70, SYCL"), ("b s", "B70, Vulkan")]
    compare("b70-generation", "Arc Pro B70: tokens generated per second", duo, [(name, [d[key.replace("*", k)]["tg_mean"] for k in ("sycl", "vulkan")]) for name, key in lines])
    compare("b70-prompt", "Arc Pro B70: prompt tokens per second", duo, [(name, [d[key.replace("*", k)]["long"]["pp"] for k in ("sycl", "vulkan")]) for name, key in lines])

    q = c["quality"]
    marks = json.loads((HERE.parent / "quality" / q["file"]).read_text(encoding="utf-8"))["models"]
    compare("quality", "Mistral 5 Nano: questions passed", [("a", "Q4"), ("b", "IQ3")],
          [(e["name"], [100 * sum(marks[v][e["id"]]["passed"].values()) / marks[v][e["id"]]["questions"] for v, _ in q["versions"]]) for e in q["tests"]], "%", 100)


if __name__ == "__main__":
    main()
