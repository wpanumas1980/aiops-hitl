from collections import defaultdict, deque
from datetime import datetime, timezone
import json
import time
from typing import Dict, List
import docker
import numpy as np
from app.agent import analyze_incident
from app.config import (
    LOT_TRIGGER_THRESHOLD,
    MONITOR_INTERVAL_SEC,
    TARGET_CONTAINERS,
    TIME_WINDOW_SEC,
)
from app.database import get_connection
from app.log_sanitizer import LogSanitizer
from app.rag import HybridRAG

ERROR_KEYWORDS = ("error", "exception", "502", "500", "failed", "timed out", "refused", "warning", "stress", "oom")


def _calc_cpu_pct(stats: Dict) -> float:
    try:
        cpu_delta = stats["cpu_stats"]["cpu_usage"]["total_usage"] - stats["precpu_stats"]["cpu_usage"]["total_usage"]
        sys_delta = stats["cpu_stats"]["system_cpu_usage"] - stats["precpu_stats"]["system_cpu_usage"]
        online_cpus = stats["cpu_stats"].get("online_cpus") or len(
            stats["cpu_stats"]["cpu_usage"].get("percpu_usage", [1])
        )
        if sys_delta > 0 and cpu_delta > 0:
            return round((cpu_delta / sys_delta) * online_cpus * 100.0, 2)
    except Exception:
        pass
    return 0.0


def _calc_mem_pct(stats: Dict) -> float:
    try:
        usage = stats["memory_stats"].get("usage", 0)
        limit = stats["memory_stats"].get("limit", 1)
        if limit > 0:
            return round((usage / limit) * 100.0, 2)
    except Exception:
        pass
    return 0.0


