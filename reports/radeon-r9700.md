# Radeon AI PRO R9700: nine hours of measurements, December 25, 2026

Same machine and same files as the [common protocol](protocol.md), llama.cpp b13704, except `llama-server`, in b13665 as for the B70.
Program: `protocol/extended.py`.

## Conclusions

- **Lower the power limit.** From 300 to 210 W, generation loses 1 to 5%, prompt processing 10 to 14%, and each joule produces 20 to 41% more
  tokens. At 270 W, generation loses less than 1%.
- **Vulkan for one user, ROCm for many.** On the MoE models, Vulkan generates 23 to 38% faster with a single request. ROCm takes the lead
  between 8 and 16 concurrent requests; at 32, it produces 18 to 47% more tokens, on every model.
- **Long context.** With 65,536 tokens in context, generation loses 17 to 36%.
- **Quantization.** On Qwen3.6 35B, a MoE, going from Q4 (22 GB) to IQ2 (11 GB) only brings about 20% more speed.
- **Vulkan needs coopmat**, its matrix extension: without it, prompt processing is 1.5 to 2.2 times slower.
- **One hour without a pause**: 28.7 tok/s from start to finish on Qwen3.8 27B, at 299 W. The memory reaches 98 °C, the chip 90 °C.

## A model larger than the card: the processor threads fall asleep

Mistral 5 Nano exceeds 32 GB: the processor computes some of the experts. By default, it ran at 12 tok/s with ROCm, with the card almost
idle. One environment variable is enough to fix this:

| llama-server, context of 131,072 tokens | Default | `OMP_WAIT_POLICY=active` |
|---|---:|---:|
| Mistral 5 Nano IQ3, ROCm | 12.0 | 54.7 |
| Mistral 5 Nano IQ3, Vulkan | 25.9 | 50.8 |
| Mistral 5 Nano Q4, ROCm | 11.7 | 41.7 |
| Mistral 5 Nano Q4, Vulkan | 24.9 | 36.9 |
| Mistral 5 Nano IQ3, ROCm, expert cache | 56.8 | 56.8 |
| Mistral 5 Nano Q4, ROCm, expert cache | 50.8 | 50.7 |
| Qwen4, ROCm, fits on the card | 64.5 | 64.7 |

Tokens generated per second, mean of six answers.

- **Cause.** Built with GCC, llama.cpp uses libgomp, which puts the threads to sleep after a short wait. Waking them up every time the work
  moves from the card to the processor costs more than the computation itself. Intel's OpenMP, loaded in its place, also fixes the problem
  (54.4 tok/s), whereas four other settings, on model loading or batch size, change nothing.
- **Recommended setting: `GOMP_SPINCOUNT=3000000`.** Same speed, and the processor is back to idle, 22 W, less than five seconds after the
  answer. With `OMP_WAIT_POLICY=active`, it stays at 104 W for six minutes.
- **Arc Pro B70**: Mistral with Vulkan goes from 23.1 to 40.0 tok/s in IQ3 and from 18.7 to 29.2 in Q4 ([details](arc-pro-b70.md)).
- **RTX 4090**: Mistral IQ3 goes from 16.4 to 70.9 tok/s without the expert cache ([results](rtx-4090.md)).

## MTP: with or without tokens proposed ahead?

`--spec-type draft-mtp --spec-draft-n-max 3`, context of 131,072 tokens (65,536 for the 27B models). Tokens generated per second, mean of six
answers:

| Model | Vulkan, without → with | ROCm, without → with | Tokens accepted |
|---|---:|---:|---:|
| Qwen3.8 27B | 28.7 → 62.0 | 28.4 → 57.1 | 57% |
| Qwen3.8 27B Turbo | 30.4 → 59.1 | 30.3 → 54.4 | 71 to 73% |
| Qwen3.6 27B | 31.3 → 73.5 | 30.8 → 67.5 | 73 to 74% |
| Qwen4 | 103.0 → 127.1 | 64.5 → 106.6 | 46% |
| Qwen4 uncensored | 106.9 → 129.1 | 73.2 → 115.7 | 45 to 47% |
| Mistral 5 Nano IQ3, expert cache | — | 56.8 → 62.5 | 38% |
| Mistral 5 Nano IQ3, no cache | 50.8 → 44.5 | 54.7 → 49.2 | 36% |
| Mistral 5 Nano Q4, expert cache | — | 50.7 → 61.1 | 38% |
| Mistral 5 Nano Q4, no cache | — | 41.7 → 41.7 | 38% |

- **Turn it on for the 27B models and Qwen4.** Vulkan stays ahead of ROCm with MTP, but the gap on Qwen4 falls to 12 to 19%.
- **Compared with the Arc Pro B70, also with MTP and its best backend**: 33% faster on both versions of Qwen4 (127 and 129 tok/s against 96 and
  97), within 5% on the 27B models ([every card and every backend](mtp.md)).
- **On Mistral 5 Nano, only with the expert cache**: +10% in IQ3, +21% in Q4.
- **Processing a long prompt gets slower**: 2 to 4% on the 27B models, 4 to 16% on Qwen4, 17 to 26% on Mistral with ROCm.
- **The gain depends on the text**: on Qwen4 with Vulkan, 24 to 33% on code or a calculation, 6 to 14% on an explanation in French.
- The processor threads are kept awake in all the measurements with MTP. Without MTP, Qwen4 and the 27B models use the default setting: they
  fit entirely on the card and do not depend on it. For Qwen3.6 27B, the file with the MTP layer is not the one measured without MTP, with
  the same quantization.
- The processor governor was `performance` for the measurements without MTP and `powersave` for those with it. Three configurations repeated
  with `performance` give the same speeds within 1%.

## Repeats: are the figures stable?

The common protocol ran four more times in full, and a fifth time by half: 610 tests, no failure. Difference between each test and the first
pass, in the worst case:

| | Median difference | Largest difference |
|---|---:|---:|
| Generation | 1.0% | 4.5% |
| Prompt processing | 0.8% | 17.8% |

- **The conclusions of the protocol hold.** With the median of all the passes, the R9700 generates 5 to 32% faster than the B70, instead of 4
  to 31%. The lead of Vulkan over ROCm on the 20 to 35B MoE models is 18 to 37%, instead of 20 to 43%.
- **The 512-token prompt is the least reliable test.** On the fast models, it lasts less than 0.2 seconds: a single pass can be off by 18%.
- **With ROCm, every generation is 0.7 to 4.4% faster than in the first pass.** The machine was restarted in between; the cause is not known.
  These passes then differ very little from one another: 0.2% in median.
- **To remember**: between two cards or two backends, a difference of less than 5% in generation proves nothing.

## Limits

- Outside the common protocol, a single run per test; each `llama-bench` value is the mean of three measurements.
- Mistral Q4 with the expert cache does not start with Vulkan (the context cannot be created), as on the B70.
- At 6:17 a.m., the display of the AMD driver froze and the memory clock no longer rose normally. No published measurement dates from that
  period; the machine was restarted before going on.
- Power comes from the sensors of the card and of the processor, not from a measurement at the wall.

Raw measurements: `protocol/results/radeon-ai-pro-r9700/extended/`. The `server-offload` folder holds the settings tried to find the cause,
`server-spin` the measurements repeated with the threads kept awake, `server-mtp` the measurements with MTP.
