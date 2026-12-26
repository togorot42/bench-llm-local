# RTX 4090: Qwen4 under load, December 26, 2026

`llama-server` (llama.cpp b13665) on the RTX 4090, in the [same machine](rtx-4090.md#hardware) as every other measurement: contexts that are
really full, several requests at once, KV cache, expert cache, batch, then a comparison with the two RTX 5060 Ti in the same conditions.

## Conclusions

- **One or two users: `--moe-cache-fit` and MTP.** 175 tok/s on short questions, still 160 with 120K tokens in context.
- **Four users or more: no MTP.** With eight requests at once, 437 tok/s in total without it, 207 with it.
- **Let `--moe-cache-fit` choose the size of the expert cache.** If the card has to be shared, 8 GiB keep 91% of the speed and free 6 GiB.
- **Short of RAM? Add `--load-mode mmap`**: the same speed, with 2 GiB taken instead of 22 (measured without MTP).
- **Keep the batch of 8,192 that `--moe-cache-fit` picks**: it reads a prompt of 32K tokens 4.1 times faster than the default of 512.
- **KV cache: F16 as long as it fits.** Q8_0 and Q4_0 save memory, not time, and the card draws more power on Qwen3.8 27B.
- **Against the two RTX 5060 Ti in the same conditions, with MTP**: 28% faster on uncensored Qwen4, 14% on Qwen3.8 27B Heretic.

## Method

- **Prompts**: the documentation of llama.cpp, in English, cut to the exact number of tokens, then a question. Nothing is kept from one request to
  the next. Each answer has 512 tokens, 128 in the batch tests. Temperature 0.6, top-p 0.95, top-k 20.
- **Qwen4**: UD-Q4_K_M, 131,072 tokens reserved, KV cache in Q8_0, flash attention, 16 threads kept awake and `--moe-cache-fit`, unless stated
  otherwise.
- **Speeds** come from the server. The time to first token (TTFT) is seen by the client.
- **Power** comes from the energy counters of the card and of the processor while the answer is written; for several requests at once, from the
  first request to the last token. Tokens per joule count both.
- **Memory**: highest reading on the card; for the RAM, drop in available memory since the start of the server. The file cache is not counted, since
  Linux can take it back.
- **Passes**: three for the long contexts and the requests at once, one for the rest.
- **The first reading is slower.** Qwen4 leaves 11 GiB of embeddings in its file and fetches them as tokens appear. Without MTP, the first of the
  three passes reads 10 to 23% slower than the next two.

## Long context: up to 120K tokens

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

## From 1 to 8 requests at once

Eight requests of 512 tokens, sent in groups of 1, 2, 4 and 8 to a server with eight slots of 16,384 tokens. Mean of three passes. The total
includes the reading of the prompts.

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

## Against the two RTX 5060 Ti

The same test as in the other reports (`bench-spec.sh`): six short questions, then a prompt of about 11,000 tokens. Context of 65,536 tokens, KV
cache in Q8_0. The rows of the pair and the ones without MTP date from December 25.

### Qwen4 uncensored, Q4_K_M

| Card | Setting | Generation (tok/s) | After 11,000 tokens (tok/s) | Prompt (tok/s) | TTFT, 11,000 tokens (s) | Card memory (GiB) | RAM (GiB) | Card (W) | Processor (W) | Tokens per joule | Tokens accepted |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| RTX 4090 | expert cache, MTP, batch of 2,048 | 190.5 | 159.4 | 3,915 | 2.8 | 22.8 | 21.6 | 231 | 54 | 0.67 | 46% |
| Two RTX 5060 Ti | `tensor`, MTP, batch of 2,048 | 148.8 | 126.5 | 3,418 | 3.2 * | 28.7 | 3.1 | 218 | 57 | 0.54 | 47% |
| RTX 4090 | expert cache, MTP, batch of 8,192 | 184.4 | 168.3 | 4,847 | 2.3 | 23.2 | 22.3 | 230 | 57 | 0.64 | 46% |

With the same batch, the RTX 4090 generates 28% faster, 26% after a long prompt, and reads 15% faster. With the batch of 8,192 that
`--moe-cache-fit` picks, it reads 42% faster. The model does not fit in its 24 GB: it takes 22 GiB of RAM, against 3 for the pair.

### Qwen3.8 27B Heretic, Q4_K_M

| Card | Setting | Generation (tok/s) | After 11,000 tokens (tok/s) | Prompt (tok/s) | TTFT, 11,000 tokens (s) | Card memory (GiB) | RAM (GiB) | Card (W) | Processor (W) | Tokens per joule | Tokens accepted |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| RTX 4090 | MTP | 116.1 | 111.6 | 3,123 | 3.5 | 19.9 | 3.3 | 309 | 53 | 0.32 | 65% |
| Two RTX 5060 Ti | `tensor`, MTP | 101.9 | 108.9 | 1,451 | 7.5 * | 20.6 | 3.8 | 260 | 57 | 0.32 | 67% |
| RTX 4090 | without MTP | 52.7 | 50.7 | 3,262 | 3.4 * | 18.8 | 2.8 | 356 | 54 | 0.13 | — |
| Two RTX 5060 Ti | `tensor`, without MTP | 45.1 | 43.0 | 1,537 | 7.1 * | 19.2 | 3.2 | 306 | 56 | 0.12 | — |

The RTX 4090 generates 14% faster and reads 2.2 times faster, for as many tokens per joule. MTP multiplies its speed by 2.2.

\* Computed from the reading speed: the TTFT was not recorded on December 25.

## KV cache: F16, Q8_0 and Q4_0

The context is filled up to 1,024 tokens from its end, then 512 tokens are written. One pass, without MTP.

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
- The effect of Q4_0 on the quality of the answers was not measured.
- F16 against Q8_0 on five models, with 4K tokens in context: [RTX 4090](rtx-4090.md#batch-size-and-kv-cache).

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

`--ubatch-size` is set by hand and `--moe-cache-fit` picks the rest. One pass.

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
- For models that fit on the card, 2,048 is the best choice: [five models](rtx-4090.md#batch-size-and-kv-cache).
- Generation and card memory do not change: the expert cache takes what the batch leaves.

The prompts of 16K and 32K of the last row are the second and third passes of the long contexts: like the other rows, they read a text whose
embeddings are already in RAM.

## Reproduce

```sh
sudo protocol/server-tests.py --bin /home/llm/llama.cpp/build/bin/llama-server --models-dir /home/llm/models --output <folder>
sudo CTX_MEASURE=131072 ./bench-spec.sh protocol/results/geforce-rtx-4090/extended/server-qwen4-64k/list.txt <folder>
sudo CTX_MEASURE=131072 ./bench-spec.sh protocol/results/geforce-rtx-4090/extended/server-heretic-mtp/list.txt <folder>
```

`--passes 3` repeats each test three times. NVIDIA cards only.

Data: `protocol/results/geforce-rtx-4090/server-tests/`, `extended/server-qwen4-64k/` and `extended/server-heretic-mtp/`. The startup log of the
server with eight slots and no MTP is missing.
