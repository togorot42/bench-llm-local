# Arc Pro B70: Qwen4 and Mistral 5 Nano, December 24, 2026

ASUS 32 GB card (subsystem `1043:8020`), factory limit of 312 W, PCIe 5.0 x16. Ryzen 9 9950X3D, 2 × 32 GB of DDR5 at 5,600 MT/s, Debian 13,
kernel 7.3.8, Mesa 26.1.6, Intel Compute Runtime 26.44, oneAPI 2026.2. `llama-server` b13665 with its default settings, context of 131,072
tokens. Commands: [`lists/server-moe.txt`](../lists/server-moe.txt). Data: `protocol/results/arc-b70/extended/server-moe/`.

Speeds in tok/s.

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

## Conclusions

- **SYCL is the backend to choose on this card, with these drivers.** It processes prompts 1.6 to 2.5 times faster than Vulkan and generates
  1.6 to 2.4 times faster on three of the four models. On uncensored Qwen4, Vulkan generates 5% faster.
- **No expert cache with SYCL**: it costs Mistral 5 Nano 13% of generation in IQ3 and 30% in Q4.
- **Mistral Q4 with the expert cache does not start with Vulkan**: the context cannot be created, twice out of two attempts.

## Limits

- Each configuration was measured only once.
- Mistral with Vulkan was measured before the [thread setting](radeon-r9700.md) found on the R9700: it is probably underestimated.
- Vulkan depends on the driver: Mesa 26.1.6 here, which is not the most recent one.
