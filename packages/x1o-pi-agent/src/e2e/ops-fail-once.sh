#!/bin/bash
# E2E test wrapper for X1O_DSH_WATCH_OPS_BIN.
# Simulates a failed first restart so that x1o-dsh-watch escalates to the real Pi agent.
# Any other call, and all later calls, are delegated to the real x1o-dsh-ops.
set -u
REAL=/usr/local/sbin/x1o-dsh-ops
MARK=/var/lib/x1o-dsh-ops-e2e/.fail-once
echo "$(date -Is) wrapper: $*" >> /var/log/pi-agent/e2e/ops-wrapper.log
if [ "${1:-}" = "restart" ] && [ -f "$MARK" ]; then
  rm -f "$MARK"
  echo '{"ok": false, "code": 5, "summary": "E2E simulated: restart failed (injected once)"}'
  exit 5
fi
exec "$REAL" "$@"
