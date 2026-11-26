CREATE EXTENSION IF NOT EXISTS vector;

-- 1. Knowledge Base (Runbook chunks + 384-dim embeddings)
CREATE TABLE IF NOT EXISTS runbook_chunks (
    id SERIAL PRIMARY KEY,
    source_file TEXT NOT NULL,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    embedding vector(384) NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_runbook_embedding
    ON runbook_chunks USING hnsw (embedding vector_cosine_ops);

-- 2. Health Score & Level of Trust Timeline
CREATE TABLE IF NOT EXISTS trust_timeline (
    id SERIAL PRIMARY KEY,
    service_name TEXT NOT NULL,
    cpu_pct DOUBLE PRECISION NOT NULL DEFAULT 0,
    mem_pct DOUBLE PRECISION NOT NULL DEFAULT 0,
    health_score DOUBLE PRECISION NOT NULL,
    lot_score DOUBLE PRECISION NOT NULL,
    is_anomaly BOOLEAN NOT NULL DEFAULT FALSE,
    recorded_at TIMESTAMPTZ DEFAULT NOW()
);

-- 3. Incidents & HITL Approval State
CREATE TABLE IF NOT EXISTS incidents (
    id SERIAL PRIMARY KEY,
    service_name TEXT NOT NULL,
    severity TEXT NOT NULL,
    health_score DOUBLE PRECISION NOT NULL,
    lot_score DOUBLE PRECISION NOT NULL,
    symptoms JSONB NOT NULL,
    masked_logs JSONB NOT NULL,
    retrieved_runbooks JSONB NOT NULL,
    rca_summary TEXT NOT NULL,
    recommended_steps TEXT NOT NULL,
    proposed_command TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending', -- pending | approved | rejected | executed | failed
    diagnosis_time_ms DOUBLE PRECISION DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    resolved_at TIMESTAMPTZ
);

-- 4. Audit Logs for HITL Actions
CREATE TABLE IF NOT EXISTS audit_logs (
    id SERIAL PRIMARY KEY,
    incident_id INTEGER REFERENCES incidents(id),
    action TEXT NOT NULL,
    command_executed TEXT,
    execution_output TEXT,
    actor TEXT NOT NULL DEFAULT 'admin',
    created_at TIMESTAMPTZ DEFAULT NOW()
);
