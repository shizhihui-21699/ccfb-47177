#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
PORT="${PORT:-8791}"
echo "书刊拼版折手系统：http://127.0.0.1:${PORT}/"
exec python3 server.py --host 127.0.0.1 --port "${PORT}"
