# Eleven other models on the Arc Pro B70, December 24, 2026

Same machine as for [Qwen4 and Mistral](arc-pro-b70.md), `llama-server` b13665, 26 measurements without a failure. All the models fit
entirely in the 32 GB of the card. Data: `protocol/results/arc-b70/extended/server-others/`, commands: [`lists/server-others.txt`](../lists/server-others.txt).

Speeds in tok/s. Power: median of the card while it generates the short answers.

| Model | Generation, SYCL | Generation, Vulkan | Prompt, SYCL | Prompt, Vulkan | Card, SYCL (W) | Card, Vulkan (W) | Memory, SYCL (MiB) | Context |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| gpt-oss 20B, MXFP4 | 130.0 | 99.1 | 2,378 | 2,393 | 241 | 200 | 12,266 | 65,536 |
| Gemma 4 E4B, Q4_K_M | 110.3 | 85.3 | 3,699 | 2,735 | 211 | 195 | 4,884 | 32,768 |
| Gemma 4 26B-A4B, UD-Q4_K_M | 94.4 | 78.2 | 2,243 | 1,735 | 214 | 185 | 17,699 | 65,536 |
| Qwen3.5 9B, Q4_K_M | 91.0 | 73.2 | 3,497 | 1,850 | 288 | 249 | 6,601 | 65,536 |
| Devstral Small 2 24B, UD-Q4_K_XL | 34.9 | 29.1 | 1,197 | 659 | 298 | 262 | 19,784 | 65,536 |
| Qwen3.5 27B, Q4_K_M | 29.3 | 25.0 | 1,098 | 467 | 296 | 267 | 18,982 | 65,536 |
| Qwen3.6 27B, UD-Q4_K_XL | 28.7 | 24.9 | 1,080 | 470 | 290 | 264 | 20,333 | 65,536 |
| Qwen3.8 27B, Q4_K_M | 27.4 | 24.3 | 1,049 | 484 | 269 | 250 | 20,844 | 65,536 |
| Qwen3.8 27B, with MTP | 63.1 | 50.6 | 1,125 | 452 | 217 | 300 | 22,105 | 65,536 |
| Qwen3.8 27B Turbo, Q4_K_M | 28.7 | 25.2 | 1,151 | 613 | 277 | 262 | 20,763 | 65,536 |
| Qwen3.8 27B Turbo, with MTP | 57.3 | 46.1 | 1,140 | 576 | 228 | 276 | 21,492 | 65,536 |
| Qwen3.8 27B Heretic, Q4_K_M | 31.2 | 26.6 | 1,152 | 615 | 288 | 270 | 19,044 | 65,536 |
| Qwen2.5 Coder 32B, Q4_K_M | 26.0 | 23.0 | 593 | 204 | 290 | 275 | 22,406 | 24,576 |

## Conclusions

- **SYCL generates 13 to 31% faster than Vulkan** on the thirteen configurations.
- **In prompt processing, SYCL is 1.3 to 2.9 times faster**, except on gpt-oss 20B, where the two backends are level.
- **MTP doubles the generation speed of Qwen3.8 27B**: × 2.3 with SYCL and × 2.1 with Vulkan; × 2.0 and × 1.8 for the Turbo variant. 60 to 72%
  of the proposed tokens are accepted.

## Limits

- A single series.
- For the fast models, power relies on few readings: 6 for gpt-oss 20B with SYCL.
- Vulkan depends on the driver: Mesa 26.1.6 here. llama.cpp has also gained code dedicated to the Xe2 chips since then (b13704).
