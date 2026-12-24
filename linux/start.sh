#!/bin/bash
set -eu
cd "$(dirname "$(readlink -f "$0")")"
lib="$PWD/.venv/lib/python3.12/site-packages/nvidia"
export LD_LIBRARY_PATH="$lib/cublas/lib:$lib/cudnn/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export HF_HUB_OFFLINE=1
exec .venv/bin/python live.py "$@"
