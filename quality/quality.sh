#!/usr/bin/env bash
# Measures the quality of a GGUF model with inspect_evals: code (BigCodeBench), reasoning (MuSR),
# tool calls (BFCL). Method taken from llm-quant-bench (Yves Rougy), deterministic scoring.
#
# Usage: quality.sh <name> <file.gguf> [<n_code> <n_reasoning> <n_tools>]
#   Without numbers: 1140, 250 and 1000 questions.
#
# Stops llama-swap and the containers named in CONTAINERS during the measurement, then restarts them (trap).
# Run as root in a screen session; inspect runs under the llm account.

set -uo pipefail

NAME=${1:?name required}; MODEL=${2:?GGUF file required}
N_CODE=${3:-1140}; N_REASON=${4:-250}; N_TOOLS=${5:-1000}
SERVER=${SERVER:-/home/llm/llama.cpp/build/bin/llama-server}
EFFORT=${EFFORT:-low}          # reasoning_effort of the chat template
MAX_TOKENS=${MAX_TOKENS:-8192} # limit in tokens, not in time: does not favour the faster model
CONNECTIONS=${CONNECTIONS:-4}
MARGIN=${MARGIN:-1024}         # MiB left free on the card; IQ3 runs out of memory at 1024 during MuSR, use 2560
D=/home/llm/quality
PORT=18125
read -ra AGENTS <<<"${CONTAINERS:-}"  # containers to stop during the measurement, separated by spaces
STOPPED=()
SWAP=0
SRV=""; INS=""

log() { printf '[quality %(%H:%M:%S)T] %s\n' -1 "$*"; }

restore() {
  [[ -n "$INS" ]] && kill "$INS" 2>/dev/null && wait "$INS" 2>/dev/null
  [[ -n "$SRV" ]] && kill "$SRV" 2>/dev/null && wait "$SRV" 2>/dev/null
  [[ $SWAP -eq 1 ]] && systemctl start llama-swap && SWAP=0
  [[ ${#STOPPED[@]} -gt 0 ]] && docker start "${STOPPED[@]}" >/dev/null && STOPPED=()
  log "services restarted"
}
trap restore EXIT
trap 'exit 130' INT TERM

systemctl is-active --quiet llama-swap && systemctl stop llama-swap && SWAP=1
for c in "${AGENTS[@]}"; do
  docker ps --format '{{.Names}}' | grep -qx "$c" && docker stop "$c" >/dev/null && STOPPED+=("$c")
done

mkdir -p "$D/logs/$NAME"; chown -R llm:llm "$D/logs"
"$SERVER" --port $PORT --host 127.0.0.1 --model "$MODEL" --moe-cache-fit --fit-target "$MARGIN" \
  --ctx-size $((32768 * CONNECTIONS)) --parallel "$CONNECTIONS" --flash-attn on \
  --cache-type-k q8_0 --cache-type-v q8_0 -t 16 --cpu-range 0-15 --metrics \
  --temp 1.0 --top-p 1.0 --top-k 0 --min-p 0.005 --seed 42 \
  --chat-template-kwargs "{\"reasoning_effort\":\"$EFFORT\"}" >> "$D/logs/$NAME/server.log" 2>&1 &
SRV=$!
for _ in $(seq 300); do
  kill -0 $SRV 2>/dev/null || { log "the server does not start"; tail -5 "$D/logs/$NAME/server.log"; exit 1; }
  curl -sf -m 2 http://127.0.0.1:$PORT/health >/dev/null && break
  sleep 1
done
log "$NAME: server ready"

run() { # task limit options...
  local task=$1 limit=$2 start=$SECONDS code; shift 2
  [[ $limit -gt 0 ]] || return 0
  runuser -u llm -- env HOME=/home/llm LLAMACPP_BASE_URL=http://127.0.0.1:$PORT/v1 LLAMACPP_API_KEY=local \
    "$D/v/bin/inspect" eval "inspect_evals/$task" --model "openai-api/llamacpp/$NAME" \
    --limit "$limit" --sample-shuffle 42 --seed 42 --max-tokens "$MAX_TOKENS" \
    --max-connections "$CONNECTIONS" --max-sandboxes "$CONNECTIONS" --no-fail-on-error \
    --log-dir "$D/logs/$NAME" --display plain "$@" &
  INS=$!
  # inspect retries forever if the server goes down: both are watched.
  wait -n "$SRV" "$INS"; code=$?
  if ! kill -0 "$SRV" 2>/dev/null; then
    log "$NAME: the server went down during $task"; tail -3 "$D/logs/$NAME/server.log"; exit 1
  fi
  INS=""
  log "$NAME: $task, $limit questions in $((SECONDS - start)) s (code $code)"
}
run bigcodebench "$N_CODE"
run musr "$N_REASON"
run bfcl "$N_TOOLS"
log "$NAME: done"
