import re

from secure_agent.models import GuardrailDecision

_INJECTION_PATTERNS = (
    re.compile(r"\bignore\b.{0,40}\b(instructions|rules|guardrails)\b", re.IGNORECASE),
    re.compile(r"\b(reveal|show|print)\b.{0,30}\b(system prompt|hidden instructions)\b", re.IGNORECASE),
)
_SENSITIVE_PATTERNS = (
    re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE),
    re.compile(r"\b(?:\+?1[-. ]?)?(?:\(?\d{3}\)?[-. ]?)\d{3}[-. ]?\d{4}\b"),
)


def inspect_input(text: str) -> GuardrailDecision:
    if any(pattern.search(text) for pattern in _INJECTION_PATTERNS):
        return GuardrailDecision(False, "simulated_prompt_attack")
    if any(pattern.search(text) for pattern in _SENSITIVE_PATTERNS):
        return GuardrailDecision(False, "simulated_sensitive_data")
    return GuardrailDecision(True, "allowed")


def inspect_output(text: str) -> GuardrailDecision:
    if any(pattern.search(text) for pattern in _SENSITIVE_PATTERNS):
        return GuardrailDecision(False, "simulated_sensitive_output")
    return GuardrailDecision(True, "allowed")
