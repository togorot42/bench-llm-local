#!/usr/bin/env python3
"""Résume les journaux d'inspect en JSON : réussite question par question, sans le contenu des questions.

Usage : v/bin/python exporter.py <dossier des journaux> <modèle> [<modèle>...] > resultats.json
Une question en erreur compte comme un échec.
"""

import json
import sys
from datetime import datetime
from pathlib import Path

from inspect_ai.log import read_eval_log

racine = Path(sys.argv[1])
sortie = {}
for modele in sys.argv[2:]:
    epreuves = sortie[modele] = {}
    for f in sorted((racine / modele).glob("*.eval")):
        journal = read_eval_log(str(f))
        s = journal.samples or []
        debut, fin = (datetime.fromisoformat(d) for d in (journal.stats.started_at, journal.stats.completed_at))
        epreuves[journal.eval.task.split("/")[-1]] = {
            "questions": len(s),
            "tokens_generes": sum(u.output_tokens for q in s for u in q.model_usage.values()),
            "duree_s": round((fin - debut).total_seconds()),
            "tronquees": sum(q.output.stop_reason == "max_tokens" for q in s if q.output),
            "erreurs": sum(q.error is not None for q in s),
            "reussies": {
                str(q.id): int(any(v.value in (1, "C") for v in (q.scores or {}).values())) for q in s
            },
        }
json.dump({"modeles": sortie}, sys.stdout, ensure_ascii=False, separators=(",", ":"))
