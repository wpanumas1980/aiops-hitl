import os

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://aiops:aiops_pass@pgvector-db:5432/aiops_db",
)

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini").lower()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

TARGET_CONTAINERS = [
    c.strip()
    for c in os.getenv("TARGET_CONTAINERS", "target-nginx,target-app,target-redis").split(",")
    if c.strip()
]

MONITOR_INTERVAL_SEC = int(os.getenv("MONITOR_INTERVAL_SEC", "5"))
TIME_WINDOW_SEC = int(os.getenv("TIME_WINDOW_SEC", "60"))
LOT_TRIGGER_THRESHOLD = float(os.getenv("LOT_TRIGGER_THRESHOLD", "0.75"))
RUNBOOKS_DIR = os.getenv("RUNBOOKS_DIR", "/app/runbooks")
