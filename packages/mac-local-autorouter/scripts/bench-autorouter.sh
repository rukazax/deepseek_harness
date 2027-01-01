#!/bin/bash
# Benchmark AutoRouter (Blood) on the Mac: latency overhead vs direct llama-swap, streaming, concurrency.
# Run on the Mac as ai-nas:  bash ~/LLM/bench_autorouter.sh
set -u
AR=http://127.0.0.1:8801
LS=http://127.0.0.1:8800
MODEL="${1:-01-qwen4-35b-base}"

echo "== 1. /health + /v1/models =="
curl -s -m 3 $AR/health; echo
curl -s -m 3 $AR/v1/models | python3 -c "import sys,json; d=json.load(sys.stdin); print('models:', len(d['data']))"

echo "== 2. Warm-up (loads model) =="
curl -s -m 180 $AR/v1/chat/completions -H 'Content-Type: application/json' \
  -d "{\"model\":\"$MODEL\",\"messages\":[{\"role\":\"user\",\"content\":\"hi\"}],\"max_tokens\":8}" >/dev/null

echo "== 3. Latency: AutoRouter vs direct llama-swap (same model, 64 tokens) =="
for target in "$AR" "$LS"; do
  T0=$(python3 -c 'import time;print(time.time())')
  R=$(curl -s -m 120 $target/v1/chat/completions -H 'Content-Type: application/json' \
    -d "{\"model\":\"$MODEL\",\"messages\":[{\"role\":\"user\",\"content\":\"Write a short poem about the sea.\"}],\"max_tokens\":64}")
  T1=$(python3 -c 'import time;print(time.time())')
  echo "$R" | python3 -c "import sys,json; d=json.load(sys.stdin); t=d.get('timings',{}); print('$target wall=%.2fs prompt_tps=%.1f gen_tps=%.1f' % ($T1-$T0, t.get('prompt_per_second',0), t.get('predicted_per_second',0)))" 2>/dev/null || echo "$target FAILED"
done

echo "== 4. Auto mode =="
curl -s -m 120 $AR/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"model":"auto","messages":[{"role":"user","content":"Напиши рассказ про кота"}],"max_tokens":32}' | python3 -c "import sys,json; d=json.load(sys.stdin); print('model:', d.get('model','?')[:80], '| content:', (d.get('choices',[{}])[0].get('message',{}).get('content') or '')[:60])" 2>/dev/null || echo "auto FAILED"

echo "== 5. Streaming SSE =="
curl -s -m 120 -N $AR/v1/chat/completions -H 'Content-Type: application/json' \
  -d "{\"model\":\"$MODEL\",\"messages\":[{\"role\":\"user\",\"content\":\"Count 1 to 5\"}],\"max_tokens\":32,\"stream\":true}" | head -c 300; echo

echo "== 6. Concurrency (4 parallel) =="
for i in 1 2 3 4; do
  curl -s -m 120 $AR/v1/chat/completions -H 'Content-Type: application/json' \
    -d "{\"model\":\"$MODEL\",\"messages\":[{\"role\":\"user\",\"content\":\"2+$i=?\"}],\"max_tokens\":8}" >/dev/null &
done
wait
echo "4 parallel done"
echo "DONE"
