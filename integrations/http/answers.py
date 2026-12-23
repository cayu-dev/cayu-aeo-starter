"""THE AGENT'S OWN. The Answers page's routes: the latest pass, and making one now."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from cayu import CayuApp
from cayu.server.app_errors import AppErrorRoute
from cayu.server.etag import tagged_json
from cayu.server.operator_sign_in import may_change_dependency
from cayu.tasks import Task, TaskOrder, TaskQuery, TaskStatus, create_task_once, task_occurrence
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

import configuration.aeo as settings
from operations.approvals import standing
from operations.passes import PASS, latest_report, new_pass, why_it_failed, why_not_made
from sample.report import sample_report


ENDED = (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED)


class Ask(BaseModel):
    after: str | None  # `last` as the page showed it.


def build_answers_router(app: CayuApp, *, person: Any) -> APIRouter:
    router = APIRouter(route_class=AppErrorRoute)

    @router.get("/answers")
    async def answers(request: Request, response: Response, signed_in: Any = Depends(person)) -> Any:
        return tagged_json(request, response, await latest(app))

    @router.post("/answers/ask", dependencies=[Depends(may_change_dependency(person))])
    async def ask_now(ask: Ask) -> dict[str, str]:
        """Queue a pass for the worker, unless one is waiting, running or has ended since the page was read.

        So asking again after a lost response never pays for a second pass.
        """

        waiting = await _unfinished(app)
        if waiting is None:
            # Named after the pass that ended last, so people who ask at the same moment get one pass.
            if ask.after != await _last(app):
                raise HTTPException(409, "A pass ended after this page was loaded, so nothing new was asked. The page now shows it.")
            key = f"aeo-now-after-{ask.after or 'none'}{'-made-up' if settings.MADE_UP_ANSWERS else ''}"
            waiting = (await create_task_once(app.task_store, new_pass(retry_key=key))).task
        return {"task_id": waiting.id}

    return router


async def latest(app: CayuApp) -> dict[str, Any]:
    last = await _last(app)  # Read before the report, so it is never newer than what the page shows.
    # The example is made from the files as they are now, and is there before any pass.
    report = sample_report() if settings.MADE_UP_ANSWERS else await latest_report(app)
    if report is not None:
        report = {**report, "suggestions": [{**item, "proposal": await _now(app, item["proposal"])} for item in report["suggestions"]]}
    return {"report": report, "asking": await _unfinished(app) is not None, "problem": await _failure(app), "last": last}


async def _now(app: CayuApp, proposal: dict[str, Any] | None) -> dict[str, Any] | None:
    """Where a suggestion stands now: it may have been answered since the report was written."""

    if proposal is None or proposal["status"] in ("completed", "denied"):
        return proposal
    outcome = await app.read_tool_call_proposal(proposal["session_id"])
    return proposal if outcome is None else standing(outcome)


async def _failure(app: CayuApp) -> str | None:
    """Why the newest pass failed. A failure never hides behind the last good report."""

    last = await _newest(app, TaskStatus.COMPLETED, TaskStatus.FAILED)
    return why_it_failed(last) if last and last.status is TaskStatus.FAILED else None


async def _last(app: CayuApp) -> str | None:
    last = await _newest(app, *ENDED)
    return last.id if last else None


async def _newest(app: CayuApp, *ended: TaskStatus) -> Task | None:
    newest = TaskQuery(type=PASS, limit=1, order_by=TaskOrder.UPDATED_AT_DESC)
    found = [await app.task_store.list_tasks(newest.model_copy(update={"status": status})) for status in ended]
    return max((task for tasks in found for task in tasks), key=lambda task: task.updated_at, default=None)


async def _unfinished(app: CayuApp) -> Task | None:
    """The pass that runs, or that the worker makes next. One that is scheduled for later isn't."""

    for status in (TaskStatus.RUNNING, TaskStatus.CLAIMED):
        if tasks := await app.task_store.list_tasks(TaskQuery(type=PASS, status=status, limit=1)):
            return tasks[0]
    series = await app.task_store.load_task_series(PASS)
    paused = series is not None and series.paused
    for task in await app.task_store.list_tasks(TaskQuery(type=PASS, status=TaskStatus.PENDING)):
        due = task.available_at is None or task.available_at <= datetime.now(UTC)
        if due and not why_not_made(task) and not (paused and task_occurrence(task)):
            return task
    return None
