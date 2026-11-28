#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
  echo "提示：建议先创建虚拟环境：python3 -m venv .venv && source .venv/bin/activate" >&2
fi

exec python -m clarify_panel "$@"
