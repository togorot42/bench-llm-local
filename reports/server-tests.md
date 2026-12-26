# Qwen4 under load: RTX 4090 and R9700, December 26, 2026

`llama-server` (llama.cpp b13665) in the [same machine](rtx-4090.md#hardware) as every other measurement. On both cards: contexts that are really
full, several requests at once, types of KV cache and batch sizes. Then these two cards and the two RTX 5060 Ti in the same conditions. On the
RTX 4090 only: the size of the expert cache. On the R9700 only: the prompt cache.

## Conclusions

- **Short prompts, one or two users: MTP on both cards**, with `--moe-cache-fit` on the RTX 4090 and Vulkan on the R9700: 175 and 131 tok/s.
- **Long prompts: it depends on the length of the answer.** MTP writes faster but reads more slowly. After 120K tokens, it pays off from about 4,200
  tokens written on the RTX 4090. On the R9700, Vulkan without MTP finishes first up to about 800 tokens, ROCm with MTP from there to 3,600, Vulkan with
  MTP beyond. See [response time](#response-time-and-energy-of-a-whole-request).
- **In a conversation, the text is only read once.** On the R9700, the next answer after 120K tokens starts in 0.1 to 0.3 seconds instead of 36 to 45, thanks
  to the [prompt cache](#r9700-prompt-cache). To choose, add up all the answers.
- **Four users or more on the RTX 4090: no MTP.** With eight requests at once, 437 tok/s in total without it, 207 with it. On the R9700, MTP then
  hardly matters: −4 to +7%.
- **The RTX 4090 generates faster everywhere**: 27 to 43% ahead of the R9700 with a long context, 20 to 55% more tokens in total from one to eight
  requests, each card with its best setting.
- **RTX 4090: let `--moe-cache-fit` choose the size of the expert cache.** If the card has to be shared, 8 GiB keep 91% of the speed and free 6 GiB.
- **Short of RAM? Add `--load-mode mmap`**: the same speed, with 2 GiB taken instead of 22 (measured without MTP).
- **Batch: 8,192 on the RTX 4090**, as picked by `--moe-cache-fit`: it reads a prompt of 32K tokens 4.1 times faster than the default of 512. On the
  R9700, 4,096 with Vulkan and 1,024 with ROCm are enough: 18 to 25% faster than 512.
- **KV cache: F16 as long as it fits.** On the RTX 4090, Q8_0 and Q4_0 save memory, not time, and the card draws more power on Qwen3.8 27B. On the
  R9700 with ROCm and without MTP, Qwen4 generates 17% faster in F16 than in Q8_0 with 64K tokens in context, 38% with 120K.
- **R9700 with Vulkan and MTP: F16 or a batch of 4,096, not both.** Together, they overflow the card with 120K tokens: 67 tok/s instead of 121 to 126.
- **Several users on one server: `--kv-unified`.** On the R9700, requests run at full speed whatever their slots, and each may use the whole context.
- **Same conditions, with MTP**: on uncensored Qwen4, 190 tok/s for the RTX 4090, 149 for the two RTX 5060 Ti and 134 for the R9700; on Qwen3.8 27B
  Heretic, 116, 102 and 73.

## Method

- **Prompts**: the documentation of llama.cpp, in English, cut to the exact number of tokens, then a question. Nothing is kept from one request to
  the next, except to test the prompt cache. Each answer has 512 tokens, 128 in the batch tests. Temperature 0.6, top-p 0.95, top-k 20.
- **Qwen4**: UD-Q4_K_M, 131,072 tokens reserved, KV cache in Q8_0, flash attention, 16 threads kept awake. On the RTX 4090, `--moe-cache-fit`
  unless stated otherwise: the model exceeds its 24 GB. On the R9700, it fits entirely: batch of 2,048 (`-b 2048 -ub 2048`), without an expert cache.
- **Speeds** come from the server. The time to first token (TTFT) is seen by the client.
- **Power** comes from the energy counters of the card and of the processor while the answer is written; for several requests at once, from the first
  request to the last token. The R9700 has no such counter: its power sensor is read twenty times per second. Tokens per joule count the card and the
  processor.
- **Memory**: highest reading on the card; for the RAM, drop in available memory since the start of the server. The file cache is not counted, since
  Linux can take it back.
- **Passes**: on the RTX 4090, three for the long contexts and the requests at once, one for the rest. One pass on the R9700.
- **The first reading is slower.** Qwen4 leaves 11 GiB of embeddings in its file and fetches them as tokens appear. On the RTX 4090 without MTP,
  the first of the three passes reads 10 to 23% slower than the next two. On the R9700, a request that is not recorded fetches the embeddings of
  all the prompts first.

## Long context: up to 120K tokens

### RTX 4090

One request at a time, mean of three passes.

| Prompt | MTP | Generation (tok/s) | Prompt (tok/s) | TTFT (s) | Card memory (GiB) | RAM (GiB) | Card (W) | Processor (W) | Tokens per joule | Tokens accepted |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1K | without | 131.5 | 2,088 | 0.5 | 22.6 | 21.6 | 211 | 53 | 0.50 | — |
| 1K | with | 173.8 | 1,640 | 0.6 | 22.9 | 22.9 | 245 | 55 | 0.58 | 49% |
| 16K | without | 129.3 | 6,230 | 2.7 | 22.6 | 21.6 | 213 | 53 | 0.49 | — |
| 16K | with | 178.8 | 4,666 | 3.5 | 22.9 | 23.0 | 241 | 56 | 0.60 | 54% |
| 32K | without | 128.2 | 6,216 | 5.3 | 22.6 | 21.5 | 214 | 54 | 0.48 | — |
| 32K | with | 177.9 | 4,620 | 7.1 | 22.9 | 23.0 | 242 | 53 | 0.60 | 54% |
| 64K | without | 126.1 | 6,045 | 11.0 | 22.6 | 21.5 | 214 | 53 | 0.47 | — |
| 64K | with | 168.4 | 4,571 | 14.3 | 22.9 | 23.0 | 245 | 53 | 0.56 | 52% |
| 96K | without | 124.5 | 6,004 | 16.5 | 22.6 | 21.5 | 212 | 53 | 0.47 | — |
| 96K | with | 160.1 | 4,380 | 22.6 | 22.9 | 23.0 | 243 | 55 | 0.54 | 49% |
| 120K | without | 123.0 | 6,028 | 20.4 | 22.6 | 21.5 | 216 | 54 | 0.46 | — |
| 120K | with | 160.0 | 4,355 | 28.3 | 22.9 | 23.0 | 246 | 54 | 0.53 | 51% |

- From 1K to 120K tokens, generation loses 6% without MTP and 8% with it. MTP brings 29 to 39%, whatever the length.
- Reading is what takes time: about 6,000 tok/s, a quarter fewer with MTP.

### R9700

One request at a time, one pass.

| Prompt | Backend | MTP | Generation (tok/s) | Prompt (tok/s) | TTFT (s) | Card memory (GiB) | RAM (GiB) | Card (W) | Processor (W) | Tokens per joule | Tokens accepted |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1K | Vulkan | without | 103.4 | 3,254 | 0.3 | 24.9 | 1.0 | 268 | 50 | 0.33 | — |
| 1K | Vulkan | with | 128.2 | 2,404 | 0.4 | 27.3 | 1.1 | 283 | 53 | 0.38 | 47% |
| 1K | ROCm | without | 67.3 | 2,018 | 0.5 | 26.0 | 1.1 | 230 | 52 | 0.24 | — |
| 1K | ROCm | with | 111.7 | 3,448 | 0.3 | 28.4 | 1.3 | 283 | 56 | 0.33 | 51% |
| 16K | Vulkan | without | 100.3 | 3,681 | 4.5 | 25.0 | 1.0 | 268 | 51 | 0.31 | — |
| 16K | Vulkan | with | 124.9 | 3,184 | 5.1 | 27.4 | 1.1 | 290 | 53 | 0.36 | 48% |
| 16K | ROCm | without | 62.9 | 3,622 | 4.5 | 26.0 | 1.1 | 242 | 52 | 0.21 | — |
| 16K | ROCm | with | 106.6 | 3,790 | 4.3 | 28.4 | 1.3 | 281 | 56 | 0.32 | 54% |
| 32K | Vulkan | without | 98.3 | 3,561 | 9.2 | 25.0 | 1.0 | 269 | 50 | 0.31 | — |
| 32K | Vulkan | with | 138.1 | 3,108 | 10.5 | 27.5 | 1.1 | 289 | 53 | 0.40 | 57% |
| 32K | ROCm | without | 59.6 | 3,748 | 8.7 | 26.2 | 1.2 | 258 | 51 | 0.19 | — |
| 32K | ROCm | with | 104.4 | 3,546 | 9.2 | 28.8 | 1.3 | 285 | 56 | 0.31 | 51% |
| 64K | Vulkan | without | 95.9 | 3,397 | 19.3 | 25.2 | 1.0 | 270 | 49 | 0.30 | — |
| 64K | Vulkan | with | 128.0 | 2,924 | 22.4 | 27.7 | 1.1 | 290 | 52 | 0.37 | 53% |
| 64K | ROCm | without | 54.0 | 3,644 | 18.0 | 26.2 | 1.2 | 286 | 51 | 0.16 | — |
| 64K | ROCm | with | 107.0 | 3,474 | 18.9 | 28.8 | 1.3 | 284 | 56 | 0.32 | 55% |
| 96K | Vulkan | without | 95.1 | 3,277 | 30.0 | 25.3 | 1.0 | 274 | 50 | 0.29 | — |
| 96K | Vulkan | with | 118.7 | 2,801 | 35.1 | 28.3 | 1.2 | 290 | 53 | 0.35 | 49% |
| 96K | ROCm | without | 48.9 | 3,571 | 27.5 | 26.2 | 1.2 | 298 | 50 | 0.14 | — |
| 96K | ROCm | with | 100.8 | 3,243 | 30.3 | 28.8 | 1.4 | 284 | 56 | 0.30 | 52% |
| 120K | Vulkan | without | 94.1 | 3,193 | 38.5 | 25.4 | 1.0 | 274 | 50 | 0.29 | — |
| 120K | Vulkan | with | 123.5 | 2,724 | 45.1 | 28.5 | 1.2 | 291 | 54 | 0.36 | 51% |
| 120K | ROCm | without | 44.9 | 3,468 | 35.4 | 26.2 | 1.3 | 299 | 50 | 0.13 | — |
| 120K | ROCm | with | 99.0 | 3,153 | 39.0 | 28.8 | 1.4 | 283 | 56 | 0.29 | 52% |

- **Vulkan and MTP generate fastest**: 119 to 138 tok/s, whatever the length. The differences come from the share of tokens accepted. But this is only a
  part of the wait: with MTP, Vulkan reads 13 to 15% more slowly from 16K tokens. The [whole request](#response-time-and-energy-of-a-whole-request)
  decides.
- **ROCm without MTP slows down as the context fills up**: a third of its speed is lost at 120K tokens, against 9% with Vulkan. MTP then multiplies
  it by 2.2. The KV cache in Q8_0 is the reason: [in F16, only 8% is lost](#r9700-f16-and-the-best-batch).
- **ROCm reads faster**: 5 to 9% from 32K tokens without MTP, 14 to 19% from 16K with it. The first token comes 3 to 6 seconds sooner with 120K tokens.
  Without MTP, [a batch of 4,096](#r9700-batch) is enough for Vulkan to catch up.
- **Against the RTX 4090**, each card with its best backend for generation: the 4090 generates 27 to 31% faster without MTP and 29 to 43% with it. From
  16K tokens, it reads 1.5 to 1.9 times faster. The R9700 needs only 1 GiB of RAM, against 22 for the expert cache.
- On 1K tokens, reading lasts half a second at most: this speed is not reliable.

### R9700: F16 and the best batch

The same prompts of 64K and 120K tokens, with the KV cache in F16 and the best batch of the [batch tests](#r9700-batch): 4,096 with Vulkan, 1,024 with
ROCm. One pass.

| Prompt | Backend | MTP | Setting | Generation (tok/s) | Prompt (tok/s) | TTFT (s) | Card memory (GiB) | RAM (GiB) | Card (W) | Processor (W) | Tokens per joule | Tokens accepted |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 64K | Vulkan | without | Q8_0, 2,048 | 95.9 | 3,397 | 19.3 | 25.2 | 1.0 | 270 | 49 | 0.30 | — |
| 64K | Vulkan | without | F16, chosen batch | 96.5 | 3,574 | 18.3 | 27.7 | 1.2 | 266 | 50 | 0.31 | — |
| 64K | Vulkan | with | Q8_0, 2,048 | 128.0 | 2,924 | 22.4 | 27.7 | 1.1 | 290 | 52 | 0.37 | 53% |
| 64K | Vulkan | with | F16, chosen batch | 130.4 | 3,102 | 21.1 | 31.1 | 1.4 | 289 | 53 | 0.38 | 54% |
| 64K | ROCm | without | Q8_0, 2,048 | 54.0 | 3,644 | 18.0 | 26.2 | 1.2 | 286 | 51 | 0.16 | — |
| 64K | ROCm | without | F16, chosen batch | 63.5 | 3,620 | 18.1 | 26.7 | 1.1 | 221 | 52 | 0.23 | — |
| 64K | ROCm | with | Q8_0, 2,048 | 107.0 | 3,474 | 18.9 | 28.8 | 1.3 | 284 | 56 | 0.32 | 55% |
| 64K | ROCm | with | F16, chosen batch | 104.4 | 3,502 | 18.7 | 29.2 | 1.2 | 272 | 56 | 0.32 | 52% |
| 120K | Vulkan | without | Q8_0, 2,048 | 94.1 | 3,193 | 38.5 | 25.4 | 1.0 | 274 | 50 | 0.29 | — |
| 120K | Vulkan | without | F16, chosen batch | 94.3 | 3,355 | 36.6 | 28.3 | 1.2 | 271 | 49 | 0.30 | — |
| 120K | Vulkan | with | Q8_0, 2,048 | 123.5 | 2,724 | 45.1 | 28.5 | 1.2 | 291 | 54 | 0.36 | 51% |
| 120K | Vulkan | with | F16, chosen batch | 66.7 | 1,868 | 65.8 | 31.4 | 3.0 | 228 | 48 | 0.24 | 51% |
| 120K | ROCm | without | Q8_0, 2,048 | 44.9 | 3,468 | 35.4 | 26.2 | 1.3 | 299 | 50 | 0.13 | — |
| 120K | ROCm | without | F16, chosen batch | 61.8 | 3,455 | 35.6 | 26.7 | 1.1 | 231 | 53 | 0.22 | — |
| 120K | ROCm | with | Q8_0, 2,048 | 99.0 | 3,153 | 39.0 | 28.8 | 1.4 | 283 | 56 | 0.29 | 52% |
| 120K | ROCm | with | F16, chosen batch | 104.0 | 3,288 | 37.4 | 29.2 | 1.3 | 279 | 57 | 0.31 | 55% |

- **ROCm without MTP: F16 removes the slowdown.** With 120K tokens, 61.8 tok/s instead of 44.9, and the card draws 231 W instead of 299. That is only 8%
  slower than with 1K tokens in Q8_0.
- **ROCm with MTP: the setting hardly matters**, −2 to +5% in generation. The differences follow the share of tokens accepted.
- **Vulkan without MTP**: reading is 5% faster and generation unchanged, for 2.5 to 3 GiB more on the card.
- **Vulkan with MTP: with 120K tokens, it no longer fits.** The card is full, 31.4 GiB out of 31.9, and the server takes 1.8 GiB more RAM. Generation
  is almost halved, and the first token comes after 66 seconds instead of 45. With 64K tokens, it still fits, for 6% in reading and 2% in generation.

### R9700: the KV cache type or the batch?

Vulkan with MTP and the two settings changed one at a time. One pass.

| Prompt | KV cache, batch | Generation (tok/s) | Prompt (tok/s) | TTFT (s) | Total, 512 tokens (s) | Card memory (GiB) | RAM (GiB) | Card (W) | Processor (W) | Tokens per joule | Tokens accepted |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 64K | Q8_0, 2,048 | 128.0 | 2,924 | 22.4 | 26.4 | 27.7 | 1.1 | 290 | 52 | 0.37 | 53% |
| 64K | Q8_0, 4,096 | 128.5 | 3,101 | 21.1 | 25.1 | 29.3 | 1.4 | 288 | 53 | 0.38 | 53% |
| 64K | F16, 2,048 | 124.0 | 2,921 | 22.4 | 26.6 | 29.2 | 1.1 | 287 | 52 | 0.37 | 48% |
| 64K | F16, 4,096 | 130.4 | 3,102 | 21.1 | 25.1 | 31.1 | 1.4 | 289 | 53 | 0.38 | 54% |
| 120K | Q8_0, 2,048 | 123.5 | 2,724 | 45.1 | 49.3 | 28.5 | 1.2 | 291 | 54 | 0.36 | 51% |
| 120K | Q8_0, 4,096 | 120.8 | 2,914 | 42.2 | 46.4 | 30.4 | 1.5 | 289 | 52 | 0.35 | 50% |
| 120K | F16, 2,048 | 125.6 | 2,760 | 44.5 | 48.6 | 29.7 | 1.2 | 290 | 53 | 0.37 | 52% |
| 120K | F16, 4,096 | 66.7 | 1,868 | 65.8 | 73.5 | 31.4 | 3.0 | 228 | 48 | 0.24 | 51% |

- **Neither is enough to overflow the card.** With 120K tokens, F16 takes 1.3 GiB more and the batch of 4,096 1.9. Each of them fits; both do not.
- **With MTP, choose the batch of 4,096 and Q8_0**: it reads 6 to 7% faster than 2,048. F16 alone brings nothing: 1% in reading, −3 to +2% in
  generation.

## Response time and energy of a whole request

The prompt is read, then the answer is written. The tables add up both, from the measurements of the [long contexts](#long-context-up-to-120k-tokens).
Seconds until the last of 512 tokens:

| Prompt | RTX 4090 | RTX 4090, MTP | R9700, ROCm | R9700, ROCm, MTP | R9700, Vulkan | R9700, Vulkan, MTP |
|---|---:|---:|---:|---:|---:|---:|
| 1K | 4.4 | 3.6 | 8.1 | 4.9 | 5.3 | 4.4 |
| 16K | 6.6 | 6.4 | 12.7 | 9.1 | 9.5 | 9.2 |
| 32K | 9.3 | 10.0 | 17.3 | 14.1 | 14.4 | 14.2 |
| 64K | 15.1 | 17.4 | 27.5 | 23.7 | 24.6 | 26.4 |
| 96K | 20.6 | 25.8 | 38.0 | 35.4 | 35.4 | 39.4 |
| 120K | 24.6 | 31.5 | 46.8 | 44.1 | 43.9 | 49.3 |

Energy of the card and the processor for the same requests, in kilojoules:

| Prompt | RTX 4090 | RTX 4090, MTP | R9700, ROCm | R9700, ROCm, MTP | R9700, Vulkan | R9700, Vulkan, MTP |
|---|---:|---:|---:|---:|---:|---:|
| 1K | 1.1 | 1.0 | 2.3 | 1.6 | 1.7 | 1.4 |
| 16K | 1.9 | 1.9 | 3.8 | 3.1 | 3.1 | 3.1 |
| 32K | 2.8 | 2.9 | 5.6 | 4.8 | 4.8 | 4.7 |
| 64K | 4.7 | 5.2 | 9.4 | 8.1 | 8.2 | 8.6 |
| 96K | 6.6 | 7.6 | 13.3 | 12.0 | 11.9 | 12.8 |
| 120K | 8.2 | 9.5 | 16.3 | 14.9 | 14.8 | 15.9 |

- **Reading decides**: with 120K tokens, it takes 76 to 92% of the time.
- **On the RTX 4090, MTP makes this answer later from 32K tokens**: by 7%, then 15% with 64K tokens and 28% with 120K, for 5 to 16% more energy.
- **On the R9700, MTP always helps ROCm**: 6 to 40% less time. With Vulkan, it costs 7 to 12% from 64K tokens.
- **The R9700 takes 1.2 to 1.8 times as long as the RTX 4090**, and 1.4 to 1.8 times the energy.

MTP reads more slowly and writes faster, so it pays off from a certain length of answer. In tokens written, computed from the same measurements:

| Prompt | RTX 4090: time | RTX 4090: energy | R9700, ROCm: time | R9700, ROCm: energy | R9700, Vulkan: time | R9700, Vulkan: energy |
|---|---:|---:|---:|---:|---:|---:|
| 1K | always | always | always | always | always | always |
| 16K | 400 | 400 | always | always | 400 | 400 |
| 32K | 800 | 800 | always | always | 500 | 400 |
| 64K | 1,700 | 2,000 | always | always | 1,200 | 1,100 |
| 96K | 3,400 | 4,200 | 300 | 200 | 2,500 | 2,300 |
| 120K | 4,200 | 4,700 | 300 | 200 | 2,600 | 2,200 |

### R9700: which setting for which answer?

The same calculation with every KV cache type and batch measured. Seconds until the last token; the quickest setting is given for each case, and the best
of each line is in bold.

| Prompt | Tokens written | Vulkan | Vulkan, MTP | ROCm | ROCm, MTP |
|---|---:|---:|---:|---:|---:|
| 64K | 128 | **19.7** (F16, 4,096) | 22.1 (F16, 4,096) | 20.1 (F16, 1,024) | 19.9 (F16, 1,024) |
| 64K | 512 | 23.6 (F16, 4,096) | 25.1 (F16, 4,096) | 26.2 (F16, 1,024) | **23.6** (F16, 1,024) |
| 64K | 2,048 | 39.5 (F16, 4,096) | **36.8** (F16, 4,096) | 50.3 (F16, 1,024) | 38.0 (Q8_0, 2,048) |
| 64K | 8,192 | 103.1 (F16, 4,096) | **83.8** (F16, 4,096) | 147.0 (F16, 1,024) | 95.3 (Q8_0, 2,048) |
| 120K | 128 | 38.0 (F16, 4,096) | 43.2 (Q8_0, 4,096) | **37.6** (F16, 1,024) | 38.6 (F16, 1,024) |
| 120K | 512 | **42.1** (F16, 4,096) | 46.4 (Q8_0, 4,096) | 43.8 (F16, 1,024) | 42.3 (F16, 1,024) |
| 120K | 2,048 | 58.3 (F16, 4,096) | 59.1 (Q8_0, 4,096) | 68.6 (F16, 1,024) | **57.1** (F16, 1,024) |
| 120K | 8,192 | 123.4 (F16, 4,096) | **109.7** (F16, 2,048) | 167.8 (F16, 1,024) | 116.1 (F16, 1,024) |

- **120K tokens**: Vulkan without MTP finishes first up to about 800 tokens written, ROCm with MTP from there to 3,600, Vulkan with MTP beyond.
- **64K tokens**: Vulkan with MTP finishes first from about 1,400 tokens written. Below, Vulkan without MTP and ROCm with MTP are level.
- **If the length is not known: ROCm with MTP in F16.** It is within 6% of the best with 120K tokens and, with 64K, within 4% up to 2,048 tokens written.
- One pass: a difference of less than 5% proves nothing.

## R9700: prompt cache

`llama-server` keeps what it has read (`--cache-prompt`, on by default). A first request reads a text and writes 512 tokens; the next ones begin with the
same text. F16 and a batch of 4,096 for Vulkan, Q8_0 and 2,048 with MTP, F16 and 1,024 for ROCm. One pass.

| Conversation | Request | Vulkan: TTFT (s) | Vulkan, MTP: TTFT (s) | ROCm: TTFT (s) | ROCm, MTP: TTFT (s) | Vulkan: tokens read | Vulkan, MTP: tokens read | ROCm: tokens read | ROCm, MTP: tokens read |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 64K | First request, nothing in cache | 18.5 | 22.5 | 17.8 | 18.6 | 65,536 | 65,536 | 65,536 | 65,536 |
| 64K | Next turn, whole answer kept | 0.28 | 0.35 | 0.09 | 0.10 | 31 | 31 | 31 | 31 |
| 64K | Next turn, reasoning removed | 0.29 | 0.29 | 0.20 | 0.24 | 291 | 291 | 291 | 291 |
| 64K | Another question on the same text | 1.34 | 0.83 | 0.39 | 0.42 | 4,083 | 2,035 | 1,015 | 1,015 |
| 64K | Back after another conversation | 0.75 | 0.44 | 0.28 | 0.35 | 33 | 33 | 33 | 33 |
| 120K | First request, nothing in cache | 37.0 | 45.4 | 35.6 | 37.7 | 122,880 | 122,880 | 122,880 | 122,880 |
| 120K | Next turn, whole answer kept | 0.10 | 0.12 | 0.09 | 0.11 | 31 | 31 | 31 | 31 |
| 120K | Next turn, reasoning removed | 0.21 | 0.27 | 0.19 | 0.26 | 291 | 291 | 291 | 291 |
| 120K | Another question on the same text | 1.48 | 0.91 | 0.42 | 0.47 | 4,083 | 2,035 | 1,015 | 1,015 |
| 120K | Back after another conversation | 0.96 | 0.61 | 0.45 | 0.60 | 33 | 33 | 33 | 33 |

- **The next turn only reads what is new**: with 120K tokens, the first one comes after 0.1 to 0.3 seconds instead of 36 to 45, for less than 0.1 kJ instead
  of 12 to 14.
- **Removing the reasoning from the earlier turns, as most programs do, costs almost nothing**: the server goes back to the end of the previous prompt and
  reads the visible part of the answer again, 291 tokens here with the new question.
- **Another question on the same text: 0.4 to 1.5 seconds.** Qwen4 has a recurrent state, which cannot be cut anywhere. The server restarts from its last
  checkpoint, one batch before the end: the smaller the batch, the less there is to read again.
- **Another conversation does not erase the first one**: the server sets it aside in RAM and takes it back in less than a second. With 120K tokens, it takes
  3.1 GiB in F16, 3.5 with MTP, and 2.1 in Q8_0 with MTP. `--cache-ram` sets the limit: 8 GiB by default, 16 here.
- **The text is only read once, so all the answers add up.** Ten answers of 512 tokens on 120K tokens take 93 to 94 seconds with Vulkan, without or with
  MTP, and with ROCm and MTP, but 120 with ROCm without MTP. With twenty, Vulkan with MTP leads: 143 seconds, against 148 and 150. Computed from these
  measurements, reasoning removed.
- **MTP gained less on the later answers**: 41 to 53% of its tokens were accepted, against 50 to 54% on the first one. With 120K tokens, Vulkan then writes 110
  to 116 tok/s instead of 126.

## From 1 to 8 requests at once

Eight requests of 512 tokens, sent in groups of 1, 2, 4 and 8 to a server with eight slots of 16,384 tokens. The total includes
the reading of the prompts.

### RTX 4090: 1 to 8 requests

Mean of three passes.

| Requests | MTP | Total (tok/s) | Each (tok/s) | Prompts (tok/s) | TTFT, mean (s) | TTFT, longest (s) | Card memory (GiB) | RAM (GiB) | Card (W) | Processor (W) | Tokens per joule | Tokens accepted |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | without | 122 | 134.9 | 1,274 | 0.40 | 0.49 | 22.6 | 21.8 | 206 | 55 | 0.47 | — |
| 1 | with | 148 | 175.1 | 954 | 0.54 | 0.58 | 22.9 | 23.4 | 223 | 58 | 0.53 | 48% |
| 2 | without | 189 | 110.4 | 1,271 | 0.78 | 0.84 | 22.6 | 21.8 | 208 | 55 | 0.72 | — |
| 2 | with | 202 | 133.9 | 931 | 1.06 | 1.16 | 22.9 | 23.4 | 210 | 61 | 0.74 | 49% |
| 4 | without | 301 | 87.7 | 2,050 | 0.98 | 1.26 | 22.6 | 21.8 | 231 | 56 | 1.05 | — |
| 4 | with | 250 | 83.9 | 1,298 | 1.54 | 1.76 | 22.9 | 23.4 | 191 | 60 | 1.00 | 48% |
| 8 | without | 437 | 63.3 | 3,141 | 1.28 | 1.50 | 22.6 | 21.8 | 234 | 59 | 1.49 | — |
| 8 | with | 207 | 30.6 | 1,943 | 2.08 | 2.12 | 22.9 | 23.4 | 147 | 60 | 1.00 | 49% |

- Without MTP, eight requests at once give 3.6 times the throughput of a single one, and 3.2 times more tokens per joule.
- MTP brings 21% to a single request and 7% to two. It costs 17% with four and 53% with eight. The card then draws 147 W, against 234 without MTP:
  it is waiting. The cause was not looked for.

### R9700: 1 to 8 requests

One pass.

| Requests | Backend | MTP | Total (tok/s) | Each (tok/s) | Prompts (tok/s) | TTFT, mean (s) | TTFT, longest (s) | Card memory (GiB) | RAM (GiB) | Card (W) | Processor (W) | Tokens per joule | Tokens accepted |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | Vulkan | without | 100 | 104.2 | 2,489 | 0.21 | 0.25 | 25.2 | 1.3 | 280 | 52 | 0.30 | — |
| 1 | Vulkan | with | 123 | 131.5 | 2,193 | 0.23 | 0.32 | 27.6 | 1.5 | 288 | 54 | 0.36 | 48% |
| 1 | ROCm | without | 67 | 68.2 | 2,848 | 0.18 | 0.24 | 25.9 | 1.5 | 245 | 54 | 0.22 | — |
| 1 | ROCm | with | 106 | 110.9 | 2,537 | 0.20 | 0.23 | 28.4 | 1.8 | 294 | 58 | 0.30 | 50% |
| 2 | Vulkan | without | 150 | 82.0 | 1,635 | 0.58 | 1.12 | 25.2 | 1.4 | 270 | 53 | 0.46 | — |
| 2 | Vulkan | with | 166 | 96.5 | 1,901 | 0.51 | 0.71 | 27.6 | 1.6 | 278 | 55 | 0.50 | 47% |
| 2 | ROCm | without | 120 | 62.6 | 2,730 | 0.35 | 0.39 | 25.9 | 1.5 | 245 | 54 | 0.40 | — |
| 2 | ROCm | with | 145 | 79.4 | 2,613 | 0.37 | 0.42 | 28.4 | 1.8 | 294 | 56 | 0.41 | 49% |
| 4 | Vulkan | without | 223 | 62.8 | 1,818 | 1.02 | 1.35 | 25.2 | 1.4 | 276 | 53 | 0.68 | — |
| 4 | Vulkan | with | 232 | 71.0 | 2,142 | 0.91 | 1.02 | 27.7 | 1.6 | 262 | 54 | 0.73 | 51% |
| 4 | ROCm | without | 202 | 53.5 | 3,442 | 0.58 | 0.61 | 26.0 | 1.5 | 292 | 54 | 0.58 | — |
| 4 | ROCm | with | 210 | 60.8 | 3,200 | 0.62 | 0.64 | 28.5 | 1.8 | 289 | 56 | 0.61 | 48% |
| 8 | Vulkan | without | 282 | 40.2 | 2,119 | 1.79 | 1.93 | 25.2 | 1.4 | 272 | 51 | 0.87 | — |
| 8 | Vulkan | with | 270 | 41.5 | 1,888 | 1.74 | 2.17 | 27.7 | 1.6 | 237 | 52 | 0.93 | 48% |
| 8 | ROCm | without | 255 | 34.3 | 3,478 | 1.12 | 1.18 | 26.0 | 1.6 | 294 | 55 | 0.73 | — |
| 8 | ROCm | with | 274 | 39.9 | 3,032 | 1.26 | 1.35 | 28.6 | 1.9 | 277 | 56 | 0.82 | 49% |

- **Vulkan leads**: without MTP, by 50% for one request and 10% for eight; with it, by 17% for one, and the two are level for eight.
- **MTP can stay on.** It brings 23% to a single request with Vulkan and 59% with ROCm, 11 and 21% to two, 4% to four. With eight, it costs 4% with
  Vulkan and brings 7% with ROCm.
- Without MTP, eight requests at once give 2.8 times the throughput of a single one with Vulkan and 3.8 times with ROCm.
- **Against the RTX 4090**, each card with its best setting: the 4090 produces 20% more tokens with one request, 21% with two, 30% with four and 55%
  with eight. On these short prompts, the R9700 answers a single request sooner: 0.2 seconds before the first token, against 0.4.

### Slots that follow one another

With `--parallel`, this version of llama.cpp only computes together the requests whose slots follow one another. In a first series on the R9700 with
ROCm and without MTP, `llama-server` picked the slots:

| Requests | Slots | Each (tok/s) |
|---|---|---:|
| 2 | 3 and 4, 5 and 6 | 62.6 |
| 2 | 0 and 2, 1 and 7 | 31.0 |
| 4 | 0, 2, 3 and 4; 1, 5, 6 and 7 | 28.7 |
| 4 | 0 to 3, 4 to 7 (table above) | 53.5 |

The tables above only use slots that follow one another. On the R9700, each request sets its own (`id_slot`). On the RTX 4090, the server had picked them
that way: its log shows it with MTP; without MTP, the log is missing, but every group of the same size ran at the same speed, within 2%. According to
the code of llama.cpp, `--kv-unified` removes this limit; the next section confirms it.

### R9700: one KV cache for all the slots

The same requests, sent to a server started with `--kv-unified`: the eight slots share one cache of 131,072 tokens, and `llama-server` picks the slots.
One pass.

| Requests | Backend | MTP | Setting | Total (tok/s) | Each (tok/s) | Prompts (tok/s) | TTFT, mean (s) | TTFT, longest (s) | Card memory (GiB) | RAM (GiB) | Card (W) | Processor (W) | Tokens per joule | Tokens accepted |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 4 | Vulkan | without | neighbouring slots | 223 | 62.8 | 1,818 | 1.02 | 1.35 | 25.2 | 1.4 | 276 | 53 | 0.68 | — |
| 4 | Vulkan | without | `--kv-unified` | 227 | 62.4 | 2,380 | 0.82 | 1.08 | 25.3 | 1.3 | 279 | 52 | 0.68 | — |
| 4 | Vulkan | with | neighbouring slots | 232 | 71.0 | 2,142 | 0.91 | 1.02 | 27.7 | 1.6 | 262 | 54 | 0.73 | 51% |
| 4 | Vulkan | with | `--kv-unified` | 219 | 66.4 | 1,897 | 1.04 | 1.42 | 27.7 | 1.6 | 241 | 53 | 0.74 | 47% |
| 4 | ROCm | without | neighbouring slots | 202 | 53.5 | 3,442 | 0.58 | 0.61 | 26.0 | 1.5 | 292 | 54 | 0.58 | — |
| 4 | ROCm | without | `--kv-unified` | 197 | 52.5 | 3,035 | 0.65 | 0.77 | 26.4 | 1.5 | 279 | 54 | 0.59 | — |
| 4 | ROCm | with | neighbouring slots | 210 | 60.8 | 3,200 | 0.62 | 0.64 | 28.5 | 1.8 | 289 | 56 | 0.61 | 48% |
| 4 | ROCm | with | `--kv-unified` | 203 | 58.8 | 3,148 | 0.63 | 0.70 | 29.0 | 1.8 | 270 | 55 | 0.63 | 46% |
| 8 | Vulkan | without | neighbouring slots | 282 | 40.2 | 2,119 | 1.79 | 1.93 | 25.2 | 1.4 | 272 | 51 | 0.87 | — |
| 8 | Vulkan | without | `--kv-unified` | 292 | 40.6 | 2,576 | 1.44 | 1.59 | 25.3 | 1.4 | 281 | 51 | 0.88 | — |
| 8 | Vulkan | with | neighbouring slots | 270 | 41.5 | 1,888 | 1.74 | 2.17 | 27.7 | 1.6 | 237 | 52 | 0.93 | 48% |
| 8 | Vulkan | with | `--kv-unified` | 261 | 40.3 | 2,182 | 1.73 | 1.88 | 27.7 | 1.7 | 226 | 51 | 0.94 | 47% |
| 8 | ROCm | without | neighbouring slots | 255 | 34.3 | 3,478 | 1.12 | 1.18 | 26.0 | 1.6 | 294 | 55 | 0.73 | — |
| 8 | ROCm | without | `--kv-unified` | 249 | 33.4 | 3,287 | 1.14 | 1.25 | 26.4 | 1.5 | 293 | 54 | 0.72 | — |
| 8 | ROCm | with | neighbouring slots | 274 | 39.9 | 3,032 | 1.26 | 1.35 | 28.6 | 1.9 | 277 | 56 | 0.82 | 49% |
| 8 | ROCm | with | `--kv-unified` | 269 | 39.5 | 3,352 | 1.15 | 1.22 | 29.0 | 1.9 | 279 | 54 | 0.81 | 47% |

- **Distant slots no longer slow anything down.** The second group of four ran in slots 0, 5, 6 and 7, from 2% slower to 20% faster than the first one,
  in slots 1 to 4. With ROCm and no MTP, four requests in distant slots now get 195 tok/s in total, against 111 before.
- **Compared with neighbouring slots, the total changes by −5 to +3%.** The speed comes back without having to choose the slots.
- **Each request may use the whole context**: 131,072 tokens instead of 16,384 per slot, as long as the total fits.
- With eight requests, MTP costs 10% with Vulkan and brings 8% with ROCm.

Without `--parallel`, `llama-server` already works this way, with four slots.

## Three configurations in the same conditions

The same test as in the other reports (`bench-spec.sh`): six short questions, then a prompt of about 11,000 tokens. Context of 65,536 tokens, KV
cache in Q8_0. The rows of the pair and the ones without MTP date from December 25. RAM ran at 5,600 MT/s for the pair and for the R9700 without MTP, at
6,000 for the others.

### Qwen4 uncensored, Q4_K_M

| Card | Setting | Generation (tok/s) | After 11,000 tokens (tok/s) | Prompt (tok/s) | TTFT, 11,000 tokens (s) | Card memory (GiB) | RAM (GiB) | Card (W) | Processor (W) | Tokens per joule | Tokens accepted |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| RTX 4090 | expert cache, MTP, batch of 2,048 | 190.5 | 159.4 | 3,915 | 2.8 | 22.8 | 21.6 | 231 | 54 | 0.67 | 46% |
| Two RTX 5060 Ti | `tensor`, MTP, batch of 2,048 | 148.8 | 126.5 | 3,418 | 3.2 * | 28.7 | 3.1 | 218 | 57 | 0.54 | 47% |
| R9700 | Vulkan, MTP, batch of 2,048 | 133.9 | 128.9 | 3,147 | 3.5 | 24.6 | 1.9 | 273 | 52 | 0.41 | 47% |
| R9700 | ROCm, MTP, batch of 2,048 | 116.2 | 106.0 | 3,668 | 3.0 | 25.4 | 2.0 | 292 | 56 | 0.33 | 45% |
| RTX 4090 | expert cache, MTP, batch of 8,192 | 184.4 | 168.3 | 4,847 | 2.3 | 23.2 | 22.3 | 230 | 57 | 0.64 | 46% |

- **RTX 4090 against the pair, same batch**: 28% faster in generation, 26% after a long prompt, 15% in reading. With the batch of 8,192 that
  `--moe-cache-fit` picks, it reads 42% faster. The model does not fit in its 24 GB: it takes 22 GiB of RAM, against 3 for the pair.
- **R9700 with Vulkan**: 134 tok/s, 30% behind the RTX 4090 and 10% behind the pair. After a long prompt, it is level with the pair.
- **R9700 with ROCm**: 13% slower than with Vulkan in generation, but 17% faster in reading: ahead of the pair, 6% behind the RTX 4090.

### Qwen3.8 27B Heretic, Q4_K_M

| Card | Setting | Generation (tok/s) | After 11,000 tokens (tok/s) | Prompt (tok/s) | TTFT, 11,000 tokens (s) | Card memory (GiB) | RAM (GiB) | Card (W) | Processor (W) | Tokens per joule | Tokens accepted |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| RTX 4090 | MTP | 116.1 | 111.6 | 3,123 | 3.5 | 19.9 | 3.3 | 309 | 53 | 0.32 | 65% |
| Two RTX 5060 Ti | `tensor`, MTP | 101.9 | 108.9 | 1,451 | 7.5 * | 20.6 | 3.8 | 260 | 57 | 0.32 | 67% |
| R9700 | Vulkan, MTP | 73.3 | 78.7 | 1,038 | 10.6 | 19.4 | 3.2 | 295 | 45 | 0.22 | 64% |
| R9700 | ROCm, MTP | 65.8 | 66.9 | 1,113 | 9.8 | 19.8 | 3.2 | 298 | 50 | 0.19 | 66% |
| RTX 4090 | without MTP | 52.7 | 50.7 | 3,262 | 3.4 * | 18.8 | 2.8 | 356 | 54 | 0.13 | — |
| Two RTX 5060 Ti | `tensor`, without MTP | 45.1 | 43.0 | 1,537 | 7.1 * | 19.2 | 3.2 | 306 | 56 | 0.12 | — |
| R9700 | Vulkan, without MTP | 32.9 | 31.9 | 1,063 | 10.3 * | 18.3 | 2.8 | 300 | 44 | 0.10 | — |
| R9700 | ROCm, without MTP | 32.5 | 31.4 | 1,119 | 9.8 * | 18.7 | 2.8 | 299 | 55 | 0.09 | — |

- **RTX 4090 against the pair**: 14% faster in generation, 2.2 times in reading, for as many tokens per joule. MTP multiplies its speed by 2.2.
- **R9700**: 73 tok/s with Vulkan, 66 with ROCm. It is 37% behind the RTX 4090 and 28% behind the pair, with a third fewer tokens per joule. MTP
  multiplies its speed by 2.2 with Vulkan and by 2 with ROCm.

\* Computed from the reading speed: the TTFT was not recorded on December 25.

## KV cache: F16, Q8_0 and Q4_0

The context is filled up to 1,024 tokens from its end, then 512 tokens are written. One pass, without MTP.

### RTX 4090: KV cache

| Model, context | KV cache | Size (GiB) | Saved on the card (GiB) | Expert cache (GiB) | Generation (tok/s) | Prompt (tok/s) | TTFT (s) | Card memory (GiB) | RAM (GiB) | Card (W) | Processor (W) | Tokens per joule |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Qwen3.8 27B, 32K | F16 | 2.00 | — | — | 41.6 | 3,120 | 10.2 | 20.2 | 1.0 | 320 | 53 | 0.11 |
| Qwen3.8 27B, 32K | Q8_0 | 1.06 | 0.8 | — | 41.8 | 3,077 | 10.3 | 19.4 | 1.0 | 355 | 53 | 0.10 |
| Qwen3.8 27B, 32K | Q4_0 | 0.56 | 1.3 | — | 41.6 | 3,076 | 10.3 | 18.9 | 0.9 | 351 | 53 | 0.10 |
| Qwen3.8 27B, 64K | F16 | 4.00 | — | — | 38.0 | 2,710 | 23.8 | 22.3 | 1.0 | 321 | 53 | 0.10 |
| Qwen3.8 27B, 64K | Q8_0 | 2.12 | 1.7 | — | 38.5 | 2,651 | 24.4 | 20.6 | 1.0 | 379 | 53 | 0.09 |
| Qwen3.8 27B, 64K | Q4_0 | 1.12 | 2.7 | — | 38.3 | 2,656 | 24.3 | 19.6 | 1.0 | 371 | 53 | 0.09 |
| Qwen4 35B-A3B, 32K | F16 | 0.78 | — | 15.6 | 128.8 | 4,822 | 6.6 | 22.6 | 21.0 | 214 | 53 | 0.48 |
| Qwen4 35B-A3B, 32K | Q8_0 | 0.42 | 0.0 | 15.9 | 128.1 | 4,811 | 6.6 | 22.6 | 20.9 | 212 | 53 | 0.48 |
| Qwen4 35B-A3B, 32K | Q4_0 | 0.22 | 0.0 | 16.1 | 127.8 | 4,812 | 6.6 | 22.6 | 21.0 | 211 | 53 | 0.48 |
| Qwen4 35B-A3B, 64K | F16 | 1.56 | — | 14.6 | 125.9 | 5,211 | 12.4 | 22.6 | 21.1 | 213 | 54 | 0.47 |
| Qwen4 35B-A3B, 64K | Q8_0 | 0.83 | 0.0 | 15.4 | 125.8 | 7,019 | 9.2 | 22.7 | 21.1 | 215 | 54 | 0.47 |
| Qwen4 35B-A3B, 64K | Q4_0 | 0.44 | 0.0 | 15.8 | 125.2 | 7,221 | 8.9 | 22.6 | 21.1 | 214 | 53 | 0.47 |

- **Speed**: the type of the cache changes generation by 1% at most. On Qwen3.8 27B, reading loses 1 to 2% with a quantized cache.
- **Memory**: on Qwen3.8 27B with 64K tokens, Q8_0 saves 1.7 GiB on the card and Q4_0 2.7. It is slightly less than the difference in cache size,
  since the compute buffers grow by 0.2 GiB.
- **Power**: on Qwen3.8 27B, the card draws 10 to 18% more with a quantized cache, for the same speed: 8 to 12% fewer tokens per joule.
- **Qwen4**: its KV cache is small, and `--moe-cache-fit` gives the memory it frees to the expert cache, without any gain in speed. The reading
  speeds at 64K do not depend on the type either: F16 came first and had to fetch the embeddings from the file.

### R9700: KV cache

| Model, context | Backend | KV cache | Size (GiB) | Saved on the card (GiB) | Generation (tok/s) | Prompt (tok/s) | TTFT (s) | Card memory (GiB) | RAM (GiB) | Card (W) | Processor (W) | Tokens per joule |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Qwen3.8 27B, 32K | Vulkan | F16 | 2.00 | — | 26.5 | 1,065 | 29.8 | 19.9 | 0.9 | 299 | 39 | 0.08 |
| Qwen3.8 27B, 32K | Vulkan | Q8_0 | 1.06 | 0.8 | 26.5 | 1,029 | 30.9 | 19.1 | 0.9 | 300 | 39 | 0.08 |
| Qwen3.8 27B, 32K | Vulkan | Q4_0 | 0.56 | 1.3 | 26.9 | 1,029 | 30.9 | 18.6 | 0.9 | 300 | 40 | 0.08 |
| Qwen3.8 27B, 32K | ROCm | F16 | 2.00 | — | 25.8 | 1,208 | 26.3 | 20.1 | 0.9 | 300 | 50 | 0.07 |
| Qwen3.8 27B, 32K | ROCm | Q8_0 | 1.06 | 0.8 | 26.4 | 1,181 | 26.9 | 19.3 | 0.8 | 300 | 50 | 0.08 |
| Qwen3.8 27B, 32K | ROCm | Q4_0 | 0.56 | 1.3 | 26.4 | 1,187 | 26.7 | 18.8 | 0.8 | 300 | 50 | 0.08 |
| Qwen3.8 27B, 64K | Vulkan | F16 | 4.00 | — | 24.3 | 952 | 67.8 | 21.9 | 1.0 | 300 | 40 | 0.07 |
| Qwen3.8 27B, 64K | Vulkan | Q8_0 | 2.12 | 1.6 | 24.5 | 904 | 71.4 | 20.3 | 1.0 | 300 | 39 | 0.07 |
| Qwen3.8 27B, 64K | Vulkan | Q4_0 | 1.12 | 2.6 | 25.1 | 906 | 71.2 | 19.3 | 1.0 | 300 | 39 | 0.07 |
| Qwen3.8 27B, 64K | ROCm | F16 | 4.00 | — | 23.1 | 1,034 | 62.4 | 22.2 | 0.9 | 300 | 50 | 0.07 |
| Qwen3.8 27B, 64K | ROCm | Q8_0 | 2.12 | 1.7 | 23.9 | 1,016 | 63.5 | 20.5 | 0.9 | 300 | 50 | 0.07 |
| Qwen3.8 27B, 64K | ROCm | Q4_0 | 1.12 | 2.7 | 24.2 | 1,018 | 63.4 | 19.5 | 0.9 | 300 | 50 | 0.07 |
| Qwen4 35B-A3B, 32K | Vulkan | F16 | 0.78 | — | 102.0 | 3,589 | 8.8 | 23.9 | 0.9 | 272 | 51 | 0.32 |
| Qwen4 35B-A3B, 32K | Vulkan | Q8_0 | 0.42 | 0.4 | 101.3 | 3,574 | 8.9 | 23.5 | 0.8 | 269 | 51 | 0.32 |
| Qwen4 35B-A3B, 32K | Vulkan | Q4_0 | 0.22 | 0.6 | 101.1 | 3,585 | 8.9 | 23.3 | 0.8 | 268 | 52 | 0.32 |
| Qwen4 35B-A3B, 32K | ROCm | F16 | 0.78 | — | 65.0 | 3,875 | 8.2 | 24.4 | 1.1 | 234 | 54 | 0.23 |
| Qwen4 35B-A3B, 32K | ROCm | Q8_0 | 0.42 | 0.3 | 60.2 | 3,910 | 8.1 | 24.1 | 1.0 | 259 | 53 | 0.19 |
| Qwen4 35B-A3B, 32K | ROCm | Q4_0 | 0.22 | 0.5 | 60.6 | 3,894 | 8.2 | 23.9 | 1.0 | 258 | 53 | 0.20 |
| Qwen4 35B-A3B, 64K | Vulkan | F16 | 1.56 | — | 98.9 | 3,433 | 18.8 | 24.8 | 0.8 | 269 | 52 | 0.31 |
| Qwen4 35B-A3B, 64K | Vulkan | Q8_0 | 0.83 | 0.7 | 98.1 | 3,418 | 18.9 | 24.1 | 0.8 | 270 | 50 | 0.31 |
| Qwen4 35B-A3B, 64K | Vulkan | Q4_0 | 0.44 | 1.1 | 98.6 | 3,417 | 18.9 | 23.7 | 0.8 | 270 | 50 | 0.31 |
| Qwen4 35B-A3B, 64K | ROCm | F16 | 1.56 | — | 63.3 | 3,757 | 17.2 | 25.3 | 1.1 | 234 | 53 | 0.22 |
| Qwen4 35B-A3B, 64K | ROCm | Q8_0 | 0.83 | 0.5 | 54.0 | 3,742 | 17.2 | 24.8 | 1.0 | 284 | 53 | 0.16 |
| Qwen4 35B-A3B, 64K | ROCm | Q4_0 | 0.44 | 0.9 | 55.1 | 3,743 | 17.2 | 24.4 | 1.1 | 283 | 53 | 0.16 |

- **Qwen4 with ROCm: keep F16.** With Q8_0 or Q4_0, generation is 7% slower with 32K tokens in context and 13 to 15% with 64K. The card then draws
  284 W instead of 234, for 26 to 27% fewer tokens per joule. Yet F16 only takes 0.5 GiB more than Q8_0.
- **This explains the slowdown of ROCm with a long context**: in Q8_0, generation loses 20% from 1K to 64K tokens, and a third to 120K. In F16, 64K
  tokens are only 6% slower than 1K in Q8_0, and [120K tokens 8%](#r9700-f16-and-the-best-batch).
- **Qwen4 with Vulkan: the type does not matter**, 1% at most. Vulkan stays 56 to 57% faster than ROCm, even in F16.
- **Qwen3.8 27B**: a quantized cache generates 0 to 5% faster and reads 2 to 5% slower. With 64K tokens, Q8_0 saves 1.6 to 1.7 GiB on the card and Q4_0
  2.6 to 2.7. Unlike on the RTX 4090, the power does not change: the card is always at its limit of 300 W.
- **Against the RTX 4090**, in F16 with 64K tokens: the 4090 generates 56% faster on Qwen3.8 27B and 27% on Qwen4 than the R9700 with Vulkan.

The effect of Q4_0 on the quality of the answers was not measured.

## Size of the expert cache

Qwen4 does not fit in 24 GB: about 19 GiB of experts stay in RAM, and the card keeps a copy of the most used ones. Eight questions of 512
tokens, then a prompt of 16K. The sizes set by hand use the batch of `--moe-cache-fit`, 8,192.

| Size | MTP | Expert cache (GiB) | Generation (tok/s) | Prompt of 512 (tok/s) | TTFT (s) | Generation after 16K (tok/s) | Card memory (GiB) | RAM (GiB) | Card (W) | Processor (W) | Tokens per joule | Tokens accepted |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2 GiB | without | 2.0 | 82.8 | 662 | 0.78 | 82.2 | 10.6 | 21.4 | 164 | 55 | 0.38 | — |
| 4 GiB | without | 4.0 | 101.3 | 709 | 0.73 | 100.7 | 12.6 | 21.3 | 180 | 55 | 0.43 | — |
| 8 GiB | without | 8.0 | 122.3 | 833 | 0.62 | 120.3 | 16.6 | 21.3 | 199 | 55 | 0.48 | — |
| 12 GiB | without | 12.0 | 130.2 | 1,084 | 0.48 | 127.2 | 20.6 | 21.2 | 207 | 55 | 0.50 | — |
| `--moe-cache-fit` | without | 14.0 | 134.9 | 1,289 | 0.40 | 129.3 | 22.6 | 21.8 | 213 | 54 | 0.51 | — |
| `--moe-cache-fit --fit-target 256` | without | 14.7 | 133.0 | 1,361 | 0.38 | 129.2 | 23.3 | 21.3 | 210 | 55 | 0.50 | — |
| `--moe-cache-fit --load-mode mmap` | without | 14.0 | 133.2 | 1,355 | 0.38 | 129.2 | 22.5 | 2.0 | 208 | 54 | 0.51 | — |
| 2 GiB | with | 2.0 | 79.2 | 635 | 0.81 | 81.0 | 14.8 | 23.6 | 161 | 57 | 0.36 | 49% |
| 4 GiB | with | 4.0 | 109.5 | 665 | 0.77 | 110.9 | 16.8 | 23.7 | 185 | 55 | 0.46 | 49% |
| 8 GiB | with | 8.0 | 157.4 | 794 | 0.65 | 157.4 | 20.8 | 23.6 | 225 | 55 | 0.56 | 49% |
| `--moe-cache-fit` | with | 12.1 | 175.1 | 963 | 0.54 | 178.8 | 22.9 | 23.4 | 239 | 56 | 0.59 | 48% |
| `--moe-cache-fit --fit-target 256` | with | 12.8 | 180.9 | 1,058 | 0.49 | out of memory | 23.5 | 22.8 | 244 | 54 | 0.61 | 49% |

- **The whole card for the model: `--moe-cache-fit`.** Past 12 GiB, the gain is small: 2 to 4%.
- **A shared card: 8 GiB**, 91% of the speed for 6 GiB less. With 4 GiB, 75% of the speed for 10 GiB less.
- **MTP needs a large cache**: it costs 4% with 2 GiB, then brings 8% with 4, 29% with 8 and 30% with `--moe-cache-fit`.
- **No smaller margin**: 256 MiB instead of 1,024 bring nothing without MTP. With MTP, the card runs out of memory on the prompt of 16K.
- **`--load-mode mmap`**: the experts stay in the file cache instead of a locked copy. The speed is the same, but if other programs need this memory,
  the experts will have to be read again from the SSD.
- **With MTP, the sizes set by hand take 2.2 GiB too much on the card**: `-ub 8192` also applies to the MTP model. Add `--spec-draft-n-ubatch 512`,
  as `--moe-cache-fit` does.
- With MTP, a cache of 12 GiB is what `--moe-cache-fit` picks.
- Without an expert cache, [the measurements of December 25](rtx-4090.md#models-larger-than-the-card) give 120 tok/s, 132 with MTP, on other
  questions.

The rows `--moe-cache-fit` come from the two series above: requests sent one at a time, with eight slots that take 0.4 GiB from the cache, then
the prompt of 16K.

## Batch

One pass, with prompts of 4K, 16K and 32K tokens, on Qwen4.

### RTX 4090: batch

`--ubatch-size` is set by hand and `--moe-cache-fit` picks the rest.

| `--ubatch-size` | Expert cache (GiB) | Compute buffers (GiB) | Prompt of 4K (tok/s) | of 16K | of 32K | TTFT, 4K (s) | 16K | 32K | Generation (tok/s) | Card memory (GiB) | RAM (GiB) | Card (W) | Processor (W) | Tokens per joule |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 512 | 16.3 | 0.5 | 2,083 | 1,815 | 1,628 | 2.0 | 9.0 | 20.1 | 128.8 | 22.6 | 20.5 | 214 | 54 | 0.49 |
| 1,024 | 16.3 | 0.6 | 3,294 | 3,131 | 3,093 | 1.2 | 5.2 | 10.6 | 130.8 | 22.6 | 20.6 | 215 | 54 | 0.49 |
| 2,048 | 16.1 | 1.0 | 4,677 | 4,621 | 4,643 | 0.9 | 3.6 | 7.1 | 128.9 | 22.9 | 20.7 | 192 | 54 | 0.53 |
| 4,096 | 15.4 | 1.4 | 6,319 | 6,090 | 5,938 | 0.7 | 2.7 | 5.5 | 128.4 | 22.6 | 20.9 | 209 | 54 | 0.49 |
| 8,192 | 14.0 | 2.7 | 5,575 | 6,744 | 6,658 | 0.7 | 2.4 | 4.9 | 129.5 | 22.6 | 21.5 | 215 | 54 | 0.48 |

- **The larger the batch, the faster the reading**: the experts that a batch needs are copied to the card once per batch. On 16K and 32K
  tokens, 8,192 is 11 and 12% faster than 4,096.
- For prompts of 4K tokens, 4,096 is enough.
- Generation and card memory do not change: the expert cache takes what the batch leaves.

The prompts of 16K and 32K of the last row are the second and third passes of the long contexts: like the other rows, they read a text whose
embeddings are already in RAM.

### R9700: batch

| Backend | `--ubatch-size` | Compute buffers (GiB) | Prompt of 4K (tok/s) | of 16K | of 32K | TTFT, 4K (s) | 16K | 32K | Generation (tok/s) | Card memory (GiB) | RAM (GiB) | Card (W) | Processor (W) | Tokens per joule |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Vulkan | 512 | 0.2 | 3,021 | 3,091 | 2,997 | 1.4 | 5.3 | 10.9 | 100.0 | 24.4 | 0.7 | 238 | 53 | 0.34 |
| Vulkan | 1,024 | 0.4 | 3,581 | 3,632 | 3,506 | 1.1 | 4.5 | 9.4 | 99.5 | 24.6 | 0.8 | 238 | 48 | 0.34 |
| Vulkan | 2,048 | 0.7 | 3,655 | 3,681 | 3,561 | 1.1 | 4.5 | 9.2 | 100.3 | 25.0 | 1.0 | 269 | 50 | 0.31 |
| Vulkan | 4,096 | 1.5 | 3,994 | 3,819 | 3,746 | 1.0 | 4.3 | 8.8 | 99.2 | 26.0 | 1.0 | 237 | 53 | 0.34 |
| Vulkan | 8,192 | 3.1 | 4,049 | 3,826 | 3,774 | 1.0 | 4.3 | 8.7 | 99.7 | 27.9 | 1.5 | 238 | 52 | 0.34 |
| ROCm | 512 | 0.6 | 3,438 | 3,285 | 3,237 | 1.2 | 5.0 | 10.1 | 62.8 | 25.1 | 0.9 | 246 | 54 | 0.20 |
| ROCm | 1,024 | 0.8 | 3,902 | 3,894 | 3,823 | 1.1 | 4.2 | 8.6 | 62.4 | 25.5 | 1.0 | 245 | 54 | 0.20 |
| ROCm | 2,048 | 1.4 | 3,913 | 3,622 | 3,748 | 1.0 | 4.5 | 8.7 | 62.9 | 26.2 | 1.2 | 258 | 51 | 0.19 |
| ROCm | 4,096 | 2.2 | 3,809 | 3,874 | 3,794 | 1.1 | 4.2 | 8.6 | 62.5 | 27.3 | 1.2 | 244 | 54 | 0.20 |
| ROCm | 8,192 | 4.5 | 3,826 | 3,585 | 3,652 | 1.1 | 4.6 | 9.0 | 62.7 | 30.1 | 1.8 | 244 | 54 | 0.20 |

- **Vulkan: 4,096.** It reads 4 to 9% faster than 2,048, for 0.9 GiB more on the card. 8,192 adds 1% at most, for 1.9 GiB more.
- **ROCm: 1,024 is enough.** From 1,024 to 8,192, the speeds are within 9% of one another, without a trend.
- **The default of 512 is the slowest**: the best batch reads 24 to 34% faster with Vulkan, 14 to 19% with ROCm. Each with its best batch, the two
  backends read at the same speed, within 4%.
- **There is less at stake than on the RTX 4090**, which has to copy the experts to the card for each batch: on 32K tokens, 8,192 reads 4.1 times faster
  than 512 there, and 1.3 times here with Vulkan.
- Generation does not depend on the batch.

For the batch of 2,048, the prompts of 16K and 32K are the ones of the long contexts.

## Reproduce

```sh
sudo protocol/server-tests.py --bin /home/llm/llama.cpp/build/bin/llama-server --models-dir /home/llm/models --output <folder>
sudo protocol/server-tests.py --bin /home/llm/llama.cpp/build/bin/llama-server --models-dir /home/llm/models --output <folder> \
  --device ROCm0 --fits --stages context,concurrent,kv,batch,tuned,unified,reuse   # R9700; with Vulkan0, add corners
sudo CTX_MEASURE=131072 ./bench-spec.sh protocol/results/geforce-rtx-4090/extended/server-qwen4-64k/list.txt <folder>
sudo CTX_MEASURE=131072 ./bench-spec.sh protocol/results/geforce-rtx-4090/extended/server-heretic-mtp/list.txt <folder>
sudo CTX_MEASURE=65536 ./bench-spec.sh protocol/results/radeon-ai-pro-r9700/extended/server-mtp-64k/list.txt <folder>
```

`--passes 3` repeats each test three times. The expert cache tests are for NVIDIA cards only.

Data: in `protocol/results/geforce-rtx-4090/`, `server-tests/`, `extended/server-qwen4-64k/` and `extended/server-heretic-mtp/`; the startup log of the
server with eight slots and no MTP is missing. In `protocol/results/radeon-ai-pro-r9700/`, `server-tests/` and `extended/server-mtp-64k/`;
`slots-apart.jsonl` holds the first series with ROCm.
