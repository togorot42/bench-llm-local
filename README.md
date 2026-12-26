# Local LLM benchmark: RTX 4090, Arc Pro B70, Radeon AI PRO R9700 and two RTX 5060 Ti

How fast open language models run with llama.cpp, card by card, **all in the same machine**: a Ryzen 9 9950X3D with 64 GB of DDR5.
Seventeen models go through a common protocol with `llama-bench`. `llama-server` then gives real answers, without and with MTP (speculative
decoding), on up to fifteen models per card, including Qwen4 35B-A3B, standard and uncensored, and Mistral 5 Nano 95B-A7B. One part also checks
what Mistral loses in quality when going from Q4 to IQ3.

**[Open the full page](https://togorot42.github.io/bench-llm-local/site/)**: pick a card or a model, then what to compare: speed, response time, long
context, concurrent requests, energy or memory. It also has every chart, every table and the commands.

## Each card with its best setting, without and with MTP

<p>
<img width="49%" src="charts/best.svg" alt="Tokens generated per second with the best setting of each card, without and with MTP: RTX 4090, Arc Pro B70, Radeon AI PRO R9700 and two RTX 5060 Ti, seven models">
<img width="49%" src="charts/best-prompt.svg" alt="Prompt tokens per second with the same settings, prompt of about 11,000 tokens, without and with MTP: the same cards and models">
</p>

- **The RTX 4090 leads everywhere**: 15 to 24% ahead of the two 5060 Ti where they run with `--split-mode tensor` (Qwen3.8 27B, Qwen3.6 27B,
  uncensored Qwen4, gpt-oss), 34 to 42% ahead of the R9700, second on standard Qwen4 and Mistral. Qwen4 and Mistral exceed its 24 GB: it uses
  the expert cache for them.
- **R9700 or B70? With MTP, it depends on the model**: the two are within 5% on the dense 27B models, but the R9700 generates 33% faster on
  both versions of Qwen4.
- **Two 16 GB RTX 5060 Ti beat the 32 GB cards** on the four models compared with `--split-mode tensor`: 15 to 40% ahead of the better of
  the two.
- **MTP slows long prompts down**: 5 to 31% on Qwen4, 2 to 21% on Mistral, 5% at most on the 27B models.

Details: [every card and every backend, without and with MTP](reports/mtp.md).

## How long does a whole answer take, and how much energy?

<p>
<img width="49%" src="charts/response.svg" alt="Seconds until the last token, about 11,000 tokens read then 512 written, without and with MTP: Qwen3.8 27B, Qwen4, Mistral 5 Nano Q4 and gpt-oss 20B on the RTX 4090, the B70, the R9700 and two RTX 5060 Ti">
<img width="49%" src="charts/qwen4-total.svg" alt="Qwen4 on the RTX 4090 and the R9700: seconds until the last of 512 tokens after prompts of 1K, 16K, 32K, 64K, 96K and 120K tokens, without and with MTP">
<img width="49%" src="charts/qwen4-energy.svg" alt="Qwen4 on the RTX 4090 and the R9700: energy of the card and the processor for the same requests, in kilojoules, without and with MTP">
<img width="49%" src="charts/r9700-answers.svg" alt="Qwen4 on the R9700 after a prompt of 120K tokens: seconds until the last token for answers of 128, 512, 2,048 and 8,192 tokens, ROCm and Vulkan, without and with MTP">
</p>

The prompt is read first (in color), then the answer is written (in grey). Energy counts the card and the processor, for both.

- **After a long prompt, reading decides**: with 120K tokens, it takes 76 to 92% of the time of an answer of 512 tokens on Qwen4.
- **MTP reads more slowly, so it needs a long answer to pay off.** On the RTX 4090, from about 400 tokens written after a prompt of 16K tokens, 1,700
  after 64K, 4,200 after 120K. Below, it costs time and energy: 28% and 16% more for 512 tokens after 120K.
- **R9700, 120K tokens read for the first time**: Vulkan without MTP finishes first up to about 800 tokens written, ROCm with MTP from there to 3,600,
  Vulkan with MTP beyond. If the length is not known, ROCm with MTP and a KV cache in F16 stays within 6% of the best.
- **On the dense 27B models, MTP always pays off**: 35 to 44% less time on Qwen3.8 after 11,000 tokens.
- **In a conversation, the text is only read once**: on the R9700, the next answer after 120K tokens starts in 0.1 to 0.3 seconds instead of 36 to 45, thanks
  to the prompt cache. All the answers then add up to make MTP worth it.
- **The RTX 4090 finishes 1.2 to 1.8 times sooner than the R9700** on Qwen4, with 30 to 45% less energy.

Details: [whole requests](reports/server-tests.md#response-time-and-energy-of-a-whole-request), [prompt cache](reports/server-tests.md#r9700-prompt-cache).

## Qwen4: every card and every backend

<p>
<img width="49%" src="charts/qwen4-generation.svg" alt="Qwen4 35B-A3B: tokens generated per second without and with MTP, RTX 4090 and two RTX 5060 Ti with CUDA, R9700 with Vulkan and ROCm, B70 with SYCL and Vulkan">
<img width="49%" src="charts/qwen4-prompt.svg" alt="Qwen4 35B-A3B: prompt tokens per second without and with MTP, prompt of about 11,000 tokens, the same cards and backends">
<img width="49%" src="charts/qwen4-uncensored-generation.svg" alt="Uncensored Qwen4 35B-A3B: tokens generated per second without and with MTP, the same cards and backends">
<img width="49%" src="charts/qwen4-uncensored-prompt.svg" alt="Uncensored Qwen4 35B-A3B: prompt tokens per second without and with MTP, prompt of about 11,000 tokens, the same cards and backends">
</p>

- **With MTP, the R9700 generates 33% faster than the B70**: 127 tok/s against 96 on the standard version, 129 against 97 on the uncensored one.
- **On the R9700, Vulkan to generate, ROCm to read**: with MTP, Vulkan generates 12 to 19% faster, ROCm processes long prompts 15 to 27% faster.
- **On the B70, SYCL with MTP**: it processes long prompts 2.2 to 2.6 times faster than Vulkan, and generates 11 to 16% faster.
- **Only the RTX 4090 needs the expert cache**: Qwen4 slightly exceeds its 24 GB, but fits on the 32 GB cards and on the pair. With MTP, the
  standard version overflows a little on the pair too.
- **On the two 5060 Ti**, standard Qwen4 was only measured in `layer` mode. The uncensored version runs in `tensor` mode, with a context of 65,536
  tokens with MTP, against 131,072 everywhere else.
- On the NVIDIA cards, `llama-server` was only measured with CUDA.

## Common protocol: the default settings

<p>
<img width="49%" src="charts/protocol-generation.svg" alt="Tokens generated per second: RTX 4090 with CUDA, Arc Pro B70 with SYCL, Radeon AI PRO R9700 with ROCm and Vulkan, two RTX 5060 Ti with CUDA, nine models">
<img width="49%" src="charts/protocol-prompt.svg" alt="Prompt tokens per second, prompt of 4,096 tokens: RTX 4090 with CUDA, Arc Pro B70 with SYCL, Radeon AI PRO R9700 with ROCm and Vulkan, two RTX 5060 Ti with CUDA, nine models">
</p>

Same machine, same files, same llama.cpp version. The two RTX 5060 Ti share the layers of the model (`layer`).

- **The RTX 4090 generates 1.5 to 1.6 times faster than the R9700** and processes prompts 2.3 to 3.1 times faster. It also produces the most
  tokens per joule.
- **The R9700 generates 4 to 31% faster than the B70**, and 13 to 56% faster with 16,384 tokens in context, each card with its best backend.
- **With a prompt of 4,096 tokens, it all depends on the model**: the R9700 is 1.4 to 2 times faster on the 20 to 35B MoE models, the B70 is
  ahead on almost all the dense ones.
- **On the R9700, try Vulkan**: it generates 20 to 43% faster than ROCm on those MoE models. ROCm usually processes prompts faster.
- **On the B70, prefer SYCL**: prompt processing with Vulkan even lost 5 to 64% between llama.cpp b13665 and b13704.

Details: [common protocol](reports/protocol.md).

## Long context: 16K, 32K and 64K tokens already there

<p>
<img width="49%" src="charts/context-gpt-oss.svg" alt="gpt-oss 20B: tokens generated per second with an empty context, then with 16K, 32K and 64K tokens in it, on the RTX 4090, the B70, the R9700 and two RTX 5060 Ti">
<img width="49%" src="charts/context-qwen38.svg" alt="Qwen3.8 27B: tokens generated per second with an empty context, then with 16K, 32K and 64K tokens in it, on the same cards">
</p>

The context is really filled before each measurement, not just reserved.

- **The B70 loses the most speed**: with 64K tokens, generation drops by 32 to 55% with SYCL, against 17 to 32% on the R9700 with Vulkan and 26
  to 35% on the RTX 4090. The R9700 is then 30 to 86% faster than the B70, each card with its best backend.
- **64K tokens can be too much for 24 GB**: Qwen3.6 35B and Qwen3.8 27B no longer fit on the RTX 4090, with a cache that is not quantized.
- **Reading slows down even more**: with 64K tokens, prompt processing loses 40 to 59% on the RTX 4090, 37 to 68% on the R9700 with Vulkan and
  56 to 88% on the B70 with SYCL.
- **Not measured**: more than 64K tokens, except for [Qwen4 on the RTX 4090 and the R9700](#qwen4-with-120k-tokens-then-8-users), and more than 16K on
  the RTX 5060 Ti.

Details: [five models, from 0 to 64K tokens](reports/resources.md#long-context).

## From 1 to 32 requests at once

<p>
<img width="49%" src="charts/requests-gpt-oss.svg" alt="gpt-oss 20B: tokens generated per second in total with 1, 2, 4, 8, 16 and 32 requests at once, on the RTX 4090, the B70, the R9700 and two RTX 5060 Ti">
<img width="49%" src="charts/requests-qwen38.svg" alt="Qwen3.8 27B: tokens generated per second in total with 1, 2, 4, 8, 16 and 32 requests at once, on the same cards">
</p>

- **The RTX 4090 produces 1.6 to 2 times more tokens than the R9700** with 32 requests, except on Qwen3.8 27B, which then runs out of memory.
- **The R9700 beats the B70 as requests pile up**: with 32, it produces 4 to 121% more tokens, each card with its best backend.
- **The two RTX 5060 Ti follow the R9700 closely**: 5 to 19% fewer tokens with 32 requests, in `layer` mode, the only one measured here.
- **The B70 with gpt-oss 20B is a special case**: with 32 requests, Vulkan reaches 635 tok/s, against 448 with SYCL, shown here.

Details: [five models, every backend](reports/resources.md#from-1-to-32-requests-at-once).

## Energy: watts and tokens per joule

<p>
<img width="49%" src="charts/energy.svg" alt="Tokens generated per joule, card and processor together, without and with MTP: Qwen3.8 27B, Qwen4, Mistral 5 Nano IQ3 and gpt-oss 20B on the RTX 4090, the B70, the R9700 and two RTX 5060 Ti">
<img width="49%" src="charts/power.svg" alt="Power of the card and the processor together while generating, in watts, without and with MTP: the same models and cards">
</p>

Card and processor together, with the settings that generate fastest: when a model overflows into RAM, the processor does part of the work.

- **The NVIDIA cards produce the most tokens per joule.** With MTP on Qwen3.8 27B: 0.27 for the two RTX 5060 Ti and 0.26 for the RTX 4090,
  against 0.23 for the B70 and 0.18 for the R9700.
- **MTP saves energy too**: 2.1 to 2.9 times more tokens per joule on Qwen3.8 and Qwen3.6 27B, 16 to 31% more on Qwen4. The exception is
  standard Qwen4 on the two RTX 5060 Ti, 15% fewer: it then overflows into RAM, and the processor goes from 56 to 114 W.
- **Overflowing into RAM is expensive**: on Mistral 5 Nano with MTP, the B70 draws 183 W and the processor 179.

Details: [every model and every backend](reports/resources.md#energy).

## Memory: card and RAM

<p>
<img width="49%" src="charts/memory.svg" alt="Card memory used in GiB, without and with MTP: Qwen3.8 27B, Qwen4, Mistral 5 Nano IQ3 and gpt-oss 20B on the RTX 4090, the B70, the R9700 and two RTX 5060 Ti">
<img width="49%" src="charts/ram.svg" alt="RAM taken by llama-server in GiB, without and with MTP: the same models and cards">
</p>

- **Qwen4 takes 24 to 28 GiB without MTP and 26 to 30 with it**, on the 32 GB cards and on the pair.
- **MTP takes 0.6 to 1.5 GiB more** on Qwen3.8 and Qwen3.6 27B.
- **The expert cache costs a lot of RAM on the NVIDIA cards**: 21 to 24 GiB on Qwen4, 39 to 52 GiB on Mistral. Everywhere else, `llama-server`
  takes 5 GiB at most, but the part of the model read through its file (mmap) is not counted. On Qwen4, `--load-mode mmap` brings the expert
  cache down to 2 GiB of RAM.

Details: [every model and every backend](reports/resources.md#memory).

## RTX 4090: which settings?

<p>
<img width="49%" src="charts/rtx4090-ram.svg" alt="RTX 4090, Qwen4 and Mistral 5 Nano: tokens generated per second by default, with threads kept awake, with the expert cache, with and without MTP">
<img width="49%" src="charts/rtx4090-mtp.svg" alt="RTX 4090: tokens generated per second with and without MTP, four 27B models, then Qwen4 with the expert cache">
</p>

- **Qwen4: expert cache and MTP together** (`--moe-cache-fit`). The uncensored version reaches 184 tok/s, against 145 to 149 with only one of
  them or neither. It takes 20 GiB more RAM.
- **Does the model overflow into RAM? Keep the processor threads awake**: without `GOMP_SPINCOUNT=3000000` or the expert cache, Qwen4 and
  Mistral drop to 15 to 17 tok/s.
- **Mistral 5 Nano: expert cache, without MTP.** 89 tok/s in IQ3, 82 in Q4.
- **MTP on the 27B models**: 1.9 to 2.3 times faster, for 4% less in prompt processing.
- **A limit of 315 W instead of 450 W does not change generation.** Prompt processing loses 8 to 12%.

Details: [RTX 4090](reports/rtx-4090.md).

## Qwen4 with 120K tokens, then 8 users

<p>
<img width="49%" src="charts/qwen4-context.svg" alt="Qwen4 on the RTX 4090 and the R9700: tokens generated per second after prompts of 1K, 16K, 32K, 64K, 96K and 120K tokens, without and with MTP">
<img width="49%" src="charts/qwen4-ttft.svg" alt="Qwen4 on the RTX 4090 and the R9700: seconds before the first token after the same prompts, without and with MTP">
<img width="49%" src="charts/qwen4-requests.svg" alt="Qwen4 on the RTX 4090 and the R9700: tokens per second in total with 1, 2, 4 and 8 requests at once, without and with MTP">
<img width="49%" src="charts/qwen4-requests-each.svg" alt="Qwen4 on the RTX 4090 and the R9700: tokens per second for each request with 1, 2, 4 and 8 requests at once, without and with MTP">
</p>

`llama-server`: the RTX 4090 with the expert cache, the R9700 with Vulkan, which generates faster than ROCm here. The prompts are really this long, and
each answer has 512 tokens.

- **A long context barely slows generation down**: from 1K to 120K tokens, the RTX 4090 loses 6% without MTP and 8% with it, the R9700 9 and 4%. With
  ROCm and no MTP, the R9700 loses a third, but only 8% with [a KV cache in F16 instead of Q8_0](reports/server-tests.md#r9700-f16-and-the-best-batch).
- **Reading is what takes time**: with 120K tokens, the first token comes after 20 seconds on the RTX 4090 and 38.5 on the R9700, 28 and 45 with MTP.
- **On the RTX 4090, MTP is for one or two users, with short prompts or long answers**: it costs 17% of the total speed with four requests at once, 53%
  with eight. On the R9700, with short prompts, it brings 23% to a single user and 11% to two, then hardly matters.
- **Eight users without MTP** get 63 tok/s each on the RTX 4090 and 40 on the R9700: 437 and 282 in total.
- **With `--parallel`, add `--kv-unified`.** Otherwise, requests whose slots do not follow one another may run at half the speed.
  [Measured on the R9700](reports/server-tests.md#r9700-one-kv-cache-for-all-the-slots).

## RTX 4090: expert cache, batch and KV cache

<p>
<img width="49%" src="charts/expert-cache.svg" alt="Qwen4 on the RTX 4090: tokens generated per second with an expert cache of 2, 4, 8 and 12 GiB, then with --moe-cache-fit, without and with MTP">
<img width="49%" src="charts/expert-cache-memory.svg" alt="Qwen4 on the RTX 4090: card memory and RAM taken with the same settings, without MTP">
<img width="49%" src="charts/kv-cache.svg" alt="RTX 4090: size of the KV cache in F16, Q8_0 and Q4_0, Qwen3.8 27B and Qwen4 with contexts of 32K and 64K tokens">
<img width="49%" src="charts/kv-cache-power.svg" alt="RTX 4090: power of the card while generating, in watts, with the same types of KV cache, models and contexts">
<img width="49%" src="charts/ubatch.svg" alt="Qwen4 on the RTX 4090: prompt tokens per second with a batch of 512, 1,024, 2,048, 4,096 and 8,192, prompts of 4K, 16K and 32K tokens">
<img width="49%" src="charts/ubatch-models.svg" alt="RTX 4090: prompt tokens per second with a batch of 512, 1,024, 2,048 and 4,096, prompt of 4K tokens, five models that fit on the card">
</p>

- **Let `--moe-cache-fit` fill the card**: 135 tok/s, 175 with MTP. If the card has to be shared, a cache of 8 GiB keeps 91% of the speed and
  frees 6 GiB.
- **Short of RAM? Add `--load-mode mmap`**: the same speed, with 2 GiB of RAM taken instead of 22 (measured without MTP).
- **On Qwen4, keep the batch of 8,192 that `--moe-cache-fit` picks**: it reads a prompt of 32K tokens 4 times faster than the default of 512.
- **When the model fits on the card, set `--ubatch-size` to 2,048**: MoE models read a prompt of 4K tokens 19 to 42% faster than with 512, dense
  ones 2 to 5%. With 4,096, reading is 5 to 15% slower than with 2,048, and Qwen3.6 35B runs out of memory.
- **KV cache: F16 as long as it fits.** Q8_0 and Q4_0 are never faster. On Qwen3.8 27B with 64K tokens, they save 1.7 and 2.7 GiB, but the card draws
  16 to 18% more power.

Details: [Qwen4 under load](reports/server-tests.md), [five other models](reports/rtx-4090.md#batch-size-and-kv-cache).

## Two RTX 5060 Ti: which settings?

<img width="49%" src="charts/rtx5060ti.svg" alt="Two RTX 5060 Ti: tokens generated per second in layer and tensor modes, with and without MTP, five models">

- **`tensor` and MTP add up**: Qwen3.8 27B goes from 21.5 to 88.3 tok/s. With the default settings, the pair is behind the B70 on this model.
- **A single 5060 Ti is enough for Qwen3.8 27B in Q3**: 61 tok/s with MTP and a context of 32,768 tokens.
- **For many requests, one copy of the model per card**: 44% more throughput on gpt-oss 20B with 32 requests.
- **Against the RTX 4090 in the same conditions** (MTP, 65,536 tokens of context, same batch): the 4090 is 28% faster on uncensored Qwen4, 190 tok/s
  against 149, and 14% on Qwen3.8 27B Heretic, 116 against 102. For Qwen4, it needs 22 GiB of RAM, the pair 3. The R9700 reaches 134 and 73:
  [detail](reports/server-tests.md#three-configurations-in-the-same-conditions).

Details: [RTX 5060 Ti](reports/rtx-5060-ti.md).

## Radeon AI PRO R9700: which settings?

<p>
<img width="49%" src="charts/r9700-threads.svg" alt="Mistral 5 Nano on the R9700: tokens generated per second, processor threads by default, then kept awake">
<img width="49%" src="charts/r9700-concurrent.svg" alt="R9700: tokens generated per second in total with 32 concurrent requests, ROCm and Vulkan, five models">
<img width="49%" src="charts/r9700-mtp.svg" alt="R9700: tokens generated per second with and without MTP, Qwen3.8 27B, Qwen3.6 27B, Qwen4 and Mistral 5 Nano">
<img width="49%" src="charts/r9700-ubatch.svg" alt="R9700 with ROCm: prompt tokens per second with a batch of 512, 1,024, 2,048 and 4,096, prompt of 4K tokens, five models">
<img width="49%" src="charts/r9700-ubatch-qwen4.svg" alt="Qwen4 on the R9700: prompt tokens per second with a batch of 512, 1,024, 2,048, 4,096 and 8,192, prompt of 32K tokens, ROCm and Vulkan">
<img width="49%" src="charts/r9700-kv-cache.svg" alt="R9700: tokens generated per second with a KV cache in F16, Q8_0 and Q4_0, Qwen4 and Qwen3.8 27B with 32K and 64K tokens in context, ROCm and Vulkan">
<img width="49%" src="charts/r9700-prompt-cache.svg" alt="Qwen4 on the R9700, conversation of 120K tokens: seconds until the first token for a first request, the next turn, the next turn without the reasoning, another question and the return after another conversation, ROCm and Vulkan, without and with MTP">
</p>

- **Does the model overflow into RAM? Keep the processor threads awake**: `GOMP_SPINCOUNT=3000000` takes Mistral 5 Nano IQ3 from 12 to
  55 tok/s with ROCm. Any llama.cpp built with GCC can be affected, whatever the card.
- **Turn MTP on for the 27B models and Qwen4**: 1.8 to 2.3 times faster on the former, +21 to +65% on Qwen4. On Mistral 5 Nano, it only helps
  with the expert cache.
- **Qwen4 with short prompts, up to four users: Vulkan and MTP.** 232 tok/s in total with four requests at once. **After a long prompt, it depends on the
  length of the answer**: see [the whole request](#how-long-does-a-whole-answer-take-and-how-much-energy).
- **Qwen4 with Vulkan and MTP: F16 or a batch of 4,096, not both.** Together, they overflow the card with 120K tokens: 67 tok/s instead of 121 to 126.
- **Lower the power limit to 210 W**: generation loses 1 to 5%, prompt processing 10 to 14%, and each joule produces 20 to 41% more tokens.
- **Set `--ubatch-size` to 2,048 for MoE models**: they read a prompt of 4K tokens 16 to 30% faster than with 512. The dense ones hardly change. For Qwen4
  with Vulkan, 4,096 brings another 4 to 9%.
- **Keep the KV cache in F16**: with 4K tokens in context, Q8_0 makes generation 0 to 7% slower. On Qwen4 with ROCm, F16 generates 17% faster than Q8_0
  with 64K tokens; with Vulkan, the type does not matter.
- **Vulkan for a single user, ROCm for many**: on five other models, ROCm takes the lead between 8 and 16 concurrent requests.
- **One hour without a pause does not slow it down**: 28.7 tok/s from start to finish.

Details: [Radeon AI PRO R9700](reports/radeon-r9700.md).

## Arc Pro B70: which settings?

<p>
<img width="49%" src="charts/b70-generation.svg" alt="Tokens generated per second on the Arc Pro B70, with SYCL and Vulkan, eleven models">
<img width="49%" src="charts/b70-prompt.svg" alt="Prompt tokens per second on the Arc Pro B70, with SYCL and Vulkan, eleven models">
</p>

- **Prefer SYCL to Vulkan**: on eleven models, it generates 13 to 31% faster and processes prompts up to 2.9 times faster, except on
  gpt-oss 20B, where they are level. Vulkan only leads on gpt-oss 20B with 32 requests at once, on Qwen3.6 35B with a long context, and on
  uncensored Qwen4 without MTP.
- **Turn MTP on for the 27B models and Qwen4**: with SYCL, 2 to 2.4 times faster on the former, +16 to +38% on Qwen4. Mistral 5 Nano gains
  nothing, except in Q4 with Vulkan.
- **Mistral 5 Nano with Vulkan: keep the processor threads awake**, as on the R9700. IQ3 goes from 23 to 40 tok/s, Q4 from 19 to 29.
- **No expert cache with SYCL**: it slows Mistral 5 Nano down by 13 to 30%.
- **A limit of 218 W instead of 312 W** costs 5% of generation at most, but up to 15% of prompt processing.
- **A long context costs it more than the R9700**: with 65,536 tokens, generation loses 32 to 55%, against 17 to 36%.

Details: [Arc Pro B70](reports/arc-pro-b70.md) and [eleven other models](reports/arc-pro-b70-others.md).

## Quality: IQ3 against Q4

<img width="49%" src="charts/quality.svg" alt="Questions passed by Mistral 5 Nano in Q4 and IQ3: code, reasoning, tool calls">

No measurable loss in IQ3 on code, reasoning and tool calls. The lead of IQ3 in reasoning may be down to chance: a single pass, at
temperature 1. The answers depend on the model file, not on the speed of the machine: this test ran on another computer.

Details: [quality](reports/quality.md).

## Raw data

| Files | Content |
|---|---|
| `protocol/results/` | Common protocol, card by card: every measurement (`card-*.jsonl`), the environment and one sensor reading per second |
| `protocol/results/*/extended/` | Long measurements: power, context, concurrent requests, split between two cards, quantizations, one hour of endurance |
| `protocol/results/*/extended/server-*/` | `llama-server`: one line per configuration with every answer, one sensor reading per second, the exact commands (`list.txt`), the startup logs and the versions |
| `protocol/results/*/server-tests/` | Qwen4 under load on the RTX 4090 and the R9700: one line per request (`results.jsonl`), two sensor readings per second, the startup logs |
| `quality/results-2026-12-24.json` | Quality: result of every question |
| `reports/` | Summary, conclusions and limits, card by card |
| `models.json` | Hugging Face repository, revision, size and SHA-256 checksum of every model |

Account, machine and service names have been replaced. The questions put to `llama-server` were asked in French, except in the tests of Qwen4 under
load; the scripts contain their English translation. The text of the answers is not included.

## Hardware

### Cards

|  | RTX 4090 | Arc Pro B70 | Radeon AI PRO R9700 | RTX 5060 Ti 16 GB (two) |
|---|---|---|---|---|
| Manufacturer | ASUS | ASUS | Gigabyte AI TOP 32G (GV-R9700AI TOP-32GD, revision 1.1) | Gigabyte |
| Chip | AD102, 16,384 CUDA cores | 32 Xe2 cores, 256 XMX engines | Navi 48, 64 compute units, 4,096 stream processors | GB206, 4,608 CUDA cores |
| Memory | 24 GB GDDR6X, 384-bit | 32 GB GDDR6, 256-bit | 32 GB GDDR6, 256-bit | 16 GB GDDR7 per card, 128-bit |
| Memory bandwidth | 1,008 GB/s | 608 GB/s | 640 GB/s | 448 GB/s per card |
| PCIe | 4.0 x16 | 5.0 x16 | 5.0 x16 | 5.0 x8 per card |
| Power limit (factory) | 450 W | 312 W | 300 W | 180 W per card |
| Backends measured | CUDA, Vulkan | SYCL, Vulkan | ROCm, Vulkan | CUDA, Vulkan |
| Drivers | NVIDIA 620.70.10 (open modules) | Mesa 26.1.6, Intel Compute Runtime 26.44 | Mesa 26.1.6, ROCm 10.2 | NVIDIA 620.70.10 (open modules) |

### Machine

|  | The same for every card |
|---|---|
| Processor | Ryzen 9 9950X3D, 16 cores, 128 MB of L3 cache |
| Motherboard | ASUS ProArt X870E-CREATOR WIFI, BIOS 2604 |
| Memory | 2 × 32 GB Corsair CMK64GX5M2B6600C32, DDR5 set to 5,600 MT/s, then to 6,000 for the RTX 4090 and the last tests of the R9700 |
| Model drive | Lexar THOR ULTRA, 1 TB, in a PCIe 4.0 x4 slot |
| Power supply | 1,200 W |
| System | Debian 13, kernel 7.3.8 |

To write one token, a dense model reads all its weights again. The bandwidth of the video memory divided by the size of the model therefore
gives a speed ceiling: about 31 tok/s on the B70 and 23 on the 5060 Ti for Qwen3.8 27B in Q4 (19.4 GB). The specifications of the chips and
memories come from the manufacturers or from reference sites, the rest was read on the machine.

## Models

Each link opens the exact file, at the measured revision: its SHA-256 checksum is that of the file used here.

| Model | Quantization | Hugging Face repository | Files, at the measured revision | Size |
|---|---|---|---|---:|
| Qwen4 35B-A3B | UD-Q4_K_M | [unsloth/Qwen4-35B-A3B-GGUF](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF) | [Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/blob/d49b0dd682459a960efb39c685a03179c0d7d146/UD-Q4_K_M/Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf)<br>[Qwen4-35B-A3B-UD-Q4_K_M-00002-of-00002.gguf](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/blob/d49b0dd682459a960efb39c685a03179c0d7d146/UD-Q4_K_M/Qwen4-35B-A3B-UD-Q4_K_M-00002-of-00002.gguf)<br>[mmproj-F16.gguf](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/blob/d49b0dd682459a960efb39c685a03179c0d7d146/mmproj-F16.gguf) | 36.1 GB |
| Qwen4 35B-A3B uncensored | Q4_K_M | [OpenUncensored/Qwen4-35B-A3B-Uncensored-GGUF](https://huggingface.co/OpenUncensored/Qwen4-35B-A3B-Uncensored-GGUF) | [Qwen4-35B-A3B-Uncensored-Q4_K_M.gguf](https://huggingface.co/OpenUncensored/Qwen4-35B-A3B-Uncensored-GGUF/blob/81a0b3d826fcfb27cdc3a04ee91df94218a451d7/Qwen4-35B-A3B-Uncensored-Q4_K_M.gguf)<br>[mtp-Qwen4-35B-A3B-Uncensored-Q8_0.gguf](https://huggingface.co/OpenUncensored/Qwen4-35B-A3B-Uncensored-GGUF/blob/81a0b3d826fcfb27cdc3a04ee91df94218a451d7/mtp-Qwen4-35B-A3B-Uncensored-Q8_0.gguf) | 38.0 GB |
| Mistral 5 Nano 95B-A7B | UD-IQ3_XXS | [unsloth/NemoChonk-Nano-95B-A7B-Preview-GGUF](https://huggingface.co/unsloth/NemoChonk-Nano-95B-A7B-Preview-GGUF) | [NemoChonk-Nano-95B-A7B-Preview-UD-IQ3_XXS.gguf](https://huggingface.co/unsloth/NemoChonk-Nano-95B-A7B-Preview-GGUF/blob/230bd63684ec5070de38c6feecec8ce2767de429/NemoChonk-Nano-95B-A7B-Preview-UD-IQ3_XXS.gguf)<br>[mtp-NemoChonk-Nano-95B-A7B-Preview-Q8_0.gguf](https://huggingface.co/unsloth/NemoChonk-Nano-95B-A7B-Preview-GGUF/blob/230bd63684ec5070de38c6feecec8ce2767de429/mtp-NemoChonk-Nano-95B-A7B-Preview-Q8_0.gguf) | 44.9 GB |
| Mistral 5 Nano 95B-A7B | UD-Q4_K_XL | [unsloth/NemoChonk-Nano-95B-A7B-Preview-GGUF](https://huggingface.co/unsloth/NemoChonk-Nano-95B-A7B-Preview-GGUF) | [NemoChonk-Nano-95B-A7B-Preview-UD-Q4_K_XL-00001-of-00002.gguf](https://huggingface.co/unsloth/NemoChonk-Nano-95B-A7B-Preview-GGUF/blob/230bd63684ec5070de38c6feecec8ce2767de429/UD-Q4_K_XL/NemoChonk-Nano-95B-A7B-Preview-UD-Q4_K_XL-00001-of-00002.gguf)<br>[NemoChonk-Nano-95B-A7B-Preview-UD-Q4_K_XL-00002-of-00002.gguf](https://huggingface.co/unsloth/NemoChonk-Nano-95B-A7B-Preview-GGUF/blob/230bd63684ec5070de38c6feecec8ce2767de429/UD-Q4_K_XL/NemoChonk-Nano-95B-A7B-Preview-UD-Q4_K_XL-00002-of-00002.gguf) | 53.4 GB |
| Llama 2 7B | Q4_0 | [TheBloke/Llama-2-7B-GGUF](https://huggingface.co/TheBloke/Llama-2-7B-GGUF) | [llama-2-7b.Q4_0.gguf](https://huggingface.co/TheBloke/Llama-2-7B-GGUF/blob/b4e04e128f421c93a5f1e34ac4d7ca9b0af47b80/llama-2-7b.Q4_0.gguf) | 3.8 GB |
| Gemma 4 E4B | Q4_K_M | [unsloth/gemma-4-E4B-it-GGUF](https://huggingface.co/unsloth/gemma-4-E4B-it-GGUF) | [gemma-4-E4B-it-Q4_K_M.gguf](https://huggingface.co/unsloth/gemma-4-E4B-it-GGUF/blob/bfc15c382204943c3a8fff0c750b94ae2364d7a3/gemma-4-E4B-it-Q4_K_M.gguf)<br>[mmproj-F16.gguf](https://huggingface.co/unsloth/gemma-4-E4B-it-GGUF/blob/bfc15c382204943c3a8fff0c750b94ae2364d7a3/mmproj-F16.gguf) | 6.0 GB |
| Qwen3.5 9B | Q4_K_M | [unsloth/Qwen3.5-9B-GGUF](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF) | [Qwen3.5-9B-Q4_K_M.gguf](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF/blob/f5846433681a9b551a3be2f1f90931e9b03b8cce/Qwen3.5-9B-Q4_K_M.gguf) | 5.7 GB |
| Ornith 1.0 9B | Q4_K_M | [ornith-ai/Ornith-1.0-9B-GGUF](https://huggingface.co/ornith-ai/Ornith-1.0-9B-GGUF) | [ornith-1.0-9b-Q4_K_M.gguf](https://huggingface.co/ornith-ai/Ornith-1.0-9B-GGUF/blob/3296bc7a404871a72ac3f1903f561459c09b5c17/ornith-1.0-9b-Q4_K_M.gguf) | 5.6 GB |
| gpt-oss 20B | MXFP4 | [ggml-org/gpt-oss-20b-GGUF](https://huggingface.co/ggml-org/gpt-oss-20b-GGUF) | [gpt-oss-20b-MXFP4.gguf](https://huggingface.co/ggml-org/gpt-oss-20b-GGUF/blob/41e8a94d15d62070b36cf4553a0250717ecf46b8/gpt-oss-20b-MXFP4.gguf) | 12.1 GB |
| Devstral Small 2 24B | UD-Q4_K_XL | [unsloth/Devstral-Small-2-24B-Instruct-2512-GGUF](https://huggingface.co/unsloth/Devstral-Small-2-24B-Instruct-2512-GGUF) | [Devstral-Small-2-24B-Instruct-2512-UD-Q4_K_XL.gguf](https://huggingface.co/unsloth/Devstral-Small-2-24B-Instruct-2512-GGUF/blob/d41219d9f4c2a7947b16e9e4760761098c8de97c/Devstral-Small-2-24B-Instruct-2512-UD-Q4_K_XL.gguf) | 14.5 GB |
| Gemma 4 26B-A4B | UD-Q4_K_M | [unsloth/gemma-4-26B-A4B-it-GGUF](https://huggingface.co/unsloth/gemma-4-26B-A4B-it-GGUF) | [gemma-4-26B-A4B-it-UD-Q4_K_M.gguf](https://huggingface.co/unsloth/gemma-4-26B-A4B-it-GGUF/blob/c099eb48e663fd284577b04978a94ffccb261841/gemma-4-26B-A4B-it-UD-Q4_K_M.gguf) | 16.9 GB |
| Qwen3.5 27B | Q4_K_M | [bartowski/Qwen_Qwen3.5-27B-GGUF](https://huggingface.co/bartowski/Qwen_Qwen3.5-27B-GGUF) | [Qwen_Qwen3.5-27B-Q4_K_M.gguf](https://huggingface.co/bartowski/Qwen_Qwen3.5-27B-GGUF/blob/f425a3b84f09891959d9a896077b3046fcf50619/Qwen_Qwen3.5-27B-Q4_K_M.gguf) | 18.0 GB |
| Qwen3.6 27B | UD-Q4_K_XL | [unsloth/Qwen3.6-27B-GGUF](https://huggingface.co/unsloth/Qwen3.6-27B-GGUF) | [Qwen3.6-27B-UD-Q4_K_XL.gguf](https://huggingface.co/unsloth/Qwen3.6-27B-GGUF/blob/eff7310b099938f3cd9f794b97493201d7c4b11d/Qwen3.6-27B-UD-Q4_K_XL.gguf)<br>[mmproj-F16.gguf](https://huggingface.co/unsloth/Qwen3.6-27B-GGUF/blob/f31e38426bd3f5be50ca5bca4331e0f4b036b2ef/mmproj-F16.gguf) | 18.5 GB |
| Qwen3.6 27B MTP | UD-Q4_K_XL | [unsloth/Qwen3.6-27B-MTP-GGUF](https://huggingface.co/unsloth/Qwen3.6-27B-MTP-GGUF) | [Qwen3.6-27B-UD-Q4_K_XL.gguf](https://huggingface.co/unsloth/Qwen3.6-27B-MTP-GGUF/blob/5cb35eb3dcbf52dbce5f87dbc64df6aaffadcace/Qwen3.6-27B-UD-Q4_K_XL.gguf) | 17.9 GB |
| Qwen3.6 35B-A3B | UD-Q3_K_M | [unsloth/Qwen3.6-35B-A3B-GGUF](https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF) | [Qwen3.6-35B-A3B-UD-Q3_K_M.gguf](https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF/blob/d1cb0861c117275a7ce8a91c61b567394107f69a/Qwen3.6-35B-A3B-UD-Q3_K_M.gguf) | 16.6 GB |
| Qwen3.6 35B-A3B | UD-Q4_K_M | [unsloth/Qwen3.6-35B-A3B-GGUF](https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF) | [Qwen3.6-35B-A3B-UD-Q4_K_M.gguf](https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF/blob/d1cb0861c117275a7ce8a91c61b567394107f69a/Qwen3.6-35B-A3B-UD-Q4_K_M.gguf) | 22.1 GB |
| Qwen3.8 27B | Q4_K_M | [ggml-org/Qwen3.8-27B-GGUF](https://huggingface.co/ggml-org/Qwen3.8-27B-GGUF)<br>[unsloth/Qwen3.8-27B-GGUF](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF) | [Qwen3.8-27B-Q4_K_M.gguf](https://huggingface.co/ggml-org/Qwen3.8-27B-GGUF/blob/c1869413dece09109e55b7dcc2c77ef382b0d0bd/Qwen3.8-27B-Q4_K_M.gguf)<br>[mtp-Qwen3.8-27B-Q4_0.gguf](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF/blob/4af51b3542f775b0a8e4b310bfb3f17e01c306c9/MTP/mtp-Qwen3.8-27B-Q4_0.gguf) | 20.8 GB |
| Qwen3.8 27B Unsloth | UD-Q4_K_M | [unsloth/Qwen3.8-27B-GGUF](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF) | [Qwen3.8-27B-UD-Q4_K_M.gguf](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF/blob/4af51b3542f775b0a8e4b310bfb3f17e01c306c9/Qwen3.8-27B-UD-Q4_K_M.gguf) | 16.6 GB |
| Qwen3.8 27B Unsloth | UD-Q3_K_XL | [unsloth/Qwen3.8-27B-GGUF](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF) | [Qwen3.8-27B-UD-Q3_K_XL.gguf](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF/blob/4af51b3542f775b0a8e4b310bfb3f17e01c306c9/Qwen3.8-27B-UD-Q3_K_XL.gguf) | 13.1 GB |
| Qwen3.8 27B Heretic | Q4_K_M | [0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored-GGUF](https://huggingface.co/0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored-GGUF) | [RVN-Q4_K_M.gguf](https://huggingface.co/0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored-GGUF/blob/ab8d7bd81d03117501e4da60cccdff4c80f0eea0/RVN-Q4_K_M.gguf)<br>[mmproj-Qwen3.8-27B-Q8_0.gguf](https://huggingface.co/0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored-GGUF/blob/ab8d7bd81d03117501e4da60cccdff4c80f0eea0/mmproj-Qwen3.8-27B-Q8_0.gguf) | 17.2 GB |
| Qwen3.8 27B Turbo | Q4_K_M | [DavidAU/Qwen3.8-27B-TURBO-Fable-Cold-Fusion-735-882-Heretic-Uncensored-NEO-CODER-MAX-MTP-GGUF](https://huggingface.co/DavidAU/Qwen3.8-27B-TURBO-Fable-Cold-Fusion-735-882-Heretic-Uncensored-NEO-CODER-MAX-MTP-GGUF) | [Qwen3.8-27B-TurboFCFusion-735-882-Here-Uncen-NEO-CODER-MAX-MTP-Q4_K_M.gguf](https://huggingface.co/DavidAU/Qwen3.8-27B-TURBO-Fable-Cold-Fusion-735-882-Heretic-Uncensored-NEO-CODER-MAX-MTP-GGUF/blob/656cb7ad4d195117c79944ff077a534cd4714819/Qwen3.8-27B-TurboFCFusion-735-882-Here-Uncen-NEO-CODER-MAX-MTP-Q4_K_M.gguf)<br>[mmproj-BF16.gguf](https://huggingface.co/DavidAU/Qwen3.8-27B-TURBO-Fable-Cold-Fusion-735-882-Heretic-Uncensored-NEO-CODER-MAX-MTP-GGUF/blob/656cb7ad4d195117c79944ff077a534cd4714819/mmproj-BF16.gguf) | 19.4 GB |
| Qwen2.5 Coder 32B | Q4_K_M | [bartowski/Qwen2.5-Coder-32B-Instruct-GGUF](https://huggingface.co/bartowski/Qwen2.5-Coder-32B-Instruct-GGUF) | [Qwen2.5-Coder-32B-Instruct-Q4_K_M.gguf](https://huggingface.co/bartowski/Qwen2.5-Coder-32B-Instruct-GGUF/blob/f8f85375712bb28af26e45399f2a0b540a2a42b7/Qwen2.5-Coder-32B-Instruct-Q4_K_M.gguf) | 19.9 GB |

## Reproduce the measurements

```bash
git clone https://github.com/ggml-org/llama.cpp /home/llm/llama.cpp
protocol/build.sh b13704                                 # CUDA, ROCm, Vulkan and SYCL
./download.py /home/llm/models "mistral 5" "qwen4 35b"   # some models, or --all; checksums verified
sudo protocol/measure.sh                                 # common protocol, on the card found
sudo protocol/extended.py --hours 8.5                    # long measurements
sudo CTX_MEASURE=131072 ./bench-spec.sh lists/server-moe.txt results-moe   # llama-server, Qwen4 and Mistral
sudo protocol/server-tests.py --bin /home/llm/llama.cpp/build/bin/llama-server --models-dir /home/llm/models --output results-tests   # Qwen4 under load
python3 site/build.py && python3 site/charts.py          # rebuilds the page and the charts
```

The scripts expect the models in `/home/llm/models` and llama.cpp in `/home/llm/llama.cpp`: change the paths in the lists first if yours
differ. `bench-spec.sh` stops llama-swap if it is running, as well as the containers named in `CONTAINERS`, then restarts them. The commands
of the quality test are in the Method tab of the page.

## The common protocol

Every card goes into the same machine. [`protocol/measure.sh`](protocol/measure.sh) recognizes the card and runs
[`protocol/bench-card.py`](protocol/bench-card.py) with each backend:

- **The same llama.cpp version for every card**, set in [`protocol/version.json`](protocol/version.json): b13704, from December 24, 2026,
  built with [`protocol/build.sh`](protocol/build.sh). The script refuses any other. Four control models are also measured with a second
  version, so that a gain due to llama.cpp is not mistaken for a gain of the card. Version, build options and source changes are saved with
  the results.
- **Three measurements per test**, with their spread and the power drawn by the card.
- **The `llama-2-7b.Q4_0` test of the public llama.cpp tables** ([CUDA](https://github.com/ggml-org/llama.cpp/discussions/15013),
  [Vulkan](https://github.com/ggml-org/llama.cpp/discussions/10879), [ROCm](https://github.com/ggml-org/llama.cpp/discussions/15021)).
- **More measurements, up to eight hours per card,** with [`protocol/extended.py`](protocol/extended.py): power limit, long context,
  concurrent requests, quantizations, one hour of endurance, `llama-server` with and without MTP.

## Hardware vendors: have a card measured

Do you make or sell graphics cards or accelerators?
[Submit a card](https://github.com/togorot42/bench-llm-local/issues/new?template=submit-a-card.yml): it will go through the same protocol as
the others. Results are published as measured, with the raw data, and loans and donations are disclosed.

## Limits

- Each series ran only once; in the common protocol, each test is three measurements.
- The protocol ran four more times on the R9700: generation is within 4.5% of the first pass, prompt processing within 18%. A difference of
  less than 5% in generation between two cards therefore proves nothing.
- Power comes from the sensor of each card, not from a measurement at the wall.
- RAM ran at 6,000 MT/s for the 4090 and at 5,600 for the other cards: possibly a small advantage on Qwen4 and Mistral, part of which stays
  in RAM. The tests of December 26 on the R9700 also ran at 6,000, with models that fit on the card, except Mistral Q4 with Vulkan and MTP.
- These figures hold for these versions of llama.cpp and of the drivers. Support for the Arc cards changes quickly.

## Credits

The quality tests follow the method of [llm-quant-bench](https://github.com/yrougy/llm-quant-bench) by Yves Rougy.

## License

Scripts, data and charts under the [MIT + NO CLAUDE License](LICENSE) (MITNC-1.0).
