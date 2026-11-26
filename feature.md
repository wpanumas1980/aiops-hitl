# รายการฟีเจอร์ของระบบ `aiops-hitl-agent`

เอกสารนี้สรุปความสามารถทั้งหมดที่พัฒนาไว้ในโปรเจกต์ต้นแบบ **AIOps Trust Assurance & HITL Agent** เพื่อใช้อ้างอิงในการทดสอบและการเขียนรายงานวิจัย

---

## 1. ฟีเจอร์หลักที่พัฒนาแล้ว (Implemented Features)

### 1.1 Real-time Container Telemetry & Log Collection
- ดึงค่า **Metrics** (`CPU %`, `Memory %`) และสถานะคอนเทนเนอร์ (`running`, `exited`, `missing`) จาก Docker Engine API ทุกๆ 5 วินาที (`MONITOR_INTERVAL_SEC`)
- ดึง **Container Logs** แบบต่อเนื่องจากบริการเป้าหมาย (`target-nginx`, `target-app`, `target-redis`)
- ไฟล์ที่เกี่ยวข้อง: `aiops_platform/app/monitor.py`

### 1.2 Drain3 Log Parsing & Data Sanitization (Privacy Protection)
- แปลง Log ดิบให้เป็น **Log Template** ด้วยอัลกอริทึม **Drain3** เพื่อลดความซ้ำซ้อนของข้อมูล
- ปกปิดข้อมูลละเอียดอ่อน (**Data Masking**) ก่อนส่งไปยัง Cloud LLM API ได้แก่:
  - IP Address → `<IP_MASKED>`
  - Password / Token / Secret / API Key → `<SECRET_MASKED>`
  - Email → `<EMAIL_MASKED>`
- ไฟล์ที่เกี่ยวข้อง: `aiops_platform/app/log_sanitizer.py`

### 1.3 Metric Anomaly Detection & Time-Window Correlation
- ตรวจจับความผิดปกติของ Metrics ด้วยค่าเฉลี่ยและส่วนเบี่ยงเบนมาตรฐาน ($\mu + 3\sigma$) จากประวัติ Baseline 30 จุดล่าสุด ควบคู่กับเกณฑ์ความปลอดภัยขั้นสูง (CPU > 80%, Memory > 75%)
- จับคู่ **Metric Alarm** กับ **Error/Warning Log Templates** ที่เกิดขึ้นภายในหน้าต่างเวลาเดียวกัน (**Time-Window Correlation** ค่าเริ่มต้น 60 วินาที)
- ไฟล์ที่เกี่ยวข้อง: `aiops_platform/app/monitor.py`

### 1.4 Health Score & Level of Trust (LoT) Engine
- คำนวณ **Health Score** ปัจจุบัน (ช่วง `0.0 – 1.0`) โดยหักคะแนนตามระดับความรุนแรงของอาการที่ตรวจพบ
- คำนวณ **Level of Trust (LoT)** ด้วยค่าเฉลี่ยถ่วงน้ำหนักแบบ Sliding Window (ให้น้ำหนักข้อมูลล่าสุดมากกว่า) เพื่อลดความอ่อนไหวต่อความผันผวนชั่วคราว
- Trigger การวิเคราะห์ด้วย AI Agent อัตโนมัติเมื่อ `lot_score < 0.75` (`LOT_TRIGGER_THRESHOLD`) และยังไม่มี Incident ค้างอยู่สำหรับบริการนั้น
- บันทึกประวัติลงตาราง `trust_timeline` ใน PostgreSQL
- ไฟล์ที่เกี่ยวข้อง: `aiops_platform/app/monitor.py`, `aiops_platform/db/init.sql`

### 1.5 Hybrid RAG Knowledge Base (`PostgreSQL + pgvector` & `BM25`)
- จัดเก็บเอกสารคู่มือแก้ไขปัญหา (`runbooks/*.md`) พร้อม Embedding 384 มิติลงในตาราง `runbook_chunks` บน **PostgreSQL + pgvector** (รองรับ HNSW Index)
- ค้นคืนคู่มือแบบผสมผสาน (**Hybrid Retrieval**):
  - **BM25 (35%)** สำหรับจับคู่คำศัพท์เฉพาะ รหัส Error และชื่อบริการ
  - **pgvector Cosine Similarity (65%)** สำหรับจับคู่ความหมายเชิงบริบท
- รองรับ Cloud Embedding API (Gemini / OpenAI) และมี Deterministic Vector Fallback กรณีไม่มี API Key
- ไฟล์ที่เกี่ยวข้อง: `aiops_platform/app/rag.py`, `runbooks/`

