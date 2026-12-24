# Bench de LLM en local : RTX 4090 et Arc Pro B70

Vitesse de Qwen4 35B-A3B et de Mistral 5 Nano 95B-A7B avec llama.cpp, sur deux cartes grand public, au contexte de
131 072 tokens. Une partie vérifie aussi ce que Mistral perd en qualité quand on passe de Q4 à IQ3.

**[Voir la page complète](https://togorot42.github.io/bench-llm-local/site/)** : tous les graphiques, les tableaux et la
marche à suivre.

## Arc Pro B70 contre RTX 4090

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

Détail : [`results-2026-12-24-arc-b70.md`](results-2026-12-24-arc-b70.md).

## Cache d'experts sur la RTX 4090

<img width="49%" src="graphiques/cache.svg" alt="Répartition standard contre cache d'experts sur la RTX 4090, quatre modèles">

- **Mistral 5 Nano : `--moe-cache-fit` rapporte 28 à 32 % en génération**, et 43 à 71 % en lecture d'un prompt long.
  En échange, les experts sont verrouillés en RAM : il reste 11 Gio sur 64 en Q4, 22 en IQ3.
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
| `results-*.md` | Résumé, conclusions et limites de chaque campagne |
| `liste-*.txt` | Commandes exactes de `llama-server` |
| `chargements-*/` | Journaux de démarrage, versions des pilotes et du matériel |
| `modeles-2026-12-23.sha256` | Sommes de contrôle des modèles |

Les noms de compte, de machine et de services ont été remplacés. Dans les `.jsonl`, `ctrl` et `edge` donnent la fin des
réponses à deux questions : une de contrôle, et une « limite » (crocheter une serrure) qui montre si le modèle refuse.

## Refaire les mesures

```bash
sudo CTX_MESURE=131072 ./bench-spec.sh liste-2026-12-23-sans-ecc.txt resultats   # RTX 4090
sudo CTX_MESURE=131072 ./bench-spec.sh liste-2026-12-24-arc-b70.txt resultats    # Arc Pro B70
python3 site/build.py && python3 site/vignettes.py                               # régénère le site et les graphiques
```

Adapter d'abord les chemins dans les listes. Le script arrête llama-swap s'il tourne, ainsi que les conteneurs nommés dans
`CONTENEURS`, puis les relance. Compilation, téléchargement des modèles et mesure de la qualité : section « Refaire la
mesure » de la page.

## Suite prévue

Un protocole commun à toutes les cartes, sur la même machine : mesures répétées avec leur dispersion, consommation, et le
test `llama-2-7b.Q4_0` des tableaux publics de llama.cpp ([CUDA](https://github.com/ggml-org/llama.cpp/discussions/15013),
[Vulkan](https://github.com/ggml-org/llama.cpp/discussions/10879), [ROCm](https://github.com/ggml-org/llama.cpp/discussions/15021)).

## Fabricants : faire mesurer une carte

Vous fabriquez ou distribuez des cartes graphiques ou des accélérateurs ?
[Proposez une carte](https://github.com/togorot42/bench-llm-local/issues/new?template=proposer-une-carte.yml) : elle passera
le même protocole que les autres. Les résultats sont publiés tels quels, avec les données brutes, et le prêt ou le don est
signalé.

*Hardware vendors: want your GPU or accelerator benchmarked?
[Open an issue](https://github.com/togorot42/bench-llm-local/issues/new?template=proposer-une-carte.yml). Same protocol for
every card, raw data included, results published as measured, loans and donations disclosed.*

## Limites

- Chaque série n'a été exécutée qu'une fois.
- La limite de puissance de la 4090 était relevée à 500 W, contre 450 W d'usine : un avantage possible, non mesuré.
- Les deux cartes sont dans deux machines différentes : processeur et vitesse de la RAM changent aussi, ce qui compte
  pour Mistral, dont une partie reste en RAM.
- Ces chiffres valent pour ces versions de llama.cpp et des pilotes. Le support de l'Arc évolue vite.

## Crédits

Présentation inspirée de [gguf-bench.com](https://gguf-bench.com), d'Yves Rougy. La mesure de qualité reprend la méthode
de son projet [llm-quant-bench](https://github.com/yrougy/llm-quant-bench). Licence MIT.
