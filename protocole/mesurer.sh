#!/bin/bash
# mesurer.sh [--essai] : reconnaît la carte montée dans la machine et passe tout le protocole, sans autre réglage.
#   NVIDIA : CUDA et Vulkan ; AMD : ROCm et Vulkan ; Intel : SYCL et Vulkan. Version de référence, puis version témoin.
#   --essai : affiche ce qui serait lancé, sans mesurer.
#   CARTES=2 : répartit chaque modèle sur deux cartes identiques. MOTEURS=cuda : ne mesure que ce moteur.
B=/home/llm/bench M=/home/llm/models L=/home/llm/llama.cpp
R=$L-b13704 T=$L                      # arbres de la référence et du témoin, compilés avec compiler.sh
IGPU='Ryzen|RAPHAEL|GRANITE|llvmpipe'  # circuit graphique du processeur : jamais mesuré
cd "$(dirname "$(readlink -f "$0")")" || exit 1
PCIS=()
for d in /sys/bus/pci/devices/*; do   # la carte est le contrôleur graphique branché sur un port PCIe du processeur
  case $(cat "$d/class") in 0x0300*|0x0302*|0x0380*) ;; *) continue ;; esac
  [ "$(cat "$d/vendor") $(cat "$d/device")" = "0x1002 0x13c0" ] && continue
  [ "${#PCIS[@]}" -gt 0 ] && [ "$(cat "$d/vendor") $(cat "$d/device")" != "$MARQUE $MODELE" ] && continue
  PCIS+=("$(basename "$d")"); MARQUE=$(cat "$d/vendor"); MODELE=$(cat "$d/device")
done
[ "${#PCIS[@]}" -ge "${CARTES:=1}" ] || { echo "${#PCIS[@]} carte trouvée, $CARTES demandées"; exit 1; }
PCI=$(IFS=,; echo "${PCIS[*]:0:CARTES}")  # adresses séparées par des virgules
[ -n "$PCI" ] || { echo "aucune carte trouvée"; exit 1; }
case "$MARQUE $MODELE" in  # cartes que lspci ne nomme pas encore
  "0x8086 0xe223") NOM="Arc Pro B70" ;;
  "0x1002 0x7551") NOM="Radeon AI PRO R9700" ;;
  "0x10de "*) NOM=$(nvidia-smi -i "${PCIS[0]}" --query-gpu=name --format=csv,noheader | sed 's/^NVIDIA //') ;;
  *) NOM=$(lspci -s "${PCIS[0]}" | sed 's/.*\[\(.*\)\].*/\1/') ;;
esac
[ "$CARTES" -gt 1 ] && NOM="$CARTES x $NOM"
CARTE=$(tr 'A-Z /' 'a-z--' <<<"$NOM" | tr -cd 'a-z0-9-')
export CUDA_DEVICE_ORDER=PCI_BUS_ID  # CUDA0 est alors la première adresse PCI
case $MARQUE in
  0x10de) MOTEUR=cuda; PREFIXE=CUDA ;;
  0x1002) MOTEUR=rocm; PREFIXE=ROCm ;;
  0x8086) MOTEUR=sycl; PREFIXE= ;;
  *) echo "marque inconnue : $MARQUE"; exit 1 ;;
esac
appareil() { "$1/build/bin/llama-bench" --list-devices 2>/dev/null | grep -E "^ *$2[0-9]+:" | grep -vE "$IGPU" | head -"$CARTES" | sed 's/^ *//; s/:.*//' | paste -sd/; }
dit() { echo "[suite $(date +%T)] $*"; }
passe() {  # titre, moteur, arbre, options
  local titre=$1 moteur=$2 arbre=$3 dev; shift 3
  [[ " ${MOTEURS:-$moteur} " = *" $moteur "* ]] || return
  if [ "$moteur" = sycl ]; then
    local w=/usr/local/bin/llama-server-sycl; [ "$arbre" = "$R" ] && w=$B/llama-server-sycl-b13704
    set -- "$@" --bin "env LLAMA_BIN=llama-bench $w" --compilation "$arbre/build-sycl"
  else
    dev=$(appareil "$arbre" "$([ "$moteur" = vulkan ] && echo Vulkan || echo $PREFIXE)")
    [ -n "$dev" ] || { dit "ÉCHEC : $moteur ne voit pas la carte"; return; }
    set -- "$@" --bin "$arbre/build/bin/llama-bench" --compilation "$arbre/build" --device "$dev"
  fi
  dit "$titre"
  set -- ./bench-carte.py --carte "$CARTE" --moteur "$moteur" --pci "$PCI" --dossier-modeles $M --sortie "$SORTIE" "$@"
  if [ -n "$ESSAI" ]; then printf '%q ' "$@"; echo; else "$@"; fi
}
ESSAI=; [ "${1:-}" = --essai ] && ESSAI=1
SORTIE=$B/protocole-$CARTE
if [ -z "$ESSAI" ]; then
  mkdir -p "$SORTIE"; exec > >(tee -a "$SORTIE/journal.log") 2>&1
  garder=${MOTEURS:-.*}               # le tableau de bord n'annonce que les moteurs mesurés
  sed "s/-sycl-/-$MOTEUR-/" $B/liste-protocole.txt | grep -E -- "-(${garder// /|})-" >"$SORTIE/liste.txt"
  printf '%s\n' "$SORTIE/journal.log" "$SORTIE/liste.txt" "$SORTIE" >$B/courante
fi
dit "$NOM ($PCI)"
passe "$MOTEUR, référence" "$MOTEUR" "$R"
passe "vulkan, référence" vulkan "$R"
passe "$MOTEUR, témoin" "$MOTEUR" "$T" --temoin
passe "vulkan, témoin" vulkan "$T" --temoin
echo "FIN $(date +%T)"
