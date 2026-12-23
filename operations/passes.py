"""One pass: ask every assistant every question, count, check what was said, suggest.

The report is the task's result, which the web page reads and the next pass compares itself with,
so the agent needs no database of its own."""

from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import datetime
from functools import cache
from typing import Any
from zoneinfo import ZoneInfo

from cayu import CayuApp, Message, RunRequest
from cayu.context import StructuredOutputSpec
from cayu.sessions import RunOnceSessionNotFinished, run_once
from cayu.tasks import (
    Task,
    TaskCreate,
    TaskCreationDefaults,
    TaskQuery,
    TaskStatus,
    TaskTypeSpec,
    complete_managed_task,
    task_occurrence,
)

import configuration.aeo as settings
from agents.agent import AGENT
from configuration.aeo import load_company
from configuration.providers import has_model
from domain.company import Assistant, Company, parse_company
from domain.report import build_report, readable
from domain.statements import SCHEMA, request, settle, to_judge
from integrations.assistants import UNCOUNTED, ask, why_not
from operations.approvals import propose
from policies.budgets import Budget, build_budget
from sample.report import sample_report
from tools import approved_suggestion

PASS = "aeo-pass"
# What a pass has to say to be allowed to ask real assistants, which costs money. The schedule, the page and
# `run.py` say it by themselves. `cayu task create` needs it in a file.
REAL_ANSWERS = "real_answers"
# One pass at a time, however it was asked for.
ONE_AT_A_TIME = {"title": "Ask the assistants", "restartable": True, "concurrency_key": PASS}


def pass_type() -> TaskTypeSpec:
    return TaskTypeSpec(
        name=PASS,
        description="Asks every assistant every question and reports what they say",
        input_schema={"type": "object", "properties": {REAL_ANSWERS: {"type": "boolean"}}, "additionalProperties": False},
        creation=TaskCreationDefaults(**ONE_AT_A_TIME),
    )


def new_pass(**fields: Any) -> TaskCreate:
    return TaskCreate(type=PASS, input={REAL_ANSWERS: not settings.MADE_UP_ANSWERS}, **ONE_AT_A_TIME, **fields)


def why_not_made(task: Task) -> str | None:
    """Why this pass isn't made, or None. One that costs money is one that was asked for as such, not one that
    was queued while the answers were made up, or that doesn't say."""

    real = task.input.get(REAL_ANSWERS)
    if settings.MADE_UP_ANSWERS:
        return "Nobody was asked: this pass is for real answers, and MADE_UP_ANSWERS is True." if real else None
    return None if real else NOT_SAID


# The number that `date` adds makes it a new pass each time.
NOT_SAID = """\
Nobody was asked: this pass doesn't say that it may ask real assistants, which costs money. Choose Ask now on the page, or run \
echo '{"real_answers": true}' > pass.json && uv run cayu task create aeo-pass --input-file pass.json --operation-id "pass-$(date +%s)\""""


def why_it_failed(task: Task) -> str:
    error = task.error or {}
    return str(error.get("message") or error.get("error") or "It gave no reason.")


async def handle_pass(app: CayuApp, task: Task, worker_id: str) -> None:
    if why := why_not_made(task):
        raise ValueError(why)  # It fails, so nobody takes it for a pass that found nothing.
    if settings.MADE_UP_ANSWERS:
        report = sample_report()
    else:
        occurrence = task_occurrence(task)
        # A retry of the same occurrence finds the answers it already has.
        run = occurrence[1].strftime("%Y%m%dT%H%M") if occurrence else task.id
        report = await run_pass(app, load_company(), run)
    await complete_managed_task(app.task_store, task, worker_id, report)


async def run_pass(app: CayuApp, company: Company, run: str) -> dict[str, Any]:
    """`run` names the pass: running it again under the same name asks nothing twice."""

    asked_at = datetime.now(ZoneInfo(settings.TIMEZONE)).isoformat(timespec="seconds")
    previous = await latest_report(app)
    budget = await build_budget(app)
    # Assistants are asked side by side, and each one question at a time.
    asked = await asyncio.gather(*(_ask_all(app, company, assistant, run, budget) for assistant in company.assistants))
    answers = [answer for each in asked for answer in each]
    statements, unchecked = await _check(app, company, answers, run, budget)
    report = build_report(company, asked_at, answers, statements, unchecked, previous)
    return {**report, "sample": False, **await _put_up(app, report)}


async def _ask_all(app: CayuApp, company: Company, assistant: Assistant, run: str, budget: Budget) -> list[dict[str, Any]]:
    return [
        await ask(app, run, question, assistant, number, budget)
        for question in company.questions
        for number in range(1, company.repeats + 1)
    ]


