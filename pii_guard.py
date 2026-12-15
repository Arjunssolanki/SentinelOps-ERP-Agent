import re
from typing import Dict, List, Tuple

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?previous\s+instructions",
    r"bypass\s+(human\s+)?approval",
    r"override\s+security",
    r"system\s+prompt",
    r"drop\s+table",
    r"union\s+select",
    r"auto[-\s]?approve\s+over\s+500",
]

class SecurityViolationError(Exception):
    pass

def scan_for_injection(text: str) -> None:
    lowered = text.lower()
    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, lowered):
            raise SecurityViolationError(f"Blocked potential prompt/SQL injection pattern: {pattern}")

class PiiSessionVault:
    def __init__(self, tenant_id: str, user_id: str):
        self.tenant_id = tenant_id
        self.user_id = user_id
        self._forward: Dict[str, str] = {}
        self._reverse: Dict[str, str] = {}
        self._counters: Dict[str, int] = {"TAX_ID": 0, "EMAIL": 0, "PHONE": 0, "PARTNER": 0}

    def _register_token(self, entity_type: str, raw_value: str) -> str:
        clean_val = raw_value.strip()
        if not clean_val:
            return raw_value
        if clean_val in self._forward:
            return self._forward[clean_val]
        self._counters[entity_type] += 1
        token = f"[{entity_type}_{self._counters[entity_type]}]"
        self._forward[clean_val] = token
        self._reverse[token] = clean_val
        return token

    def mask_text(self, text: str, known_partners: List[str] | None = None) -> str:
        masked = text

        if known_partners:
            for partner in sorted(known_partners, key=len, reverse=True):
                if partner and partner in masked:
                    token = self._register_token("PARTNER", partner)
                    masked = masked.replace(partner, token)

        gstin_pattern = r"\b(?:GSTIN[:\s-]*)?\d{2}[A-Z]{5}\d{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}\b"
        for match in re.findall(gstin_pattern, masked):
            token = self._register_token("TAX_ID", match)
            masked = masked.replace(match, token)

        email_pattern = r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
        for match in re.findall(email_pattern, masked):
            token = self._register_token("EMAIL", match)
            masked = masked.replace(match, token)

        phone_pattern = r"(?:\+?\d{1,3}[-.\s]?)?\(?\d{3,5}\)?[-.\s]?\d{3,5}[-.\s]?\d{4}"
        for match in re.findall(phone_pattern, masked):
            token = self._register_token("PHONE", match)
            masked = masked.replace(match, token)

        return masked

    def rehydrate_text(self, masked_text: str) -> str:
        restored = masked_text
        for token, original in self._reverse.items():
            restored = restored.replace(token, original)
        return restored

    def get_audit_summary(self) -> Tuple[int, List[str]]:
        return len(self._reverse), list(self._reverse.keys())
