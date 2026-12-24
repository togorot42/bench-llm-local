# Local LLM benchmark: Arc Pro B70

How fast Qwen4 35B-A3B and Mistral 5 Nano 95B-A7B run with llama.cpp on a 32 GB Arc Pro B70, with SYCL and Vulkan and a context of 131,072
tokens. One part also checks what Mistral loses in quality when going from Q4 to IQ3.

**[Open the full page](https://togorot42.github.io/bench-llm-local/site/)**: every chart, every table and the commands.

## Arc Pro B70: Qwen4 and Mistral 5 Nano

<p>
<img width="49%" src="charts/b70-moe-generation.svg" alt="Tokens generated per second on the Arc Pro B70, with SYCL and Vulkan: Qwen4 and Mistral 5 Nano, four models">
<img width="49%" src="charts/b70-moe-prompt.svg" alt="Prompt tokens per second on the Arc Pro B70, with SYCL and Vulkan: Qwen4 and Mistral 5 Nano, four models">
</p>

- **SYCL processes the long prompt 1.6 to 2.5 times faster than Vulkan** and generates 1.6 to 2.4 times faster on three of the four models. On
  uncensored Qwen4, Vulkan generates 5% faster.
- **The expert cache slows the B70 down with SYCL**, by 13 to 30%.

Details: [Arc Pro B70](reports/arc-pro-b70.md).

## Quality: IQ3 against Q4

<img width="49%" src="charts/quality.svg" alt="Questions passed by Mistral 5 Nano in Q4 and IQ3: code, reasoning, tool calls">

No measurable loss in IQ3 on code, reasoning and tool calls. The lead of IQ3 in reasoning may be down to chance: a single pass, at
temperature 1. The answers depend on the model file, not on the speed of the machine: this test ran on another computer.

Details: [quality](reports/quality.md).

## Raw data

| Files | Content |
|---|---|
| `protocol/results/arc-b70/extended/server-moe/` | `llama-server`: one line per configuration with every answer, the exact commands (`list.txt`), the startup logs and the versions |
| `quality/results-2026-12-24.json` | Quality: result of every question |
| `reports/` | Summary, conclusions and limits, card by card |

Account, machine and service names have been replaced. The questions put to `llama-server` were asked in French; the scripts contain their English
translation. The text of the answers is not included.

## Reproduce the measurements

```bash
sudo CTX_MEASURE=131072 ./bench-spec.sh lists/server-moe.txt results-moe   # Qwen4 and Mistral
python3 site/build.py && python3 site/charts.py                              # rebuilds the page and the charts
```

Change the paths in the lists first. `bench-spec.sh` stops llama-swap if it is running, as well as the containers named in `CONTAINERS`,
then restarts them. Building llama.cpp, downloading the models and running the quality test: see
the end of the page.

## Next

A common protocol for every card, in the same machine: repeated measurements with their spread, power draw, and the `llama-2-7b.Q4_0` test of
the public llama.cpp tables ([CUDA](https://github.com/ggml-org/llama.cpp/discussions/15013),
[Vulkan](https://github.com/ggml-org/llama.cpp/discussions/10879), [ROCm](https://github.com/ggml-org/llama.cpp/discussions/15021)).

## Hardware vendors: have a card measured

Do you make or sell graphics cards or accelerators?
[Submit a card](https://github.com/togorot42/bench-llm-local/issues/new?template=submit-a-card.yml): it will go through the same protocol as
the others. Results are published as measured, with the raw data, and loans and donations are disclosed.

## Limits

- Each series ran only once.
- These figures hold for these versions of llama.cpp and of the drivers. Support for the Arc cards changes quickly.

## Credits

The quality tests follow the method of [llm-quant-bench](https://github.com/yrougy/llm-quant-bench) by Yves Rougy.

## License

Scripts, data and charts under the [MIT + NO CLAUDE License](LICENSE) (MITNC-1.0).
