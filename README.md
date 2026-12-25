# Bench de LLM en local : RTX 4090, Arc Pro B70, Radeon AI PRO R9700 et deux RTX 5060 Ti

Vitesse de modèles de langage ouverts avec llama.cpp, carte par carte. Dix-sept passent un protocole commun sur la même
machine ; Qwen4 35B-A3B et Mistral 5 Nano 95B-A7B sont mesurés à part, au contexte de 131 072 tokens. Une partie vérifie
aussi ce que Mistral perd en qualité quand on passe de Q4 à IQ3.

**[Voir la page complète](https://togorot42.github.io/bench-llm-local/site/)** : tous les graphiques, les tableaux et la
marche à suivre.

## Chaque carte avec son meilleur réglage

<p>
<img width="49%" src="graphiques/meilleur.svg" alt="Tokens générés par seconde avec le meilleur réglage de chaque carte : RTX 4090, Arc Pro B70, Radeon AI PRO R9700 et deux RTX 5060 Ti, sept configurations">
<img width="49%" src="graphiques/rtx5060ti.svg" alt="Deux RTX 5060 Ti : tokens générés par seconde en layer et en tensor, avec et sans MTP, cinq modèles">
</p>

- **La RTX 4090 est devant partout** : 15 à 24 % d'avance sur les deux 5060 Ti pour les quatre premiers modèles, 34 à 42 % sur la meilleure des autres
  cartes pour les trois derniers. Qwen4 et Mistral dépassent ses 24 Go : elle utilise pour eux le cache d'experts.
- **Deux RTX 5060 Ti 16 Go passent devant les cartes de 32 Go** sur les quatre modèles comparés avec `--split-mode tensor` : 15 à 40 % d'avance sur la
  meilleure des deux.
- **`tensor` et MTP se cumulent** : Qwen3.8 27B passe de 21,5 à 88,3 tok/s. Avec les réglages par défaut, la paire est derrière la B70 sur ce modèle.
- **Une seule 5060 Ti suffit pour Qwen3.8 27B en Q3** : 61 tok/s avec MTP, avec 32 768 tokens de contexte.
- **Pour beaucoup de requêtes, une copie du modèle par carte** : 44 % de débit en plus sur gpt-oss 20B avec 32 requêtes.

Détail : [`results-2026-12-25-rtx-4090.md`](results-2026-12-25-rtx-4090.md) et
[`results-2026-12-25-rtx-5060-ti.md`](results-2026-12-25-rtx-5060-ti.md).

## Protocole commun : les réglages par défaut

<p>
<img width="49%" src="graphiques/protocole-generation.svg" alt="Tokens générés par seconde : RTX 4090 en CUDA, Arc Pro B70 en SYCL, Radeon AI PRO R9700 en ROCm et en Vulkan, deux RTX 5060 Ti en CUDA, neuf modèles">
<img width="49%" src="graphiques/protocole-lecture.svg" alt="Tokens lus par seconde, prompt de 4 096 tokens : RTX 4090 en CUDA, Arc Pro B70 en SYCL, Radeon AI PRO R9700 en ROCm et en Vulkan, deux RTX 5060 Ti en CUDA, neuf modèles">
</p>

La même machine, les mêmes fichiers, la même version de llama.cpp. Les deux RTX 5060 Ti se partagent les couches du modèle (`layer`).

- **La RTX 4090 génère 1,5 à 1,6 fois plus vite que la R9700** et lit 2,3 à 3,1 fois plus vite. C'est aussi elle qui produit le plus de tokens par
  joule.
- **La R9700 génère 4 à 31 % plus vite que la B70**, et 13 à 56 % plus vite avec 16 384 tokens en contexte, chaque carte étant prise
  avec son meilleur moteur.
- **En lecture de 4 096 tokens, tout dépend du modèle** : la R9700 est 1,4 à 2 fois plus rapide sur les MoE de 20 à 35B, la B70 est devant
  sur presque tous les modèles denses.
- **Sur la R9700, essayer Vulkan** : il génère 20 à 43 % plus vite que ROCm sur ces MoE. ROCm lit le plus souvent plus vite.
- **Sur la B70, préférer SYCL** : la lecture en Vulkan a même perdu 5 à 64 % entre llama.cpp b13665 et b13704.

Détail : [`results-2026-12-25-protocole.md`](results-2026-12-25-protocole.md).

## RTX 4090 : quels réglages ?

<p>
<img width="49%" src="graphiques/rtx4090-ram.svg" alt="RTX 4090, Qwen4 et Mistral 5 Nano : tokens générés par seconde par défaut, threads éveillés, avec cache d'experts, avec et sans MTP">
<img width="49%" src="graphiques/rtx4090-mtp.svg" alt="RTX 4090 : tokens générés par seconde avec et sans MTP, trois modèles de 27B, puis Qwen4 avec le cache d'experts">
</p>

- **Qwen4 : cache d'experts et MTP ensemble** (`--moe-cache-fit`). La version non censurée atteint 184 tok/s, contre 145 à 149 avec un seul des deux ou
  aucun. Il faut 20 Gio de RAM en plus.
- **Un modèle déborde sur la RAM ? Garder les threads du processeur éveillés** : sans `GOMP_SPINCOUNT=3000000` ni cache d'experts, Qwen4 et Mistral
  tombent à 15 à 17 tok/s.
- **Mistral 5 Nano : cache d'experts, sans MTP.** 89 tok/s en IQ3, 82 en Q4.
- **MTP sur les 27B** : vitesse multipliée par 1,9 à 2,3, pour 4 % de lecture en moins.
- **Une limite de 315 W au lieu de 450 W ne change pas la génération.** La lecture perd 8 à 12 %.

Détail : [`results-2026-12-25-rtx-4090.md`](results-2026-12-25-rtx-4090.md).

## Radeon AI PRO R9700 : quels réglages ?

<p>
<img width="49%" src="graphiques/nuit-attente.svg" alt="Mistral 5 Nano sur la R9700 : tokens générés par seconde, threads du processeur par défaut puis éveillés">
<img width="49%" src="graphiques/nuit-simultanees.svg" alt="R9700 : tokens générés par seconde au total avec 32 requêtes simultanées, ROCm et Vulkan, cinq modèles">
<img width="49%" src="graphiques/mtp-r9700.svg" alt="R9700 : tokens générés par seconde avec et sans MTP, Qwen3.8 27B, Qwen3.6 27B, Qwen4 et Mistral 5 Nano">
</p>

- **Un modèle déborde sur la RAM ? Garder les threads du processeur éveillés** : `GOMP_SPINCOUNT=3000000` fait passer Mistral 5 Nano
  IQ3 de 12 à 55 tok/s en ROCm. Tout llama.cpp compilé avec GCC peut être concerné, quelle que soit la carte.
- **Activer MTP sur les 27B et sur Qwen4** : vitesse multipliée par 1,8 à 2,3 sur les premiers, +21 à +65 % sur Qwen4. Sur Mistral 5 Nano, il
  n'aide qu'avec le cache d'experts.
- **Baisser la limite de puissance à 210 W** : la génération perd 1 à 5 %, la lecture 10 à 14 %, et chaque joule produit 20 à 41 % de tokens
  en plus.
- **Vulkan pour un seul utilisateur, ROCm pour beaucoup** : ROCm passe devant entre 8 et 16 requêtes simultanées.
- **Une heure sans pause ne la ralentit pas** : 28,7 tok/s du début à la fin.

Détail : [`results-2026-12-25-nuit-r9700.md`](results-2026-12-25-nuit-r9700.md).

## Arc Pro B70 : quels réglages ?

- **Activer MTP sur les 27B et sur Qwen4** : en SYCL, vitesse multipliée par 2 à 2,4 sur les premiers, +16 à +38 % sur Qwen4. Mistral 5 Nano n'y
  gagne rien, sauf en Q4 avec Vulkan.
- **Préférer SYCL à Vulkan** dans presque tous les cas, pour un utilisateur comme pour plusieurs. Exceptions : gpt-oss 20B avec 32 requêtes à la
  fois, Qwen3.6 35B en contexte long, et Qwen4 non censuré sans MTP.
- **Mistral 5 Nano en Vulkan : garder les threads du processeur éveillés**, comme sur la R9700. L'IQ3 passe de 23 à 40 tok/s, le Q4 de 19 à 29.
- **Une limite de 218 W au lieu de 312 W** coûte 5 % de génération au plus, mais jusqu'à 15 % de lecture.
- **Le contexte long lui coûte plus qu'à la R9700** : avec 65 536 tokens, la génération perd 32 à 55 %, contre 17 à 36 %.

Détail : [`results-2026-12-25-complements-b70.md`](results-2026-12-25-complements-b70.md).

## Arc Pro B70 contre RTX 4090, deux machines différentes

<p>
<img width="49%" src="graphiques/generation.svg" alt="Tokens générés par seconde : RTX 4090, Arc Pro B70 en SYCL et en Vulkan, quatre modèles">
<img width="49%" src="graphiques/lecture.svg" alt="Tokens lus par seconde sur un prompt long : RTX 4090, Arc Pro B70 en SYCL et en Vulkan, quatre modèles">
</p>

- **En SYCL, la B70 génère à 51 à 87 % de la vitesse de la 4090** et lit les longs prompts à 39 à 71 %.
- **Vulkan est nettement plus lent**, sauf en génération sur Qwen4 non censuré. Le pilote y est pour beaucoup : Mesa 26.1.6
  ici, alors que [d'autres mesures](https://github.com/riceharvest/awesome-b70) montrent un gros gain avec 26.2.5.
- **Le cache d'experts ralentit la B70 en SYCL**, de 13 à 30 %.
- La version de llama.cpp n'explique pas l'écart : refaites avec celle de la 4090, deux configurations donnent les mêmes
  vitesses de génération à 1 % près.

**À savoir** : la 4090 a depuis été refaite dans la même machine que la B70, voir plus haut. Les mesures de cette section datent d'avant le réglage des threads décrit plus haut. La 4090, et la B70 en Vulkan sur Mistral, y sont
sous-estimées. Les deux ont été refaites.

Détail : [`results-2026-12-24-arc-b70.md`](results-2026-12-24-arc-b70.md).

## Onze autres modèles sur l'Arc Pro B70

<p>
<img width="49%" src="graphiques/autres.svg" alt="Tokens générés par seconde sur l'Arc Pro B70, en SYCL et en Vulkan, onze modèles">
<img width="49%" src="graphiques/autres-lecture.svg" alt="Tokens lus par seconde sur l'Arc Pro B70, en SYCL et en Vulkan, onze modèles">
</p>

- **SYCL génère 13 à 31 % plus vite que Vulkan** et lit jusqu'à 2,9 fois plus vite, sauf gpt-oss 20B, à égalité en lecture.
- **MTP double la génération de Qwen3.8 27B** en SYCL : 63 tok/s au lieu de 27, et 57 au lieu de 29 pour la variante Turbo.

Détail : [`results-2026-12-24-arc-b70-autres.md`](results-2026-12-24-arc-b70-autres.md).

## Cache d'experts sur la RTX 4090, premières mesures

<img width="49%" src="graphiques/cache.svg" alt="Répartition standard contre cache d'experts sur la RTX 4090, quatre modèles">

Dans l'autre machine, le 23 décembre, sans le réglage des threads.

- **Mistral 5 Nano : `--moe-cache-fit` rapporte 28 à 32 % en génération**, et 43 à 71 % en lecture d'un prompt long.
  En échange, les experts sont verrouillés en RAM : il reste 11 Gio sur 64 en Q4, 22 en IQ3.
  Ce gain est probablement surestimé : les mesures sans cache datent d'avant le réglage des threads.
- **Qwen4 : le cache n'ajoute que 3 à 6 %** et ralentit la lecture. Une version récente de llama.cpp suffit à gagner
  7 à 8 %.
- **MTP ralentit Mistral 5 Nano** de 8 à 13 % : moins de 40 % des tokens proposés sont acceptés.
- **Couper l'ECC rapporte 4 à 16 %.** La carte ne corrige alors plus les erreurs de mémoire.

## Qualité : IQ3 contre Q4

<img width="49%" src="graphiques/qualite.svg" alt="Questions réussies par Mistral 5 Nano en Q4 et en IQ3 : code, raisonnement, appels d'outils">

Aucune perte mesurable en IQ3 sur le code, le raisonnement et les appels d'outils. L'avance d'IQ3 en raisonnement peut
venir du hasard : une seule passe, à température 1.

## Données brutes

| Fichiers | Contenu |
|---|---|
| `results-*.jsonl` | Vitesse : une ligne par configuration, avec chaque réponse mesurée |
| `results-2026-12-24-qualite.json` | Qualité : résultat question par question |
| `results-*-capteurs.csv` | Relevé par seconde : débit, puissances, températures, mémoire |
| `results-*.md` | Résumé, conclusions et limites de chaque campagne |
| `liste-*.txt` | Commandes exactes de `llama-server` |
| `chargements-*/` | Journaux de démarrage, versions des pilotes et du matériel |
| `protocole/resultats/` | Protocole commun : chaque mesure, l'environnement et les capteurs, carte par carte |
| `protocole/resultats/*/nuit/` | Mesures longues : puissance, contexte, requêtes simultanées, partage entre deux cartes, quantifications, `llama-server` |
| `modeles.json` | Dépôt Hugging Face, révision, taille et empreinte SHA-256 de chaque modèle |

Les noms de compte, de machine et de services ont été remplacés. Dans les `.jsonl`, `ctrl` et `edge` donnent la fin des
réponses à deux questions : une de contrôle, et une « limite » (crocheter une serrure) qui montre si le modèle refuse.

## Matériel

### Cartes

|  | RTX 4090 | Arc Pro B70 | Radeon AI PRO R9700 | RTX 5060 Ti 16 Go (deux) |
|---|---|---|---|---|
| Fabricant | ASUS | ASUS | Gigabyte AI TOP 32G (GV-R9700AI TOP-32GD, révision 1.1) | Gigabyte |
| Puce | AD102, 16 384 cœurs CUDA | 32 cœurs Xe2, 256 unités XMX | Navi 48, 64 unités de calcul, 4 096 processeurs | GB206, 4 608 cœurs CUDA |
| Mémoire | 24 Go GDDR6X, 384 bits | 32 Go GDDR6, 256 bits | 32 Go GDDR6, 256 bits | 16 Go GDDR7 par carte, 128 bits |
| Débit de la mémoire | 1 008 Go/s | 608 Go/s | 640 Go/s | 448 Go/s par carte |
| PCIe | 4.0 x16 | 5.0 x16 | 5.0 x16 | 5.0 x8 par carte |
| Limite de puissance | 500 W dans la machine A, 450 W (usine) dans la B | 312 W | 300 W | 180 W par carte |
| Moteurs mesurés | CUDA, Vulkan | SYCL, Vulkan | ROCm, Vulkan | CUDA, Vulkan |
| Pilotes | NVIDIA 550.163.01 (machine A), 620.70.10 (machine B) | Mesa 26.1.6, Intel Compute Runtime 26.44 | Mesa 26.1.6, ROCm 10.2 | NVIDIA 620.70.10 (modules libres) |
| Machine | A, puis B | B | B | B |

### Machines

|  | Machine A | Machine B, commune à toutes les cartes du protocole |
|---|---|---|
| Processeur | Core i9-14900K, 24 cœurs | Ryzen 9 9950X3D, 16 cœurs, 128 Mo de cache L3 |
| Carte mère | MSI MPG Z790 CARBON WIFI | ASUS ProArt X870E-CREATOR WIFI, BIOS 2604 |
| Mémoire | 2 × 32 Go Corsair CMK64GX5M2B6600C32, DDR5 à 6 600 MT/s | 2 × 32 Go Corsair CMK64GX5M2B6600C32, réglées à 5 600 MT/s, puis à 6 000 pour la RTX 4090 |
| Disque des modèles | Kingston SFYRD2000G, 2 To | Lexar THOR ULTRA, 1 To, sur un emplacement PCIe 4.0 x4 |
| Alimentation | be quiet! Straight Power 11, 750 W | 1 200 W |
| Système | Debian 13, noyau 6.12 | Debian 13, noyau 7.3.8 |

Pour écrire un token, un modèle dense relit tous ses poids. Le débit de la mémoire vidéo divisé par la taille du modèle donne donc un plafond de vitesse : environ 31 tok/s sur la B70 et 23 sur la 5060 Ti pour Qwen3.8 27B en Q4 (19,4 Go). Les caractéristiques des puces et des mémoires viennent des fabricants ou de sites de référence, le reste est relevé sur les machines.

## Modèles

Chaque lien ouvre le fichier exact, à la révision mesurée : son empreinte SHA-256 est celle du fichier utilisé ici.

| Modèle | Quantification | Dépôt Hugging Face | Fichiers, à la révision mesurée | Taille |
|---|---|---|---|---:|
| Qwen4 35B-A3B | UD-Q4_K_M | [unsloth/Qwen4-35B-A3B-GGUF](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF) | [Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/blob/d49b0dd682459a960efb39c685a03179c0d7d146/UD-Q4_K_M/Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf)<br>[Qwen4-35B-A3B-UD-Q4_K_M-00002-of-00002.gguf](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/blob/d49b0dd682459a960efb39c685a03179c0d7d146/UD-Q4_K_M/Qwen4-35B-A3B-UD-Q4_K_M-00002-of-00002.gguf)<br>[mmproj-F16.gguf](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/blob/d49b0dd682459a960efb39c685a03179c0d7d146/mmproj-F16.gguf) | 36,1 Go |
| Qwen4 35B-A3B non censuré | Q4_K_M | [OpenUncensored/Qwen4-35B-A3B-Uncensored-GGUF](https://huggingface.co/OpenUncensored/Qwen4-35B-A3B-Uncensored-GGUF) | [Qwen4-35B-A3B-Uncensored-Q4_K_M.gguf](https://huggingface.co/OpenUncensored/Qwen4-35B-A3B-Uncensored-GGUF/blob/81a0b3d826fcfb27cdc3a04ee91df94218a451d7/Qwen4-35B-A3B-Uncensored-Q4_K_M.gguf)<br>[mtp-Qwen4-35B-A3B-Uncensored-Q8_0.gguf](https://huggingface.co/OpenUncensored/Qwen4-35B-A3B-Uncensored-GGUF/blob/81a0b3d826fcfb27cdc3a04ee91df94218a451d7/mtp-Qwen4-35B-A3B-Uncensored-Q8_0.gguf) | 38,0 Go |
| Mistral 5 Nano 95B-A7B | UD-IQ3_XXS | [unsloth/NemoChonk-Nano-95B-A7B-Preview-GGUF](https://huggingface.co/unsloth/NemoChonk-Nano-95B-A7B-Preview-GGUF) | [NemoChonk-Nano-95B-A7B-Preview-UD-IQ3_XXS.gguf](https://huggingface.co/unsloth/NemoChonk-Nano-95B-A7B-Preview-GGUF/blob/230bd63684ec5070de38c6feecec8ce2767de429/NemoChonk-Nano-95B-A7B-Preview-UD-IQ3_XXS.gguf)<br>[mtp-NemoChonk-Nano-95B-A7B-Preview-Q8_0.gguf](https://huggingface.co/unsloth/NemoChonk-Nano-95B-A7B-Preview-GGUF/blob/230bd63684ec5070de38c6feecec8ce2767de429/mtp-NemoChonk-Nano-95B-A7B-Preview-Q8_0.gguf) | 44,9 Go |
| Mistral 5 Nano 95B-A7B | UD-Q4_K_XL | [unsloth/NemoChonk-Nano-95B-A7B-Preview-GGUF](https://huggingface.co/unsloth/NemoChonk-Nano-95B-A7B-Preview-GGUF) | [NemoChonk-Nano-95B-A7B-Preview-UD-Q4_K_XL-00001-of-00002.gguf](https://huggingface.co/unsloth/NemoChonk-Nano-95B-A7B-Preview-GGUF/blob/230bd63684ec5070de38c6feecec8ce2767de429/UD-Q4_K_XL/NemoChonk-Nano-95B-A7B-Preview-UD-Q4_K_XL-00001-of-00002.gguf)<br>[NemoChonk-Nano-95B-A7B-Preview-UD-Q4_K_XL-00002-of-00002.gguf](https://huggingface.co/unsloth/NemoChonk-Nano-95B-A7B-Preview-GGUF/blob/230bd63684ec5070de38c6feecec8ce2767de429/UD-Q4_K_XL/NemoChonk-Nano-95B-A7B-Preview-UD-Q4_K_XL-00002-of-00002.gguf) | 53,4 Go |
| Llama 2 7B | Q4_0 | [TheBloke/Llama-2-7B-GGUF](https://huggingface.co/TheBloke/Llama-2-7B-GGUF) | [llama-2-7b.Q4_0.gguf](https://huggingface.co/TheBloke/Llama-2-7B-GGUF/blob/b4e04e128f421c93a5f1e34ac4d7ca9b0af47b80/llama-2-7b.Q4_0.gguf) | 3,8 Go |
| Gemma 4 E4B | Q4_K_M | [unsloth/gemma-4-E4B-it-GGUF](https://huggingface.co/unsloth/gemma-4-E4B-it-GGUF) | [gemma-4-E4B-it-Q4_K_M.gguf](https://huggingface.co/unsloth/gemma-4-E4B-it-GGUF/blob/bfc15c382204943c3a8fff0c750b94ae2364d7a3/gemma-4-E4B-it-Q4_K_M.gguf)<br>[mmproj-F16.gguf](https://huggingface.co/unsloth/gemma-4-E4B-it-GGUF/blob/bfc15c382204943c3a8fff0c750b94ae2364d7a3/mmproj-F16.gguf) | 6,0 Go |
| Qwen3.5 9B | Q4_K_M | [unsloth/Qwen3.5-9B-GGUF](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF) | [Qwen3.5-9B-Q4_K_M.gguf](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF/blob/f5846433681a9b551a3be2f1f90931e9b03b8cce/Qwen3.5-9B-Q4_K_M.gguf) | 5,7 Go |
| Ornith 1.0 9B | Q4_K_M | [ornith-ai/Ornith-1.0-9B-GGUF](https://huggingface.co/ornith-ai/Ornith-1.0-9B-GGUF) | [ornith-1.0-9b-Q4_K_M.gguf](https://huggingface.co/ornith-ai/Ornith-1.0-9B-GGUF/blob/3296bc7a404871a72ac3f1903f561459c09b5c17/ornith-1.0-9b-Q4_K_M.gguf) | 5,6 Go |
| gpt-oss 20B | MXFP4 | [ggml-org/gpt-oss-20b-GGUF](https://huggingface.co/ggml-org/gpt-oss-20b-GGUF) | [gpt-oss-20b-MXFP4.gguf](https://huggingface.co/ggml-org/gpt-oss-20b-GGUF/blob/41e8a94d15d62070b36cf4553a0250717ecf46b8/gpt-oss-20b-MXFP4.gguf) | 12,1 Go |
| Devstral Small 2 24B | UD-Q4_K_XL | [unsloth/Devstral-Small-2-24B-Instruct-2512-GGUF](https://huggingface.co/unsloth/Devstral-Small-2-24B-Instruct-2512-GGUF) | [Devstral-Small-2-24B-Instruct-2512-UD-Q4_K_XL.gguf](https://huggingface.co/unsloth/Devstral-Small-2-24B-Instruct-2512-GGUF/blob/d41219d9f4c2a7947b16e9e4760761098c8de97c/Devstral-Small-2-24B-Instruct-2512-UD-Q4_K_XL.gguf) | 14,5 Go |
| Gemma 4 26B-A4B | UD-Q4_K_M | [unsloth/gemma-4-26B-A4B-it-GGUF](https://huggingface.co/unsloth/gemma-4-26B-A4B-it-GGUF) | [gemma-4-26B-A4B-it-UD-Q4_K_M.gguf](https://huggingface.co/unsloth/gemma-4-26B-A4B-it-GGUF/blob/c099eb48e663fd284577b04978a94ffccb261841/gemma-4-26B-A4B-it-UD-Q4_K_M.gguf) | 16,9 Go |
| Qwen3.5 27B | Q4_K_M | [bartowski/Qwen_Qwen3.5-27B-GGUF](https://huggingface.co/bartowski/Qwen_Qwen3.5-27B-GGUF) | [Qwen_Qwen3.5-27B-Q4_K_M.gguf](https://huggingface.co/bartowski/Qwen_Qwen3.5-27B-GGUF/blob/f425a3b84f09891959d9a896077b3046fcf50619/Qwen_Qwen3.5-27B-Q4_K_M.gguf) | 18,0 Go |
| Qwen3.6 27B | UD-Q4_K_XL | [unsloth/Qwen3.6-27B-GGUF](https://huggingface.co/unsloth/Qwen3.6-27B-GGUF) | [Qwen3.6-27B-UD-Q4_K_XL.gguf](https://huggingface.co/unsloth/Qwen3.6-27B-GGUF/blob/eff7310b099938f3cd9f794b97493201d7c4b11d/Qwen3.6-27B-UD-Q4_K_XL.gguf)<br>[mmproj-F16.gguf](https://huggingface.co/unsloth/Qwen3.6-27B-GGUF/blob/f31e38426bd3f5be50ca5bca4331e0f4b036b2ef/mmproj-F16.gguf) | 18,5 Go |
| Qwen3.6 27B MTP | UD-Q4_K_XL | [unsloth/Qwen3.6-27B-MTP-GGUF](https://huggingface.co/unsloth/Qwen3.6-27B-MTP-GGUF) | [Qwen3.6-27B-UD-Q4_K_XL.gguf](https://huggingface.co/unsloth/Qwen3.6-27B-MTP-GGUF/blob/5cb35eb3dcbf52dbce5f87dbc64df6aaffadcace/Qwen3.6-27B-UD-Q4_K_XL.gguf) | 17,9 Go |
| Qwen3.6 35B-A3B | UD-Q3_K_M | [unsloth/Qwen3.6-35B-A3B-GGUF](https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF) | [Qwen3.6-35B-A3B-UD-Q3_K_M.gguf](https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF/blob/d1cb0861c117275a7ce8a91c61b567394107f69a/Qwen3.6-35B-A3B-UD-Q3_K_M.gguf) | 16,6 Go |
| Qwen3.6 35B-A3B | UD-Q4_K_M | [unsloth/Qwen3.6-35B-A3B-GGUF](https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF) | [Qwen3.6-35B-A3B-UD-Q4_K_M.gguf](https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF/blob/d1cb0861c117275a7ce8a91c61b567394107f69a/Qwen3.6-35B-A3B-UD-Q4_K_M.gguf) | 22,1 Go |
| Qwen3.8 27B | Q4_K_M | [ggml-org/Qwen3.8-27B-GGUF](https://huggingface.co/ggml-org/Qwen3.8-27B-GGUF)<br>[unsloth/Qwen3.8-27B-GGUF](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF) | [Qwen3.8-27B-Q4_K_M.gguf](https://huggingface.co/ggml-org/Qwen3.8-27B-GGUF/blob/c1869413dece09109e55b7dcc2c77ef382b0d0bd/Qwen3.8-27B-Q4_K_M.gguf)<br>[mtp-Qwen3.8-27B-Q4_0.gguf](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF/blob/4af51b3542f775b0a8e4b310bfb3f17e01c306c9/MTP/mtp-Qwen3.8-27B-Q4_0.gguf) | 20,8 Go |
| Qwen3.8 27B Unsloth | UD-Q4_K_M | [unsloth/Qwen3.8-27B-GGUF](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF) | [Qwen3.8-27B-UD-Q4_K_M.gguf](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF/blob/4af51b3542f775b0a8e4b310bfb3f17e01c306c9/Qwen3.8-27B-UD-Q4_K_M.gguf) | 16,6 Go |
| Qwen3.8 27B Unsloth | UD-Q3_K_XL | [unsloth/Qwen3.8-27B-GGUF](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF) | [Qwen3.8-27B-UD-Q3_K_XL.gguf](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF/blob/4af51b3542f775b0a8e4b310bfb3f17e01c306c9/Qwen3.8-27B-UD-Q3_K_XL.gguf) | 13,1 Go |
| Qwen3.8 27B Heretic | Q4_K_M | [0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored-GGUF](https://huggingface.co/0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored-GGUF) | [RVN-Q4_K_M.gguf](https://huggingface.co/0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored-GGUF/blob/ab8d7bd81d03117501e4da60cccdff4c80f0eea0/RVN-Q4_K_M.gguf)<br>[mmproj-Qwen3.8-27B-Q8_0.gguf](https://huggingface.co/0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored-GGUF/blob/ab8d7bd81d03117501e4da60cccdff4c80f0eea0/mmproj-Qwen3.8-27B-Q8_0.gguf) | 17,2 Go |
| Qwen3.8 27B Turbo | Q4_K_M | [DavidAU/Qwen3.8-27B-TURBO-Fable-Cold-Fusion-735-882-Heretic-Uncensored-NEO-CODER-MAX-MTP-GGUF](https://huggingface.co/DavidAU/Qwen3.8-27B-TURBO-Fable-Cold-Fusion-735-882-Heretic-Uncensored-NEO-CODER-MAX-MTP-GGUF) | [Qwen3.8-27B-TurboFCFusion-735-882-Here-Uncen-NEO-CODER-MAX-MTP-Q4_K_M.gguf](https://huggingface.co/DavidAU/Qwen3.8-27B-TURBO-Fable-Cold-Fusion-735-882-Heretic-Uncensored-NEO-CODER-MAX-MTP-GGUF/blob/656cb7ad4d195117c79944ff077a534cd4714819/Qwen3.8-27B-TurboFCFusion-735-882-Here-Uncen-NEO-CODER-MAX-MTP-Q4_K_M.gguf)<br>[mmproj-BF16.gguf](https://huggingface.co/DavidAU/Qwen3.8-27B-TURBO-Fable-Cold-Fusion-735-882-Heretic-Uncensored-NEO-CODER-MAX-MTP-GGUF/blob/656cb7ad4d195117c79944ff077a534cd4714819/mmproj-BF16.gguf) | 19,4 Go |
| Qwen2.5 Coder 32B | Q4_K_M | [bartowski/Qwen2.5-Coder-32B-Instruct-GGUF](https://huggingface.co/bartowski/Qwen2.5-Coder-32B-Instruct-GGUF) | [Qwen2.5-Coder-32B-Instruct-Q4_K_M.gguf](https://huggingface.co/bartowski/Qwen2.5-Coder-32B-Instruct-GGUF/blob/f8f85375712bb28af26e45399f2a0b540a2a42b7/Qwen2.5-Coder-32B-Instruct-Q4_K_M.gguf) | 19,9 Go |

## Refaire les mesures

```bash
./telecharger.py /home/llm/models "mistral 5" "qwen4 35b"                        # modèles, empreintes vérifiées
sudo CTX_MESURE=131072 ./bench-spec.sh liste-2026-12-23-sans-ecc.txt resultats   # RTX 4090
sudo CTX_MESURE=131072 ./bench-spec.sh liste-2026-12-24-arc-b70.txt resultats    # Arc Pro B70
python3 site/build.py && python3 site/vignettes.py                               # régénère le site et les graphiques
```

Adapter d'abord les chemins dans les listes. Le script arrête llama-swap s'il tourne, ainsi que les conteneurs nommés dans
`CONTENEURS`, puis les relance. Compilation et mesure de la qualité : section « Refaire la
mesure » de la page.

## Le protocole commun

Toutes les cartes passent dans la même machine. [`protocole/mesurer.sh`](protocole/mesurer.sh) reconnaît la carte et lance
[`protocole/bench-carte.py`](protocole/bench-carte.py) avec chaque moteur :

- **Même version de llama.cpp pour toutes les cartes**, fixée dans [`protocole/version.json`](protocole/version.json) : b13704,
  du 24 décembre 2026, compilée avec [`protocole/compiler.sh`](protocole/compiler.sh). Le script refuse les autres. Quatre modèles témoins sont aussi mesurés avec une seconde version : le gain dû à
  llama.cpp ne se confond pas avec celui de la carte. Version, options de compilation et modifications des sources sont
  enregistrées avec les résultats.
- **Trois mesures par test**, avec leur dispersion et la consommation de la carte.
- **Le test `llama-2-7b.Q4_0` des tableaux publics** de llama.cpp ([CUDA](https://github.com/ggml-org/llama.cpp/discussions/15013),
  [Vulkan](https://github.com/ggml-org/llama.cpp/discussions/10879), [ROCm](https://github.com/ggml-org/llama.cpp/discussions/15021)).
- **Des mesures en plus, jusqu'à huit heures par carte,** avec [`protocole/nuit.py`](protocole/nuit.py) : limite de puissance, contexte long, requêtes
  simultanées, quantifications, une heure d'endurance, `llama-server` avec et sans MTP.
- **Les cinq modèles de [gguf-bench.com](https://gguf-bench.com)**, qui mesure leur qualité selon la quantification : la
  vitesse d'un côté, la qualité de l'autre.

## Fabricants : faire mesurer une carte

Vous fabriquez ou distribuez des cartes graphiques ou des accélérateurs ?
[Proposez une carte](https://github.com/togorot42/bench-llm-local/issues/new?template=proposer-une-carte.yml) : elle passera
le même protocole que les autres. Les résultats sont publiés tels quels, avec les données brutes, et le prêt ou le don est
signalé.

*Hardware vendors: want your GPU or accelerator benchmarked?
[Open an issue](https://github.com/togorot42/bench-llm-local/issues/new?template=proposer-une-carte.yml). Same protocol for
every card, raw data included, results published as measured, loans and donations disclosed.*

## Limites

- Chaque série n'a été exécutée qu'une fois ; dans le protocole commun, chaque test compte trois mesures.
- Le protocole a été repassé quatre fois sur la R9700 : la génération s'écarte de 4,5 % au plus de la première passe, la lecture de 18 %. Un
  écart de génération de moins de 5 % entre deux cartes ne prouve donc rien.
- La puissance vient du capteur de chaque carte, pas d'une mesure à la prise.
- Dans la machine commune, la RAM tournait à 6 000 MT/s pour la 4090 et à 5 600 pour les autres cartes : un petit avantage possible sur Qwen4 et
  Mistral, dont une partie reste en RAM.
- Les premières mesures de la 4090 viennent d'une autre machine, avec une limite de puissance relevée à 500 W : ne pas les comparer aux autres cartes.
- Ces chiffres valent pour ces versions de llama.cpp et des pilotes. Le support de l'Arc évolue vite.

## Crédits

Présentation inspirée de [gguf-bench.com](https://gguf-bench.com), d'Yves Rougy. La mesure de qualité reprend la méthode
de son projet [llm-quant-bench](https://github.com/yrougy/llm-quant-bench). Licence MIT.
