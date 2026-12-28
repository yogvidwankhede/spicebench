#!/bin/sh
# Run one experiment end to end: start a model server, ask, grade, re-grade the saved answers, report.
#   scripts/reproduce.sh configs/qwen3.5-9b-4bit.json [out.json]
# Needs ngspice and mlx-lm (Apple silicon). PYTHON and PORT can be overridden.
# LIMIT=60 stops after 60 new tasks; run the same command again to continue.
# To use another OpenAI-compatible server, start it yourself and run `python -m spicebench.run` with --url.
set -eu
cd "$(dirname "$0")/.."
config=${1:?usage: scripts/reproduce.sh CONFIG [OUT]}
PYTHON=${PYTHON:-python3}
PORT=${PORT:-8090}
out=${2:-results/reproduced/$(basename "$config")}

if curl -sf "http://127.0.0.1:$PORT/v1/models" >/dev/null; then
    echo "something is already serving on port $PORT; set PORT" >&2
    exit 1
fi
# Downloads the pinned revision unless it is already in the Hugging Face cache.
snapshot=$("$PYTHON" -c 'import json, sys
from huggingface_hub import snapshot_download
c = json.load(open(sys.argv[1]))
print(snapshot_download(c["model"], revision=c.get("revision")))' "$config")

log=$(mktemp)
"$PYTHON" -m mlx_lm server --model "$snapshot" --port "$PORT" >"$log" 2>&1 &
server=$!
trap 'kill $server 2>/dev/null || true' EXIT INT TERM
until curl -sf "http://127.0.0.1:$PORT/v1/models" >/dev/null; do
    kill -0 $server 2>/dev/null || { tail "$log" >&2; exit 1; }
    sleep 2
done

if ! "$PYTHON" -m spicebench.run "$config" --url "http://127.0.0.1:$PORT" --out "$out" ${LIMIT:+--limit "$LIMIT"}; then
    sleep 2
    if ! kill -0 $server 2>/dev/null; then
        status=0
        wait $server || status=$?
        echo "model server exited with status $status; last lines of its log:" >&2
        tail -5 "$log" >&2
    fi
    exit 1
fi
"$PYTHON" -m spicebench.report "$out" --verify
"$PYTHON" -m spicebench.report "$out" --yield-out "${out%.json}.yield.json"
