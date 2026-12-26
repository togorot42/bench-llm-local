# Radeon AI PRO R9700, December 25 and 26, 2026

Same machine and same files as the [common protocol](protocol.md), llama.cpp b13704, except `llama-server`, in b13665 as for the B70.
Program: `protocol/extended.py`.

## Conclusions

- **Lower the power limit.** From 300 to 210 W, generation loses 1 to 5%, prompt processing 10 to 14%, and each joule produces 20 to 41% more
  tokens. At 270 W, generation loses less than 1%.
- **Vulkan for one user, ROCm for many.** On the MoE models, Vulkan generates 23 to 38% faster with a single request. ROCm takes the lead
  between 8 and 16 concurrent requests; at 32, it produces 18 to 47% more tokens, on every model.
- **Long context.** With 65,536 tokens in context, generation loses 17 to 36%.
- **Quantization.** On Qwen3.6 35B, a MoE, going from Q4 (22 GB) to IQ2 (11 GB) only brings about 20% more speed.
- **A batch of 2,048 for MoE models**: they read prompts 16 to 30% faster than with the default of 512. For Qwen4 with Vulkan, 4,096 brings another 4 to
  9%.
- **With ROCm, keep the KV cache in F16.** Without MTP, Qwen4 generates 17% faster than in Q8_0 with 64K tokens in context, 38% with 120K. With Vulkan,
  the type hardly matters.
