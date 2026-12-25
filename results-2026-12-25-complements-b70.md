# Arc Pro B70 : MTP, threads, utilisateurs simultanés, puissance et contexte, 25 décembre 2026

Carte ASUS 32 Go (sous-système `1043:8020`), limite d'usine de 312 W, même machine et mêmes fichiers que le
[protocole commun](results-2026-12-25-protocole.md). llama.cpp b13704, sauf `llama-server`, en b13665. Ces mesures complètent celles du 24 décembre
et suivent le même programme que [celles de la R9700](results-2026-12-25-nuit-r9700.md) : `protocole/nuit.py --etapes`.

## Conclusions

- **MTP à activer sur les 27B et sur Qwen4**, pas sur Mistral 5 Nano.
- **SYCL plutôt que Vulkan**, pour un utilisateur comme pour plusieurs. Exceptions : gpt-oss 20B avec 32 requêtes à la fois, Qwen3.6 35B à partir de
  32 768 tokens en contexte, et Qwen4 non censuré sans MTP.
- **Mistral en Vulkan était bien sous-estimé** : avec les threads du processeur éveillés, il génère 56 à 73 % plus vite. SYCL reste devant.
- **Une limite de 218 W au lieu de 312 W** coûte 5 % de génération au plus en SYCL, mais jusqu'à 15 % de lecture. Elle ne fait économiser de
  l'énergie que sur les modèles qui dépassaient cette puissance.
- **Contexte long.** Avec 65 536 tokens en contexte, la génération perd 32 à 55 % en SYCL, contre 17 à 36 % sur la R9700.

## MTP

`--spec-type draft-mtp --spec-draft-n-max 3`, contexte de 131 072 tokens (65 536 pour les 27B). Tokens générés par seconde, moyenne de six réponses :

| Modèle | SYCL, sans → avec | Vulkan, sans → avec | Tokens acceptés |
|---|---:|---:|---:|
| Qwen3.8 27B | 27,4 → 63,1 | 24,3 → 50,6 | 60 à 63 % |
| Qwen3.8 27B Turbo | 28,7 → 57,3 | 25,2 → 46,1 | 72 % |
| Qwen3.6 27B | 28,7 → 70,1 | 24,9 → 53,2 | 72 à 73 % |
| Qwen4 | 82,7 → 95,7 | 50,3 → 82,2 | 45 % |
| Qwen4 non censuré | 70,3 → 97,3 | 73,9 → 87,4 | 46 % |
| Mistral 5 Nano IQ3, sans cache | 55,9 → 52,4 | 40,0 → 37,5 | 37 % |
| Mistral 5 Nano IQ3, cache d'experts | 48,7 → 41,1 | 39,3 → 37,3 | 35 % |
| Mistral 5 Nano Q4, sans cache | 44,7 → 43,6 | 29,2 → 33,7 | 36 à 38 % |
| Mistral 5 Nano Q4, cache d'experts | 31,4 → 27,4 | échec | 39 % |

- Sur Mistral, MTP ne rapporte que dans un cas, le Q4 en Vulkan (+15 %). Sur la R9700, il est utile avec le cache d'experts ; ici, non.
- La lecture d'un prompt long perd 6 à 13 % en Vulkan. En SYCL, elle varie de −10 à +7 %.
- Les mesures sans MTP datent du 24 décembre, sauf Mistral en Vulkan, refait le 25 avec les threads éveillés.

## Mistral en Vulkan : threads éveillés

| llama-server, contexte de 131 072 tokens | Par défaut | `OMP_WAIT_POLICY=active` |
|---|---:|---:|
| Mistral 5 Nano IQ3 | 23,1 | 40,0 |
| Mistral 5 Nano Q4 | 18,7 | 29,2 |
| Mistral 5 Nano IQ3, cache d'experts | 38,1 | 39,3 |
| Qwen4, entier sur la carte | 50,3 | 50,6 |

`GOMP_SPINCOUNT=3000000` donne 38,3 tok/s en IQ3. SYCL n'est pas concerné : compilé avec l'OpenMP d'Intel, que llama.cpp règle lui-même, il
génère 55,9 tok/s en IQ3 et 44,7 en Q4 sans rien changer.

