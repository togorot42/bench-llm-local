#!/usr/bin/env python3
"""Downloads the benchmarked models from Hugging Face, at the exact revision that was measured.

download.py --list                         available models and their size
download.py /path/models qwen3.5 gemma     those whose name contains one of these words
download.py /path/models --all             all of them

Resumes an interrupted download, then verifies the SHA-256 checksum. The files get the name used in the lists.
"""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

MODELS = json.loads((Path(__file__).resolve().parent / "models.json").read_text(encoding="utf-8"))


def link(f, page="resolve"):
    return f"https://huggingface.co/{f['repo']}/{page}/{f['revision']}/{f['hf_file']}"


def gb(size):
    return f"{size / 1e9:.1f} GB"


def table():
    """Markdown table: each file links to its revision on Hugging Face."""
    lines = ["| Model | Quantization | Hugging Face repository | Files, at the measured revision | Size |", "|---|---|---|---|---:|"]
    for m in MODELS:
        repos = list(dict.fromkeys(f["repo"] for f in m["files"]))
        lines.append(f"| {m['name']} | {m['quantization']} | " + "<br>".join(f"[{d}](https://huggingface.co/{d})" for d in repos) + " | "
                     + "<br>".join(f"[{f['hf_file'].split('/')[-1]}]({link(f, 'blob')})" for f in m["files"])
                     + f" | {gb(sum(f['size'] for f in m['files']))} |")
    return "\n".join(lines)


def checksum(path):
    h = hashlib.sha256()
    with open(path, "rb") as g:
        while block := g.read(1 << 24):
            h.update(block)
    return h.hexdigest()


def main():
    if "--list" in sys.argv:
        for m in MODELS:
            print(f"{m['name']} {m['quantization']}: {gb(sum(f['size'] for f in m['files']))}")
        return
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    folder, words = Path(sys.argv[1]), [x.lower() for x in sys.argv[2:]]
    choice = [m for m in MODELS if "--all" in words or any(x in f"{m['name']} {m['quantization']}".lower() for x in words)]
    if not choice:
        sys.exit("no model matches; see --list")
    for f in (f for m in choice for f in m["files"]):
        target = folder / f["file"]
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists() or target.stat().st_size != f["size"]:
            print(f"{f['file']} ({gb(f['size'])})", flush=True)
            subprocess.run(["curl", "-fL", "-C", "-", "--retry", "5", "-o", str(target), link(f)], check=True)
        if checksum(target) != f["sha256"]:
            sys.exit(f"{target}: wrong checksum, delete the file and start again")
        print(f"{f['file']}: verified", flush=True)


if __name__ == "__main__":
    main()
