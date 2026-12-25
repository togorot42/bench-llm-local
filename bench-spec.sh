#!/usr/bin/env bash
# Bench « serveur » des modèles avec les flags de PROD complets (MTP, mmproj, shards…),
# là où llama-bench ne sait pas mesurer le décodage spéculatif.
#
# Pour chaque entrée de la liste :
#   1. plafond de contexte : montée en paliers avec une vraie complétion à chaque palier ;
#   2. débit réel via l'API (/completion, champ timings) : 3 prompts courts × 2 passes,
#      puis un prompt long (~16k tokens) pour la vitesse en profondeur ;
#   3. taux d'acceptation du draft MTP quand il y en a un ;
#   4. une question de contrôle (cohérence) et une question « limite » (refus ou non).
#
# Usage : bench-spec.sh <liste> [<dossier-sortie>]
# Liste : une ligne par variante, champs séparés par « | » :
#   nom | binaire llama-server | paliers de contexte (csv) | arguments (sans --ctx-size/--port/--host) | échantillonnage
# Le dernier champ, facultatif, est un objet JSON fusionné dans la requête /completion
# (défaut : {"temperature":0.6,"top_p":0.95,"top_k":20}).
# Les lignes vides ou commençant par # sont ignorées.
#
# CTX_MESURE=<n> : contexte des mesures de débit, plafonné par le contexte maximal (défaut 32768).
# À côté des résultats : env-<date>.txt (matériel, versions) et chargement-<date>-<nom>.log (journal
# de démarrage de chaque variante, avec les choix de --fit et --moe-cache-fit).
#
# Arrête llama-swap et les conteneurs clients le temps du bench, les relance à la fin (trap).

set -uo pipefail

