# Without and with MTP: every card, every backend, December 24 to 26, 2026

`llama-server` (llama.cpp b13665), the same machine and the same files for every card. MTP: `--spec-type draft-mtp --spec-draft-n-max 3`. In
each cell, the speed without MTP, then with it, for the setting that generates fastest with that backend.

## Tokens generated per second

Mean of six answers.

| Card, backend | Qwen3.8 27B | Qwen3.8 27B Turbo | Qwen3.6 27B | Qwen4 | Qwen4 uncensored | Mistral IQ3 | Mistral Q4 |
|---|---:|---:|---:|---:|---:|---:|---:|
| RTX 4090, CUDA | 45.6 → 102.3 | 48.7 → 92.8 | 49.2 → 113.7 | 133.0 → 172.0 | 146.7 → 184.2 | 88.7 → 76.5 | 81.7 → 73.6 |
| Two RTX 5060 Ti, CUDA | 39.3 → 88.3 | 23.0 → 45.1 | — → 98.6 | 94.1 → 106.9 | 121.1 → 148.8 | 60.0 → 58.3 | 54.6 → 53.8 |
| R9700, Vulkan | 28.7 → 62.0 | 30.4 → 59.1 | 31.3 → 73.5 | 103.0 → 127.1 | 106.9 → 129.1 | 50.8 → 44.5 | 36.9 → 38.6 |
| R9700, ROCm | 28.4 → 57.1 | 30.3 → 54.4 | 30.8 → 67.5 | 64.5 → 106.6 | 73.2 → 115.7 | 56.8 → 62.5 | 50.7 → 61.1 |
| B70, SYCL | 27.4 → 63.1 | 28.7 → 57.3 | 28.7 → 70.1 | 82.7 → 95.7 | 70.3 → 97.3 | 55.9 → 52.4 | 44.7 → 43.6 |
| B70, Vulkan | 24.3 → 50.6 | 25.2 → 46.1 | 24.9 → 53.2 | 50.3 → 82.2 | 73.9 → 87.4 | 40.0 → 37.5 | 29.2 → 33.7 |

## Prompt tokens per second

A prompt of about 11,000 tokens, with the same settings.

| Card, backend | Qwen3.8 27B | Qwen3.8 27B Turbo | Qwen3.6 27B | Qwen4 | Qwen4 uncensored | Mistral IQ3 | Mistral Q4 |
|---|---:|---:|---:|---:|---:|---:|---:|
| RTX 4090, CUDA | 3,354 → 3,211 | 3,270 → 3,141 | 3,286 → 3,162 | 6,344 → 4,348 | 6,559 → 5,668 | 2,535 → 2,310 | 2,188 → 2,101 |
| Two RTX 5060 Ti, CUDA | 1,607 → 1,524 | 1,821 → 1,415 | — → 1,481 | 4,772 → 3,313 | 3,843 → 3,418 | 1,231 → 1,148 | 1,174 → 1,107 |
| R9700, Vulkan | 1,093 → 1,054 | 1,063 → 1,026 | 1,056 → 1,020 | 3,566 → 3,013 | 3,512 → 3,053 | 847 → 934 | 893 → 783 |
| R9700, ROCm | 1,284 → 1,261 | 1,119 → 1,094 | 1,146 → 1,128 | 4,009 → 3,831 | 3,776 → 3,508 | 1,761 → 1,463 | 1,925 → 1,530 |
| B70, SYCL | 1,049 → 1,125 | 1,151 → 1,140 | 1,080 → 1,129 | 2,786 → 2,653 | 2,830 → 2,687 | 1,001 → 982 | 810 → 746 |
| B70, Vulkan | 484 → 452 | 613 → 576 | 470 → 442 | 1,376 → 1,191 | 1,157 → 1,030 | 624 → 558 | 519 → 468 |

## Settings

| Card, backend | 27B models | Qwen4 | Mistral 5 Nano |
|---|---|---|---|
| RTX 4090, CUDA | default | expert cache | expert cache |
| Two RTX 5060 Ti, CUDA | `tensor` (Turbo: `layer`) | `layer` (uncensored: `tensor`) | expert cache, `layer` |
| R9700, Vulkan | default | default | threads kept awake |
| R9700, ROCm | default | default | expert cache |
| B70, SYCL | default | default | default |
| B70, Vulkan | default | default | threads kept awake |

Context of 65,536 tokens for the 27B models and 131,072 for the others, except uncensored Qwen4 on the two RTX 5060 Ti with MTP: 65,536.

## Conclusions

- **R9700 or B70? With MTP, it depends on the model.** On the three dense 27B models, the two are within 5%, each with its best backend. On
  Qwen4, the R9700 generates 33% faster than the B70: 127 and 129 tok/s against 96 and 97.
- **On Mistral 5 Nano, MTP widens the gap**: with each card at its best, the R9700 leads by 12% in IQ3 and 37% in Q4. MTP speeds it up with the
  expert cache, whereas it slows the B70 down.
- **The best backend for generation is not always the best one for prompts.** On Qwen4 with MTP, the R9700 generates 12 to 19% faster with
  Vulkan, but processes long prompts 15 to 27% faster with ROCm. On the B70, SYCL leads on both.
- **MTP slows long prompts down**, by 5 to 31% on Qwen4 and 2 to 21% on Mistral with the fastest setting of each card, by 5% at most on
  Qwen3.8 and Qwen3.6 27B. With SYCL, the B70 even gains 5 to 7% on these two models.
- **With several requests at once, MTP can cost speed**: on Qwen4 with the RTX 4090, it helps one or two users, then costs 17% of the total with four
  requests and 53% with eight. On the R9700, it brings 4% with four, then costs 4% with eight with Vulkan and brings 7% with ROCm.
  [Detail](server-tests.md#from-1-to-8-requests-at-once).
- **Qwen3.8 27B Heretic**, not measured with MTP on the B70: 52.7 → 116.1 tok/s on the RTX 4090, 45.1 → 101.9 on the two RTX 5060 Ti, 32.9 → 73.3 on
  the R9700 with Vulkan and 32.5 → 65.8 with ROCm. [Same conditions for the three](server-tests.md#three-configurations-in-the-same-conditions).

## Limits

- On the NVIDIA cards, `llama-server` was only measured with CUDA. The [common protocol](protocol.md) also measures Vulkan on them, without MTP.
- On the two RTX 5060 Ti, standard Qwen4, Mistral and Turbo were not measured in `tensor` mode, nor Qwen3.6 27B in this mode without MTP.
- RAM ran at 6,000 MT/s for the RTX 4090 and at 5,600 for the others: possibly a small advantage on Qwen4 and Mistral. The R9700 also ran at
  6,000 with MTP on Heretic, which fits on the card, and on Mistral Q4 with Vulkan, which does not: the gain of 4% shown there proves nothing.
- For Qwen3.6 27B, the file with the MTP layer is not the one measured without MTP, with the same quantization.
- Every setting tried, card by card: [RTX 4090](rtx-4090.md), [RTX 5060 Ti](rtx-5060-ti.md), [R9700](radeon-r9700.md), [B70](arc-pro-b70.md).

Raw measurements: `protocol/results/*/extended/server-*/`.
