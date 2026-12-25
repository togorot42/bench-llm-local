#!/usr/bin/env python3
"""SVG charts for the README files, drawn from campaign.json: ../charts/*.svg. Light or dark depending on the reader."""

import html
import json
import re
from pathlib import Path

from build import read_lines, read_protocol, read_server

HERE = Path(__file__).resolve().parent
NAMES = {"Qwen4 35B-A3B uncensored, Q4_K_M": "Qwen4 uncensored", "Qwen4 35B-A3B, UD-Q4_K_M": "Qwen4",
         "Mistral 5 Nano 95B-A7B, UD-IQ3_XXS": "Mistral 5 Nano IQ3", "Mistral 5 Nano 95B-A7B, UD-Q4_K_XL": "Mistral 5 Nano Q4"}
STYLE = """
text{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;fill:#1a1a19} .t{font-size:15px;font-weight:600} .l,.n{font-size:12px;fill:#5f5e5a} .v{font-size:12px}
.f{fill:#fff;stroke:#e1e0db} .a{fill:#a6a6a6} .b{fill:#2a78d6} .c{fill:#f47230} .d{fill:#00b894} .e{fill:#6a4ce2}
@media(prefers-color-scheme:dark){text{fill:#f0efea} .l,.n{fill:#b3b2ab} .f{fill:#1a1a19;stroke:#3a3a37} .a{fill:#8b8b88} .b{fill:#3987e5} .c{fill:#e76624} .d{fill:#00a888} .e{fill:#9887ef}}
"""


def chart(name, title, series, lines, unit="", top=None):
    """series: [(class, legend)]; lines: [(label, [value for each series])]. Bars start from zero."""
    width, x0, full, step = 420, 150, 205, 14
    top = top or max(v for _, vals in lines for v in vals if v is not None)
    body, x, y = [], 16, 38
    for css, legend in series:
        if x + 15 + len(legend) * 6.8 > width - 10:  # legend too long: second line
            x, y = 16, y + 17
        body.append(f'<rect class="{css}" x="{x}" y="{y}" width="10" height="10" rx="2"/><text class="l" x="{x + 15}" y="{y + 9}">{html.escape(legend)}</text>')
        x += 34 + round(len(legend) * 6.8)
    y += 28
    for label, vals in lines:
        body.append(f'<text class="n" x="{x0 - 10}" y="{y + sum(v is not None for v in vals) * step / 2 + 3:.0f}" text-anchor="end">{html.escape(label)}</text>')
        present = [(css, v) for (css, _), v in zip(series, vals, strict=True) if v is not None]
        for i, (css, v) in enumerate(present):
            w, yy = max(4, v / top * full), y + i * step
            body.append(f'<path class="{css}" d="M{x0} {yy}h{w - 3:.1f}a3 3 0 0 1 3 3v6a3 3 0 0 1-3 3h-{w - 3:.1f}z"/>'
                        f'<text class="v" x="{x0 + w + 6:.1f}" y="{yy + 10}">{v:,.0f}{unit}</text>')
        y += len(present) * step + 10
    height = y + 6
    summary = "; ".join(f"{e}: " + ", ".join(f"{leg} {v:,.0f}{unit}" for (_, leg), v in zip(series, vals, strict=True) if v is not None) for e, vals in lines)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="t d">\n'
           f'<title id="t">{html.escape(title)}</title><desc id="d">{html.escape(summary)}</desc>\n<style>{STYLE}</style>\n'
           f'<rect class="f" x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="8"/>\n<text class="t" x="16" y="26">{html.escape(title)}</text>\n'
           + "\n".join(body) + "\n</svg>\n")
    (HERE.parent / "charts" / f"{name}.svg").write_text(svg, encoding="utf-8")


