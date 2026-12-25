# Arc Pro B70 contre RTX 4090 (2026-12-24)

Version illustrée : [`site/index.html`](site/index.html), section « Arc Pro B70 contre RTX 4090 ».

- Liste : [`liste-2026-12-24-arc-b70.txt`](liste-2026-12-24-arc-b70.txt), contexte de 131 072 tokens.
- Résultats bruts : [`results-2026-12-24-arc-b70.jsonl`](results-2026-12-24-arc-b70.jsonl).
- Journaux et versions : [`chargements-2026-12-24-arc-b70/`](chargements-2026-12-24-arc-b70/).
- Référence RTX 4090 : [`results-2026-12-23.md`](results-2026-12-23.md), série sans ECC, llama.cpp b13554.

Matériel : Arc Pro B70 32 Go (PCIe 5.0 x16, 312 W), Ryzen 9 9950X3D, 2 × 32 Go de DDR5 à 5 600 MT/s. Debian 13, noyau
7.3.8, Mesa 26.1.6, Intel Compute Runtime 26.44, oneAPI 2026.2. llama.cpp b13665 (`868803eb5`).

| Configuration | Génération (tok/s) | Par rapport à la 4090 | Lecture, prompt long (tok/s) | Par rapport à la 4090 | Mémoire (Mio) |
|---|---|---|---|---|---|
| Qwen4 non censuré, Vulkan, standard | 73,9 | 54 % | 1 157 | 16 % | 24 388 |
| Qwen4 non censuré, SYCL, standard | 70,3 | 51 % | 2 830 | 39 % | 25 270 |
| Qwen4, Vulkan, standard | 50,3 | 42 % | 1 376 | 21 % | 25 545 |
| Qwen4, SYCL, standard | 82,7 | 69 % | 2 786 | 43 % | 26 320 |
| Mistral IQ3, Vulkan, standard | 23,1 | 36 % | 582 | 37 % | 28 425 |
| Mistral IQ3, Vulkan, cache | 38,1 | 46 % | 539 | 24 % | 29 158 |
| Mistral IQ3, SYCL, standard | 55,9 | 87 % | 1 001 | 63 % | 31 643 |
| Mistral IQ3, SYCL, cache | 48,7 | 59 % | 834 | 37 % | 31 681 |
| Mistral Q4, Vulkan, standard | 18,7 | 33 % | 493 | 43 % | 28 476 |
| Mistral Q4, Vulkan, cache | échec | — | — | — | — |
| Mistral Q4, SYCL, standard | 44,7 | 78 % | 810 | 71 % | 31 247 |
| Mistral Q4, SYCL, cache | 31,4 | 42 % | 574 | 30 % | 31 672 |

## Conclusions

- **SYCL est le moteur à prendre sur cette carte, avec ces pilotes.** Il lit les prompts 1,6 à 2,5 fois plus vite que
  Vulkan et génère 1,6 à 2,4 fois plus vite sur trois modèles sur quatre. Sur Qwen4 non censuré, Vulkan génère 5 % plus vite.
- **La B70 génère à 51 à 87 % de la vitesse de la 4090** en SYCL, et lit à 39 à 71 %.
- **Pas de cache d'experts en SYCL** : il fait perdre 13 % en génération sur Mistral IQ3 et 30 % sur Q4.
- **Mistral Q4 avec le cache en Vulkan ne démarre pas** : échec à la création du contexte, deux fois sur deux.

## Témoin : même version de llama.cpp que la 4090

Deux configurations refaites en b13554 ([`results-2026-12-24-arc-b70-temoin.jsonl`](results-2026-12-24-arc-b70-temoin.jsonl)) :

| Configuration | Génération, b13665 | Génération, b13554 | Lecture, b13665 | Lecture, b13554 |
|---|---|---|---|---|
| Qwen4 non censuré, SYCL | 70,3 | 70,0 | 2 830 | 2 803 |
| Mistral IQ3, SYCL | 55,9 | 56,1 | 1 001 | 1 094 |

L'écart entre les deux cartes ne vient donc pas de la version de llama.cpp.

## Limites

- **À refaire avec [`GOMP_SPINCOUNT`](results-2026-12-25-nuit-r9700.md).** Trouvé le 25 décembre : quand un modèle déborde sur la RAM, les threads du processeur s'endorment
  entre deux calculs. La 4090, et Mistral en Vulkan sur la B70, sont sous-estimés ici. La 4090 a depuis été refaite dans la machine de la B70 : [résultats](results-2026-12-25-rtx-4090.md). SYCL n'est pas touché.
  [Refait le 25 décembre](results-2026-12-25-complements-b70.md), Mistral en Vulkan sur la B70 atteint 40,0 tok/s en IQ3 et 29,2 en Q4.
- Chaque configuration n'a été mesurée qu'une fois.
- Les deux cartes sont dans deux machines : processeur et RAM diffèrent, ce qui compte pour Mistral, en partie en RAM.
- **Vulkan est sans doute désavantagé par le pilote.** Des mesures publiques sur la même carte donnent un débit de
  génération doublé entre Mesa 25.3 et 26.2.5 ([awesome-b70](https://github.com/riceharvest/awesome-b70)) ; ici, c'est 26.1.6.
