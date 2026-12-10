#!/bin/bash
set -eu
cd "$(dirname "$0")"/..
export PYTHONPATH=$PWD/assemblage-code/backend
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=3 OPENBLAS_NUM_THREADS=1
export LD_PRELOAD="$PWD/large-vlm/loopback.so"
unset HTTP_PROXY HTTPS_PROXY ALL_PROXY http_proxy https_proxy all_proxy
if [[ "$1" == 8 ]]; then
 w=large-vlm/Qwen3VL-8B-Instruct-Q4_K_M.gguf
 p=large-vlm/mmproj-Qwen3VL-8B-Instruct-Q8_0.gguf
 port=19683
else
 w=works-vlm/Qwen3VL-2B-Instruct-Q4_K_M.gguf
 p=works-vlm/mmproj-Qwen3VL-2B-Instruct-Q8_0.gguf
 port=19682
fi
exec taskset -c 6-8 decomp/env/bin/python assemblage-code/docs/experiments/assembly-vision/local_benchmark.py --runtime works-vlm/llama-b13082/llama-server --runtime-tag b13082 --weights "$w" --projector "$p" --cases large-vlm/targeted.json --output "large-vlm/targeted-${1}b.json" --port "$port" --threads 3 --max-side 512 --context 4096
