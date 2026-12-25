# Radeon AI PRO R9700: nine hours of measurements, December 25, 2026

Same machine and same files as the [common protocol](protocol.md), llama.cpp b13704, except `llama-server`, in b13665 as for the B70.
Program: `protocol/extended.py`.

## Conclusions

- **Lower the power limit.** From 300 to 210 W, generation loses 1 to 5%, prompt processing 10 to 14%, and each joule produces 20 to 41% more
  tokens. At 270 W, generation loses less than 1%.
- **Vulkan for one user, ROCm for many.** On the MoE models, Vulkan generates 23 to 38% faster with a single request. ROCm takes the lead
  between 8 and 16 concurrent requests; at 32, it produces 18 to 47% more tokens, on every model.
- **Long context.** With 65,536 tokens in context, generation loses 17 to 36%.
- **Quantization.** On Qwen3.6 35B, a MoE, going from Q4 (22 GB) to IQ2 (11 GB) only brings about 20% more speed.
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
- **Consequence for the measurements already published**: Mistral with Vulkan on the B70 is probably underestimated. It will be repeated.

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
- Power comes from the sensors of the card and of the processor, not from a measurement at the wall.

Raw measurements: `protocol/results/radeon-ai-pro-r9700/extended/`. The `server-offload` folder holds the settings tried to find the cause,
`server-spin` the measurements repeated with the threads kept awake.
