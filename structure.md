# โครงสร้างโปรเจกต์ `aiops-hitl-agent`

```text
aiops-hitl-agent/
├── .env.example                          # ตัวอย่างค่า Config (DB, Cloud LLM API Key, LoT Threshold)
├── README.md                             # คู่มือเริ่มต้นใช้งานและวิธีทดสอบ Fault Injection
├── docker-compose.yml                    # Orchestration สำหรับ Target Services และ AIOps Platform
├── structure.md                          # เอกสารอธิบายโครงสร้างไฟล์และโฟลเดอร์ของโปรเจกต์
│
├── target_nginx/                         # [Target] Reverse Proxy หน้าด่าน (พอร์ต 8080)
│   └── nginx.conf                        # การตั้งค่า Proxy ไปยัง target-app (พร้อม timeout สำหรับทดสอบ F-04)
│
├── target_app/                           # [Target] Backend Service จำลอง
│   ├── Dockerfile                        # Image สำหรับรัน target-app
│   ├── requirements.txt                  # Dependencies (FastAPI, Uvicorn, Redis)
│   └── main.py                           # API หลัก (/, /health) และ Endpoint จำลองปัญหา (/stress/*)
│
├── runbooks/                             # [Knowledge Base] คลังคู่มือ SOP สำหรับ Hybrid RAG
│   ├── F01_cpu_saturation.md             # แนวทางแก้ปัญหา CPU Usage สูงผิดปกติ
│   ├── F02_memory_exhaustion.md          # แนวทางแก้ปัญหา Memory เต็ม / เสี่ยง OOM
│   ├── F03_service_down_502.md           # แนวทางแก้ปัญหา target-app หยุดทำงาน (502 Bad Gateway)
│   ├── F04_high_latency.md               # แนวทางแก้ปัญหา Response Latency / Upstream Timeout
│   └── F05_redis_connection_error.md     # แนวทางแก้ปัญหาเชื่อมต่อ target-redis ไม่ได้
│
├── scripts/                              # สคริปต์ช่วยทดสอบ
│   └── fault_inject.sh                   # สคริปต์จำลองเหตุขัดข้อง F01 ถึง F05
│
└── aiops_platform/                       # [Platform] ระบบเฝ้าระวัง, Hybrid RAG, AI Agent และ HITL UI
    ├── Dockerfile                        # Image สำหรับรัน aiops-platform
    ├── requirements.txt                  # Dependencies (FastAPI, Drain3, pgvector, rank-bm25, Docker SDK)
    ├── db/
    │   └── init.sql                      # สคีมา PostgreSQL + pgvector (runbook_chunks, trust_timeline, incidents, audit_logs)
    ├── templates/
    │   └── dashboard.html                # หน้าเว็บ HITL Dashboard (HTML + Tailwind CSS + Chart.js)
    └── app/
        ├── __init__.py                   # Package marker
        ├── config.py                     # โหลดค่า Environment Variables
        ├── database.py                   # จัดการการเชื่อมต่อ PostgreSQL และลงทะเบียน pgvector
        ├── log_sanitizer.py              # แปลง Log เป็น Template ด้วย Drain3 และทำ Data Masking
        ├── monitor.py                    # เก็บ Metrics/Logs, ตรวจจับ Anomaly, Time-window Correlation และคำนวณ LoT
        ├── rag.py                        # Hybrid RAG (BM25 + pgvector Cosine Similarity)
        ├── agent.py                      # เรียก Cloud LLM API (Gemini / OpenAI) พร้อมโหมด Fallback
        ├── executor.py                   # ตัวรันคำสั่ง Docker เฉพาะที่อยู่ใน Whitelist หลังได้รับ Approve
        └── main.py                       # FastAPI App, Background Monitor Loop และ API Endpoints
```

---

## สรุปการแบ่งกลุ่มตามหน้าที่

| กลุ่ม | โฟลเดอร์ / ไฟล์ | หน้าที่ |
| :--- | :--- | :--- |
| **Target Infrastructure** | `target_nginx/`, `target_app/`, `target-redis` (ใน `docker-compose.yml`) | ระบบจำลองเป้าหมายสำหรับสร้าง Traffic, Logs, Metrics และทดสอบ Fault Injection |
| **Monitoring & Trust** | `aiops_platform/app/log_sanitizer.py`, `monitor.py` | เก็บ Telemetry, สกัด Log Template (Drain3), ปกปิดข้อมูลลับ, จับคู่ Time-window และคำนวณ Health Score / Level of Trust |
| **Knowledge & AI Agent** | `runbooks/`, `aiops_platform/db/init.sql`, `rag.py`, `agent.py` | จัดเก็บ Runbook Embeddings ใน `pgvector`, ค้นคืนแบบ Hybrid (BM25 + Vector) และให้ Cloud LLM API วิเคราะห์ RCA + ร่างคำสั่ง |
| **Human-in-the-Loop** | `dashboard.html`, `executor.py`, `main.py` | แสดง Dashboard, รับการกด Approve/Reject จากผู้ดูแลระบบ และสั่งรันคำสั่งบน Container อย่างปลอดภัย |
