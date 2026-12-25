# Quality of Mistral 5 Nano, IQ3 against Q4, December 24, 2026

The tests follow the method of [llm-quant-bench](https://github.com/yrougy/llm-quant-bench) by Yves Rougy: inspect_evals tests with
deterministic scoring, the same questions for both versions. Result of every question:
[`quality/results-2026-12-24.json`](../quality/results-2026-12-24.json). Scripts: [`quality/`](../quality/).

| Test | Questions | UD-Q4_K_XL | UD-IQ3_XXS | Difference (points, at 95%) | Passed by one only (Q4 / IQ3) |
|---|---:|---:|---:|---:|---:|
| Code (BigCodeBench) | 400 | 62.7% | 63.0% | +0.2 ± 3.4 | 24 / 25 |
| Reasoning (MuSR) | 250 | 63.2% | 70.0% | +6.8 ± 5.5 | 17 / 34 |
| Tool calls (BFCL) | 500 | 66.6% | 68.8% | +2.2 ± 2.3 | 12 / 23 |

## Conclusions

- **No measurable loss in IQ3.** On code, a loss of more than 3 points is unlikely.
- **That does not make IQ3 "better".** The lead in reasoning (p = 0.02 for three tests) may come from the draw: a single pass, at
  temperature 1. It would have to be repeated with other seeds to settle the question.
- **IQ3 is therefore the default choice**: on the [RTX 4090](rtx-4090.md) with the expert cache, 88.7 tok/s against 81.7, and 20 GiB of free
  RAM against 9.

## Running out of video memory in IQ3

With `--moe-cache-fit` and the default margin (1,024 MiB), the IQ3 server stopped on "CUDA error: out of memory" at the first MuSR question,
with 4 requests in parallel. MuSR and BFCL were repeated with `--fit-target 2560`, without incident. The margin changes where the experts are
placed, not the weights. Q4 held with the default margin.

## Limits

- The test ran on another computer than the speed measurements. The answers depend on the model file, not on the speed of the machine.
- A single model, a single pass, `reasoning_effort` set to "low", 8,192 tokens at most per answer (code answers cut short: 6 in Q4, 10 in
  IQ3).
- Questions in English. Neither other languages, nor long contexts, nor images are tested.
- One BFCL conversation per version exceeded the context of 32,768 tokens: counted as a failure.
