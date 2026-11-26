import json
import re
from typing import Dict, List
import httpx
from app.config import (
    GEMINI_API_KEY,
    GEMINI_MODEL,
    LLM_PROVIDER,
    OPENAI_API_KEY,
    OPENAI_MODEL,
)


def _extract_json_block(text: str) -> Dict:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass
    return {}


def _fallback_diagnosis(service_name: str, symptoms: List[str], runbooks: List[Dict]) -> Dict:
    """Deterministic fallback when no Cloud LLM API key is configured."""
    top_rb = runbooks[0] if runbooks else {}
    cmd_match = re.search(r"```bash\s*(.*?)\s*```", top_rb.get("content", ""), re.DOTALL)
    proposed_cmd = cmd_match.group(1).strip() if cmd_match else f"docker restart {service_name}"
    return {
        "rca_summary": (
            f"[Fallback Analysis - No LLM Key] Service '{service_name}' experienced anomalies: "
            f"{', '.join(symptoms)}. Matched Runbook: {top_rb.get('title', 'N/A')}."
        ),
        "recommended_steps": (
            f"1. Inspect container '{service_name}' logs and resource metrics.\n"
            f"2. Follow SOP in {top_rb.get('source_file', 'Runbook')}.\n"
            f"3. Approve the proposed remediation command below if safe."
        ),
        "proposed_command": proposed_cmd,
    }


def analyze_incident(
    service_name: str,
    health_score: float,
    lot_score: float,
    symptoms: List[str],
    masked_logs: List[str],
    runbooks: List[Dict],
) -> Dict:
    """Call Cloud LLM API (Gemini or OpenAI) to generate explainable RCA & safe command."""
    runbook_text = "\n\n---\n\n".join(
        f"[{rb['source_file']}] {rb['title']} (score={rb['hybrid_score']})\n{rb['content']}"
        for rb in runbooks
    )
    prompt = f"""You are an AIOps SRE Assistant. Analyze the following containerized server incident.
All logs have been sanitized/masked via Drain3.

Target Service: {service_name}
Current Health Score: {health_score:.2f} (0.0-1.0)
Current Level of Trust (LoT): {lot_score:.2f} (0.0-1.0)
Detected Symptoms: {json.dumps(symptoms)}
Recent Masked Log Templates:
{json.dumps(masked_logs[:10], indent=2)}

Retrieved Runbooks (Hybrid RAG):
{runbook_text}

Respond ONLY in valid JSON with exact keys:
{{
  "rca_summary": "Clear explanation of the root cause in Thai or English",
  "recommended_steps": "Numbered remediation steps referencing the Runbook",
  "proposed_command": "Single safe docker command, e.g. docker restart target-app or docker start target-redis"
}}"""

    if LLM_PROVIDER == "gemini" and GEMINI_API_KEY and GEMINI_API_KEY != "your_gemini_api_key_here":
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
            resp = httpx.post(
                url,
                json={"contents": [{"parts": [{"text": prompt}]}]},
                timeout=25.0,
            )
            if resp.status_code == 200:
                text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                parsed = _extract_json_block(text)
                if parsed.get("rca_summary") and parsed.get("proposed_command"):
                    return parsed
        except Exception:
            pass

    if LLM_PROVIDER == "openai" and OPENAI_API_KEY:
        try:
            resp = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {OPENAI_API_KEY}"},
                json={
                    "model": OPENAI_MODEL,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.2,
                },
                timeout=25.0,
            )
            if resp.status_code == 200:
                text = resp.json()["choices"][0]["message"]["content"]
                parsed = _extract_json_block(text)
                if parsed.get("rca_summary") and parsed.get("proposed_command"):
                    return parsed
        except Exception:
            pass

    return _fallback_diagnosis(service_name, symptoms, runbooks)
