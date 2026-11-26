# Runbook F-04: High Response Latency / Upstream Timeout

## Symptoms
- `target-nginx` logs show `upstream timed out (110: Operation timed out)` or slow response times.
- `target-app` logs report high latency or blocking I/O delays.
- Health Score degrades due to timeout error logs correlated with request handling.

## Root Cause Analysis
- Blocking synchronous sleep, slow database queries, or downstream bottleneck in `target-app`.

## Remediation Steps
1. Check `target-app` logs for slow endpoints or timeout warnings.
2. Restart `target-app` to clear blocked worker threads.
3. Confirm Nginx upstream timeout errors cease.

## Safe Automated Command (HITL)
```bash
docker restart target-app
```