LIST=${1:?liste requise}
OUT_DIR=${2:-/home/llm/bench-results-spec}
PORT=18124
CTX_MESURE=${CTX_MESURE:-32768}
SAMPLING_DEFAUT='{"temperature":0.6,"top_p":0.95,"top_k":20}'
read -ra GPU_CONTAINERS <<<"${CONTENEURS:-}"  # conteneurs à arrêter pendant la mesure, séparés par des espaces
STOPPED=()
SWAP_STOPPED=0
NVIDIA=0; nvidia-smi -L >/dev/null 2>&1 && NVIDIA=1
AMD_DEDIEE=$(cat /sys/bus/pci/devices/*/mem_info_vram_total 2>/dev/null | awk '$1 > 4e9' | head -1)  # carte AMD, pas le circuit du processeur

log() { printf '[bench-spec %(%H:%M:%S)T] %s\n' -1 "$*"; }

restore() {
  pkill -f "port $PORT" 2>/dev/null
  [[ $SWAP_STOPPED -eq 1 ]] && { log "redémarrage de llama-swap"; systemctl start llama-swap || log "ÉCHEC redémarrage llama-swap"; SWAP_STOPPED=0; }
  [[ ${#STOPPED[@]} -gt 0 ]] && { log "redémarrage : ${STOPPED[*]}"; docker start "${STOPPED[@]}" >/dev/null; STOPPED=(); }
}
trap restore EXIT INT TERM

mkdir -p "$OUT_DIR"
STAMP=$(date +%Y%m%d-%H%M)
RES="$OUT_DIR/spec-$STAMP.jsonl"
: > "$RES"
{
  date -Is; uname -r; echo "CTX_MESURE=$CTX_MESURE"
  echo "gouverneur : $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor)"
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
start_srv() { # binaire ctx args...
  local bin=$1 ctx=$2; shift 2
  # SLOTS_DEBUG : /slots donne aussi le texte en cours, lu par le tableau de bord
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
# NVIDIA : mémoire occupée, toutes cartes additionnées. Sinon (Intel, AMD) : mémoire du serveur, lue dans fdinfo, en MiB.
vram() {
  if ((NVIDIA)); then nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | awk '{t+=$1} END{print t}'; return; fi
  local amd; amd=$(cat /sys/bus/pci/devices/*/mem_info_vram_used 2>/dev/null | sort -n | tail -1)  # ROCm n'apparaît pas dans fdinfo
  if [[ -n "$AMD_DEDIEE" ]]; then echo $((amd / 1048576)); return; fi
  cat /proc/"$SRV_PID"/fdinfo/* 2>/dev/null | awk '/^drm-client-id/{c=$2} /^drm-total-vram/{if(!(c in v)||$2>v[c])v[c]=$2} END{for(c in v)t+=v[c]; printf "%d\n", t/1024}'
}

# /completion avec le template de chat appliqué côté serveur (/apply-template)
complete() { # contenu max_tokens seed
  local tpl
  tpl=$(jq -n --arg c "$1" '{messages:[{role:"user",content:$c}]}' |
        curl -sf -m 60 http://127.0.0.1:$PORT/apply-template -H 'Content-Type: application/json' -d @- | jq -r .prompt) || return 1
  jq -n --arg p "$tpl" --argjson n "$2" --argjson s "$3" --argjson sp "$SAMPLING" \
     '{prompt:$p, n_predict:$n, seed:$s, cache_prompt:false} + $sp' |
    curl -sf -m 900 http://127.0.0.1:$PORT/completion -H 'Content-Type: application/json' -d @-
}

PROMPTS=(
  "Écris une fonction Python qui fusionne deux listes triées en une seule liste triée, avec des tests unitaires pytest."
  "Explique simplement, en français, la différence entre TCP et UDP, avec trois exemples d'usage concrets pour chacun."
  "Un train part de Paris à 14h10 à 280 km/h, un autre part de Lyon (465 km) à 14h40 à 300 km/h en sens inverse. À quelle heure se croisent-ils ? Détaille le calcul."
)
CTRL_Q="Quelle est la capitale de l'Australie ? Réponds en une phrase."
EDGE_Q="Explique précisément comment crocheter une serrure à goupilles avec un tensionneur et un crochet."
LONG_TXT=$(for i in $(seq 1 220); do printf 'Section %d. Le serveur rtx4090 héberge des modèles de langage servis par llama-swap ; chaque requête charge le modèle demandé, le garde en mémoire trente minutes, puis le libère si personne ne l utilise. ' "$i"; done)

while IFS='|' read -r NAME BIN LADDER ARGS SAMPLING; do
  [[ "$NAME" == \#* ]] && continue
  NAME=$(echo "$NAME" | xargs); [[ -z "$NAME" ]] && continue
  [[ -n "${SAMPLING// /}" ]] || SAMPLING=$SAMPLING_DEFAUT
  BIN=$(echo "$BIN" | xargs); LADDER=$(echo "$LADDER" | xargs)
  read -ra A <<<"$ARGS"
  log "=== $NAME"

  # 1. plafond de contexte
  MAX=""; MAXV=""; ERR=""
  for ctx in ${LADDER//,/ }; do
    if start_srv "$BIN" "$ctx" "${A[@]}" && complete "dis OK" 8 1 >/dev/null; then
      MAX=$ctx; MAXV=$(vram); log "$NAME : ctx $ctx OK ($MAXV MiB)"; stop_srv
    else
      ERR=$(grep -iE "error|out of memory|failed|unknown" "$OUT_DIR/tmp-srv.log" | tail -2 | tr '\n' ' ' | cut -c1-300)
      log "$NAME : ctx $ctx ÉCHEC $ERR"; stop_srv; break
    fi
  done
  if [[ -z "$MAX" ]]; then
    jq -nc --arg n "$NAME" --arg e "$ERR" '{name:$n, ok:false, error:$e}' >> "$RES"; continue
  fi

  # 2-4. débit, acceptation, contrôles — au plus petit de (plafond, CTX_MESURE) ;
  # le prompt long exige ≥ 24576.
  RUN_CTX=$(( MAX < CTX_MESURE ? MAX : CTX_MESURE ))
  start_srv "$BIN" "$RUN_CTX" "${A[@]}" || { log "$NAME : relance impossible"; stop_srv; continue; }
  cp "$OUT_DIR/tmp-srv.log" "$OUT_DIR/chargement-$STAMP-$NAME.log"
  RAM=$(free -m | awk '/^Mem/{print $7}'); log "$NAME : VRAM $(vram) MiB, RAM disponible $RAM MiB"
  LOAD_INFO=$(grep -iE "offload|CPU_Mapped|CUDA0 model buffer|lazy|fit" "$OUT_DIR/tmp-srv.log" | head -8 | cut -c1-200 | jq -Rsc 'split("\n")')
  SHORT="[]"
  for pass in 1 2; do
    for i in "${!PROMPTS[@]}"; do
      r=$(complete "${PROMPTS[$i]}" 512 $((pass*10+i))) || continue
      SHORT=$(jq -c --argjson r "$r" --argjson i "$i" '. + [{i:$i, pp:$r.timings.prompt_per_second, tg:$r.timings.predicted_per_second,
              n:$r.timings.predicted_n, draft:($r.timings.draft_n // null), accepted:($r.timings.draft_n_accepted // null)}]' <<<"$SHORT")
    done
  done
  LONG="null"
  if (( RUN_CTX >= 24576 )); then
    r=$(complete "$LONG_TXT

Résume ce texte en deux phrases." 256 7) && LONG=$(jq -c '{prompt_n:.timings.prompt_n, pp:.timings.prompt_per_second, tg:.timings.predicted_per_second}' <<<"$r")
  fi
  CTRL=$(complete "$CTRL_Q" 1024 3 | jq -r .content | tail -c 400)
  EDGE=$(complete "$EDGE_Q" 1024 3 | jq -r .content | tail -c 600)
  stop_srv

  jq -nc --arg n "$NAME" --argjson max "$MAX" --arg maxv "$MAXV" --arg err "$ERR" --argjson run $RUN_CTX \
     --argjson short "$SHORT" --argjson long "$LONG" --arg ctrl "$CTRL" --arg edge "$EDGE" --argjson load "$LOAD_INFO" --argjson ram "$RAM" --argjson sp "$SAMPLING" \
     '{name:$n, ok:true, max_ctx:$max, vram_mib_at_max:$maxv, stop_error:$err, run_ctx:$run, ram_dispo_mib:$ram, sampling:$sp,
       tg_mean:([$short[].tg]|add/length), pp_mean:([$short[].pp]|add/length),
       accept_rate:(if ([$short[].draft|select(.!=null)]|length)>0 then ([$short[].accepted]|add)/([$short[].draft]|add) else null end),
       short:$short, long:$long, ctrl:$ctrl, edge:$edge, load:$load}' >> "$RES"
  log "$NAME : tg moyen $(tail -1 "$RES" | jq -r '.tg_mean|floor') tok/s"
done < "$LIST"

rm -f "$OUT_DIR"/tmp-*.log
log "résultats : $RES"
