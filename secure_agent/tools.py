from secure_agent.models import Ticket

_TICKETS = {
    "T-1001": Ticket(
        ticket_id="T-1001",
        status="open",
        summary="Synthetic demo record: customer cannot reset a password.",
    ),
    "T-1002": Ticket(
        ticket_id="T-1002",
        status="resolved",
        summary="Synthetic demo record: billing address was updated.",
    ),
}


def get_ticket(ticket_id: str) -> Ticket | None:
    return _TICKETS.get(ticket_id)
