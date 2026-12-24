#!/usr/bin/env python3
"""Sums up the inspect logs as JSON: result question by question, without the content of the questions.

Usage: v/bin/python export.py <log folder> <model> [<model>...] > results.json
A question that ends in an error counts as a failure.
"""

import json
import sys
from pathlib import Path

from inspect_ai.log import read_eval_log

root = Path(sys.argv[1])
output = {}
for model in sys.argv[2:]:
    tests = output[model] = {}
    for f in sorted((root / model).glob("*.eval")):
        log = read_eval_log(str(f))
        s = log.samples or []
        tests[log.eval.task.split("/")[-1]] = {
            "questions": len(s),
            "generated_tokens": sum(u.output_tokens for q in s for u in q.model_usage.values()),
            "truncated": sum(q.output.stop_reason == "max_tokens" for q in s if q.output),
            "errors": sum(q.error is not None for q in s),
            "passed": {
                str(q.id): int(any(v.value in (1, "C") for v in (q.scores or {}).values())) for q in s
            },
        }
json.dump({"models": output}, sys.stdout, ensure_ascii=False, separators=(",", ":"))
