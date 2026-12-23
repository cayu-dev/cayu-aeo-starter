"""The monthly budget. Every model call this agent makes is given it, and Cayu checks it before the
call: the assistants the agent asks spend the same money as the model that reads their answers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from cayu import CayuApp, EventType
from cayu.budgets import BudgetLimit, BudgetWindow, PriceBook, UsageMetrics, default_price_book, estimate_model_step_cost
from cayu.providers import GatewayPrices, GatewayProvider, RetryPolicy
from cayu.sessions import EventQuery

from configuration.aeo import monthly_budget
from domain.company import PROVIDERS


@dataclass(frozen=True, slots=True)
class Budget:
    # The most to spend in a calendar month. None: no limit.
    amount: Decimal | None
    prices: PriceBook

    def limits(self, *, searches: bool) -> tuple[BudgetLimit, ...]:
        """What a run may still spend. The month's spending is counted over the whole application.

        A provider decides itself how often to search for one answer. No price can be fixed for such an
        answer beforehand, so Cayu makes it only under a limit that allows that, and counts what it cost
        when it ends. Such a limit also passes over what has no price, so `covers` is asked before the
        first answer and `has_uncounted_cost` before each call."""

        if self.amount is None:
            return ()
        month = BudgetWindow.calendar(period="month")
        return (BudgetLimit.usd(self.amount, scope="app", window=month, pricing=self.prices, allow_unpriced=searches),)

    @property
    def retries(self) -> RetryPolicy | None:
        """How a run tries a failed call again. None: as Cayu does, up to five times.

        Any failed call may have cost something, except one that was refused for coming too soon (429). So with
        a budget only that one is tried again. If a 429 cuts off an answer that had begun, its question can
        be tried again too. After that `has_uncounted_cost` stops the asking."""

        if self.amount is None:
            return None
        return RetryPolicy(
            retry_on_status_codes=(429,), retry_on_rate_limit=False, retry_on_timeout=False,
            retry_on_connection_error=False, max_unknown_attempts=1,
        )  # fmt: skip

    def covers(self, provider: str, model: str) -> bool:
        """Whether what this model and its searches cost can be counted."""

        if self.amount is None:
            return True
        one_answer = UsageMetrics(
            provider_name=provider, model=model, input_tokens=1, output_tokens=1, total_tokens=2,
            hosted_tools={"web_search_calls": 1},
        )  # fmt: skip
        return estimate_model_step_cost(metrics=one_answer, pricing=self.prices, effective_on=datetime.now(UTC).date()).priced

    async def has_uncounted_cost(self, app: CayuApp) -> bool:
        """Whether a call of this month has no known cost, such as one that was cut off."""

        if self.amount is None:
            return False
        month = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        spent = (await app.get_sessions_cost(EventQuery(since=month), self.prices)).totals
        if spent.unpriced_model_steps or spent.missing_usage_model_steps or spent.unpriced_auxiliary_attempts:
            return True
        # A call that broke off never says what it used, so the costs above leave it out.
        used = (await app.session_store.read_usage_accounting(EventQuery(since=month))).summary.usage
        return bool(used.hosted_tools.web_search_outcome_unknown) or await _broke_off(app, month)


async def _broke_off(app: CayuApp, since: datetime) -> bool:
    """Whether a model call failed after part of its answer had arrived. One that was refused costs nothing."""

    arrived = (EventType.MODEL_TEXT_DELTA, EventType.MODEL_THINKING_DELTA, EventType.MODEL_HOSTED_TOOL_CALL)
    seen = 0
    while failed := await app.session_store.query_events(
        EventQuery(event_type=EventType.MODEL_ERROR, since=since, after_sequence=seen)
    ):
        for error in failed:
            step, attempt = (error.event.payload.get(name) for name in ("model_step_id", "model_attempt_id"))
            if step is None:
                continue
            parts = await app.session_store.query_events(
                EventQuery(session_id=error.event.session_id, model_step_id=step, event_types=arrived, limit=5000)
            )
            if any(part.event.payload.get("model_attempt_id") == attempt for part in parts):
                return True
        seen = failed[-1].sequence
    return False


async def build_budget(app: CayuApp) -> Budget:
    """The budget with today's prices: Cayu's own list, and Cayu Gateway's when the agent's model runs there."""

    amount, prices = monthly_budget(), default_price_book()
    # Cayu copies and compares the whole list many times for each call, so it gets the part this agent can use.
    prices = prices.model_copy(update={"prices": tuple(price for price in prices.prices if price.provider_name in PROVIDERS)})
    gateways = [app.get_provider(name) for name in app.list_providers()] if amount else []
    for provider in gateways:
        if isinstance(provider, GatewayProvider):
            prices = await GatewayPrices(provider).priced(prices)
    return Budget(amount, prices)
