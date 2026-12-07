"""Safety guard for AI interactions."""

from __future__ import annotations

import logging
import re
from typing import Any, ClassVar

from app.exceptions import ValidationError

logger = logging.getLogger(__name__)


class SafetyGuard:
    """Safety checks for AI interactions."""

    FORBIDDEN_PATTERNS: ClassVar[list[str]] = [
        r"\b(drop|delete|truncate|alter|create)\s+(table|database|schema)\b",
        r"\b(exec|execute|eval)\s*\(",
        r"\b(script|onload|onerror)\s*=",
        r"\b(<|>)([^>]*<[^>]*>)+\b",
    ]

    BLOCKED_COMMANDS: ClassVar[list[str]] = [
        "rm",
        "dd",
        "mkfs",
        "fdisk",
        "shutdown",
        "reboot",
        "init",
        "chmod",
        "chown",
        "su",
        "sudo",
        "passwd",
    ]

    def __init__(self, *, strict_mode: bool = True) -> None:
        self.strict_mode = strict_mode

    EMERGENCY_PATTERNS: ClassVar[list[str]] = [
        r"chest pain",
        r"can(?:not|'t) breathe",
        r"difficulty breathing",
        r"shortness of breath",
        r"\bstroke\b",
        r"face droop",
        r"slurred speech",
        r"severe bleeding",
        r"uncontrolled bleeding",
        r"\bunconscious\b",
        r"not breathing",
    ]

    EMERGENCY_MESSAGE = (
        "This may need emergency care. Contact local emergency services now, "
        "or go to the nearest emergency department. I can help with appointments "
        "after you are safe, and I cannot diagnose symptoms."
    )

    def emergency_message(self, content: str) -> str | None:
        """Return a fixed escalation message for urgent symptoms."""
        if not content:
            return None
        for pattern in self.EMERGENCY_PATTERNS:
            if re.search(pattern, content, re.IGNORECASE):
                return self.EMERGENCY_MESSAGE
        return None

    def check_content_safety(self, content: str) -> bool:
        """Check if content is safe to process."""
        if not content:
            return True

        for pattern in self.FORBIDDEN_PATTERNS:
            if re.search(pattern, content, re.IGNORECASE):
                logger.warning(f"Blocked content pattern detected: {pattern}")
                if self.strict_mode:
                    msg = "Content contains forbidden patterns"
                    raise ValidationError(msg, code="CONTENT_BLOCKED")
                return False

        return True

    def validate_tool_arguments(self, arguments: dict[str, Any]) -> bool:
        """Validate arguments for tool calls."""
        if not arguments:
            return True

        for key, value in arguments.items():
            if self._contains_malicious_content(value):
                logger.warning(f"Blocked content in argument {key}")
                if self.strict_mode:
                    msg = "Argument contains forbidden content"
                    raise ValidationError(msg, code="ARGUMENT_BLOCKED")
                return False

        return True

    def _contains_malicious_content(self, value: Any) -> bool:
        """Check if a value contains malicious content."""
        if isinstance(value, str):
            for cmd in self.BLOCKED_COMMANDS:
                if re.search(rf"\b{cmd}\b", value, re.IGNORECASE):
                    return True

            for pattern in self.FORBIDDEN_PATTERNS:
                if re.search(pattern, value, re.IGNORECASE):
                    return True

        elif isinstance(value, dict):
            return any(self._contains_malicious_content(v) for v in value.values())

        elif isinstance(value, list):
            return any(self._contains_malicious_content(v) for v in value)

        return False

    def sanitize_output(self, text: str) -> str:
        """Sanitize AI output before sending to user."""
        if not text:
            return text

        sanitized = re.sub(r"\b\d{4,}\b", "XXX", text)

        return re.sub(r"(?i)\b(patient|doctor|admin)_(id|name|email)\b", "REDACTED", sanitized)

    def is_response_appropriate(self, response: str) -> bool:
        """Check if response is appropriate for medical domain."""
        inappropriate_keywords = [
            "diagnose",
            "prescribe",
            "treatment plan",
            "medication",
            "dose",
            "side effects",
            "contraindication",
        ]

        response_lower = response.lower()

        for keyword in inappropriate_keywords:
            if keyword in response_lower:
                logger.warning(f"Response contains medical keyword: {keyword}")
                if self.strict_mode:
                    return False

        return True

    def validate_patient_claims(self, claims: list[str]) -> list[str]:
        """Validate claims about patient data."""
        valid_claims = []
        for claim in claims:
            if self.check_content_safety(claim):
                valid_claims.append(claim)

        return valid_claims
