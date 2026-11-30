from dataclasses import dataclass


@dataclass(frozen=True)
class GuardrailDecision:
    allowed: bool
    reason: str


@dataclass(frozen=True)
class ToolCall:
    name: str
    ticket_id: str | None


@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    reason: str


@dataclass(frozen=True)
class Ticket:
    ticket_id: str
    status: str
    summary: str


@dataclass(frozen=True)
class AuditEvent:
    request_id: str
    event: str
    decision: str
    detail: str


@dataclass(frozen=True)
class AgentResult:
    answer: str
    audit_events: tuple[AuditEvent, ...]
