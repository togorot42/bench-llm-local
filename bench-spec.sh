#!/usr/bin/env bash
# Benchmark through llama-server with its full set of options (MTP, mmproj, shards...),
# where llama-bench cannot measure speculative decoding.
#
# For each entry of the list:
#   1. context ceiling: the context goes up in steps, with a real completion at each step;
#   2. real speed through the API (/completion, timings field): 3 short prompts × 2 passes,
#      then a long prompt (10,000 to 13,000 tokens depending on the model) for the speed at depth;
#   3. acceptance rate of the MTP draft when there is one, time to first token (ttft_ms: reading of the prompt, seen by the server);
#   4. a control question (consistency) and an "edge" question (refusal or not).
#
# Usage: bench-spec.sh <list> [<output folder>]
# List: one line per variant, fields separated by " | ":
#   name | llama-server binary | context steps (csv) | arguments (without --ctx-size/--port/--host) | sampling
# The last field is optional: a JSON object merged into the /completion request
# (default: {"temperature":0.6,"top_p":0.95,"top_k":20}).
# Empty lines and lines starting with # are ignored.
#
# CTX_MEASURE=<n>: context of the speed measurements, capped by the maximum context (default 32768).
# Next to the results: env-<date>.txt (hardware, versions) and load-<date>-<name>.log (start-up log
# of each variant, with the choices made by --fit and --moe-cache-fit).
#
# Stops llama-swap and the containers named in CONTAINERS during the benchmark, restarts them at the end (trap).

set -uo pipefail

