#!/bin/bash
# compiler.sh <version> : compile llama.cpp pour toutes les cartes, dans un arbre à part (llama.cpp-<version>).
#   build/       CUDA + HIP + Vulkan (gcc)      build-sycl/  SYCL pour les Arc (icpx)
set -eo pipefail
T=${1:?version attendue, par exemple b13704}; D=/home/llm/llama.cpp-$T; ROCM=/opt/rocm/core-10.2
cd /home/llm/llama.cpp; git fetch -q --tags; [ -d "$D" ] || git worktree add -q "$D" "$T"
cd "$D"; git log -1 --format='== %h %cI %s'
COMMUN=(-DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=OFF -DGGML_BACKEND_DL=ON -DGGML_CPU_ALL_VARIANTS=ON)
( export HIPCXX=$ROCM/lib/llvm/bin/clang++ HIP_PATH=$ROCM PATH=/usr/local/cuda/bin:$PATH
  cmake -S . -B build -G Ninja "${COMMUN[@]}" -DGGML_CUDA=ON -DGGML_VULKAN=ON -DGGML_HIP=ON \
    -DGPU_TARGETS="gfx1030;gfx1100;gfx1101;gfx1102;gfx1200;gfx1201" -DCMAKE_PREFIX_PATH=$ROCM
  cmake --build build -j 32 )
# shellcheck disable=SC1091
( set +e; set --; source /opt/intel/oneapi/setvars.sh --force; source /opt/intel/oneapi/compiler/2026.2/env/vars.sh; set -e
  cmake -S . -B build-sycl "${COMMUN[@]}" -DGGML_SYCL=ON -DGGML_SYCL_F16=ON -DCMAKE_C_COMPILER=icx -DCMAKE_CXX_COMPILER=icpx
  cmake --build build-sycl -j 32 )
sed "s#/home/llm/llama.cpp/build-sycl#$D/build-sycl#" /usr/local/bin/llama-server-sycl > "/home/llm/bench/llama-server-sycl-$T"
chmod +x "/home/llm/bench/llama-server-sycl-$T"
echo "COMPILE_OK $T"
