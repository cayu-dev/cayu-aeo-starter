"""Asks a person about each suggestion, until they answer, and never again after."""

from __future__ import annotations

from typing import Any

from cayu import CayuApp
from cayu.approvals import ResolutionActor, ToolCallProposalOutcome, ToolCallProposalStatus

from agents.agent import AGENT
from tools import approved_suggestion

ANSWERED_OR_WAITING = ("pending_approval", "unsettled", "completed", "denied")


async def propose(app: CayuApp, suggestion: dict[str, Any], asked_at: str) -> dict[str, Any]:
    """Where the question about this suggestion stands, asking it if nobody has.

    Its session is named after the suggestion's cause, so the next pass finds this question, or the
    answer to it. An approval that couldn't be carried out is no answer: it is asked again under the
    next number, and the tool finds what an earlier try may have written."""

    session_id = first = f"suggestion-{suggestion['id']}"
    attempt = 1
    while outcome := await app.read_tool_call_proposal(session_id):
        if outcome.approval_refusal is not None:
            # This version of the agent can't carry out what an older one asked for.
            await app.close_session(
                session_id, reason=outcome.approval_refusal, closed_by=ResolutionActor(subject="aeo-pass"), waiting_on=outcome.approval_id
            )
        elif standing(outcome)["status"] in ANSWERED_OR_WAITING:
            break
        attempt += 1
        session_id = f"{first}-{attempt}"
    if outcome is None:
        arguments = approved_suggestion.arguments(suggestion, asked_at)
        outcome = await app.propose_tool_call(
            AGENT.name, approved_suggestion.TOOL.spec.name, arguments, session_id=session_id, title=suggestion["title"]
        )
    return standing(outcome)


def standing(outcome: ToolCallProposalOutcome) -> dict[str, Any]:
    """Where a question stands, for the report and the page. "unsettled" is approved, and still being
    carried out."""

    status = outcome.status.value
    if outcome.status is ToolCallProposalStatus.UNSETTLED:
        if outcome.approval_id is None:
            status = "not_asked"  # It stopped before it reached anyone.
        elif outcome.abandoned:
            status = "failed"  # Nothing will finish it any more.
    sent = outcome.result.structured if outcome.result is not None else None
    return {
        "session_id": outcome.session_id,
        "status": status,
        "reason": outcome.reason,
        "url": (sent or {}).get("url"),
    }
