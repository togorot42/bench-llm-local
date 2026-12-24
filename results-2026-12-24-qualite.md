# Qualité de Mistral 5 Nano, IQ3 contre Q4 (2026-12-24)

Version illustrée : [`site/index.html`](site/index.html), section « Qualité ». Résultats question par question :
[`results-2026-12-24-qualite.json`](results-2026-12-24-qualite.json). Scripts : [`qualite/`](qualite/).

Méthode reprise de [llm-quant-bench](https://github.com/yrougy/llm-quant-bench) d'Yves Rougy : épreuves
d'inspect_evals à notation déterministe, mêmes questions pour les deux versions.

| Épreuve | Questions | UD-Q4_K_XL | UD-IQ3_XXS | Écart (points, à 95 %) | Réussies par une seule (Q4 / IQ3) |
|---|---|---|---|---|---|
| Code (BigCodeBench) | 400 | 62,7 % | 63,0 % | +0,2 ± 3,4 | 24 / 25 |
| Raisonnement (MuSR) | 250 | 63,2 % | 70,0 % | +6,8 ± 5,5 | 17 / 34 |
| Appels d'outils (BFCL) | 500 | 66,6 % | 68,8 % | +2,2 ± 2,3 | 12 / 23 |

## Conclusions

- **Aucune perte mesurable en IQ3.** Sur le code, une perte de plus de 3 points est peu probable.
- **IQ3 n'est pas « meilleur » pour autant.** L'avance en raisonnement (p = 0,02 pour trois épreuves) peut venir du
  tirage : une seule passe, à température 1. Il faudrait la répéter avec d'autres graines pour trancher.
- **IQ3 est donc le choix par défaut sur cette machine** : 82 tok/s contre 75, et 22 Gio de RAM libres contre 11.

## Débordement de la VRAM en IQ3

Avec `--moe-cache-fit` et la marge par défaut (1 024 Mio), le serveur IQ3 est tombé sur « CUDA error: out of memory »
à la première question de MuSR, avec 4 requêtes en parallèle. MuSR et BFCL ont été refaits avec `--fit-target 2560`,
sans incident. La marge change l'emplacement des experts, pas les poids. Q4 a tenu avec la marge par défaut.

## Limites

- Un seul modèle, une seule passe, `reasoning_effort` à « low », 8 192 tokens au plus par réponse
  (réponses de code coupées : 6 en Q4, 10 en IQ3).
- Questions en anglais. Ni le français, ni les longs contextes, ni les images ne sont testés.
- Une conversation BFCL par version a dépassé le contexte de 32 768 tokens : comptée comme un échec.