- **Qwen4 with short prompts, up to four users: Vulkan and MTP.** See [below](#qwen4-under-load).
- **Qwen4 after a long prompt: it depends on the length of the answer**, since MTP reads more slowly. With 120K tokens read for the first time: Vulkan
  without MTP up to about 800 tokens written, ROCm with MTP from there to 3,600, Vulkan with MTP beyond. [Detail](#short-or-long-answer).
- **In a conversation, the prompt cache removes the wait**: after 120K tokens, the next answer starts in 0.1 to 0.3 seconds instead of 36 to 45.
  [Detail](server-tests.md#r9700-prompt-cache).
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
| Qwen3.8 27B Heretic | 32.9 → 73.3 | 32.5 → 65.8 | 64 to 66% |
| Qwen4 | 103.0 → 127.1 | 64.5 → 106.6 | 46% |
| Qwen4 uncensored | 106.9 → 129.1 | 73.2 → 115.7 | 45 to 47% |
| Mistral 5 Nano IQ3, expert cache | — | 56.8 → 62.5 | 38% |
| Mistral 5 Nano IQ3, no cache | 50.8 → 44.5 | 54.7 → 49.2 | 36% |
| Mistral 5 Nano Q4, expert cache | — | 50.7 → 61.1 | 38% |
| Mistral 5 Nano Q4, no cache | 36.9 → 38.6 | 41.7 → 41.7 | 37 to 38% |

- **Turn it on for the 27B models and Qwen4.** Vulkan stays ahead of ROCm with MTP, but the gap on Qwen4 falls to 12 to 19%.
- **Compared with the Arc Pro B70, also with MTP and its best backend**: 33% faster on both versions of Qwen4 (127 and 129 tok/s against 96 and
  97), within 5% on the 27B models ([every card and every backend](mtp.md)).
- **On Mistral 5 Nano, only with the expert cache**: +10% in IQ3, +21% in Q4. Without it, MTP costs 10 to 12% in IQ3 and brings nothing certain in Q4:
  0% with ROCm, 4% with Vulkan but with faster RAM.
- **Processing a long prompt gets slower**: 1 to 4% on the 27B models, 4 to 16% on Qwen4, 17 to 26% on Mistral with ROCm.
- **The gain depends on the text**: on Qwen4 with Vulkan, 24 to 33% on code or a calculation, 6 to 14% on an explanation in French.
- The processor threads are kept awake in all the measurements with MTP. Without MTP, Qwen4 and the 27B models use the default setting: they
  fit entirely on the card and do not depend on it. For Qwen3.6 27B, the file with the MTP layer is not the one measured without MTP, with
  the same quantization.
- The processor governor was `performance` for the measurements without MTP and `powersave` for those with it, except Heretic and Mistral Q4 with
  Vulkan, measured on December 26 with `performance`. Three configurations repeated with `performance` give the same speeds within 1%.

## Qwen4 under load

`llama-server` with 131,072 tokens reserved and a batch of 2,048, prompts that are really this long, then several requests at once. One pass, December 26.

| | Vulkan | Vulkan, MTP | ROCm | ROCm, MTP |
|---|---:|---:|---:|---:|
| Generation with 1K tokens in context (tok/s) | 103.4 | 128.2 | 67.3 | 111.7 |
| Generation with 120K tokens (tok/s) | 94.1 | 123.5 | 44.9 | 99.0 |
| Prompt of 120K tokens (tok/s) | 3,193 | 2,724 | 3,468 | 3,153 |
| First token with 120K tokens (s) | 38.5 | 45.1 | 35.4 | 39.0 |
| 1 request, total (tok/s) | 100 | 123 | 67 | 106 |
| 2 requests | 150 | 166 | 120 | 145 |
| 4 requests | 223 | 232 | 202 | 210 |
| 8 requests | 282 | 270 | 255 | 274 |

- **Vulkan with MTP** is the best choice up to four requests at once with short prompts. With eight, MTP costs 4% with Vulkan.
- **ROCm without MTP loses a third of its speed** between 1K and 120K tokens, Vulkan 9%. The KV cache in Q8_0 is the reason: in F16, ROCm only loses 8%.
- **Vulkan and MTP: F16 or a batch of 4,096, not both.** Together, they overflow the card with 120K tokens and generation falls to 67 tok/s. Each of them
  alone fits: 126 and 121 tok/s.
- **Several users: `--kv-unified`.** Otherwise, requests whose slots do not follow one another may run at half the speed.
- Every length, energy, memory and the comparison with the RTX 4090: [Qwen4 under load](server-tests.md).
- Uncensored Qwen4 and Heretic with MTP and 65,536 tokens reserved, against the RTX 4090 and the two RTX 5060 Ti: [three configurations in the same
  conditions](server-tests.md#three-configurations-in-the-same-conditions).

### Short or long answer?

Seconds until the last token, reading included, with the quickest KV cache type and batch for each case:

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

- With 64K tokens, Vulkan with MTP finishes first from about 1,400 tokens written; below, Vulkan without MTP and ROCm with MTP are level.
- If the length is not known, **ROCm with MTP in F16** stays within 6% of the best with 120K tokens.
- In a conversation, the text is only read once: add up all the answers. [Prompt cache](server-tests.md#r9700-prompt-cache).
- Energy and the RTX 4090: [whole requests](server-tests.md#response-time-and-energy-of-a-whole-request).

## Batch size and KV cache

Five models that fit on the card, with `llama-bench`. Batch: a prompt of 4,096 tokens (`-b 4096 -ub N`), in tokens read per second. KV cache: tokens
generated per second with 4,096 tokens in context.

| Model | Backend | Batch of 512 (default) | 1,024 | 2,048 | 4,096 | 2,048 against 512 | Cache in F16 (default) | in Q8_0 | Difference |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| gpt-oss 20B | ROCm | 6,212 | 6,857 | 7,337 | 6,910 | +18% | 144.0 | 137.3 | −5% |
| gpt-oss 20B | Vulkan | 6,147 | 6,523 | 7,112 | 6,806 | +16% | 176.2 | 169.3 | −4% |
| Qwen3.6 35B-A3B | ROCm | 4,703 | 5,801 | 6,043 | 5,785 | +28% | 99.4 | 98.4 | −1% |
| Qwen3.6 35B-A3B | Vulkan | 4,335 | 5,245 | 5,614 | 5,876 | +30% | 137.0 | 134.1 | −2% |
| Gemma 4 26B-A4B | ROCm | 4,542 | 5,236 | 5,371 | 5,478 | +18% | 88.7 | 88.5 | 0% |
| Gemma 4 26B-A4B | Vulkan | 4,259 | 5,168 | 5,427 | 5,381 | +27% | 114.0 | 106.5 | −7% |
| Qwen3.5 9B | ROCm | 4,039 | 4,073 | 3,971 | 3,829 | −2% | 94.3 | 93.7 | −1% |
| Qwen3.5 9B | Vulkan | 3,943 | 3,956 | 3,898 | 3,848 | −1% | 92.3 | 91.4 | −1% |
| Qwen3.8 27B | ROCm | 1,364 | 1,370 | 1,361 | 1,327 | 0% | 28.3 | 28.2 | 0% |
| Qwen3.8 27B | Vulkan | 1,168 | 1,220 | 1,231 | 1,228 | +5% | 28.8 | 28.6 | −1% |

- **Set `--ubatch-size` to 2,048 for MoE models.** The two dense ones hardly depend on it.
- **Going up to 4,096 changes reading by −6 to +5%**, depending on the model and the backend.
- **With 4K tokens in context, F16 is never slower than Q8_0.** The difference only exceeds 3% on gpt-oss 20B, and on Gemma 4 26B with Vulkan.
- The same tests on the [RTX 4090](rtx-4090.md#batch-size-and-kv-cache): 2,048 is the best choice there too, but 4,096 is 5 to 15% slower.

Then with `llama-server`, longer contexts and Qwen4, on December 26. One pass, without MTP. Tokens generated per second with a full context:

| Model, context | Backend | F16 | Q8_0 | Q4_0 |
|---|---|---:|---:|---:|
| Qwen4, 32K | Vulkan | 102.0 | 101.3 | 101.1 |
| Qwen4, 32K | ROCm | 65.0 | 60.2 | 60.6 |
| Qwen4, 64K | Vulkan | 98.9 | 98.1 | 98.6 |
| Qwen4, 64K | ROCm | 63.3 | 54.0 | 55.1 |
| Qwen3.8 27B, 32K | Vulkan | 26.5 | 26.5 | 26.9 |
| Qwen3.8 27B, 32K | ROCm | 25.8 | 26.4 | 26.4 |
| Qwen3.8 27B, 64K | Vulkan | 24.3 | 24.5 | 25.1 |
| Qwen3.8 27B, 64K | ROCm | 23.1 | 23.9 | 24.2 |

Qwen4 with the KV cache in F16 and the best batch (4,096 with Vulkan, 1,024 with ROCm), against Q8_0 and 2,048. Tokens generated per second:

| Context | Setting | Vulkan | Vulkan, MTP | ROCm | ROCm, MTP |
|---|---|---:|---:|---:|---:|
| 64K | Q8_0, 2,048 | 95.9 | 128.0 | 54.0 | 107.0 |
| 64K | F16, best batch | 96.5 | 130.4 | 63.5 | 104.4 |
| 120K | Q8_0, 2,048 | 94.1 | 123.5 | 44.9 | 99.0 |
| 120K | F16, best batch | 94.3 | 66.7 | 61.8 | 104.0 |

Prompt tokens per second, Qwen4:

| Prompt | Backend | Batch of 512 | 1,024 | 2,048 | 4,096 | 8,192 |
|---|---|---:|---:|---:|---:|---:|
| 4K | Vulkan | 3,021 | 3,581 | 3,655 | 3,994 | 4,049 |
| 4K | ROCm | 3,438 | 3,902 | 3,913 | 3,809 | 3,826 |
| 16K | Vulkan | 3,091 | 3,632 | 3,681 | 3,819 | 3,826 |
| 16K | ROCm | 3,285 | 3,894 | 3,622 | 3,874 | 3,585 |
| 32K | Vulkan | 2,997 | 3,506 | 3,561 | 3,746 | 3,774 |
| 32K | ROCm | 3,237 | 3,823 | 3,748 | 3,794 | 3,652 |

- **Qwen4 with ROCm: F16.** In Q8_0, it loses 7% with 32K tokens, 15% with 64K and 27% with 120K, and the card draws 284 to 299 W instead of 231 to 234.
  F16 takes 0.5 GiB more. With MTP, the type hardly matters.
- **Qwen3.8 27B**: a quantized cache generates 0 to 5% faster, but reads 2 to 5% slower. With 64K tokens, Q8_0 saves 1.6 to 1.7 GiB, Q4_0 2.6 to 2.7.
- **Qwen4 with Vulkan: a batch of 4,096.** With ROCm, 1,024 is enough.
- Memory, power and the RTX 4090: [KV cache](server-tests.md#r9700-kv-cache), [batch](server-tests.md#r9700-batch), [F16 up to 120K
  tokens](server-tests.md#r9700-f16-and-the-best-batch), [`--kv-unified`](server-tests.md#r9700-one-kv-cache-for-all-the-slots).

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
- RAM ran at 5,600 MT/s on December 25 and at 6,000 on December 26. The models measured on December 26 fit on the card, except Mistral Q4 with Vulkan and
  MTP: its gain of 4% may come from there.
- Power comes from the sensors of the card and of the processor, not from a measurement at the wall.

Raw measurements: `protocol/results/radeon-ai-pro-r9700/extended/`. The `server-offload` folder holds the settings tried to find the cause,
`server-spin` the measurements repeated with the threads kept awake, `server-mtp`, `server-mtp-64k` and `server-mtp-nano-q4` the measurements with
MTP. Qwen4 under load, long KV caches and batch of Qwen4: `protocol/results/radeon-ai-pro-r9700/server-tests/`.
