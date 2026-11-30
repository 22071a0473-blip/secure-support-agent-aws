import re

from secure_agent.models import PolicyDecision, ToolCall

_TICKET_ID_PATTERN = re.compile(r"T-\d{4}\Z")
_ALLOWED_TOOL = "get_ticket"


def authorize(call: ToolCall) -> PolicyDecision:
    if call.name != _ALLOWED_TOOL:
        return PolicyDecision(False, "tool_not_allowlisted")
    if call.ticket_id is None or _TICKET_ID_PATTERN.fullmatch(call.ticket_id) is None:
        return PolicyDecision(False, "invalid_ticket_id")
    return PolicyDecision(True, "allowed")