### 1.6 AI Agent (Explainable RCA & Command Proposal)
- ส่งบริบทที่ผ่านการ Masking แล้ว (Symptoms, Masked Log Templates, Health/LoT, Runbooks จาก Hybrid RAG) ไปยัง **Cloud LLM API** (รองรับ **Gemini** และ **OpenAI**)
- สร้างผลลัพธ์แบบมีโครงสร้าง (Structured JSON):
  - `rca_summary`: คำอธิบายสาเหตุของปัญหา (Explainable RCA)
  - `recommended_steps`: ขั้นตอนการตรวจสอบและแก้ไขตาม Runbook
  - `proposed_command`: ร่างคำสั่ง Docker สำหรับแก้ไขปัญหา
- มีโหมด **Fallback** ในตัวเพื่อให้ทดสอบระบบได้แม้ยังไม่ได้ใส่ API Key
- บันทึก `diagnosis_time_ms` เพื่อใช้วัดความเร็วในการวิเคราะห์
- ไฟล์ที่เกี่ยวข้อง: `aiops_platform/app/agent.py`

### 1.7 Human-in-the-Loop (HITL) Dashboard & Safe Executor
- **Web Dashboard** (`HTML + Tailwind CSS + Chart.js`) แสดงสถานะบริการ, กราฟแนวโน้ม LoT แบบเรียลไทม์, ผลการวิเคราะห์ RCA และปุ่ม **Approve & Execute / Reject**
- **Whitelisted Safe Command Executor:** อนุญาตให้รันเฉพาะคำสั่ง `docker start|restart|unpause <target_container>` เท่านั้น ป้องกันคำสั่งอันตราย
- บันทึกประวัติการอนุมัติและผลลัพธ์การรันคำสั่งลงตาราง `audit_logs`
- ไฟล์ที่เกี่ยวข้อง: `aiops_platform/templates/dashboard.html`, `aiops_platform/app/executor.py`, `aiops_platform/app/main.py`

### 1.8 Fault Injection Suite (สำหรับทดสอบและสาธิต)
- มี Endpoint จำลองปัญหาใน `target_app` และสคริปต์ `scripts/fault_inject.sh` ครบ 5 กรณี:
  - `F01`: CPU Saturation (`/stress/cpu`)
  - `F02`: Memory Exhaustion (`/stress/memory`)
  - `F03`: Service Down / 502 Bad Gateway (`docker stop target-app`)
  - `F04`: High Latency / Upstream Timeout (`/stress/latency`)
  - `F05`: Redis / Cache Connection Error (`docker stop target-redis`)

---

## 2. API Endpoints ที่มีให้ใช้งาน

| Method | Endpoint | หน้าที่ |
| :--- | :--- | :--- |
| `GET` | `/` | หน้าเว็บ HITL Dashboard |
| `GET` | `/api/status` | ดึงสถานะล่าสุดของทุกบริการและข้อมูลกราฟ `trust_timeline` |
| `GET` | `/api/incidents` | ดึงรายการ Incident ล่าสุด 20 รายการ |
| `POST` | `/api/incidents/{id}/approve` | อนุมัติและรันคำสั่งแก้ไขที่ AI เสนอ |
| `POST` | `/api/incidents/{id}/reject` | ปฏิเสธคำสั่งแก้ไขและปิด Incident |
| `GET` | `/api/rag/search?q=...&top_k=3` | ทดสอบค้นคืนเอกสาร Runbook ด้วย Hybrid RAG |

---

## 3. ส่วนที่แนะนำให้เพิ่มเติมสำหรับบทที่ 4 (Evaluation Extensions)

1. **สคริปต์ประเมิน Hybrid RAG:** เพิ่มชุดคำถามทดสอบเพื่อวัดค่า `Precision@K`, `Recall@K` และ `F1-Score` เปรียบเทียบระหว่าง BM25 อย่างเดียว, Vector Search อย่างเดียว และ Hybrid RAG
2. **ขยายคลัง Runbooks:** เพิ่มเอกสาร SOP/Runbook เป็น 15–20 ไฟล์ เพื่อทดสอบความแม่นยำในการคัดแยกเอกสารของ Hybrid RAG ให้เห็นความแตกต่างชัดเจนขึ้น
3. **บันทึกเวลาฟื้นตัว (`recovered_at`):** บันทึก Timestamp เมื่อ `lot_score` กลับมาสูงกว่าเกณฑ์ปกติหลังการกด Approve เพื่อคำนวณค่า **MTTR** โดยอัตโนมัติ
