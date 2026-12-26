# Arc Pro B70: backends, MTP, threads, concurrent requests, power and context, December 24 and 25, 2026

ASUS 32 GB card (subsystem `1043:8020`), factory limit of 312 W, same machine and same files as the [common protocol](protocol.md). llama.cpp
b13704, except `llama-server`, in b13665. Same program as for [the R9700](radeon-r9700.md): `protocol/extended.py --stages`. The other models
measured with `llama-server` are in [a separate report](arc-pro-b70-others.md).

## Conclusions

- **SYCL rather than Vulkan**, for one user as for several. Exceptions: gpt-oss 20B with 32 requests at once, Qwen3.6 35B from 32,768 tokens in
  context upwards, and uncensored Qwen4 without MTP.
- **MTP is worth turning on for the 27B models and Qwen4**, not for Mistral 5 Nano.
- **No expert cache with SYCL**: it costs Mistral 5 Nano 13% of generation in IQ3 and 30% in Q4.
- **Mistral with Vulkan needs its threads kept awake**: it then generates 56 to 73% faster. SYCL stays ahead.
- **A limit of 218 W instead of 312 W** costs 5% of generation at most with SYCL, but up to 15% of prompt processing. It only saves energy on
  the models that drew more than that.
- **Long context.** With 65,536 tokens in context, generation loses 32 to 55% with SYCL, against 17 to 36% on the R9700.

## Qwen4 and Mistral 5 Nano: SYCL or Vulkan

`llama-server` with its default settings, context of 131,072 tokens, December 24. Speeds in tok/s.

| Configuration | Generation | Long prompt | Card memory (MiB) |
|---|---:|---:|---:|
| Qwen4 uncensored, Vulkan | 73.9 | 1,157 | 24,388 |
| Qwen4 uncensored, SYCL | 70.3 | 2,830 | 25,270 |
| Qwen4, Vulkan | 50.3 | 1,376 | 25,545 |
| Qwen4, SYCL | 82.7 | 2,786 | 26,320 |
| Mistral 5 Nano IQ3, Vulkan | 23.1 | 582 | 28,425 |
| Mistral 5 Nano IQ3, Vulkan, expert cache | 38.1 | 539 | 29,158 |
| Mistral 5 Nano IQ3, SYCL | 55.9 | 1,001 | 31,643 |
| Mistral 5 Nano IQ3, SYCL, expert cache | 48.7 | 834 | 31,681 |
| Mistral 5 Nano Q4, Vulkan | 18.7 | 493 | 28,476 |
| Mistral 5 Nano Q4, Vulkan, expert cache | failed | — | — |
| Mistral 5 Nano Q4, SYCL | 44.7 | 810 | 31,247 |
| Mistral 5 Nano Q4, SYCL, expert cache | 31.4 | 574 | 31,672 |

- SYCL processes the long prompt 1.6 to 2.5 times faster than Vulkan and generates 1.6 to 2.4 times faster on three of the four models. On
  uncensored Qwen4, Vulkan generates 5% faster.
- Mistral with Vulkan is underestimated in this table: see the threads kept awake, below.
- Mistral Q4 with the expert cache does not start with Vulkan: the context cannot be created, twice out of two attempts.

## MTP

`--spec-type draft-mtp --spec-draft-n-max 3`, context of 131,072 tokens (65,536 for the 27B models). Tokens generated per second, mean of six
answers:

| Model | SYCL, without → with | Vulkan, without → with | Tokens accepted |
|---|---:|---:|---:|
| Qwen3.8 27B | 27.4 → 63.1 | 24.3 → 50.6 | 60 to 63% |
| Qwen3.8 27B Turbo | 28.7 → 57.3 | 25.2 → 46.1 | 72% |
| Qwen3.6 27B | 28.7 → 70.1 | 24.9 → 53.2 | 72 to 73% |
| Qwen4 | 82.7 → 95.7 | 50.3 → 82.2 | 45% |
| Qwen4 uncensored | 70.3 → 97.3 | 73.9 → 87.4 | 46% |
| Mistral 5 Nano IQ3, no cache | 55.9 → 52.4 | 40.0 → 37.5 | 37% |
| Mistral 5 Nano IQ3, expert cache | 48.7 → 41.1 | 39.3 → 37.3 | 35% |
| Mistral 5 Nano Q4, no cache | 44.7 → 43.6 | 29.2 → 33.7 | 36 to 38% |
| Mistral 5 Nano Q4, expert cache | 31.4 → 27.4 | failed | 39% |

- Compared with the R9700, also with MTP and its best backend: within 5% on the 27B models, but 25% slower on both versions of Qwen4 (96 and
  97 tok/s against 127 and 129). See [every card and every backend](mtp.md).
