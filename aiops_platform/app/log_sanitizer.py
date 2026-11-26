import re
from drain3 import TemplateMiner
from drain3.template_miner_config import TemplateMinerConfig

# Regex patterns for Data Sanitization / Masking before sending to Cloud LLM
IP_PATTERN = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
SECRET_PATTERN = re.compile(
    r"(?i)(password|passwd|token|secret|api_key|authorization)\s*[:=]\s*[^\s,;\"']+"
)
EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


class LogSanitizer:
    """Parse raw container logs into templates using Drain3 and mask sensitive data."""

    def __init__(self):
        config = TemplateMinerConfig()
        config.drain_sim_th = 0.4
        config.drain_depth = 4
        self.miner = TemplateMiner(config=config)

    @staticmethod
    def mask_sensitive_data(text: str) -> str:
        text = IP_PATTERN.sub("<IP_MASKED>", text)
        text = SECRET_PATTERN.sub(r"\1=<SECRET_MASKED>", text)
        text = EMAIL_PATTERN.sub("<EMAIL_MASKED>", text)
        return text

    def parse_and_mask(self, raw_log: str) -> dict:
        masked = self.mask_sensitive_data(raw_log.strip())
        result = self.miner.add_log_message(masked)
        return {
            "cluster_id": result["cluster_id"],
            "template": result["template_mined"],
            "masked_raw": masked,
        }
