# Onze autres modèles sur l'Arc Pro B70 (2026-12-24)

Version illustrée : [`site/index.html`](site/index.html), section « Onze autres modèles sur l'Arc Pro B70 ».

- Liste : [`liste-2026-12-24-arc-b70-autres.txt`](liste-2026-12-24-arc-b70-autres.txt), 26 mesures sans échec.
- Résultats bruts : [`results-2026-12-24-arc-b70-autres.jsonl`](results-2026-12-24-arc-b70-autres.jsonl).
- Relevé par seconde : [`results-2026-12-24-arc-b70-autres-capteurs.csv`](results-2026-12-24-arc-b70-autres-capteurs.csv).
- Matériel et versions : ceux de [`results-2026-12-24-arc-b70.md`](results-2026-12-24-arc-b70.md), llama.cpp b13665.

Vitesses en tok/s. Puissance : médiane de la carte pendant la génération des réponses courtes.

| Modèle | Génération, SYCL | Génération, Vulkan | Lecture, SYCL | Lecture, Vulkan | Carte, SYCL (W) | Carte, Vulkan (W) | Mémoire, SYCL (Mio) | Contexte |
|---|---|---|---|---|---|---|---|---|
| gpt-oss 20B, MXFP4 | 130,0 | 99,1 | 2 378 | 2 393 | 241 | 200 | 12 266 | 65 536 |
| Gemma 4 E4B, Q4_K_M | 110,3 | 85,3 | 3 699 | 2 735 | 211 | 195 | 4 884 | 32 768 |
| Gemma 4 26B-A4B, UD-Q4_K_M | 94,4 | 78,2 | 2 243 | 1 735 | 214 | 185 | 17 699 | 65 536 |
| Qwen3.5 9B, Q4_K_M | 91,0 | 73,2 | 3 497 | 1 850 | 288 | 249 | 6 601 | 65 536 |
| Devstral Small 2 24B, UD-Q4_K_XL | 34,9 | 29,1 | 1 197 | 659 | 298 | 262 | 19 784 | 65 536 |
| Qwen3.5 27B, Q4_K_M | 29,3 | 25,0 | 1 098 | 467 | 296 | 267 | 18 982 | 65 536 |
| Qwen3.6 27B, UD-Q4_K_XL | 28,7 | 24,9 | 1 080 | 470 | 290 | 264 | 20 333 | 65 536 |
| Qwen3.8 27B, Q4_K_M | 27,4 | 24,3 | 1 049 | 484 | 269 | 250 | 20 844 | 65 536 |
| Qwen3.8 27B, avec MTP | 63,1 | 50,6 | 1 125 | 452 | 217 | 300 | 22 105 | 65 536 |
| Qwen3.8 27B Turbo, Q4_K_M | 28,7 | 25,2 | 1 151 | 613 | 277 | 262 | 20 763 | 65 536 |
| Qwen3.8 27B Turbo, avec MTP | 57,3 | 46,1 | 1 140 | 576 | 228 | 276 | 21 492 | 65 536 |
| Qwen3.8 27B Heretic, Q4_K_M | 31,2 | 26,6 | 1 152 | 615 | 288 | 270 | 19 044 | 65 536 |
| Qwen2.5 Coder 32B, Q4_K_M | 26,0 | 23,0 | 593 | 204 | 290 | 275 | 22 406 | 24 576 |

## Conclusions

- **SYCL génère 13 à 31 % plus vite que Vulkan** sur les treize configurations.
- **En lecture, SYCL est 1,3 à 2,9 fois plus rapide**, sauf sur gpt-oss 20B, où les deux moteurs font jeu égal.
- **MTP double la génération de Qwen3.8 27B** : × 2,3 en SYCL et × 2,1 en Vulkan ; × 2,0 et × 1,8 pour la variante Turbo.
  60 à 72 % des tokens proposés sont acceptés.

## Limites

- Une seule série. Le protocole commun répétera ces mesures.
- Pas de comparaison avec la RTX 4090 ici : ses mesures sur ces modèles datent d'août et de début décembre, avec d'autres
  versions de llama.cpp et l'ECC actif.
- Pour les modèles rapides, la puissance repose sur peu de relevés : 6 pour gpt-oss 20B en SYCL.
- Vulkan dépend du pilote : Mesa 26.1.6 ici, et llama.cpp a gagné depuis un code dédié aux puces Xe2 (b13704).
