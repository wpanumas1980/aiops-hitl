# Runbook F-02: Memory Exhaustion / Potential OOM

## Symptoms
- Container `MemoryUsageRate` exceeds 75% of its allocated memory limit (`512m`).
- Risk of Linux OOM Killer terminating the container (`Exit Code 137`).
- Logs indicate large memory allocation or memory leak warnings.

## Root Cause Analysis
- Unbounded in-memory caching, memory leak in `target-app`, or oversized payload processing.

## Remediation Steps
1. Inspect current memory usage of `target-app`.
2. Restart `target-app` to release leaked memory immediately before an OOM crash occurs.
3. Monitor `MemoryUsageRate` after restart to confirm stabilization.

## Safe Automated Command (HITL)
```bash
docker restart target-app
```
