# Two RTX 5060 Ti 16 GB, December 25, 2026

One card alone, then both together, in the same machine and with the same files as the [common protocol](protocol.md). llama.cpp b13704 for
`llama-bench`, b13665 for `llama-server`.

## Conclusions

- **With two cards, choose `--split-mode tensor`.** It generates 27 to 83% faster than `layer`, the default.
- **`tensor` and MTP add up**: Qwen3.8 27B goes from 21.5 to 88.3 tok/s, Qwen3.6 27B from 23.5 to 98.6.
- **With these settings, the pair is 15 to 40% ahead** of the better of the two 32 GB cards, B70 or R9700, on the four models that can be
  compared.
- **Without them, it is behind** on the dense 27B models: 6 to 22% slower than the B70.
- **A single card is enough for Qwen3.8 27B in Q3**: 30 tok/s, 61 with MTP, with a context of 32,768 tokens.
- **For many requests, one copy of the model per card**: 44% more throughput on gpt-oss 20B with 32 requests.

## Hardware

| | |
|---|---|
| Cards | Two Gigabyte RTX 5060 Ti 16 GB (subsystem `1458:41bb`, BIOS 98.06.4E.80.2B), GDDR7, 180 W each |
| Link | PCIe 5.0 x8 for each card, in the two slots wired to the processor |
| Machine | Ryzen 9 9950X3D, 2 × 32 GB of DDR5 at 5,600 MT/s, 1,200 W power supply, Debian 13, kernel 7.3.8 |
| Driver | NVIDIA 620.70.10, open modules |

## `layer` or `tensor`

`llama-bench`, empty context, three measurements per test. Power is that of both cards.

| Model | `layer` | `tensor` | Generation | Power | Tokens per joule | Prompt of 4,096 tokens |
|---|---:|---:|---:|---:|---:|---:|
| gpt-oss 20B | 138.1 | 222.2 | +61% | 179 → 263 W | +9% | 0% |
| Qwen3.5 9B | 76.7 | 132.9 | +73% | 189 → 297 W | +10% | 0% |
| Gemma 4 26B-A4B | 100.5 | 127.5 | +27% | 163 → 234 W | −12% | −10% |
| Qwen3.6 35B-A3B | 125.3 | 166.3 | +33% | 158 → 224 W | −7% | −10% |
| Qwen3.8 27B | 21.6 | 39.6 | +83% | 176 → 288 W | +12% | +7% |

- With `layer`, each card holds its own layers and waits for the other: for a single user, two cards do not generate faster than one. A long
  prompt is usually processed 27 to 31% faster, except on Gemma 4 E4B (−22%).
- `row` does not exist for CUDA in these versions: "device CUDA0 does not support split buffers".

## `llama-server`

Tokens generated per second, mean of six answers. Context of 65,536 tokens, 131,072 for Qwen4 and Mistral.

| Model | `layer` | `layer` and MTP | `tensor` | `tensor` and MTP |
|---|---:|---:|---:|---:|
| Qwen3.8 27B | 21.5 | 52.6 | 39.3 | **88.3** |
| Qwen3.6 27B | 23.5 | 58.5 | not measured | **98.6** |
| Qwen3.8 27B Heretic (uncensored) | 25.0 | not measured | 45.1 | **101.9** |
| Qwen3.8 27B Turbo | 23.0 | 45.1 | not measured | not measured |
| Qwen4 uncensored | 105.7 | 121.8 | 121.1 | **148.8** |
| Qwen4 | 94.1 | 106.9 | not measured | not measured |
| gpt-oss 20B | 131.8 | not applicable | **207.6** | not applicable |

- `tensor` and MTP together on uncensored Qwen4: with a context of 131,072 tokens, the server starts, then runs out of memory on the first
  question. The measurement uses 65,536.
- In `tensor` mode, llama.cpp cannot fit the model to the free memory (`--fit`): you have to choose the context yourself.
- For reference, the RTX 4090 generates 102.3 tok/s on Qwen3.8 27B with MTP and 184.2 on uncensored Qwen4, in the same machine:
  [results](rtx-4090.md). With the same context and the same batch as the pair: [190.5 on uncensored Qwen4 and 116.1 on
  Heretic](server-tests.md#three-configurations-in-the-same-conditions).

### Mistral 5 Nano, which overflows into RAM

| Setting | IQ3 | Q4 |
|---|---:|---:|
| Default | 6.4 | 6.9 |
| Threads kept awake (`GOMP_SPINCOUNT=3000000` or `OMP_WAIT_POLICY=active`) | 54.9 | 43.6 |
| Expert cache | **60.0** | **54.6** |
| Expert cache and MTP | 58.3 | 53.8 |

### A single card

| Model | Context | Generation |
|---|---:|---:|
| gpt-oss 20B | 65,536 | 132.7 |
| Qwen3.5 9B | 65,536 | 75.5 |
| Devstral Small 2 24B | 16,384 | 28.0 |
| Qwen3.8 27B Q3 | 32,768 | 30.2 |
| Qwen3.8 27B Q3 and MTP | 32,768 | 61.0 |
| Gemma 4 26B-A4B Q4, overflows into RAM | 65,536 | 77.2 |
| Qwen3.6 35B-A3B Q4, overflows into RAM | 65,536 | 89.0 |

## Several requests, two models

Tokens generated per second in total, each request reading 512 tokens and writing 128:

| Model | 1 | 2 | 4 | 8 | 16 | 32 |
|---|---:|---:|---:|---:|---:|---:|
| gpt-oss 20B, split (`layer`) | 135 | 229 | 330 | 402 | 821 | 1,139 |
| gpt-oss 20B, one copy per card | — | 272 | 460 | 659 | 794 | 1,637 |
| Qwen3.5 9B, split | 76 | 147 | 276 | 505 | 811 | 1,040 |
| Gemma 4 26B-A4B, split | 98 | 169 | 271 | 387 | 575 | 792 |
| Qwen3.6 35B-A3B, split | 125 | 216 | 337 | 484 | 646 | 809 |
| Qwen3.8 27B, split | 22 | 42 | 81 | 148 | 248 | 356 |

With 16 requests, split gpt-oss is level with the two copies. `tensor` was not measured with several requests.

Two different models, one per card, do not get in each other's way: gpt-oss 20B generates 130.6 tok/s alone and 130.4 while the other one
works, Qwen3.8 27B in Q3 with MTP 65.5 and 65.3. Prompt processing does not slow down either. Measurement: `protocol/two-models.py`.

## Limits

- A single pass, whereas the R9700 had four more. Three measurements in each test.
- Long context, beyond 16,384 tokens, was not measured.
- `tensor` was only tried on the models of the first two tables. Among the other cards, Heretic was only
  measured with MTP on the RTX 4090.
- When first installed, one of the two cards dropped off the PCIe bus three times. Since the two cards were swapped, there has been no error:
  probably a bad contact. The single-card measurements made before the swap used the other card, which stayed stable. Those of the pair were
  all made after it.

## Reproduce

```sh
CARDS=2 BACKENDS=cuda protocol/measure.sh     # common protocol, split across the two cards
protocol/extended.py --cards 2 --backends cuda --stages split,concurrent,server,spin,mtp
sudo CTX_MEASURE=131072 ./bench-spec.sh protocol/results/2-x-geforce-rtx-5060-ti/extended/server-tensor/list.txt <folder>
sudo protocol/two-models.py <folder>
```

Data: `protocol/results/geforce-rtx-5060-ti/` and `protocol/results/2-x-geforce-rtx-5060-ti/`.