- On Mistral, MTP only pays off in one case, Q4 with Vulkan (+15%). On the R9700, it is useful with the expert cache; here, it is not.
- Processing a long prompt loses 6 to 13% with Vulkan. With SYCL, it varies from −10 to +7%.
- The measurements without MTP date from December 24, except Mistral with Vulkan, repeated on the 25th with the threads kept awake.

## Mistral with Vulkan: threads kept awake

| llama-server, context of 131,072 tokens | Default | `OMP_WAIT_POLICY=active` |
|---|---:|---:|
| Mistral 5 Nano IQ3 | 23.1 | 40.0 |
| Mistral 5 Nano Q4 | 18.7 | 29.2 |
| Mistral 5 Nano IQ3, expert cache | 38.1 | 39.3 |
| Qwen4, fits on the card | 50.3 | 50.6 |

`GOMP_SPINCOUNT=3000000` gives 38.3 tok/s in IQ3. SYCL is not concerned: built with Intel's OpenMP, which llama.cpp sets up itself, it
generates 55.9 tok/s in IQ3 and 44.7 in Q4 without changing anything.

## Several requests at once

Tokens generated per second in total; each request reads 512 tokens and writes 128.

| Model | SYCL, 1 → 8 → 32 | Vulkan, 1 → 8 → 32 |
|---|---:|---:|
| gpt-oss 20B | 135 → 285 → 448 | 104 → 184 → 635 |
| Gemma 4 26B-A4B | 98 → 348 → 710 | 81 → 272 → 366 |
| Qwen3.6 35B-A3B | 110 → 350 → 495 | 99 → 312 → 398 |
| Qwen3.5 9B | 92 → 525 → 1,056 | 75 → 277 → 394 |
| Qwen3.8 27B | 28 → 167 → 357 | 24 → 98 → 177 |

With Vulkan, throughput drops on all five models between 8 and 16 requests, then rises again at 32. The cause is not known.

## Power limit

With SYCL, from 312 to 218 W:

| Model | Generation | Power while generating | Prompt processing |
|---|---:|---:|---:|
| gpt-oss 20B | −4.7% | 255 → 217 W | −5.8% |
| Gemma 4 26B-A4B | −0.7% | 220 → 217 W | −1.9% |
| Qwen3.6 35B-A3B | +0.1% | 215 → 215 W | −5.0% |
| Qwen3.8 27B | −1.8% | 268 → 218 W | −15.0% |

## Long context

Tokens generated per second, by number of tokens already in context:

| Model, SYCL | 0 | 8,192 | 32,768 | 65,536 |
|---|---:|---:|---:|---:|
| gpt-oss 20B | 136.8 | 123.8 | 96.8 | 77.3 |
| Gemma 4 26B-A4B | 99.1 | 86.0 | 73.1 | 61.0 |
| Qwen3.6 35B-A3B | 111.6 | 96.6 | 69.3 | 50.6 |
| Qwen3.5 9B | 92.4 | 84.2 | 66.4 | 51.9 |
| Qwen3.8 27B | 27.7 | 26.1 | 22.3 | 18.7 |

With Vulkan, Qwen3.6 35B overtakes SYCL from 32,768 tokens upwards: 71.7 then 56.8 tok/s. Prompt processing suffers more than generation: at
65,536 tokens, it is 2.3 to 8 times slower with SYCL than with an empty context.

## Slow prompt processing with Vulkan: cause not found

Between llama.cpp b13665 and b13704, prompt processing with Vulkan lost up to nearly two thirds of its speed on this card. Turning off the
matrix extension (`GGML_VK_DISABLE_COOPMAT=1`), the integer dot product (`GGML_VK_DISABLE_INTEGER_DOT_PRODUCT=1`) or both has not been shown
to restore it. Without the integer dot product, gpt-oss 20B processes 3,640 tok/s instead of 2,761, but another measurement with nothing
turned off gives 3,330: the difference is not conclusive.

## Limits

- A single run per test; each `llama-bench` value is the mean of three measurements. The protocol was not repeated on this card.
- **Prompt processing with Vulkan varies a lot from one run to the next**: from 321 to 420 tok/s for Qwen3.8 27B, with identical settings. Do
  not compare these values when they are less than 30% apart.
- Not measured: endurance, quantizations, batch size, and Qwen3.8 27B with Vulkan beyond 32,768 tokens.
- Mistral Q4 with SYCL, the expert cache and MTP was measured twice, 26.0 then 27.4 tok/s, because of a failed memory allocation reported by
  the kernel during the first loading.
- Vulkan depends on the driver: Mesa 26.1.6 here, which is not the most recent one.

Raw measurements: `protocol/results/arc-b70/extended/`. The `server-moe` and `server-others` folders hold the measurements of December 24.
