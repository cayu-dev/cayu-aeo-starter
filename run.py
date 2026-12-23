"""One pass now, in this process: `uv run python run.py`. With `--cost`, only what a pass costs."""

from __future__ import annotations

import argparse
import asyncio
import sys

from app import build_app
from cayu.tasks import TaskStatus
from configuration.aeo import load_company
from domain.report import summary
from operations.cost import explain_cost, saved_passes
from operations.passes import why_it_failed
from operations.workers import run_now


async def main() -> int:
    parser = argparse.ArgumentParser(description="Make one pass now and print a summary.")
    parser.add_argument("--cost", action="store_true", help="ask nobody, and say what a pass costs")
    only_cost = parser.parse_args().cost
    if only_cost:
        try:
            company = load_company()
            async with saved_passes() as app:
                print(await explain_cost(app, company))
        except ValueError as error:  # A mistake in aeo.toml or a setting.
            print(error, file=sys.stderr)
            return 1
        return 0
    async with build_app() as app:
        task = await run_now(app, waiting=lambda: print("Another pass is running. Waiting for it to end...", file=sys.stderr))
        if task.status is not TaskStatus.COMPLETED:
            print(f"The pass ended {task.status.value}: {why_it_failed(task)}", file=sys.stderr)
            return 1
        print(summary(task.result))
        print("Read it all: start the server as the README says, then http://127.0.0.1:8000")
        return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
