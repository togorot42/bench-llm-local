#!/bin/bash
# measure.sh [--dry-run]: recognises the card mounted in the machine and runs the whole protocol, with nothing else to set.
#   NVIDIA: CUDA and Vulkan; AMD: ROCm and Vulkan; Intel: SYCL and Vulkan. Reference version, then control version.
#   --dry-run: prints what would run, without measuring.
#   CARDS=2: splits each model across two identical cards. BACKENDS=cuda: measures this backend only.
B=/home/llm/bench M=/home/llm/models L=/home/llm/llama.cpp
R=$L-b13704 T=$L                      # trees of the reference and control versions, built with build.sh
IGPU='Ryzen|RAPHAEL|GRANITE|llvmpipe'  # graphics unit of the processor: never measured
cd "$(dirname "$(readlink -f "$0")")" || exit 1
PCIS=()
for d in /sys/bus/pci/devices/*; do   # the card is the graphics controller plugged into a PCIe port of the processor
  case $(cat "$d/class") in 0x0300*|0x0302*|0x0380*) ;; *) continue ;; esac
  [ "$(cat "$d/vendor") $(cat "$d/device")" = "0x1002 0x13c0" ] && continue
  [ "${#PCIS[@]}" -gt 0 ] && [ "$(cat "$d/vendor") $(cat "$d/device")" != "$VENDOR $MODEL" ] && continue
  PCIS+=("$(basename "$d")"); VENDOR=$(cat "$d/vendor"); MODEL=$(cat "$d/device")
done
[ "${#PCIS[@]}" -ge "${CARDS:=1}" ] || { echo "${#PCIS[@]} card found, $CARDS requested"; exit 1; }
PCI=$(IFS=,; echo "${PCIS[*]:0:CARDS}")  # addresses separated by commas
[ -n "$PCI" ] || { echo "no card found"; exit 1; }
case "$VENDOR $MODEL" in  # cards that lspci does not name yet
  "0x8086 0xe223") NAME="Arc Pro B70" ;;
  "0x1002 0x7551") NAME="Radeon AI PRO R9700" ;;
  "0x10de "*) NAME=$(nvidia-smi -i "${PCIS[0]}" --query-gpu=name --format=csv,noheader | sed 's/^NVIDIA //') ;;
  *) NAME=$(lspci -s "${PCIS[0]}" | sed 's/.*\[\(.*\)\].*/\1/') ;;
esac
[ "$CARDS" -gt 1 ] && NAME="$CARDS x $NAME"
CARD=$(tr 'A-Z /' 'a-z--' <<<"$NAME" | tr -cd 'a-z0-9-')
export CUDA_DEVICE_ORDER=PCI_BUS_ID  # CUDA0 is then the first PCI address
case $VENDOR in
  0x10de) BACKEND=cuda; PREFIX=CUDA ;;
  0x1002) BACKEND=rocm; PREFIX=ROCm ;;
  0x8086) BACKEND=sycl; PREFIX= ;;
  *) echo "unknown vendor: $VENDOR"; exit 1 ;;
esac
device() { "$1/build/bin/llama-bench" --list-devices 2>/dev/null | grep -E "^ *$2[0-9]+:" | grep -vE "$IGPU" | head -"$CARDS" | sed 's/^ *//; s/:.*//' | paste -sd/; }
say() { echo "[measure $(date +%T)] $*"; }
run() {  # title, backend, tree, options
  local title=$1 backend=$2 tree=$3 dev; shift 3
  [[ " ${BACKENDS:-$backend} " = *" $backend "* ]] || return
  if [ "$backend" = sycl ]; then
    local w=/usr/local/bin/llama-server-sycl; [ "$tree" = "$R" ] && w=$B/llama-server-sycl-b13704
    set -- "$@" --bin "env LLAMA_BIN=llama-bench $w" --build-dir "$tree/build-sycl"
  else
    dev=$(device "$tree" "$([ "$backend" = vulkan ] && echo Vulkan || echo $PREFIX)")
    [ -n "$dev" ] || { say "FAILED: $backend does not see the card"; return; }
    set -- "$@" --bin "$tree/build/bin/llama-bench" --build-dir "$tree/build" --device "$dev"
  fi
  say "$title"
  set -- ./bench-card.py --card "$CARD" --backend "$backend" --pci "$PCI" --models-dir $M --output "$OUTPUT" "$@"
  if [ -n "$DRY" ]; then printf '%q ' "$@"; echo; else "$@"; fi
}
DRY=; [ "${1:-}" = --dry-run ] && DRY=1
OUTPUT=$B/protocol-$CARD
if [ -z "$DRY" ]; then
  mkdir -p "$OUTPUT"; exec > >(tee -a "$OUTPUT/run.log") 2>&1
fi
say "$NAME ($PCI)"
run "$BACKEND, reference" "$BACKEND" "$R"
run "vulkan, reference" vulkan "$R"
run "$BACKEND, control" "$BACKEND" "$T" --control
run "vulkan, control" vulkan "$T" --control
echo "END $(date +%T)"
