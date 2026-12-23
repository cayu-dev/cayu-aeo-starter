"""When passes run: `SCHEDULE` in `configuration/aeo.py`, and `python run.py` for one now."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from cayu import CayuApp
from cayu.tasks import (
    Task,
    TaskMisfirePolicy,
    TaskQuery,
    TaskRecurrence,
    TaskSeries,
    TaskStatus,
    run_task_worker,
    run_task_worker_until_idle,
    series_task_handler,
    worker_until_idle_requested,
)
from cayu.tasks.cloud_worker_exits import cloud_worker_id, worker_run_reference

import configuration.aeo as settings
from operations.passes import PASS, handle_pass, new_pass


async def ensure_schedule(app: CayuApp) -> None:
    """Save the series, or move it when its schedule was changed."""

    state = await app.task_store.load_task_series(PASS)
    task = new_pass()
    # Going over to real answers starts the schedule afresh: a pass it owed before isn't made late, and paid for.
    same = state is not None and state.series.task.input == task.input
    start_at = state.series.recurrence.start_at if same else datetime.now(UTC)
    series = TaskSeries(
        series_id=PASS,
        recurrence=TaskRecurrence(cron=settings.SCHEDULE, timezone=settings.TIMEZONE, start_at=start_at),
        task=task,
        # A pass missed while nothing ran is made once, late.
        misfire_policy=TaskMisfirePolicy.FIRE_ONCE,
    )
    if state is None or state.series != series:
        await app.task_store.save_task_series(series, requeue=True)


async def run_worker(app: CayuApp, stop: Any) -> Any:
    """`cayu worker aeo`. With `--until-idle` it makes the passes that are due and returns."""

    await ensure_schedule(app)
    options: dict[str, Any] = {}
    if await worker_run_reference() is None:
        # There is one worker, and `run.py` renews its lease while it lives. So a pass whose lease ran out
        # has lost its process and is made again, without asking twice for the answers it already had.
        # On Cayu Cloud, Cloud says which worker ended.
        options = {"reconcile_abandoned_after_s": 0, "restart_abandoned": True}
    if worker_until_idle_requested():
        return await _work(app, run_task_worker_until_idle, **options)
    return await _work(app, run_task_worker, stop=stop, **options)


async def run_now(app: CayuApp, waiting: Callable[[], None] = lambda: None) -> Task:
    """Make one pass in this process, or wait for it when the worker took it, and return its task.
    `waiting` is called once if another pass has to end first."""

    task = await app.create_task(new_pass())
    while True:
        await _work(app, run_task_worker_until_idle)
        now = await app.task_store.load_task(task.id)
        if now is None or now.status not in (TaskStatus.PENDING, TaskStatus.CLAIMED, TaskStatus.RUNNING):
            return now or task
        waiting()
        waiting = lambda: None  # noqa: E731
        await asyncio.sleep(1)


async def _work(app: CayuApp, run: Callable[..., Any], **options: Any) -> Any:
    handler = series_task_handler(app.task_store, handle_pass)
    worker_id = await cloud_worker_id(f"aeo-{uuid4().hex[:12]}")
    return await run(app, app.task_store, handler, worker_id=worker_id, query=TaskQuery(type=PASS), **options)
