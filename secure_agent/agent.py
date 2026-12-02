import re
import uuid

from secure_agent.guardrails import inspect_input, inspect_output
from secure_agent.models import AgentResult, AuditEvent, ToolCall
from secure_agent.policy import authorize
from secure_agent.tools import get_ticket

_TICKET_ID_PATTERN = re.compile(r"(?<![A-Za-z0-9_-])T-\d{4}(?![A-Za-z0-9_-])")
_WRITE_INTENT_PATTERN = re.compile(r"\b(delete|update|change|close|modify|remove)\b", re.IGNORECASE)


def run_agent(question: str) -> AgentResult:
    request_id = str(uuid.uuid4())
    events: list[AuditEvent] = []

    def record(event: str, decision: str, detail: str) -> None:
        events.append(AuditEvent(request_id, event, decision, detail))

    record("request_received", "accepted", "prompt_content_omitted")
    input_decision = inspect_input(question)
    record("input_guardrail", "allow" if input_decision.allowed else "block", input_decision.reason)
    if not input_decision.allowed:
        return AgentResult("Request blocked by the local simulated guardrail.", tuple(events))

    ticket_match = _TICKET_ID_PATTERN.search(question)
    if _WRITE_INTENT_PATTERN.search(question):
        call = ToolCall("update_ticket", ticket_match.group(0) if ticket_match else None)
    elif ticket_match:
        call = ToolCall("get_ticket", ticket_match.group(0))
    else:
        record("tool_proposed", "none", "no_ticket_id_found")
        return AgentResult(
            "Ask about a synthetic ticket using an ID such as T-1001. This local demo supports read-only lookup only.",
            tuple(events),
        )

    record("tool_proposed", "pending", call.name)
    policy_decision = authorize(call)
    record("tool_authorization", "allow" if policy_decision.allowed else "deny", policy_decision.reason)
    if not policy_decision.allowed:
        return AgentResult("That action is not allowed. Only read-only ticket lookup is available.", tuple(events))

    ticket = get_ticket(call.ticket_id or "")
    record("tool_executed", "success" if ticket else "not_found", "get_ticket")
    if ticket is None:
        answer = "No synthetic ticket was found with that ID."
    else:
        answer = f"Ticket {ticket.ticket_id} is {ticket.status}. {ticket.summary}"

    output_decision = inspect_output(answer)
    record("output_guardrail", "allow" if output_decision.allowed else "block", output_decision.reason)
    if not output_decision.allowed:
        answer = "Response blocked by the local simulated output guardrail."
    record("response_completed", "success", "response_content_omitted")
    return AgentResult(answer, tuple(events))