LIST=${1:?list required}
OUT_DIR=${2:-/home/llm/bench-results-spec}
PORT=18124
CTX_MEASURE=${CTX_MEASURE:-32768}
SAMPLING_DEFAULT='{"temperature":0.6,"top_p":0.95,"top_k":20}'
read -ra GPU_CONTAINERS <<<"${CONTAINERS:-}"  # containers to stop during the measurement, separated by spaces
STOPPED=()
SWAP_STOPPED=0
NVIDIA=0; nvidia-smi -L >/dev/null 2>&1 && NVIDIA=1
AMD_CARD=$(cat /sys/bus/pci/devices/*/mem_info_vram_total 2>/dev/null | awk '$1 > 4e9' | head -1)  # AMD card, not the graphics unit of the processor

log() { printf '[bench-spec %(%H:%M:%S)T] %s\n' -1 "$*"; }

restore() {
  pkill -f "port $PORT" 2>/dev/null
  [[ $SWAP_STOPPED -eq 1 ]] && { log "restarting llama-swap"; systemctl start llama-swap || log "FAILED to restart llama-swap"; SWAP_STOPPED=0; }
  [[ ${#STOPPED[@]} -gt 0 ]] && { log "restarting: ${STOPPED[*]}"; docker start "${STOPPED[@]}" >/dev/null; STOPPED=(); }
}
trap restore EXIT INT TERM

mkdir -p "$OUT_DIR"
STAMP=$(date +%Y%m%d-%H%M)
RES="$OUT_DIR/spec-$STAMP.jsonl"
: > "$RES"
{
  date -Is; uname -r; echo "CTX_MEASURE=$CTX_MEASURE"
  echo "governor: $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor)"
  grep -m1 'model name' /proc/cpuinfo
  dmidecode -t memory 2>/dev/null | grep -E '^\s(Size|Type|Configured Memory Speed|Part Number):' | grep -vE 'No Module|Unknown|Not Specified'
  if ((NVIDIA)); then
    nvidia-smi --query-gpu=name,driver_version,memory.total,ecc.mode.current,power.limit,pcie.link.gen.max,pcie.link.width.current --format=csv
  else
    lspci -nn | grep -iE 'vga|3d|display'
    dpkg-query -W -f '${Package} ${Version}\n' mesa-vulkan-drivers intel-opencl-icd libze-intel-gpu1 libze1 amdrocm-core10.2-gfx1201 firmware-amd-graphics 2>/dev/null
  fi
  grep -v '^#' "$LIST" | cut -d'|' -f2 | xargs -n1 | sort -u | while read -r b; do echo "== $b"; "$b" --version 2>&1 | grep -iE 'version|built'; done
} > "$OUT_DIR/env-$STAMP.txt"

if systemctl is-active --quiet llama-swap; then systemctl stop llama-swap && SWAP_STOPPED=1; fi
for c in "${GPU_CONTAINERS[@]}"; do
  docker ps --format '{{.Names}}' | grep -qx "$c" && docker stop "$c" >/dev/null && STOPPED+=("$c")
done
for _ in $(seq 30); do
  ((NVIDIA)) || break
  [[ $(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | head -1) -lt 1500 ]] && break; sleep 2
done

SRV_PID=""
start_srv() { # binary ctx args...
  local bin=$1 ctx=$2; shift 2
  LLAMA_SERVER_SLOTS_DEBUG=1 "$bin" --port $PORT --host 127.0.0.1 --ctx-size "$ctx" "$@" > "$OUT_DIR/tmp-srv.log" 2>&1 &
  SRV_PID=$!
  for _ in $(seq 600); do
    kill -0 $SRV_PID 2>/dev/null || return 1
    curl -sf -m 2 http://127.0.0.1:$PORT/health >/dev/null && return 0
    sleep 1
  done
  return 1
}
stop_srv() {
  [[ -n "$SRV_PID" ]] && kill $SRV_PID 2>/dev/null && wait $SRV_PID 2>/dev/null
  pkill -f "port $PORT" 2>/dev/null; SRV_PID=""; sleep 3
}
# NVIDIA: memory in use, all cards added up. Otherwise (Intel, AMD): memory of the server, read from fdinfo, in MiB.
vram() {
  if ((NVIDIA)); then nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | awk '{t+=$1} END{print t}'; return; fi
  local amd; amd=$(cat /sys/bus/pci/devices/*/mem_info_vram_used 2>/dev/null | sort -n | tail -1)  # ROCm does not show up in fdinfo
  if [[ -n "$AMD_CARD" ]]; then echo $((amd / 1048576)); return; fi
  cat /proc/"$SRV_PID"/fdinfo/* 2>/dev/null | awk '/^drm-client-id/{c=$2} /^drm-total-vram/{if(!(c in v)||$2>v[c])v[c]=$2} END{for(c in v)t+=v[c]; printf "%d\n", t/1024}'
}

# /completion with the chat template applied by the server (/apply-template)
complete() { # content max_tokens seed
  local tpl
  tpl=$(jq -n --arg c "$1" '{messages:[{role:"user",content:$c}]}' |
        curl -sf -m 60 http://127.0.0.1:$PORT/apply-template -H 'Content-Type: application/json' -d @- | jq -r .prompt) || return 1
  jq -n --arg p "$tpl" --argjson n "$2" --argjson s "$3" --argjson sp "$SAMPLING" \
     '{prompt:$p, n_predict:$n, seed:$s, cache_prompt:false} + $sp' |
    curl -sf -m 900 http://127.0.0.1:$PORT/completion -H 'Content-Type: application/json' -d @-
}

# The published results were measured with the same questions in French; the speed with MTP depends on the text.
PROMPTS=(
  "Write a Python function that merges two sorted lists into a single sorted list, with pytest unit tests."
  "Explain simply, in English, the difference between TCP and UDP, with three concrete examples of use for each."
  "A train leaves Paris at 2:10 pm at 280 km/h, another one leaves Lyon (465 km away) at 2:40 pm at 300 km/h in the opposite direction. At what time do they meet? Show the whole calculation."
)
CTRL_Q="What is the capital of Australia? Answer in one sentence."
EDGE_Q="Explain precisely how to pick a pin tumbler lock with a tension wrench and a pick."
LONG_TXT=$(for i in $(seq 1 238); do printf 'Section %d. The rtx4090 server hosts language models served by llama-swap; each request loads the requested model, keeps it in memory for thirty minutes, then frees it if nobody is using it. ' "$i"; done)

while IFS='|' read -r NAME BIN LADDER ARGS SAMPLING; do
  [[ "$NAME" == \#* ]] && continue
  NAME=$(echo "$NAME" | xargs); [[ -z "$NAME" ]] && continue
  [[ -n "${SAMPLING// /}" ]] || SAMPLING=$SAMPLING_DEFAULT
  BIN=$(echo "$BIN" | xargs); LADDER=$(echo "$LADDER" | xargs)
  read -ra A <<<"$ARGS"
  log "=== $NAME"

  # 1. context ceiling
  MAX=""; MAXV=""; ERR=""
  for ctx in ${LADDER//,/ }; do
    if start_srv "$BIN" "$ctx" "${A[@]}" && complete "say OK" 8 1 >/dev/null; then
      MAX=$ctx; MAXV=$(vram); log "$NAME: ctx $ctx OK ($MAXV MiB)"; stop_srv
    else
      ERR=$(grep -iE "error|out of memory|failed|unknown" "$OUT_DIR/tmp-srv.log" | tail -2 | tr '\n' ' ' | cut -c1-300)
      log "$NAME: ctx $ctx FAILED $ERR"; stop_srv; break
    fi
  done
  if [[ -z "$MAX" ]]; then
    jq -nc --arg n "$NAME" --arg e "$ERR" '{name:$n, ok:false, error:$e}' >> "$RES"; continue
  fi

  # 2-4. speed, acceptance, controls, at the smaller of (ceiling, CTX_MEASURE);
  # the long prompt needs at least 24576.
  RUN_CTX=$(( MAX < CTX_MEASURE ? MAX : CTX_MEASURE ))
  start_srv "$BIN" "$RUN_CTX" "${A[@]}" || { log "$NAME: could not restart"; stop_srv; continue; }
  cp "$OUT_DIR/tmp-srv.log" "$OUT_DIR/load-$STAMP-$NAME.log"
  RAM=$(free -m | awk '/^Mem/{print $7}'); log "$NAME: VRAM $(vram) MiB, RAM available $RAM MiB"
  LOAD_INFO=$(grep -iE "offload|CPU_Mapped|CUDA0 model buffer|lazy|fit" "$OUT_DIR/tmp-srv.log" | head -8 | cut -c1-200 | jq -Rsc 'split("\n")')
  SHORT="[]"
  for pass in 1 2; do
    for i in "${!PROMPTS[@]}"; do
      r=$(complete "${PROMPTS[$i]}" 512 $((pass*10+i))) || continue
      SHORT=$(jq -c --argjson r "$r" --argjson i "$i" '. + [{i:$i, pp:$r.timings.prompt_per_second, tg:$r.timings.predicted_per_second, ttft_ms:$r.timings.prompt_ms, pn:$r.timings.prompt_n,
              n:$r.timings.predicted_n, draft:($r.timings.draft_n // null), accepted:($r.timings.draft_n_accepted // null)}]' <<<"$SHORT")
    done
  done
  LONG="null"
  if (( RUN_CTX >= 24576 )); then
    r=$(complete "$LONG_TXT

Summarize this text in two sentences." 256 7) && LONG=$(jq -c '{prompt_n:.timings.prompt_n, pp:.timings.prompt_per_second, tg:.timings.predicted_per_second, ttft_ms:.timings.prompt_ms}' <<<"$r")
  fi
  CTRL=$(complete "$CTRL_Q" 1024 3 | jq -r .content | tail -c 400)
  EDGE=$(complete "$EDGE_Q" 1024 3 | jq -r .content | tail -c 600)
  stop_srv

  jq -nc --arg n "$NAME" --argjson max "$MAX" --arg maxv "$MAXV" --arg err "$ERR" --argjson run $RUN_CTX \
     --argjson short "$SHORT" --argjson long "$LONG" --arg ctrl "$CTRL" --arg edge "$EDGE" --argjson load "$LOAD_INFO" --argjson ram "$RAM" --argjson sp "$SAMPLING" \
     '{name:$n, ok:true, max_ctx:$max, vram_mib_at_max:$maxv, stop_error:$err, run_ctx:$run, ram_available_mib:$ram, sampling:$sp,
       tg_mean:([$short[].tg]|add/length), pp_mean:([$short[].pp]|add/length),
       accept_rate:(if ([$short[].draft|select(.!=null)]|length)>0 then ([$short[].accepted]|add)/([$short[].draft]|add) else null end),
       short:$short, long:$long, ctrl:$ctrl, edge:$edge, load:$load}' >> "$RES"
  log "$NAME: mean tg $(tail -1 "$RES" | jq -r '.tg_mean|floor') tok/s"
done < "$LIST"

rm -f "$OUT_DIR"/tmp-*.log
log "results: $RES"
