import logging
import os
import time
import threading
import redis
from fastapi import FastAPI, HTTPException

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] target-app: %(message)s",
)
logger = logging.getLogger("target-app")

app = FastAPI(title="Target Demo App")

REDIS_HOST = os.getenv("REDIS_HOST", "target-redis")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
r = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, socket_timeout=2)

_memory_hog = []


@app.get("/")
def read_root():
    try:
        visits = r.incr("visits")
        logger.info("Request served successfully. visits=%s", visits)
        return {"status": "ok", "visits": visits}
    except Exception as exc:
        logger.error("Redis connection failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Redis connection error: {exc}")


@app.get("/health")
def health():
    try:
        r.ping()
        return {"status": "healthy"}
    except Exception as exc:
        logger.error("Health check failed: %s", exc)
        raise HTTPException(status_code=503, detail="Unhealthy")


@app.post("/stress/cpu")
def stress_cpu(seconds: int = 20):
    """F-01: Simulate CPU saturation."""
    logger.warning("Fault Injection F-01: Starting CPU stress for %s seconds", seconds)

    def _burn():
        end = time.time() + seconds
        while time.time() < end:
            _ = sum(i * i for i in range(10000))

    threading.Thread(target=_burn, daemon=True).start()
    return {"injected": "cpu_saturation", "duration_sec": seconds}


@app.post("/stress/memory")
def stress_memory(mb: int = 256):
    """F-02: Simulate memory leak / exhaustion."""
    logger.warning("Fault Injection F-02: Allocating %s MB in memory", mb)
    _memory_hog.append(bytearray(mb * 1024 * 1024))
    return {"injected": "memory_exhaustion", "allocated_mb": mb}


@app.get("/stress/latency")
def stress_latency(delay: float = 4.0):
    """F-04: Simulate high response latency."""
    logger.warning("Fault Injection F-04: Simulating latency of %s seconds", delay)
    time.sleep(delay)
    return {"injected": "high_latency", "delay_sec": delay}
