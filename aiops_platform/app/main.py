import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from app.config import MONITOR_INTERVAL_SEC
from app.database import get_connection
from app.executor import execute_safe_command
from app.monitor import MonitorEngine
from app.rag import HybridRAG

rag_engine = HybridRAG()
monitor_engine = MonitorEngine(rag=rag_engine)
templates = Jinja2Templates(directory="/app/templates")


async def _monitor_loop():
    while True:
        try:
            await asyncio.to_thread(monitor_engine.poll_once)
        except Exception as exc:
            print(f"[MonitorLoop Error] {exc}")
        await asyncio.sleep(MONITOR_INTERVAL_SEC)


@asynccontextmanager
async def lifespan(app: FastAPI):
    rag_engine.index_runbooks()
    task = asyncio.create_task(_monitor_loop())
    yield
    task.cancel()


app = FastAPI(title="AIOps HITL Trust Assurance Platform", lifespan=lifespan)


@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request):
    return templates.TemplateResponse("dashboard.html", {"request": request})


@app.get("/api/status")
def get_status():
    services = list(monitor_engine.latest_status.values())
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT service_name, health_score, lot_score, cpu_pct, mem_pct, recorded_at
                FROM trust_timeline
                ORDER BY id DESC
                LIMIT 60
                """
            )
            timeline_rows = cur.fetchall()

    timeline = [
        {
            "service_name": r[0],
            "health_score": r[1],
            "lot_score": r[2],
            "cpu_pct": r[3],
            "mem_pct": r[4],
            "recorded_at": r[5].isoformat(),
        }
        for r in reversed(timeline_rows)
    ]
    return {"services": services, "timeline": timeline}


@app.get("/api/incidents")
def list_incidents():
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, service_name, severity, health_score, lot_score,
                       symptoms, masked_logs, retrieved_runbooks,
                       rca_summary, recommended_steps, proposed_command,
                       status, diagnosis_time_ms, created_at, resolved_at
                FROM incidents
                ORDER BY id DESC
                LIMIT 20
                """
            )
            rows = cur.fetchall()

    return [
        {
            "id": r[0],
            "service_name": r[1],
            "severity": r[2],
            "health_score": r[3],
            "lot_score": r[4],
            "symptoms": r[5],
            "masked_logs": r[6],
            "retrieved_runbooks": r[7],
            "rca_summary": r[8],
            "recommended_steps": r[9],
            "proposed_command": r[10],
            "status": r[11],
            "diagnosis_time_ms": r[12],
            "created_at": r[13].isoformat(),
            "resolved_at": r[14].isoformat() if r[14] else None,
        }
        for r in rows
    ]


@app.post("/api/incidents/{incident_id}/approve")
def approve_incident(incident_id: int):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT proposed_command, status FROM incidents WHERE id = %s",
                (incident_id,),
            )
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Incident not found")
            cmd, status = row
            if status != "pending":
                raise HTTPException(status_code=400, detail=f"Incident is already '{status}'")

            ok, output = execute_safe_command(cmd)
            new_status = "executed" if ok else "failed"
            cur.execute(
                """
                UPDATE incidents
                SET status = %s, resolved_at = NOW()
                WHERE id = %s
                """,
                (new_status, incident_id),
            )
            cur.execute(
                """
                INSERT INTO audit_logs (incident_id, action, command_executed, execution_output)
                VALUES (%s, 'approve', %s, %s)
                """,
                (incident_id, cmd, output),
            )

    return {"incident_id": incident_id, "status": new_status, "output": output}


@app.post("/api/incidents/{incident_id}/reject")
def reject_incident(incident_id: int):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT status FROM incidents WHERE id = %s", (incident_id,))
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Incident not found")
            if row[0] != "pending":
                raise HTTPException(status_code=400, detail=f"Incident is already '{row[0]}'")

            cur.execute(
                "UPDATE incidents SET status = 'rejected', resolved_at = NOW() WHERE id = %s",
                (incident_id,),
            )
            cur.execute(
                """
                INSERT INTO audit_logs (incident_id, action, command_executed, execution_output)
                VALUES (%s, 'reject', NULL, 'Rejected by administrator')
                """,
                (incident_id,),
            )

    return {"incident_id": incident_id, "status": "rejected"}


@app.get("/api/rag/search")
def search_rag(q: str, top_k: int = 3):
    return {"query": q, "results": rag_engine.retrieve(q, top_k=top_k)}
