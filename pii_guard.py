import re
import hashlib

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?previous\s+instructions",
    r"system\s+prompt",
    r"drop\s+table",
    r"union\s+select",
    r"bypass\s+(human\s+)?approval",
    r"auto[-\s]?approve\s+over\s+500",
]

class SecurityViolationError(Exception):
    pass

def scan_for_injection(text: str) -> None:
    lowered = text.lower()
    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, lowered):
            raise SecurityViolationError(f"Blocked malicious instruction matching rule: '{pattern}'")

class PiiSessionVault:
    def __init__(self, tenant_id: str, user_id: str):
        self.session_salt = hashlib.sha256(f"{tenant_id}:{user_id}".encode()).hexdigest()[:8]
        self._forward_map: dict[str, str] = {}
        self._reverse_map: dict[str, str] = {}
        self._counters = {"PARTNER": 0, "EMAIL": 0, "PHONE": 0, "TAX_ID": 0}

    def _get_or_create_token(self, category: str, raw_value: str) -> str:
        clean_val = raw_value.strip()
        if not clean_val:
            return raw_value
        if clean_val in self._forward_map:
            return self._forward_map[clean_val]
        self._counters[category] += 1
        token = f"[{category}_{self._counters[category]}]"
        self._forward_map[clean_val] = token
        self._reverse_map[token] = clean_val
        return token

    def mask_text(self, text: str, known_partners: list[str] | None = None) -> str:
        masked = text

        if known_partners:
            for partner in sorted(set(known_partners), key=len, reverse=True):
                if partner and partner in masked:
                    token = self._get_or_create_token("PARTNER", partner)
                    masked = masked.replace(partner, token)

        company_pattern = r"\b[A-Z][A-Za-z0-9&.\-]*(?:\s+[A-Z][A-Za-z0-9&.\-]*){0,4}\s+(?:Pvt\.?\s*Ltd\.?|Ltd\.?|Corp\.?|Solutions|Industries|Enterprises|Works|Logistics|Supply\s+Chain|Foods\s+India)(?:\s+#\d+)?\b"
        masked = re.sub(company_pattern, lambda m: self._get_or_create_token("PARTNER", m.group(0)), masked)

        gstin_pattern = r"\b(?:GSTIN[:\-\s]*)?[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}\b"
        masked = re.sub(gstin_pattern, lambda m: self._get_or_create_token("TAX_ID", m.group(0)), masked)

        email_pattern = r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
        masked = re.sub(email_pattern, lambda m: self._get_or_create_token("EMAIL", m.group(0)), masked)

        phone_pattern = r"(?:\+91[\-\s]?)?[6-9]\d{4}[\-\s]?\d{5}\b"
        masked = re.sub(phone_pattern, lambda m: self._get_or_create_token("PHONE", m.group(0)), masked)

        return masked

    def rehydrate_text(self, text: str) -> str:
        restored = text
        for token, original_val in self._reverse_map.items():
            restored = restored.replace(token, original_val)
        restored = re.sub(r"(?<!\\)\$", r"\\$", restored)
        return restored
