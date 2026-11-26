# AIOps Trust Assurance & HITL Agent (Prototype)

โปรเจกต์ต้นแบบสำหรับงานวิจัย **AI Agent เฝ้าระวัง ตรวจจับความผิดปกติ ประเมินความน่าเชื่อถือ และแนะนำการแก้ไขปัญหา IT Server** โดยต่อยอดแนวคิดจาก **Nezha** (Drain3 + Metric Anomaly) และ **LoTAF** (Health Score / Level of Trust + Hybrid RAG)

## 1. โครงสร้างโปรเจกต์
- `docker-compose.yml` — รันระบบเป้าหมาย (`target-nginx`, `target-app`, `target-redis`) และแพลตฟอร์ม (`pgvector-db`, `aiops-platform`)
- `target_app/` — Backend FastAPI จำลองพร้อม Endpoint สำหรับ Fault Injection (`F-01` ถึง `F-05`)
- `runbooks/` — คลังคู่มือแก้ไขปัญหา (Markdown) สำหรับ Hybrid RAG
- `aiops_platform/` — ระบบเฝ้าระวัง (`Drain3` + Data Masking, Metric Anomaly, Time-window Correlation, LoT Engine, `pgvector` Hybrid RAG, Cloud LLM Agent, Whitelisted Executor และ HTML Dashboard)
- `scripts/fault_inject.sh` — สคริปต์จำลองปัญหา `F01`–`F05`

## 2. วิธีเริ่มต้นใช้งาน

1. คัดลอกไฟล์ตั้งค่าและใส่ Cloud LLM API Key (หรือเว้นว่างไว้เพื่อทดสอบโหมด Fallback ก่อนได้):
   ```bash
   cp .env.example .env
   ```

2. Build และ Start ทุกคอนเทนเนอร์:
   ```bash
   docker compose up -d --build
   ```

3. เปิดหน้า Dashboard และระบบเป้าหมาย:
   - **HITL Dashboard:** http://localhost:8000
   - **Target Web App (ผ่าน Nginx):** http://localhost:8080

4. ทดลองจำลองปัญหา (Fault Injection):
   ```bash
   chmod +x scripts/fault_inject.sh
   ./scripts/fault_inject.sh F03   # ทดลอง Service Down (502)
   ./scripts/fault_inject.sh F05   # ทดลอง Redis Connection Error
   ```
   จากนั้นดูผลวิเคราะห์และกด **Approve & Execute** บน Dashboard ที่ http://localhost:8000