class MonitorEngine:
    def __init__(self, rag: HybridRAG):
        self.rag = rag
        self.sanitizer = LogSanitizer()
        self.client = docker.from_env()
        self.last_log_ts: Dict[str, int] = {}
        self.metric_history: Dict[str, Dict[str, deque]] = defaultdict(
            lambda: {"cpu": deque(maxlen=30), "mem": deque(maxlen=30)}
        )
        self.health_window: Dict[str, deque] = defaultdict(lambda: deque(maxlen=6))
        self.log_window: Dict[str, deque] = defaultdict(lambda: deque(maxlen=50))
        self.latest_status: Dict[str, Dict] = {}

    def _has_open_incident(self, service_name: str) -> bool:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT COUNT(*) FROM incidents WHERE service_name = %s AND status = 'pending'",
                    (service_name,),
                )
                return cur.fetchone()[0] > 0

    def poll_once(self):
        now_ts = int(time.time())

        for cname in TARGET_CONTAINERS:
            cpu_pct = 0.0
            mem_pct = 0.0
            symptoms: List[str] = []
            penalty = 0.0

            try:
                container = self.client.containers.get(cname)
                c_status = container.status
            except Exception:
                c_status = "missing"

            if c_status != "running":
                symptoms.append(f"Container status is '{c_status}'")
                penalty += 0.65
            else:
                try:
                    stats = container.stats(stream=False)
                    cpu_pct = _calc_cpu_pct(stats)
                    mem_pct = _calc_mem_pct(stats)
                except Exception:
                    pass

                hist = self.metric_history[cname]
                # Metric Anomaly Detection (Mean + 3*Std when baseline >= 5 samples, plus hard caps)
                if len(hist["cpu"]) >= 5:
                    mu_c, std_c = float(np.mean(hist["cpu"])), float(np.std(hist["cpu"]))
                    if cpu_pct > max(75.0, mu_c + 3.0 * max(std_c, 5.0)):
                        symptoms.append(f"CPU anomaly detected ({cpu_pct:.1f}%)")
                        penalty += 0.35
                elif cpu_pct > 80.0:
                    symptoms.append(f"High CPU usage ({cpu_pct:.1f}%)")
                    penalty += 0.35

                if len(hist["mem"]) >= 5:
                    mu_m, std_m = float(np.mean(hist["mem"])), float(np.std(hist["mem"]))
                    if mem_pct > max(70.0, mu_m + 3.0 * max(std_m, 3.0)):
                        symptoms.append(f"Memory anomaly detected ({mem_pct:.1f}%)")
                        penalty += 0.35
                elif mem_pct > 75.0:
                    symptoms.append(f"High Memory usage ({mem_pct:.1f}%)")
                    penalty += 0.35

                hist["cpu"].append(cpu_pct)
                hist["mem"].append(mem_pct)

                # Collect recent logs and parse with Drain3 + Masking
                since_ts = self.last_log_ts.get(cname, now_ts - MONITOR_INTERVAL_SEC)
                try:
                    raw_logs = container.logs(since=since_ts, until=now_ts).decode("utf-8", errors="replace")
                    for line in raw_logs.splitlines():
                        if not line.strip():
                            continue
                        parsed = self.sanitizer.parse_and_mask(line)
                        is_err = any(kw in parsed["masked_raw"].lower() for kw in ERROR_KEYWORDS)
                        self.log_window[cname].append(
                            {
                                "ts": now_ts,
                                "cluster_id": parsed["cluster_id"],
                                "template": parsed["template"],
                                "is_error": is_err,
                            }
                        )
                except Exception:
                    pass
                self.last_log_ts[cname] = now_ts

            # Time-Window Correlation: inspect error log templates in last TIME_WINDOW_SEC
            recent_errors = [
                entry["template"]
                for entry in self.log_window[cname]
                if entry["is_error"] and (now_ts - entry["ts"]) <= TIME_WINDOW_SEC
            ]
            if recent_errors:
                symptoms.append(f"{len(recent_errors)} error/warning log(s) in {TIME_WINDOW_SEC}s window")
                penalty += min(0.45, 0.15 * len(recent_errors))

            health_score = round(max(0.0, 1.0 - penalty), 3)
            self.health_window[cname].append(health_score)

            # Level of Trust (LoT): weighted sliding window average (recent samples weighted higher)
            scores = list(self.health_window[cname])
            weights = np.arange(1, len(scores) + 1, dtype=np.float32)
            lot_score = round(float(np.average(scores, weights=weights)), 3)
            is_anomaly = len(symptoms) > 0

            self.latest_status[cname] = {
                "service_name": cname,
                "container_status": c_status,
                "cpu_pct": cpu_pct,
                "mem_pct": mem_pct,
                "health_score": health_score,
                "lot_score": lot_score,
                "is_anomaly": is_anomaly,
                "symptoms": symptoms,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }

            with get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO trust_timeline (service_name, cpu_pct, mem_pct, health_score, lot_score, is_anomaly)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        """,
                        (cname, cpu_pct, mem_pct, health_score, lot_score, is_anomaly),
                    )

            # Trigger AI Agent + Hybrid RAG if LoT drops below threshold
            if lot_score < LOT_TRIGGER_THRESHOLD and symptoms and not self._has_open_incident(cname):
                t0 = time.perf_counter()
                unique_templates = list(dict.fromkeys(recent_errors))
                query = f"{cname} {' '.join(symptoms)} {' '.join(unique_templates[:5])}"
                runbooks = self.rag.retrieve(query, top_k=2)
                diagnosis = analyze_incident(
                    service_name=cname,
                    health_score=health_score,
                    lot_score=lot_score,
                    symptoms=symptoms,
                    masked_logs=unique_templates,
                    runbooks=runbooks,
                )
                diag_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                severity = "CRITICAL" if lot_score < 0.5 else "WARNING"

                with get_connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO incidents (
                                service_name, severity, health_score, lot_score,
                                symptoms, masked_logs, retrieved_runbooks,
                                rca_summary, recommended_steps, proposed_command,
                                status, diagnosis_time_ms
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending', %s)
                            """,
                            (
                                cname,
                                severity,
                                health_score,
                                lot_score,
                                json.dumps(symptoms),
                                json.dumps(unique_templates),
                                json.dumps(
                                    [
                                        {
                                            "source_file": r["source_file"],
                                            "title": r["title"],
                                            "hybrid_score": r["hybrid_score"],
                                        }
                                        for r in runbooks
                                    ]
                                ),
                                diagnosis["rca_summary"],
                                diagnosis["recommended_steps"],
                                diagnosis["proposed_command"],
                                diag_ms,
                            ),
                        )
