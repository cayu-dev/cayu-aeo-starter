"""What a pass costs: `uv run python run.py --cost`. Prices are Cayu's own list. What an assistant reads and searches
for an answer is a guess until the last real pass has answers of that model, whose real cost is then used."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from cayu import CayuApp
from cayu.budgets import UsageMetrics, default_price_book, estimate_model_step_cost
from cayu.sessions import EventQuery
from cayu.tasks import TaskRecurrence, next_occurrence

import configuration.aeo as settings
from configuration.storage import build_stores
from domain.company import Assistant, Company
from operations.passes import latest_report

# Two guesses to show the range: tokens read (search results included), tokens written, searches.
LIGHT = (10_000, 500, 1)
HEAVY = (50_000, 1_500, 5)
DAYS = 30


@dataclass(frozen=True)
class Estimate:
    """What one call to an assistant costs, at least and at most (None: no price is known), and in words."""

    each: tuple[Decimal, Decimal] | None
    said: str


def saved_passes() -> CayuApp:
    """What earlier passes left, without the agent: questions can be priced before anything else is written."""

    stores = build_stores()
    return CayuApp(session_store=stores.session_store, task_store=stores.task_store, owned_resources=(stores.configured,))


async def explain_cost(app: CayuApp, company: Company) -> str:
    calls = len(company.questions) * company.repeats
    passes = _passes()
    report = await latest_report(app, made_up=False)
    estimates = [await _measured(app, assistant, report) or _guess(assistant) for assistant in company.assistants]
    lines = [
        f"{_many(len(company.questions), 'question')}, asked {_times(company.repeats)} of {_many(len(company.assistants), 'assistant')}: "
        f"{_many(calls * len(company.assistants), 'call')} a pass. SCHEDULE makes {_many(passes, 'pass', 'passes')} in the next {DAYS} days.",
    ]
    if settings.MADE_UP_ANSWERS:
        lines.append("Nothing is spent now: MADE_UP_ANSWERS is True.")
    lines += ["", "What a call costs, by Cayu's price list:"]
    lines += [f"- {assistant.name} ({assistant.model}): {estimate.said}" for assistant, estimate in zip(company.assistants, estimates)]
    known = [estimate.each for estimate in estimates if estimate.each is not None]
    if len(known) < len(estimates):
        return "\n".join([*lines, "", "So what a pass costs isn't known. While there is a monthly budget, an assistant without a price isn't asked."])
    # One call to every assistant, at least and at most.
    low, high = (sum(ends, Decimal(0)) for ends in zip(*known))
    lines += ["", f"A pass: {_range(low * calls, high * calls)}."]
    if passes:
        lines.append(f"The next {DAYS} days: {_range(low * calls * passes, high * calls * passes)}.")
        lines.append(_affordable(low * company.repeats * passes, high * company.repeats * passes))
    lines.append("The agent's own model comes on top: a call or two for a question, which reads all of its answers.")
    return "\n".join(lines)


def _affordable(low: Decimal, high: Decimal) -> str:
    """How many questions the budget is enough for, when one costs this much in a month."""

    budget = settings.monthly_budget()
    if budget is None:
        return "No monthly budget is set here. If yours is in .env, run: uv run --env-file .env python run.py --cost"
    if not low:
        return "A price of nothing says nothing about how many questions the monthly budget is enough for."
    fewest, most = int(budget / high), int(budget / low)
    if not most:
        return f"A monthly budget of {_dollars(budget)} isn't enough for one question."
    many = f"{fewest}" if fewest == most else f"{fewest} to {most}"
    return f"A monthly budget of {_dollars(budget)} is enough for about {many} question{'' if most == 1 else 's'}, without the agent's own model."


def _passes() -> int:
    now = datetime.now(UTC)
    try:
        schedule = TaskRecurrence(cron=settings.SCHEDULE, timezone=settings.TIMEZONE, start_at=now)
    except ValueError as error:
        raise ValueError(f"SCHEDULE or TIMEZONE in configuration/aeo.py can't be read: {error}") from None
    count, at = 0, now
    while (at := next_occurrence(schedule, at)) and at <= now + timedelta(days=DAYS):
        count += 1
    return count


def _guess(assistant: Assistant) -> Estimate:
    light, heavy = _priced(assistant, *LIGHT), _priced(assistant, *HEAVY)
    if light is None or heavy is None:
        return Estimate(None, "Cayu has no price for this model.")
    sizes = [
        f"{_dollars(cost)} if it reads {read:,} tokens, writes {written:,} and searches {_times(searches)}"
        for cost, (read, written, searches) in ((light, LIGHT), (heavy, HEAVY))
    ]
    return Estimate((light, heavy), f"a guess. {sizes[0]}; {sizes[1]}. After a real pass, what it really cost is used.")


def _priced(assistant: Assistant, read: int, written: int, searches: int) -> Decimal | None:
    used = UsageMetrics(
        provider_name=assistant.provider, model=assistant.model, input_tokens=read, output_tokens=written,
        total_tokens=read + written, hosted_tools={"web_search_calls": searches},
    )  # fmt: skip
    cost = estimate_model_step_cost(metrics=used, pricing=default_price_book(), effective_on=datetime.now(UTC).date())
    return cost.total_cost if cost.priced else None


async def _measured(app: CayuApp, assistant: Assistant, report: dict[str, Any] | None) -> Estimate | None:
    """What this model's calls cost in the last real pass. None if none of them has a known cost.

    A call that was cut off is no answer, but it was paid for, and the next pass can have such calls too. So a pass is
    priced with the average of every paid call. One that was refused cost nothing, and says nothing about the price."""

    if report is None:
        return None
    model = f"{assistant.provider}/{assistant.model}"
    tried = [answer for cell in report["cells"] if cell["model"] == model for answer in cell["answers"] if answer["session"]]
    answered = await _paid(app, [answer["session"] for answer in tried if not answer["problem"]])
    cut_off = await _paid(app, [answer["session"] for answer in tried if answer["problem"]])
    paid = [*answered, *cut_off]
    if not paid:
        return None
    each = sum(paid, Decimal(0)) / len(paid)
    said = [f"measured in the pass of {report['asked_at'][:10]}."]
    if answered:
        said.append(f"{_dollars(sum(answered, Decimal(0)) / len(answered))} on average for {_many(len(answered), 'answer')}.")
    if cut_off:
        said.append(f"{_many(len(cut_off), 'call')} gave no whole answer and cost {_dollars(sum(cut_off, Decimal(0)))} in all.")
        said.append(f"A pass is priced with the average of all paid calls: {_dollars(each)}.")
    if unknown := len(tried) - len(paid):
        said.append(f"No cost is known for {_many(unknown, 'other call')}, so none is counted: a refused one costs nothing, one that broke off may.")
    return Estimate((each, each), " ".join(said))


async def _paid(app: CayuApp, sessions: list[str]) -> list[Decimal]:
    """What each of these cost, without those that cost nothing or whose cost isn't fully known."""

    if not sessions:
        return []  # An empty query would mean every session.
    spent = await app.get_sessions_cost(EventQuery(session_ids=tuple(sessions)), default_price_book())
    return [
        each.total_cost
        for each in spent.session_totals
        # A call that broke off after its search has only the search's fee: what it read and wrote isn't known.
        if each.total_cost
        and each.priced_model_steps
        and not (each.unpriced_model_steps or each.missing_usage_model_steps or each.unpriced_auxiliary_attempts)
    ]


def _range(low: Decimal, high: Decimal) -> str:
    return _dollars(low) if low == high else f"{_dollars(low)} to {_dollars(high)}"


def _dollars(amount: Decimal) -> str:
    if 0 < amount < Decimal("0.001"):
        return "less than 0.001 dollars"
    return f"{amount:.2f} dollars" if amount >= 1 else f"{amount:.3f} dollars"


def _many(count: int, one: str, more: str | None = None) -> str:
    return f"{count} {one if count == 1 else more or one + 's'}"


def _times(count: int) -> str:
    return "once" if count == 1 else f"{count} times"
