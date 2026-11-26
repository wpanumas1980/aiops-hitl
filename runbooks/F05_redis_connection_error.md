# Runbook F-05: Redis / Cache Connection Error

## Symptoms
- `target-app` logs show `Redis connection failed`, `Error connecting to target-redis:6379`, or HTTP `500` responses.
- `target-redis` container is down, paused, or unreachable.
- Time-window correlation links `target-app` error logs with `target-redis` unavailability.

## Root Cause Analysis
- `target-redis` container stopped or crashed, causing `target-app` health checks and requests to fail.

## Remediation Steps
1. Do NOT only restart `target-app`; check `target-redis` container status first.
2. Start `target-redis` so `target-app` can re-establish cache/database connections.
3. Verify `/health` returns healthy.

## Safe Automated Command (HITL)
```bash
docker start target-redis
```
