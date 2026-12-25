# Protocole commun : Arc Pro B70 et Radeon AI PRO R9700, 24 et 25 décembre 2026

Même machine, mêmes fichiers, même version de llama.cpp. 168 tests par carte, aucun échec.

Deux RTX 5060 Ti, puis une RTX 4090, ont passé le même protocole ensuite : [5060 Ti](results-2026-12-25-rtx-5060-ti.md), [4090](results-2026-12-25-rtx-4090.md).

## Matériel et versions

| | |
|---|---|
| Machine | Ryzen 9 9950X3D, 2 × 32 Go de DDR5 à 5 600 MT/s, Debian 13, noyau 7.3.8 |
| Arc Pro B70 | 32 Go, limite de 312 W, PCIe 5.0 x16 |
| Radeon AI PRO R9700 | Gigabyte GV-R9700AI TOP-32GD révision 1.1, 32 Go, limite de 300 W, PCIe 5.0 x16 |
| llama.cpp | b13704 (référence), b13665 (témoin, quatre modèles) |
| Moteurs | SYCL (oneAPI 2026.2) et Vulkan sur la B70, ROCm 10.2 et Vulkan sur la R9700 ; Mesa 26.1.6 |

## Méthode

`llama-bench`, modèle entier sur la carte, flash attention active, trois mesures par test : lecture de 512 puis 4 096 tokens,
génération de 128 tokens, contexte vide puis avec 16 384 tokens. Llama 2 7B suit les réglages des tableaux publics de llama.cpp.

## Conclusions

- **Génération.** Chaque carte prise avec son meilleur moteur, la R9700 est 4 à 31 % plus rapide que la B70. L'écart passe à
  13 à 56 % avec 16 384 tokens en contexte.
- **SYCL ou Vulkan sur la B70.** SYCL est devant partout, sauf sur Qwen2.5 Coder 32B avec 16 384 tokens en contexte.
- **Lecture de 4 096 tokens.** La R9700 est 1,4 à 2 fois plus rapide sur gpt-oss 20B, Gemma 4 26B et Qwen3.6 35B. Sur les
  autres modèles, elle est jusqu'à 27 % plus lente, sauf Qwen3.8 27B Unsloth, à égalité.
- **ROCm ou Vulkan sur la R9700.** Sur ces mêmes MoE, Vulkan génère 20 à 43 % plus vite. Sur les
  autres modèles, contexte vide, les deux sont à 6 % près, sauf Gemma 4 E4B, où Vulkan a 19 % d'avance. ROCm lit le plus
  souvent plus vite, surtout les prompts courts.
- **Énergie par token généré.** En ROCm, la R9700 dépense 34 à 40 % de plus que la B70 sur Gemma 4 et Qwen3.6 35B. En
  Vulkan, l'écart tombe entre -5 et +5 %. Sur les modèles denses de 24 à 32B, les deux cartes sont à 16 % près.
- **Version de llama.cpp.** Entre b13665 et b13704, la génération ne bouge pas de plus de 1 %. La lecture varie de 5 % au plus,
  sauf en Vulkan sur la B70, où elle perd 5 à 64 %. La cause n'est pas vérifiée.

## Limites

- Les chiffres viennent de la première passe de chaque carte. Sur la B70, 35 tests refaits en SYCL donnent un écart médian de 0,09 %,
  1,3 % au plus. Sur la R9700, quatre passes de plus s'en écartent de 4,5 % au plus en génération et de 18 % en lecture, sans changer les
  conclusions ([détail](results-2026-12-25-nuit-r9700.md)).
- La puissance vient du capteur de chaque carte, pas d'une mesure à la prise.
- Le pilote Mesa 26.1.6 n'est pas le plus récent.

Mesures brutes : `protocole/resultats/`.