async def _check(
    app: CayuApp, company: Company, answers: list[dict[str, Any]], run: str, budget: Budget
) -> tuple[list[dict[str, Any]], list[str]]:
    """The statements about the company, question by question, and what couldn't be checked."""

    statements: list[dict[str, Any]] = []
    unchecked: list[str] = []
    if not company.sources:
        return [], ["No statement was checked: aeo.toml has no sources that say what is true."]
    if not has_model(app, AGENT.name):
        return [], ["No statement was checked: the agent has no model of its own, which reads them."]
    for question in company.questions:
        about_us = to_judge(company, [answer for answer in answers if answer["question"] == question.ask])
        if not about_us:
            continue
        spending = {"budget_limits": budget.limits(searches=False), "retry_policy": budget.retries}
        check = checking(company, question.ask, about_us, run).model_copy(update=spending)
        if await app.session_store.load(check.session_id) is None and await budget.has_uncounted_cost(app):
            unchecked.append(f"Statements in the answers to “{question.ask}” weren't checked: {UNCOUNTED}")
            continue
        try:
            outcome = await run_once(app, check)
        except RunOnceSessionNotFinished:
            unchecked.append(f"Statements in the answers to “{question.ask}” weren't checked: it was interrupted.")
            continue
        if not outcome.ok or outcome.structured_output is None:
            unchecked.append(
                f"Statements in the answers to “{question.ask}” weren't checked: {why_not(outcome)}"
            )
            continue
        statements += settle(company, question.ask, about_us, outcome.structured_output.output["statements"])
    return statements, unchecked


def checking(company: Company, question: str, answers: list[dict[str, Any]], run: str) -> RunRequest:
    """The model's part: which statements there are, and which source speaks to each."""

    text = json.dumps(request(company, question, answers), ensure_ascii=False)
    return RunRequest(
        agent_name=AGENT.name,
        # Named after what it reads: the same answers are checked once, other ones again.
        session_id=f"check-{run}-{hashlib.sha256(text.encode()).hexdigest()[:24]}",
        messages=[Message.text("user", text)],
        structured_output=StructuredOutputSpec(name="statements", json_schema=SCHEMA, max_retries=1),
    )


async def _put_up(app: CayuApp, report: dict[str, Any]) -> dict[str, Any]:
    """Put each suggestion up for approval, if there is somewhere for it to go."""

    # An approval nobody can carry out isn't asked for.
    problem = await approved_suggestion.problem()
    if problem:
        return approved_suggestion.only_shown(report, problem)
    suggestions = [{**item, "text": None, "proposal": await propose(app, item, report["asked_at"])} for item in report["suggestions"]]
    return {"suggestions": suggestions, "approving": approved_suggestion.WHAT_HAPPENS}


async def latest_report(app: CayuApp, *, made_up: bool | None = None) -> dict[str, Any] | None:
    """The newest finished pass, or None if the code that saved it wrote another kind of report. A run
    that was skipped or paused has no report in it, and made-up answers are never shown as real ones
    or compared with them. `made_up` says which to look for. Without it, those that are asked for now."""

    wanted = settings.MADE_UP_ANSWERS if made_up is None else made_up
    offset = 0
    while tasks := await app.task_store.latest_tasks(
        TaskQuery(type=PASS, status=TaskStatus.COMPLETED, limit=10, offset=offset)
    ):
        for task in tasks:
            if task.result and "cells" in task.result and task.result.get("sample") is wanted:
                return task.result if readable(task.result, _todays_report()) else None
        offset += len(tasks)
    return None


@cache
def _todays_report() -> dict[str, Any]:
    """A small report with every part filled in, to hold a saved one against."""

    ask, said, page = "How is Testco?", "Testco is slow.", "https://elsewhere.example/a"
    company = parse_company(
        {
            "company": {"name": "Testco"},
            "questions": [{"ask": ask, "topic": "speed"}, {"ask": "Who is good?", "topic": "choice"}],
            "assistants": [{"name": "A", "provider": "openai", "model": "m"}],
            "sources": [{"name": "Speed", "text": "Testco is fast."}],
        }
    )
    answer = {"assistant": "A", "session": "s", "citations": [page], "searched": True, "problem": None}
    answers = [{**answer, "question": question.ask, "text": said} for question in company.questions]
    judged = {"answer": 1, "quote": said, "source": "Speed", "source_quote": "Testco is fast.", "both_can_be_true": False, "relation": "contradicts"}
    wrong = settle(company, ask, answers[:1], [judged])
    before = build_report(company, "2026-01-01", answers, wrong, [], None)
    report = build_report(company, "2026-01-08", answers, wrong, ["Something."], before)
    proposal = {"session_id": "s", "status": "completed", "reason": "r", "url": "u"}
    suggestions = [{**item, "text": "t", "proposal": proposal} for item in report["suggestions"]]
    return {**report, "sample": False, "suggestions": suggestions, "approving": "a"}
