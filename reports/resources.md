# Long context, concurrent requests, energy and memory: every card, December 24 to 26, 2026

The same machine and the same files for every card. The [interactive page](https://togorot42.github.io/bench-llm-local/site/) shows the same
measurements, card by card or model by model.

## Long context

Tokens generated per second, with a context already filled: the tokens are processed before each measurement (`llama-bench -d`, llama.cpp b13704).
Three measurements of 64 tokens; at 16K, three measurements of 128 tokens, from the [common protocol](protocol.md).

| Model | Card, backend | empty | 4K | 8K | 16K | 32K | 64K |
|---|---|---:|---:|---:|---:|---:|---:|
| gpt-oss 20B | RTX 4090, CUDA | 279.2 | 261.1 | 251.5 | 241.6 | 217.5 | 182.4 |
| gpt-oss 20B | R9700, Vulkan | 178.1 | 175.8 | 170.3 | 161.0 | 145.1 | 121.3 |
| gpt-oss 20B | R9700, ROCm | 149.1 | 143.2 | 136.2 | 133.2 | 119.3 | 95.4 |
| gpt-oss 20B | B70, SYCL | 136.8 | 129.4 | 123.8 | 114.2 | 96.8 | 77.3 |
| gpt-oss 20B | B70, Vulkan | 106.0 | 100.5 | 95.0 | 87.0 | 75.8 | 59.6 |
| Qwen3.6 35B-A3B | RTX 4090, CUDA | 217.1 | 212.2 | 207.7 | 200.3 | 186.3 | out of memory |
| Qwen3.6 35B-A3B | R9700, Vulkan | 134.4 | 136.0 | 133.4 | 129.4 | 119.4 | 105.9 |
| Qwen3.6 35B-A3B | R9700, ROCm | 99.8 | 98.9 | 97.6 | 95.6 | 90.2 | 82.1 |
| Qwen3.6 35B-A3B | B70, SYCL | 111.6 | 103.3 | 96.6 | 85.3 | 69.3 | 50.6 |
| Qwen3.6 35B-A3B | B70, Vulkan | 97.4 | 92.8 | 90.2 | 83.9 | 71.7 | 56.8 |
| Gemma 4 26B-A4B | RTX 4090, CUDA | 183.7 | 169.0 | 164.4 | 162.9 | 150.8 | 136.0 |
| Gemma 4 26B-A4B | R9700, Vulkan | 118.6 | 113.5 | 110.5 | 108.5 | 101.9 | 91.5 |
| Gemma 4 26B-A4B | R9700, ROCm | 94.3 | 87.2 | 85.2 | 85.5 | 78.2 | 72.8 |
| Gemma 4 26B-A4B | B70, SYCL | 99.1 | 88.5 | 86.0 | 82.1 | 73.1 | 61.0 |
| Gemma 4 26B-A4B | B70, Vulkan | 90.2 | 73.9 | 73.0 | 70.8 | 59.8 | 48.7 |
| Qwen3.5 9B | RTX 4090, CUDA | 157.5 | 154.4 | 150.8 | 144.5 | 133.6 | 115.8 |
| Qwen3.5 9B | R9700, Vulkan | 93.2 | 92.4 | 90.6 | 87.1 | 80.7 | 70.8 |
| Qwen3.5 9B | R9700, ROCm | 96.2 | 92.7 | 92.6 | 89.4 | 82.7 | 72.6 |
| Qwen3.5 9B | B70, SYCL | 92.4 | 88.0 | 84.2 | 77.4 | 66.4 | 51.9 |
| Qwen3.5 9B | B70, Vulkan | 76.2 | 73.2 | 70.9 | 64.7 | 57.9 | 45.1 |
| Qwen3.8 27B | RTX 4090, CUDA | 46.2 | 45.5 | 45.0 | 43.8 | 41.7 | out of memory |
| Qwen3.8 27B | R9700, Vulkan | 29.1 | 28.8 | 28.5 | 27.8 | 26.4 | 24.2 |
| Qwen3.8 27B | R9700, ROCm | 28.8 | 28.3 | 27.9 | 27.1 | 25.5 | 22.9 |
| Qwen3.8 27B | B70, SYCL | 27.7 | 26.8 | 26.1 | 24.7 | 22.3 | 18.7 |
| Qwen3.8 27B | B70, Vulkan | 24.7 | 24.1 | 23.3 | 22.3 | 20.3 | — |

Prompt tokens per second, for 2,048 more tokens:

| Model | Card, backend | empty | 4K | 8K | 32K | 64K |
|---|---|---:|---:|---:|---:|---:|
| gpt-oss 20B | RTX 4090, CUDA | 17,253 | 15,689 | 14,481 | 10,051 | 7,054 |
| gpt-oss 20B | R9700, Vulkan | 7,195 | 6,534 | 6,001 | 3,866 | 2,336 |
| gpt-oss 20B | R9700, ROCm | 7,504 | 6,634 | 5,917 | 3,520 | 2,285 |
| gpt-oss 20B | B70, SYCL | 4,107 | 2,955 | 2,313 | 913 | 511 |
| gpt-oss 20B | B70, Vulkan | 3,440 | 2,462 | 2,626 | 1,293 | 829 |
| Qwen3.6 35B-A3B | RTX 4090, CUDA | 16,907 | 15,719 | 14,821 | 10,778 | out of memory |
| Qwen3.6 35B-A3B | R9700, Vulkan | 5,680 | 5,339 | 4,941 | 3,816 | 2,660 |
| Qwen3.6 35B-A3B | R9700, ROCm | 6,067 | 5,752 | 5,371 | 3,686 | 2,514 |
| Qwen3.6 35B-A3B | B70, SYCL | 4,358 | 4,205 | 4,019 | 3,105 | 1,309 |
| Qwen3.6 35B-A3B | B70, Vulkan | 2,544 | 1,824 | 1,785 | 854 | 529 |
| Gemma 4 26B-A4B | RTX 4090, CUDA | 14,417 | 12,662 | 11,767 | 8,241 | 5,840 |
| Gemma 4 26B-A4B | R9700, Vulkan | 5,587 | 4,981 | 4,567 | 3,012 | 2,031 |
| Gemma 4 26B-A4B | R9700, ROCm | 5,900 | 4,405 | 3,621 | 1,728 | 1,054 |
| Gemma 4 26B-A4B | B70, SYCL | 3,452 | 3,256 | 3,159 | 2,672 | 1,513 |
| Gemma 4 26B-A4B | B70, Vulkan | 2,140 | 1,660 | 1,469 | 878 | 560 |
| Qwen3.5 9B | RTX 4090, CUDA | 12,147 | 11,619 | 11,190 | 9,079 | 7,231 |
| Qwen3.5 9B | R9700, Vulkan | 3,926 | 3,746 | 3,654 | 2,941 | 2,310 |
| Qwen3.5 9B | R9700, ROCm | 3,996 | 3,850 | 3,695 | 2,964 | 2,326 |
| Qwen3.5 9B | B70, SYCL | 4,874 | 4,730 | 4,488 | 3,506 | 1,590 |
| Qwen3.5 9B | B70, Vulkan | 1,441 | 985 | 1,204 | 811 | 474 |
| Qwen3.8 27B | RTX 4090, CUDA | 3,765 | 3,609 | 3,467 | 2,769 | out of memory |
| Qwen3.8 27B | R9700, Vulkan | 1,244 | 1,208 | 1,167 | 958 | 786 |
| Qwen3.8 27B | R9700, ROCm | 1,377 | 1,316 | 1,266 | 983 | 774 |
| Qwen3.8 27B | B70, SYCL | 1,561 | 1,501 | 1,446 | 1,155 | 544 |
| Qwen3.8 27B | B70, Vulkan | 429 | 306 | 288 | — | — |

- With 64K tokens, generation loses 17 to 32% on the R9700 with Vulkan, 18 to 36% with ROCm, 26 to 35% on the RTX 4090 and 32 to 55% on the B70
  with SYCL. The R9700 is then 30 to 86% faster than the B70, each card with its best backend, against 4 to 30% with an empty context.
- Prompt processing loses more: with 64K tokens, 40 to 59% on the RTX 4090, 37 to 68% on the R9700 with Vulkan, 56 to 88% on the B70 with SYCL.
- The RTX 4090 runs out of memory at 64K on Qwen3.6 35B-A3B and Qwen3.8 27B: `llama-bench` ran without quantizing the cache. With a q8_0 cache,
  Qwen3.8 27B runs with 65,536 tokens in `llama-server`.
- The other models and the two RTX 5060 Ti stop at 16K: see the [common protocol](protocol.md).
- Qwen4 on the RTX 4090 and the R9700, up to 120K tokens through `llama-server`: [Qwen4 under load](server-tests.md#long-context-up-to-120k-tokens).

## From 1 to 32 requests at once

Tokens generated per second in total. Each request reads 512 tokens and writes 128 (`llama-batched-bench`, llama.cpp b13704).

| Model | Card, backend | 1 | 2 | 4 | 8 | 16 | 32 |
|---|---|---:|---:|---:|---:|---:|---:|
| gpt-oss 20B | RTX 4090, CUDA | 275 | 438 | 668 | 958 | 1,288 | 2,308 |
| gpt-oss 20B | Two RTX 5060 Ti, CUDA | 135 | 229 | 330 | 402 | 821 | 1,139 |
| gpt-oss 20B | R9700, Vulkan | 181 | 274 | 380 | 466 | 543 | 1,184 |
| gpt-oss 20B | R9700, ROCm | 147 | 250 | 382 | 576 | 952 | 1,400 |
| gpt-oss 20B | B70, SYCL | 135 | 179 | 243 | 285 | 363 | 448 |
| gpt-oss 20B | B70, Vulkan | 104 | 139 | 168 | 184 | 142 | 635 |
| Qwen3.6 35B-A3B | RTX 4090, CUDA | 218 | 372 | 599 | 861 | 1,198 | 1,673 |
| Qwen3.6 35B-A3B | Two RTX 5060 Ti, CUDA | 125 | 216 | 337 | 484 | 646 | 809 |
| Qwen3.6 35B-A3B | R9700, Vulkan | 139 | 226 | 355 | 462 | 599 | 666 |
| Qwen3.6 35B-A3B | R9700, ROCm | 101 | 179 | 307 | 426 | 611 | 911 |
| Qwen3.6 35B-A3B | B70, SYCL | 110 | 161 | 251 | 350 | 392 | 495 |
| Qwen3.6 35B-A3B | B70, Vulkan | 99 | 162 | 242 | 312 | 252 | 398 |
| Gemma 4 26B-A4B | RTX 4090, CUDA | 180 | 305 | 484 | 785 | 1,076 | 1,561 |
| Gemma 4 26B-A4B | Two RTX 5060 Ti, CUDA | 98 | 169 | 271 | 387 | 575 | 792 |
| Gemma 4 26B-A4B | R9700, Vulkan | 119 | 198 | 314 | 438 | 583 | 684 |
| Gemma 4 26B-A4B | R9700, ROCm | 92 | 170 | 279 | 420 | 657 | 918 |
| Gemma 4 26B-A4B | B70, SYCL | 98 | 160 | 249 | 348 | 499 | 710 |
| Gemma 4 26B-A4B | B70, Vulkan | 81 | 136 | 207 | 272 | 189 | 366 |
| Qwen3.5 9B | RTX 4090, CUDA | 157 | 292 | 526 | 934 | 1,495 | 2,147 |
| Qwen3.5 9B | Two RTX 5060 Ti, CUDA | 76 | 147 | 276 | 505 | 811 | 1,040 |
| Qwen3.5 9B | R9700, Vulkan | 94 | 177 | 313 | 440 | 594 | 836 |
| Qwen3.5 9B | R9700, ROCm | 96 | 160 | 275 | 512 | 845 | 1,095 |
| Qwen3.5 9B | B70, SYCL | 92 | 171 | 311 | 525 | 807 | 1,056 |
| Qwen3.5 9B | B70, Vulkan | 75 | 141 | 227 | 277 | 189 | 394 |
| Qwen3.8 27B | RTX 4090, CUDA | 46 | 88 | 166 | 296 | 490 | out of memory |
| Qwen3.8 27B | Two RTX 5060 Ti, CUDA | 22 | 42 | 81 | 148 | 248 | 356 |
| Qwen3.8 27B | R9700, Vulkan | 29 | 55 | 100 | 155 | 217 | 290 |
| Qwen3.8 27B | R9700, ROCm | 29 | 52 | 92 | 161 | 291 | 427 |
| Qwen3.8 27B | B70, SYCL | 28 | 52 | 96 | 167 | 264 | 357 |
| Qwen3.8 27B | B70, Vulkan | 24 | 46 | 79 | 98 | 69 | 177 |

- With 32 requests, the RTX 4090 produces 1.6 to 2 times more tokens than the R9700. It runs out of memory on Qwen3.8 27B.
- With 32 requests, the R9700 produces 4 to 121% more tokens than the B70, each card with its best backend.
- On the R9700, ROCm takes the lead between 8 and 16 requests; with 32, it produces 18 to 47% more tokens than Vulkan.
- On the B70 with Vulkan, throughput drops between 8 and 16 requests, then rises again at 32. The cause is not known.
- The two RTX 5060 Ti share the layers (`layer`). [One copy of the model per card](rtx-5060-ti.md) gives more with many requests.
- Qwen4 on the RTX 4090 and the R9700, from 1 to 8 requests, without and with MTP: [Qwen4 under load](server-tests.md#from-1-to-8-requests-at-once).

## Energy

`llama-server` (llama.cpp b13665), with the setting that generates fastest for each backend. In each cell, the value without MTP, then with it
when both were measured. Tokens generated per joule, card and processor together:

| Model | RTX 4090, CUDA | Two RTX 5060 Ti, CUDA | R9700, Vulkan | R9700, ROCm | B70, SYCL | B70, Vulkan |
|---|---:|---:|---:|---:|---:|---:|
| Gemma 4 E4B Q4_K_M | 0.57 | 0.46 | 0.36 | 0.29 | 0.41 | 0.37 |
| Qwen3.5 9B Q4_K_M | 0.39 | 0.31 | 0.26 | 0.27 | 0.27 | 0.26 |
| gpt-oss 20B MXFP4 | 0.70 | 0.67 | 0.48 | 0.40 | 0.44 | 0.42 |
| Devstral Small 2 24B UD-Q4_K_XL | 0.14 | 0.11 | 0.11 | 0.11 | 0.10 | 0.10 |
| Qwen3.8 27B Heretic Q4_K_M | 0.13 → 0.32 | 0.12 → 0.32 | 0.10 → 0.22 | 0.09 → 0.19 | 0.09 | 0.09 |
| Gemma 4 26B-A4B UD-Q4_K_M | 0.53 | 0.44 | 0.32 | 0.26 | 0.36 | 0.35 |
| Qwen3.6 27B UD-Q4_K_XL | 0.12 → 0.30 | — → 0.31 | 0.09 → 0.22 | 0.09 → 0.20 | 0.08 → 0.24 | 0.08 → 0.16 |
| Qwen3.5 27B Q4_K_M | 0.12 | — | 0.09 | 0.09 | 0.08 | 0.08 |
| Qwen3.8 27B Turbo Q4_K_M | 0.12 → 0.26 | 0.09 → 0.21 | 0.09 → 0.17 | 0.09 → 0.16 | 0.09 → 0.20 | 0.09 → 0.15 |
| Qwen3.8 27B Q4_K_M | 0.12 → 0.26 | 0.11 → 0.27 | 0.08 → 0.18 | 0.08 → 0.16 | 0.09 → 0.23 | 0.09 → 0.15 |
| Qwen2.5 Coder 32B Q4_K_M | 0.11 | — | 0.08 | 0.08 | 0.08 | 0.07 |
| Qwen4 35B-A3B UD-Q4_K_M | 0.49 → 0.59 | 0.47 → 0.40 | 0.30 → 0.39 | 0.22 → 0.31 | — → 0.37 | — → 0.34 |
| Qwen4 35B-A3B uncensored Q4_K_M | 0.56 → 0.65 | 0.46 → 0.54 | 0.35 → 0.45 | 0.23 → 0.35 | — → 0.38 | — → 0.36 |
| Mistral 5 Nano 95B-A7B UD-IQ3_XXS | 0.33 → 0.30 | 0.28 → 0.29 | 0.22 → 0.18 | 0.18 → 0.18 | — → 0.14 | 0.14 → 0.13 |
| Mistral 5 Nano 95B-A7B UD-Q4_K_XL | 0.30 → 0.26 | 0.27 → 0.25 | 0.16 → 0.17 | 0.16 → 0.18 | — → 0.13 | 0.12 → 0.13 |

Power of the card, in watts:

| Model | RTX 4090, CUDA | Two RTX 5060 Ti, CUDA | R9700, Vulkan | R9700, ROCm | B70, SYCL | B70, Vulkan |
|---|---:|---:|---:|---:|---:|---:|
| Gemma 4 E4B Q4_K_M | 266 | 160 | 289 | 297 | 210 | 192 |
| Qwen3.5 9B Q4_K_M | 336 | 188 | 297 | 297 | 287 | 245 |
| gpt-oss 20B MXFP4 | 317 | 252 | 300 | 295 | 242 | 199 |
| Devstral Small 2 24B UD-Q4_K_XL | 354 | 189 | 300 | 300 | 298 | 262 |
| Qwen3.8 27B Heretic Q4_K_M | 356 → 309 | 306 → 260 | 300 → 295 | 299 → 298 | 286 | 267 |
| Gemma 4 26B-A4B UD-Q4_K_M | 262 | 159 | 298 | 295 | 212 | 183 |
| Qwen3.6 27B UD-Q4_K_XL | 351 → 318 | — → 257 | 299 → 292 | 297 → 298 | 289 → 232 | 261 → 277 |
| Qwen3.5 27B Q4_K_M | 346 | — | 300 | 298 | 295 | 265 |
| Qwen3.8 27B Turbo Q4_K_M | 351 → 306 | 185 → 158 | 296 → 296 | 300 → 294 | 275 → 227 | 259 → 266 |
| Qwen3.8 27B Q4_K_M | 338 → 336 | 291 → 272 | 296 → 294 | 299 → 299 | 267 → 217 | 248 → 292 |
| Qwen2.5 Coder 32B Q4_K_M | 359 | — | 297 | 300 | 290 | 272 |
| Qwen4 35B-A3B UD-Q4_K_M | 214 → 234 | 146 → 155 | 286 → 275 | 238 → 295 | — → 205 | — → 191 |
| Qwen4 35B-A3B uncensored Q4_K_M | 205 → 227 | 205 → 218 | 252 → 239 | 264 → 285 | — → 202 | — → 191 |
| Mistral 5 Nano 95B-A7B UD-IQ3_XXS | 216 → 196 | 152 → 142 | 103 → 105 | 258 → 286 | — → 183 | 152 → 143 |
| Mistral 5 Nano 95B-A7B UD-Q4_K_XL | 213 → 214 | 143 → 149 | 94 → 92 | 247 → 278 | — → 163 | 111 → 123 |

Power of the processor, in watts:

| Model | RTX 4090, CUDA | Two RTX 5060 Ti, CUDA | R9700, Vulkan | R9700, ROCm | B70, SYCL | B70, Vulkan |
|---|---:|---:|---:|---:|---:|---:|
| Gemma 4 E4B Q4_K_M | 54 | 56 | 56 | 57 | 60 | 38 |
| Qwen3.5 9B Q4_K_M | 54 | 57 | 52 | 56 | 54 | 38 |
| gpt-oss 20B MXFP4 | 54 | 57 | 55 | 56 | 56 | 37 |
| Devstral Small 2 24B UD-Q4_K_XL | 54 | 56 | 44 | 55 | 52 | 36 |
| Qwen3.8 27B Heretic Q4_K_M | 54 → 53 | 56 → 57 | 44 → 45 | 55 → 50 | 54 | 36 |
| Gemma 4 26B-A4B UD-Q4_K_M | 54 | 56 | 56 | 56 | 53 | 38 |
| Qwen3.6 27B UD-Q4_K_XL | 54 → 55 | — → 57 | 44 → 41 | 55 → 44 | 53 → 57 | 36 → 46 |
| Qwen3.5 27B Q4_K_M | 53 | — | 44 | 55 | 53 | 36 |
| Qwen3.8 27B Turbo Q4_K_M | 54 → 54 | 56 → 56 | 44 → 51 | 56 → 56 | 53 → 58 | 36 → 38 |
| Qwen3.8 27B Q4_K_M | 54 → 53 | 56 → 57 | 44 → 49 | 55 → 56 | 52 → 58 | 35 → 37 |
| Qwen2.5 Coder 32B Q4_K_M | 53 | — | 43 | 55 | 53 | 36 |
| Qwen4 35B-A3B UD-Q4_K_M | 56 → 56 | 56 → 114 | 57 → 47 | 58 → 49 | — → 56 | — → 51 |
| Qwen4 35B-A3B uncensored Q4_K_M | 55 → 55 | 56 → 57 | 56 → 45 | 59 → 49 | — → 56 | — → 51 |
| Mistral 5 Nano 95B-A7B UD-IQ3_XXS | 57 → 57 | 63 → 60 | 131 → 138 | 62 → 54 | — → 179 | 130 → 141 |
| Mistral 5 Nano 95B-A7B UD-Q4_K_XL | 59 → 66 | 62 → 63 | 132 → 138 | 63 → 55 | — → 178 | 128 → 138 |

- The processor counts because it does part of the work when a model overflows into RAM: on Mistral 5 Nano, it draws 128 to 179 W with the B70 and
  with the R9700 in Vulkan, against 54 to 66 W with the expert cache on the other cards.
- MTP multiplies the tokens per joule by 2.1 to 2.9 on Qwen3.8 and Qwen3.6 27B, with the best backend of each card.
- On the two RTX 5060 Ti, standard Qwen4 loses 15% with MTP: part of the model no longer fits on the cards.
- The tokens per joule of the [common protocol](protocol.md) count the card only.
- Lowering the power limit: [RTX 4090](rtx-4090.md#power-limit), [R9700](radeon-r9700.md), [B70](arc-pro-b70.md).

## Memory

The same settings. Context of 131,072 tokens for Qwen4 and Mistral and of 65,536 for the others, except Gemma 4 E4B (32,768), Qwen2.5 Coder 32B
(24,576) and uncensored Qwen4 with MTP on the two RTX 5060 Ti (65,536). The cache is in q8_0.

Card memory, highest reading, in GiB:

| Model | RTX 4090, CUDA | Two RTX 5060 Ti, CUDA | R9700, Vulkan | R9700, ROCm | B70, SYCL | B70, Vulkan |
|---|---:|---:|---:|---:|---:|---:|
| Gemma 4 E4B Q4_K_M | 4.9 | 7.1 | 4.6 | 4.9 | 4.9 | 4.6 |
| Qwen3.5 9B Q4_K_M | 6.7 | 7.4 | 6.2 | 6.6 | 6.6 | 6.2 |
| gpt-oss 20B MXFP4 | 12.2 | 12.7 | 11.8 | 12.2 | 12.0 | 11.7 |
| Devstral Small 2 24B UD-Q4_K_XL | 19.3 | 20.0 | 19.0 | 19.2 | 19.7 | 18.9 |
| Qwen3.8 27B Heretic Q4_K_M | 18.8 → 19.9 | 19.2 → 20.6 | 18.3 → 19.4 | 18.7 → 19.8 | 18.8 | 18.3 |
| Gemma 4 26B-A4B UD-Q4_K_M | 17.5 | 18.3 | 16.9 | 17.4 | 17.2 | 17.0 |
| Qwen3.6 27B UD-Q4_K_XL | 20.1 → 20.7 | — → 21.6 | 19.6 → 20.2 | 20.1 → 20.7 | 20.1 → 20.9 | 19.5 → 20.1 |
| Qwen3.5 27B Q4_K_M | 18.8 | — | 18.3 | 18.8 | 18.7 | 18.3 |
| Qwen3.8 27B Turbo Q4_K_M | 20.4 → 21.2 | 21.2 → 22.4 | 20.0 → 20.7 | 20.4 → 21.1 | 20.5 → 21.4 | 19.9 → 20.7 |
| Qwen3.8 27B Q4_K_M | 20.6 → 21.6 | 21.0 → 22.4 | 20.1 → 21.2 | 20.5 → 21.6 | 20.5 → 22.0 | 20.0 → 21.1 |
| Qwen2.5 Coder 32B Q4_K_M | 21.9 | — | 21.6 | 21.8 | 22.2 | 21.5 |
| Qwen4 35B-A3B UD-Q4_K_M | 22.6 → 22.9 | 27.6 → 29.4 | 25.0 → 27.3 | 26.0 → 28.4 | 25.7 → 28.1 | 24.9 → 28.7 |
| Qwen4 35B-A3B uncensored Q4_K_M | 22.9 → 23.2 | 27.2 → 28.7 | 24.0 → 25.8 | 25.1 → 27.0 | 24.7 → 26.5 | 23.8 → 27.0 |
| Mistral 5 Nano 95B-A7B UD-IQ3_XXS | 23.3 → 22.9 | 29.2 → 25.9 | 30.2 → 30.7 | 31.5 → 31.7 | 30.9 → 31.0 | 27.2 → 27.4 |
| Mistral 5 Nano 95B-A7B UD-Q4_K_XL | 23.3 → 22.9 | 29.1 → 25.6 | 31.1 → 31.0 | 31.5 → 31.7 | 30.5 → 31.3 | 28.0 → 27.9 |

RAM taken by `llama-server`, in GiB:

| Model | RTX 4090, CUDA | Two RTX 5060 Ti, CUDA | R9700, Vulkan | R9700, ROCm | B70, SYCL | B70, Vulkan |
|---|---:|---:|---:|---:|---:|---:|
| Gemma 4 E4B Q4_K_M | 1.0 | 1.2 | 0.5 | 0.9 | 0.8 | 0.7 |
| Qwen3.5 9B Q4_K_M | 1.3 | 1.7 | 1.1 | 1.3 | 1.3 | 1.3 |
| gpt-oss 20B MXFP4 | 0.9 | 1.1 | 0.5 | 0.7 | 0.7 | 0.6 |
| Devstral Small 2 24B UD-Q4_K_XL | 1.8 | 1.1 | 0.6 | 0.7 | 0.8 | 0.8 |
| Qwen3.8 27B Heretic Q4_K_M | 2.8 → 3.3 | 3.2 → 3.8 | 2.8 → 3.2 | 2.8 → 3.2 | 2.9 | 2.9 |
| Gemma 4 26B-A4B UD-Q4_K_M | 1.5 | 1.8 | 1.2 | 1.2 | 1.9 | 1.2 |
| Qwen3.6 27B UD-Q4_K_XL | 3.0 → 3.2 | — → 4.0 | 2.7 → 3.2 | 2.8 → 3.2 | 3.0 → 3.3 | 2.8 → 3.2 |
| Qwen3.5 27B Q4_K_M | 3.0 | — | 2.8 | 2.8 | 2.8 | 3.6 |
| Qwen3.8 27B Turbo Q4_K_M | 3.1 → 3.0 | 2.9 → 3.6 | 2.9 → 3.1 | 2.5 → 2.8 | 2.6 → 3.0 | 2.6 → 2.9 |
| Qwen3.8 27B Q4_K_M | 2.8 → 3.2 | 3.2 → 3.9 | 2.7 → 3.0 | 2.7 → 3.1 | 2.8 → 3.2 | 2.9 → 3.3 |
| Qwen2.5 Coder 32B Q4_K_M | 1.0 | — | 0.8 | 0.8 | 0.9 | 1.0 |
| Qwen4 35B-A3B UD-Q4_K_M | 22.1 → 23.7 | 2.6 → 3.4 | 1.5 → 2.0 | 2.0 → 2.2 | — → 2.4 | — → 2.0 |
| Qwen4 35B-A3B uncensored Q4_K_M | 21.5 → 22.5 | 2.4 → 3.1 | 1.7 → 2.0 | 1.9 → 2.1 | — → 2.4 | — → 2.1 |
| Mistral 5 Nano 95B-A7B UD-IQ3_XXS | 40.0 → 41.4 | 39.1 → 41.0 | 2.5 → 2.5 | 4.2 → 4.8 | — → 2.8 | 2.0 → 2.6 |
| Mistral 5 Nano 95B-A7B UD-Q4_K_XL | 50.3 → 51.6 | 49.4 → 51.3 | 1.9 → 2.5 | 4.1 → 4.7 | — → 2.8 | 2.0 → 2.5 |

- The expert cache (`--moe-cache-fit`) copies the experts to RAM on the NVIDIA cards: 21 to 24 GiB for Qwen4, 39 to 52 GiB for Mistral.
- The RAM taken is the drop in available memory between an empty card and the answers. The part of the model read through its file (mmap) is not
  counted: the system can take it back, but the model then slows down.

## Not measured

- More than 64K tokens really in the context, except for Qwen4 on the RTX 4090 and the R9700, filled up to 120K. For Mistral, a context of 131,072
  tokens was reserved, but the longest prompt has about 11,000 tokens.
- More than 16K tokens of context on the RTX 5060 Ti.
- Concurrent requests with Mistral 5 Nano, with Qwen4 on the B70 and the RTX 5060 Ti, with a single RTX 5060 Ti, and in `tensor` mode. Power was
  only recorded for Qwen4.
- Power and RAM of the B70 on Qwen4 and Mistral without MTP, except on Mistral with Vulkan and the threads kept awake. The card memory given for
  these models was read when the context was reserved.
- Power at the wall: these figures come from the sensors of the card and of the processor.

Raw measurements: `protocol/results/*/extended/extended.jsonl`, then `spec-*.jsonl` and `sensors-*.csv` in `protocol/results/*/extended/server-*/`.
