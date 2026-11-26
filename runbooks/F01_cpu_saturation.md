# Runbook F-01: CPU Saturation / High CPU Usage

## Symptoms
- Container `CpuUsageRate` exceeds 80% or deviates significantly from baseline (`mean + 3*std`).
- Logs may show warnings about CPU stress, thread pool exhaustion, or slow request handling.
- Health Score and Level of Trust (LoT) drop due to sustained CPU anomaly.

## Root Cause Analysis
- Sudden traffic spike, infinite loop, or CPU-intensive background job inside `target-app`.

## Remediation Steps
1. Verify which container is consuming high CPU (`target-app` or `target-nginx`).
2. Check recent warning logs for stress tasks or runaway threads.
3. Restart the affected application container to clear stuck CPU threads.

## Safe Automated Command (HITL)
```bash
docker restart target-app
```
