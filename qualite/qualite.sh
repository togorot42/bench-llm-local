#!/usr/bin/env bash
# Mesure la qualité d'un modèle GGUF avec inspect_evals : code (BigCodeBench), raisonnement (MuSR),
# appels d'outils (BFCL). Méthode reprise de llm-quant-bench (yrougy), notation déterministe.
#
# Usage : qualite.sh <nom> <fichier.gguf> [<n_code> <n_raisonnement> <n_outils>]
#   Sans nombres : 1140, 250 et 1000 questions.
#
# Arrête llama-swap et les agents le temps de la mesure, puis les relance (trap).
# À lancer en root dans un screen ; inspect tourne sous le compte llm.

set -uo pipefail

NOM=${1:?nom requis}; MODELE=${2:?fichier GGUF requis}
N_CODE=${3:-1140}; N_RAIS=${4:-250}; N_OUTILS=${5:-1000}
SERVEUR=${SERVEUR:-/home/llm/llama.cpp-mistral/build/bin/llama-server}
EFFORT=${EFFORT:-low}          # reasoning_effort du gabarit de chat
MAX_TOKENS=${MAX_TOKENS:-8192} # limite en tokens et non en temps : ne favorise pas le modèle le plus rapide
CONNEXIONS=${CONNEXIONS:-4}
MARGE=${MARGE:-1024}          # MiB laissés libres sur la carte ; IQ3 déborde à 1024 pendant MuSR, prendre 2560
D=/home/llm/qualite
PORT=18125
read -ra AGENTS <<<"${CONTENEURS:-}"  # conteneurs à arrêter pendant la mesure, séparés par des espaces
ARRETES=()
SWAP=0
SRV=""; INS=""

log() { printf '[qualite %(%H:%M:%S)T] %s\n' -1 "$*"; }

restaurer() {
  [[ -n "$INS" ]] && kill "$INS" 2>/dev/null && wait "$INS" 2>/dev/null
  [[ -n "$SRV" ]] && kill "$SRV" 2>/dev/null && wait "$SRV" 2>/dev/null
  [[ $SWAP -eq 1 ]] && systemctl start llama-swap && SWAP=0
  [[ ${#ARRETES[@]} -gt 0 ]] && docker start "${ARRETES[@]}" >/dev/null && ARRETES=()
  log "services relancés"
}
trap restaurer EXIT
trap 'exit 130' INT TERM

systemctl is-active --quiet llama-swap && systemctl stop llama-swap && SWAP=1
for c in "${AGENTS[@]}"; do
  docker ps --format '{{.Names}}' | grep -qx "$c" && docker stop "$c" >/dev/null && ARRETES+=("$c")
done

mkdir -p "$D/journaux/$NOM"; chown -R llm:llm "$D/journaux"
"$SERVEUR" --port $PORT --host 127.0.0.1 --model "$MODELE" --moe-cache-fit --fit-target "$MARGE" \
  --ctx-size $((32768 * CONNEXIONS)) --parallel "$CONNEXIONS" --flash-attn on \
  --cache-type-k q8_0 --cache-type-v q8_0 -t 16 --cpu-range 0-15 --metrics \
  --temp 1.0 --top-p 1.0 --top-k 0 --min-p 0.005 --seed 42 \
  --chat-template-kwargs "{\"reasoning_effort\":\"$EFFORT\"}" >> "$D/journaux/$NOM/serveur.log" 2>&1 &
SRV=$!
for _ in $(seq 300); do
  kill -0 $SRV 2>/dev/null || { log "le serveur ne démarre pas"; tail -5 "$D/journaux/$NOM/serveur.log"; exit 1; }
  curl -sf -m 2 http://127.0.0.1:$PORT/health >/dev/null && break
  sleep 1
done
log "$NOM : serveur prêt"

epreuve() { # tâche limite options...
  local tache=$1 limite=$2 debut=$SECONDS code; shift 2
  [[ $limite -gt 0 ]] || return 0
  runuser -u llm -- env HOME=/home/llm LLAMACPP_BASE_URL=http://127.0.0.1:$PORT/v1 LLAMACPP_API_KEY=local \
    "$D/v/bin/inspect" eval "inspect_evals/$tache" --model "openai-api/llamacpp/$NOM" \
    --limit "$limite" --sample-shuffle 42 --seed 42 --max-tokens "$MAX_TOKENS" \
    --max-connections "$CONNEXIONS" --max-sandboxes "$CONNEXIONS" --no-fail-on-error \
    --log-dir "$D/journaux/$NOM" --display plain "$@" &
  INS=$!
  # inspect réessaie sans fin si le serveur tombe : on surveille les deux.
  wait -n "$SRV" "$INS"; code=$?
  if ! kill -0 "$SRV" 2>/dev/null; then
    log "$NOM : le serveur est tombé pendant $tache"; tail -3 "$D/journaux/$NOM/serveur.log"; exit 1
  fi
  INS=""
  log "$NOM : $tache, $limite questions en $((SECONDS - debut)) s (code $code)"
}
epreuve bigcodebench "$N_CODE"
epreuve musr "$N_RAIS"
epreuve bfcl "$N_OUTILS"
log "$NOM : terminé"
