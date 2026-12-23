"""Asks an assistant one question through its provider's API, with the provider's own web search.

Each assistant is an agent of its own with no instructions and no tools but that search, so the
model gets the question as a customer would type it. Cayu keeps every answer as a session."""

from __future__ import annotations

import hashlib
from collections.abc import Container
from typing import Any

from cayu import AgentSpec, CayuApp, EventType, Message, RunOutcome, RunRequest
from cayu.messages import CitationPart, HostedToolCallPart, MessageRole, TextPart
from cayu.providers import AnthropicWebSearch, HostedTool, ModelFinishReason, OpenAIWebSearch
from cayu.sessions import RunOnceSessionNotFinished, run_once

from configuration.providers import has_key
from domain.company import Assistant, Company, Question
from policies.budgets import Budget

UNCOUNTED = "Cayu can't tell what an earlier call of this month cost, so the monthly budget can't be kept."


def agent_name(assistant: Assistant) -> str:
    return f"ask-{assistant.provider}-{assistant.model}"


def register_assistants(app: CayuApp, company: Company, providers: Container[str]) -> None:
    """One agent for each assistant whose provider is there. The others are gaps in the report."""

    for assistant in company.assistants:
        if assistant.provider in providers:
            search: HostedTool = OpenAIWebSearch() if assistant.provider == "openai" else AnthropicWebSearch()
            spec = AgentSpec(name=agent_name(assistant), model=assistant.model, provider_name=assistant.provider)
            app.register_agent(spec, hosted_tools=[search])


async def ask(app: CayuApp, run: str, question: Question, assistant: Assistant, number: int, budget: Budget) -> dict[str, Any]:
    """The `number`th answer of this run. Asking again within the same run returns the first answer."""

    answer: dict[str, Any] = {
        "question": question.ask,
        "assistant": assistant.name,
        "session": None,
        "text": "",
        "citations": [],
        "searched": False,
        "problem": None,
    }
    what = hashlib.sha256(f"{question.ask}\n{assistant.provider}\n{assistant.model}\n{number}".encode()).hexdigest()[:24]
    session_id = f"ask-{run}-{what}"
    # An answer that is already there is only read, whatever has changed since it was paid for.
    if await app.session_store.load(session_id) is None and (problem := await _why_not_ask(app, assistant, budget)):
        return {**answer, "problem": problem}
    answer["session"] = session_id
    request = RunRequest(
        agent_name=agent_name(assistant),
        session_id=session_id,
        messages=[Message.text("user", question.ask)],
        budget_limits=budget.limits(searches=True),
        retry_policy=budget.retries,
    )
    try:
        outcome = await run_once(app, request)
    except RunOnceSessionNotFinished:
        return {**answer, "problem": "The question was interrupted."}
    if not outcome.ok:
        return {**answer, "problem": why_not(outcome)}
    # A long search can take several steps, each with its own part of the answer.
    said = [m for m in await app.session_store.load_transcript(session_id) if m.role is MessageRole.ASSISTANT]
    parts = [part for message in said for part in message.content]
    # What was said before a search and after it are two sentences. Other parts can break off in the middle of one.
    answer["text"] = "".join(
        part.text if isinstance(part, TextPart) else "\n" for part in parts if isinstance(part, (TextPart, HostedToolCallPart))
    ).strip()
    answer["citations"] = list(dict.fromkeys(part.url for part in parts if isinstance(part, CitationPart)))
    searches = [part.status for part in parts if isinstance(part, HostedToolCallPart)]
    answer["searched"] = "completed" in searches
    if outcome.finish_reason != ModelFinishReason.STOP:
        # Who is missing from half an answer can't be told.
        answer["problem"] = f"The answer isn't whole ({outcome.finish_reason or 'no reason given'})."
    elif not answer["text"]:
        answer["problem"] = "The answer was empty."
    elif searches and not answer["searched"]:
        answer["problem"] = "Its web search failed."
    return answer


async def _why_not_ask(app: CayuApp, assistant: Assistant, budget: Budget) -> str | None:
    if agent_name(assistant) not in app.list_agents():
        if has_key(assistant.provider):
            # Assistants are registered when the process starts.
            return "aeo.toml was changed after the agent started. Restart it."
        return f"there is no key for {assistant.provider}."
    if not budget.covers(assistant.provider, assistant.model):
        return f"Cayu has no price for {assistant.model}, so the monthly budget can't count it."
    return UNCOUNTED if await budget.has_uncounted_cost(app) else None


def why_not(outcome: RunOutcome) -> str:
    """Why a run has no result, such as a budget that is spent."""

    limits = [event.payload.get("message") for event in outcome.events if event.type == EventType.SESSION_LIMIT_REACHED]
    return outcome.error or next((text for text in limits if text), None) or f"It ended {outcome.status.value}."
