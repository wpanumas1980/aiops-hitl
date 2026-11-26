#!/usr/bin/env bash
set -euo pipefail

FAULT="${1:-}"

case "$FAULT" in
  F01|f01)
    echo "[Fault Injection F-01] Triggering CPU Saturation on target-app..."
    curl -s -X POST "http://localhost:8080/stress/cpu?seconds=25" && echo ""
    ;;
  F02|f02)
    echo "[Fault Injection F-02] Triggering Memory Exhaustion (320MB) on target-app..."
    curl -s -X POST "http://localhost:8080/stress/memory?mb=320" && echo ""
    ;;
  F03|f03)
    echo "[Fault Injection F-03] Stopping target-app (502 Bad Gateway simulation)..."
    docker stop target-app
    curl -s -o /dev/null -w "Nginx HTTP status: %{http_code}\n" http://localhost:8080/ || true
    ;;
  F04|f04)
    echo "[Fault Injection F-04] Triggering High Latency (6s > Nginx 5s timeout)..."
    curl -s "http://localhost:8080/stress/latency?delay=6" || true
    ;;
  F05|f05)
    echo "[Fault Injection F-05] Stopping target-redis (Cache/DB Connection Error)..."
    docker stop target-redis
    curl -s -o /dev/null -w "App HTTP status: %{http_code}\n" http://localhost:8080/ || true
    ;;
  *)
    echo "Usage: $0 {F01|F02|F03|F04|F05}"
    echo "  F01 - CPU Saturation"
    echo "  F02 - Memory Exhaustion"
    echo "  F03 - Service Down (502 Bad Gateway)"
    echo "  F04 - High Latency / Upstream Timeout"
    echo "  F05 - Redis Connection Error"
    exit 1
    ;;
esac
