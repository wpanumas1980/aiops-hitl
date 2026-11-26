# Runbook F-03: Service Down / Nginx 502 Bad Gateway

## Symptoms
- `target-nginx` logs contain `connect() failed (111: Connection refused)` or `502 Bad Gateway` or `upstream prematurely closed connection`.
- `target-app` container status is `exited`, `restarting`, or unreachable on port `8081`.
- Level of Trust (LoT) drops sharply for `target-nginx` and `target-app`.

## Root Cause Analysis
- Upstream service `target-app` crashed, stopped, or failed to bind to port `8081`.

## Remediation Steps
1. Check container status of `target-app`.
2. Start or restart `target-app` so `target-nginx` can route upstream traffic again.
3. Verify `/health` endpoint returns HTTP 200.

## Safe Automated Command (HITL)
```bash
docker start target-app
```
