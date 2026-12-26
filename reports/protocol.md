# Common protocol: Arc Pro B70 and Radeon AI PRO R9700, December 24 and 25, 2026

Same machine, same files, same llama.cpp version. 168 tests per card, no failure.

Two RTX 5060 Ti, then an RTX 4090, went through the same protocol afterwards: [5060 Ti](rtx-5060-ti.md), [4090](rtx-4090.md).

## Hardware and versions

| | |
|---|---|
| Machine | Ryzen 9 9950X3D, 2 × 32 GB of DDR5 at 5,600 MT/s, Debian 13, kernel 7.3.8 |
| Arc Pro B70 | 32 GB, limit of 312 W, PCIe 5.0 x16 |
| Radeon AI PRO R9700 | Gigabyte GV-R9700AI TOP-32GD revision 1.1, 32 GB, limit of 300 W, PCIe 5.0 x16 |
| llama.cpp | b13704 (reference), b13665 (control, four models) |
| Backends | SYCL (oneAPI 2026.2) and Vulkan on the B70, ROCm 10.2 and Vulkan on the R9700; Mesa 26.1.6 |

## Method

`llama-bench`, whole model on the card, flash attention on, three measurements per test: prompts of 512 then 4,096 tokens, generation of
128 tokens, with an empty context then with 16,384 tokens. Llama 2 7B follows the settings of the public llama.cpp tables.

## Conclusions

- **Generation.** With the best backend of each card, the R9700 is 4 to 31% faster than the B70. The gap grows to 13 to 56% with 16,384
  tokens in context.
- **SYCL or Vulkan on the B70.** SYCL leads everywhere, except on Qwen2.5 Coder 32B with 16,384 tokens in context.
- **Prompt of 4,096 tokens.** The R9700 is 1.4 to 2 times faster on gpt-oss 20B, Gemma 4 26B and Qwen3.6 35B. On the other models, it is up
  to 27% slower, except Qwen3.8 27B Unsloth, where they are level.
- **ROCm or Vulkan on the R9700.** On those same MoE models, Vulkan generates 20 to 43% faster. On the others, with an empty context, the two
  are within 6%, except on Gemma 4 E4B, where Vulkan leads by 19%. ROCm usually processes prompts faster, short ones above all.
- **Energy per generated token.** With ROCm, the R9700 uses 34 to 40% more than the B70 on Gemma 4 and Qwen3.6 35B. With Vulkan, the
  difference falls to between −5 and +5%. On the dense 24 to 32B models, the two cards are within 16%.
- **llama.cpp version.** Between b13665 and b13704, generation does not move by more than 1%. Prompt processing changes by 5% at most, except
  with Vulkan on the B70, where it loses 5 to 64%. The cause has not been verified.

## Limits

- `llama-bench` does not use MTP, and Qwen4 and Mistral 5 Nano are not in this protocol: [every card and every backend, without and with
  MTP](mtp.md).
- The figures come from the first pass of each card. On the B70, 35 tests repeated with SYCL give a median difference of 0.09%, 1.3% at most.
  On the R9700, four more passes stay within 4.5% of the first one in generation and 18% in prompt processing, without changing the
  conclusions ([details](radeon-r9700.md)).
- Power comes from the sensor of each card, not from a measurement at the wall.
- The Mesa 26.1.6 driver is not the most recent one.

Raw measurements: `protocol/results/`.
