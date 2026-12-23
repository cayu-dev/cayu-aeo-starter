"""What the owner of this agent sets: the constants below, `aeo.toml` and `guidance.md`. Only keys, the
GitHub repository and the monthly budget come from the environment (`.env.example`)."""

from __future__ import annotations

import os
import re
import tomllib
from decimal import Decimal, InvalidOperation
from pathlib import Path

from domain.company import Company, parse_company

# True: every pass reports the made-up answers of `sample/report.py` and asks nobody anything.
# False: a pass asks real assistants, which costs money.
MADE_UP_ANSWERS = True
# When a pass runs: a cron expression, here Mondays at 7:00, and its time zone.
SCHEDULE = "0 7 * * MON"
TIMEZONE = "UTC"

ROOT = Path(__file__).resolve().parents[1]
# Facts and names, which code counts with.
COMPANY = ROOT / "aeo.toml"
# Judgement, in plain language, which the agent's model reads.
GUIDANCE = ROOT / "guidance.md"


def load_company() -> Company:
    try:
        return parse_company(tomllib.loads(COMPANY.read_text(encoding="utf-8")))
    except FileNotFoundError:
        raise ValueError(f"{COMPANY.name} is missing. It says which company this is and what to ask.") from None
    except ValueError as error:  # A TOML mistake is a ValueError too.
        raise ValueError(f"{COMPANY.name}: {error}") from None


def load_guidance() -> str:
    text = GUIDANCE.read_text(encoding="utf-8").strip() if GUIDANCE.exists() else ""
    if not text:
        raise ValueError(f"{GUIDANCE.name} is missing or empty. It tells the agent's model how to read an answer.")
    return text


def _text(name: str) -> str | None:
    return os.environ.get(name, "").strip() or None


def github_repository() -> str | None:
    """Where approved suggestions become issues. Unset: suggestions are only shown."""

    repository = _text("AEO_GITHUB_REPOSITORY")
    if repository and not re.fullmatch(r"[\w.-]+/[\w.-]+", repository):
        raise ValueError("AEO_GITHUB_REPOSITORY must be owner/name, such as example/website.")
    return repository


def monthly_budget() -> Decimal | None:
    """The most to spend in a calendar month, on assistants and the agent's own model together.
    Unset: no limit."""

    text = _text("AEO_MONTHLY_BUDGET_USD")
    if text is None:
        return None
    try:
        amount = Decimal(text)
    except InvalidOperation:
        amount = Decimal(0)
    if not amount.is_finite() or amount <= 0:
        raise ValueError("AEO_MONTHLY_BUDGET_USD must be an amount in dollars, such as 100.")
    return amount