def main():
    c = json.loads((HERE / "campaign.json").read_text(encoding="utf-8"))
    (HERE.parent / "charts").mkdir(exist_ok=True)

    def generation(files):
        return {k: x["tg_mean"] for k, x in read_server(files).items()}

    q = c["best"]
    d = [generation(x["files"]) for x in q["cards"]]
    chart("best", "Best setting: tokens generated per second", [("a", "RTX 4090"), ("b", "B70"), ("d", "R9700"), ("e", "2 × 5060 Ti")],
          [(NAMES.get(name, name.split(",")[0]), [max(v for k, v in m.items() if re.match(start, k)) for m in d]) for start, name in q["models"].items()])

    q = c["protocol"]
    results = [read_protocol(x["card"])[x["backend"], False] for x in q["series"]]
    legends = [("a", "RTX 4090"), ("b", "B70 SYCL"), ("d", "R9700 ROCm"), ("c", "R9700 Vulkan"), ("e", "2 × 5060 Ti")]
    short = {key: name.split(",")[0].replace("Small 2 ", "") for key, name in q["charts"].items()}
    for name, test, title in (("protocol-generation", "tg128", "Tokens generated per second"), ("protocol-prompt", "pp4096", "Prompt tokens per second, prompt of 4,096")):
        chart(name, title, legends, [(label, [m[key][test]["mean"] for m in results]) for key, label in short.items()])

    q = c["rtx4090"]["ram"]
    d = generation(q["files"])
    chart("rtx4090-ram", "RTX 4090, Qwen4 and Mistral: tok/s generated", [("a", "Default"), ("b", "Threads awake"), ("c", "Awake + MTP"), ("d", "Expert cache"), ("e", "Cache + MTP")],
          [(NAMES[name], [d.get(k) for k in keys]) for name, keys in q["models"].items()])
    q = c["rtx4090"]["mtp"]
    d = generation(q["files"])
    chart("rtx4090-mtp", "RTX 4090: tok/s generated, with and without MTP", [("a", "Without MTP"), ("b", "With MTP")],
          [(name.split(",")[0].replace("27B Turbo", "Turbo"), [d[without], d[using]]) for name, _, without, using, charted in q["pairs"] if charted])

    q = c["rtx5060ti"]
    d = generation(q["server"])
    chart("rtx5060ti", "Two RTX 5060 Ti: tok/s generated", [("a", "layer"), ("c", "layer + MTP"), ("b", "tensor"), ("d", "tensor + MTP")],
          [(NAMES.get(name, name.split(",")[0].split(" (")[0].replace("27B Heretic", "Heretic")), [d.get(k) for k in keys]) for name, keys in list(q["server_chart"].items())[:5]])

    q = c["r9700"]["spin"]
    d = generation(q["files"])
    chart("r9700-threads", "R9700, Mistral 5 Nano: tok/s generated", [("a", "Default"), ("b", "Threads kept awake")],
          [(name.replace("Mistral 5 Nano ", ""), [d[key], d[key + "-active"]]) for key, name in q["models"].items() if key.endswith("-fit") and key.startswith("nano-")])
    q = c["r9700"]["mtp"]
    d = generation(q["files"])
    chart("r9700-mtp", "R9700: tok/s generated, with and without MTP", [("a", "Without MTP"), ("b", "With MTP")],
          [(f"{name.split(',')[0].replace('Mistral 5 Nano', 'Mistral')}, {backend}", [d[without], d[using]])
           for name, backend, without, using, charted in q["pairs"] if charted and not any(x in name for x in ("no cache", "uncensored", "Turbo"))])
    q = c["r9700"]["extended"]
    d = {(x["model"], x["backend"]): x["points"][-1]["speed_tg"] for x in read_lines(q["file"]) if x["ok"] and x["test"] == q["concurrent"]}
    chart("r9700-concurrent", "R9700: total tok/s, 32 requests at once", [("d", "ROCm"), ("c", "Vulkan")],
          [(name.split(",")[0], [d[model, k] for k in ("rocm", "vulkan")]) for model, name in q["models"].items()])

    q = c["b70"]["others"]
    d = read_server([q["file"]])
    lines = [(name.split(", Q")[0].split(", UD")[0].split(", MX")[0].replace(", with", " +").replace("Small 2 ", "").replace("27B Turbo", "Turbo").replace("27B Heretic", "Heretic"), key) for key, name in q["models"].items()]
    duo = [("b", "B70, SYCL"), ("c", "B70, Vulkan")]
    chart("b70-generation", "Arc Pro B70: tokens generated per second", duo, [(name, [d[key.replace("*", k)]["tg_mean"] for k in ("sycl", "vulkan")]) for name, key in lines])
    chart("b70-prompt", "Arc Pro B70: prompt tokens per second", duo, [(name, [d[key.replace("*", k)]["long"]["pp"] for k in ("sycl", "vulkan")]) for name, key in lines])

    q = c["quality"]
    marks = json.loads((HERE.parent / "quality" / q["file"]).read_text(encoding="utf-8"))["models"]
    chart("quality", "Mistral 5 Nano: questions passed", [("a", "Q4"), ("b", "IQ3")],
          [(e["name"], [100 * sum(marks[v][e["id"]]["passed"].values()) / marks[v][e["id"]]["questions"] for v, _ in q["versions"]]) for e in q["tests"]], "%", 100)


if __name__ == "__main__":
    main()