## Plusieurs requêtes à la fois

Tokens générés par seconde au total ; chaque requête lit 512 tokens et en écrit 128.

| Modèle | SYCL, 1 → 8 → 32 | Vulkan, 1 → 8 → 32 |
|---|---:|---:|
| gpt-oss 20B | 135 → 285 → 448 | 104 → 184 → 635 |
| Gemma 4 26B-A4B | 98 → 348 → 710 | 81 → 272 → 366 |
| Qwen3.6 35B-A3B | 110 → 350 → 495 | 99 → 312 → 398 |
| Qwen3.5 9B | 92 → 525 → 1 056 | 75 → 277 → 394 |
| Qwen3.8 27B | 28 → 167 → 357 | 24 → 98 → 177 |

En Vulkan, le débit baisse sur les cinq modèles entre 8 et 16 requêtes, puis remonte à 32. La cause n'est pas connue.

## Limite de puissance

En SYCL, de 312 à 218 W :

| Modèle | Génération | Puissance en génération | Lecture |
|---|---:|---:|---:|
| gpt-oss 20B | −4,7 % | 255 → 217 W | −5,8 % |
| Gemma 4 26B-A4B | −0,7 % | 220 → 217 W | −1,9 % |
| Qwen3.6 35B-A3B | +0,1 % | 215 → 215 W | −5,0 % |
| Qwen3.8 27B | −1,8 % | 268 → 218 W | −15,0 % |

## Contexte long

Tokens générés par seconde, selon le nombre de tokens déjà en contexte :

| Modèle, SYCL | 0 | 8 192 | 32 768 | 65 536 |
|---|---:|---:|---:|---:|
| gpt-oss 20B | 136,8 | 123,8 | 96,8 | 77,3 |
| Gemma 4 26B-A4B | 99,1 | 86,0 | 73,1 | 61,0 |
| Qwen3.6 35B-A3B | 111,6 | 96,6 | 69,3 | 50,6 |
| Qwen3.5 9B | 92,4 | 84,2 | 66,4 | 51,9 |
| Qwen3.8 27B | 27,7 | 26,1 | 22,3 | 18,7 |

En Vulkan, Qwen3.6 35B passe devant SYCL à partir de 32 768 tokens : 71,7 puis 56,8 tok/s. La lecture souffre davantage que la génération : à
65 536 tokens, elle est 2,3 à 8 fois plus lente en SYCL que contexte vide.

## Lecture lente en Vulkan : cause non trouvée

Entre llama.cpp b13665 et b13704, la lecture en Vulkan a perdu jusqu'à près de deux tiers de sa vitesse sur cette carte. Couper l'extension matricielle
(`GGML_VK_DISABLE_COOPMAT=1`), le produit entier (`GGML_VK_DISABLE_INTEGER_DOT_PRODUCT=1`) ou les deux ne la rétablit pas de façon démontrée. Sans produit
entier, gpt-oss 20B lit 3 640 tok/s au lieu de 2 761, mais une autre mesure sans rien couper donne 3 330 : l'écart n'est pas concluant.

## Limites

- Une seule exécution par test ; chaque valeur de `llama-bench` est la moyenne de trois mesures. Le protocole n'a pas été répété sur cette carte.
- **La lecture en Vulkan varie beaucoup d'un lancement à l'autre** : de 321 à 420 tok/s pour Qwen3.8 27B, à réglage identique. Ne pas comparer ces
  valeurs à moins de 30 % d'écart.
- Non mesurés : endurance, quantifications, taille de lot, et Qwen3.8 27B en Vulkan au-delà de 32 768 tokens.
- Mistral Q4 avec le cache d'experts en Vulkan ne démarre pas, comme sur la R9700.
- Mistral Q4 en SYCL avec cache d'experts et MTP a été mesuré deux fois, 26,0 puis 27,4 tok/s, à cause d'une allocation de mémoire en échec
  signalée par le noyau pendant le premier chargement.

Mesures brutes : `protocole/resultats/arc-b70/nuit/`. Les dossiers `serveur-moe` et `serveur-autres` reprennent les mesures du 24 décembre.
