"""A pass from end to end: what is asked, counted, read, suggested and paid for."""

import asyncio
import json
import re

import pytest
from cayu.evals import ScriptedModelProvider, scripted_structured_output
from cayu.providers import ModelProviderError, ModelStreamEvent
from cayu.tasks import TaskQuery, TaskStatus, complete_managed_task
from cayu.tasks.types import task_create_for

import configuration.aeo as settings
from configuration.aeo import load_company
from helpers import COMPANY, Assistant, answering, build, real_model
from operations.passes import PASS, latest_report, new_pass, run_pass, why_it_failed
from operations.workers import ensure_schedule, run_now, run_worker
from tools import approved_suggestion


def test_a_pass_asks_counts_checks_and_suggests(company):
    app, model, assistants = build()

    async def exercise():
        async with app:
            first = await run_pass(app, load_company(), "one")
            return first, await run_pass(app, load_company(), "one")

    first, again = asyncio.run(exercise())
    assert [len(asked.requests) for asked in assistants.values()] == [4, 4]  # Nothing is asked twice.
    assert len(model.requests) == 1  # Only the question whose answers name us is read, once.
    assert first["assistants"][0] == {
        "name": "OpenAI", "model": "gpt-6.3-astra", "answered": 4, "cited_us": 0, "unprompted": 2, "mentioned": 0,
    }  # fmt: skip
    cell = first["cells"][0]
    assert cell["searched"] == 2 and cell["other_sites"] == [{"name": "reviews.example", "answers": 2}]
    assert {item["verdict"] for item in first["statements"]} == {"wrong"} and len(first["statements"]) == 4
    assert [s["kind"] for s in first["suggestions"]] == ["wrong", "missing"]  # The correction is also the page to cite.
    assert again["suggestions"] == first["suggestions"]
    assert not first["gaps"]


def test_the_assistant_gets_only_the_question_and_the_model_no_tools(company):
    app, model, assistants = build()

    async def exercise():
        async with app:
            await run_pass(app, load_company(), "one")

    asyncio.run(exercise())
    [message] = assistants["openai"].requests[0].messages
    assert message.content[0].text == "Which bike?" and not assistants["openai"].requests[0].tools
    assert approved_suggestion.TOOL.spec.name not in str(model.requests[0].tools)


def test_guidance_reaches_the_model_and_the_rules_come_after_it(company, monkeypatch, tmp_path):
    guidance = tmp_path / "guidance.md"
    guidance.write_text("Mind the battery above all.\n")
    monkeypatch.setattr(settings, "GUIDANCE", guidance)
    app, model, assistants = build()

    async def exercise():
        async with app:
            await run_pass(app, load_company(), "one")

    asyncio.run(exercise())
    told = str(model.requests[0])
    assert told.index("Mind the battery above all.") < told.index("These rules win over the guidance above")
    assert not any("battery" in str(request) for asked in assistants.values() for request in asked.requests)


@pytest.mark.parametrize("name", ["COMPANY", "GUIDANCE"])
def test_a_file_that_is_missing_or_empty_stops_the_start(company, monkeypatch, tmp_path, name):
    monkeypatch.setattr(settings, name, tmp_path / "gone.md")
    with pytest.raises(ValueError, match="gone.md is missing"):
        build()
    if name == "GUIDANCE":
        (tmp_path / "gone.md").write_text(" \n")
        with pytest.raises(ValueError, match="empty"):
            build()


def test_without_a_model_everything_is_counted_and_one_line_says_what_is_not_checked(company):
    app, _, _ = build(provider=None)

    async def exercise():
        async with app:
            return await run_pass(app, load_company(), "one")

    report = asyncio.run(exercise())
    assert report["gaps"] == ["No statement was checked: the agent has no model of its own, which reads them."]
    assert {cell["answered"] for cell in report["cells"]} == {2} and report["suggestions"]


def test_half_an_answer_and_a_missing_key_are_gaps_not_absences(company):
    app, model, _ = build(assistants=None)

    async def exercise():
        async with app:
            return await run_pass(app, load_company(), "one")

    report = asyncio.run(exercise())
    assert report["gaps"] == [
        "OpenAI didn't answer 4 of 4 times: there is no key for openai.",
        "Claude didn't answer 4 of 4 times: there is no key for anthropic.",
    ]
    assert not report["suggestions"] and not model.requests

    cut, _, _ = build(reply=answering(finish="length"))

    async def cut_off():
        async with cut:
            return await run_pass(cut, load_company(), "one")

    report = asyncio.run(cut_off())
    assert {cell["answered"] for cell in report["cells"]} == {0} and not report["suggestions"]
    assert "output token limit" in report["gaps"][0]


def test_asking_assistants_spends_the_monthly_budget(company, monkeypatch):
    monkeypatch.setenv("AEO_MONTHLY_BUDGET_USD", "0.01")
    # Each answer costs more than the whole budget: the first one spends it.
    app, model, assistants = build(reply=answering(tokens=100_000))

    async def exercise():
        async with app:
            return await run_pass(app, load_company(), "one")

    report = asyncio.run(exercise())
    # The two assistants are asked side by side, so each may have a question out when it is spent.
    assert sum(len(asked.requests) for asked in assistants.values()) <= 2
    assert not model.requests
    assert any("budget reached" in gap for gap in report["gaps"]), report["gaps"]
    assert not any("HostedTool" in gap for gap in report["gaps"])  # A budget doesn't forbid searching,
    assert "budget" not in report["approving"]  # nor approving.


def test_with_a_budget_a_model_without_a_price_is_not_asked(company, monkeypatch):
    monkeypatch.setenv("AEO_MONTHLY_BUDGET_USD", "50")
    company.write_text(COMPANY.replace("claude-opus-5-5", "claude-unheard-of"))
    app, _, assistants = build()

    async def exercise():
        async with app:
            return await run_pass(app, load_company(), "one")

    report = asyncio.run(exercise())
    assert len(assistants["openai"].requests) == 4 and not assistants["anthropic"].requests
    assert any("no price for claude-unheard-of" in gap for gap in report["gaps"])


@pytest.mark.parametrize(("name", "model"), [("openai", "gpt-6.3-astra"), ("anthropic", "claude-opus-5-5")])
def test_with_a_real_model_and_a_budget_people_are_still_asked(company, sent, monkeypatch, name, model):
    monkeypatch.setenv("CAYU_MODEL", model)
    monkeypatch.setenv("AEO_MONTHLY_BUDGET_USD", "100")

    app, _, _ = build(provider=real_model(name))

    async def exercise():
        async with app:
            return [await run_pass(app, load_company(), run) for run in ("one", "two")]

    for report in asyncio.run(exercise()):  # The second pass finds the first one's proposals waiting.
        assert not report["gaps"]
        assert [item["kind"] for item in report["suggestions"]] == ["wrong", "missing"]
        assert {item["proposal"]["status"] for item in report["suggestions"]} == {"pending_approval"}


def test_a_cost_nobody_can_count_stops_the_asking_when_there_is_a_budget(company, monkeypatch):
    monkeypatch.setenv("AEO_MONTHLY_BUDGET_USD", "100")

    def cut_off(request):
        search = {"tool_type": "web_search", "hosted_tool": "web_search", "call_id": "1", "status": "outcome_unknown"}
        usage = {"input_tokens": 1000, "output_tokens": 100}
        return [
            ModelStreamEvent.hosted_tool_call(search),
            ModelStreamEvent.completed({"finish_reason": "length", "usage": usage}),
        ]

    app, _, assistants = build(reply=cut_off)

    async def exercise():
        async with app:
            return await run_pass(app, load_company(), "one")

    report = asyncio.run(exercise())
    assert sum(len(asked.requests) for asked in assistants.values()) <= 2  # One for each assistant, at most.
    assert any("can't tell what an earlier call of this month cost" in gap for gap in report["gaps"])


class BreaksOff(Assistant):
    """A provider whose calls end in `error` after `parts` arrived."""

    def __init__(self, parts, error):
        super().__init__(events=[], name="openai")
        self.parts, self.error = parts, error

    async def stream(self, request):
        self.requests.append(request)
        for part in self.parts:
            yield part
        raise self.error


ONE_ASSISTANT = COMPANY.replace(COMPANY[COMPANY.index('[[assistants]]\nname = "Claude"') : COMPANY.index("[[sources]]")], "")
DROPPED = ConnectionError("The connection dropped.")
FAILED = ModelProviderError("api_error", provider="openai", status_code=500)  # Cayu tries this one again by itself.
SEARCH = {"tool_type": "web_search", "hosted_tool": "web_search", "call_id": "1"}


@pytest.mark.parametrize(
    ("parts", "error", "asked"),
    [
        ([ModelStreamEvent.hosted_tool_call({**SEARCH, "status": "outcome_unknown"})], DROPPED, 1),
        ([ModelStreamEvent.text_delta("Testco")], DROPPED, 1),
        ([ModelStreamEvent.text_delta("Testco")], FAILED, 1),
        ([], FAILED, 4),  # Once for each answer.
        ([], DROPPED, 4),  # Nothing arrived: a provider that can't be reached doesn't use up the month.
        ([], ConnectionError("Request timed out."), 4),
        ([], RuntimeError("rate limit"), 4),  # Without a 429, nobody knows that it was refused.
        ([], ModelProviderError("odd", provider="openai"), 4),
    ],
)
def test_an_answer_that_broke_off_stops_the_asking_when_there_is_a_budget(company, monkeypatch, parts, error, asked):
    monkeypatch.setenv("AEO_MONTHLY_BUDGET_USD", "100")
    company.write_text(ONE_ASSISTANT)
    assistant = BreaksOff(parts, error)
    app, _, _ = build(assistants={"openai": assistant})

    async def exercise():
        async with app:
            return await run_pass(app, load_company(), "one")

    report = asyncio.run(exercise())
    assert len(assistant.requests) == asked
    assert any("can't tell what an earlier call" in gap for gap in report["gaps"]) == (asked == 1)


@pytest.mark.parametrize("budget", ["", "100"])
def test_a_call_that_failed_is_tried_again_only_without_a_budget(company, monkeypatch, budget):
    monkeypatch.setenv("CAYU_MODEL", "gpt-6.3-astra")
    monkeypatch.setenv("AEO_MONTHLY_BUDGET_USD", budget)

    class FailsFirst(Assistant):
        """Fails its first question and its first check of statements, then answers."""

        async def stream(self, request):
            asking = bool(request.hosted_tools)
            if asking not in [bool(earlier.hosted_tools) for earlier in self.requests]:
                self.requests.append(request)
                raise FAILED
            async for event in super().stream(request):
                yield event

    model = real_model("openai", FailsFirst)
    app, _, _ = build(provider=model, assistants={"openai": model})

    async def exercise():
        async with app:
            return await run_pass(app, load_company(), "one")

    report = asyncio.run(exercise())
    asked = sum(bool(request.hosted_tools) for request in model.requests)
    # Four answers, and one check of the only question whose answers name the company.
    assert (asked, len(model.requests) - asked) == ((4, 1) if budget else (5, 2))
    assert bool(report["statements"]) != bool(budget)


REFUSED = ModelProviderError("rate_limit_error", provider="openai", status_code=429)


@pytest.mark.parametrize("budget", ["", "100"])
def test_a_call_refused_for_coming_too_soon_is_tried_again_with_a_budget_too(company, monkeypatch, budget):
    monkeypatch.setenv("CAYU_MODEL", "gpt-6.3-astra")
    monkeypatch.setenv("AEO_MONTHLY_BUDGET_USD", budget)
    company.write_text(ONE_ASSISTANT)

    class TooSoon(Assistant):
        refused = 0

        async def stream(self, request):
            if not self.refused:
                self.refused += 1
                raise REFUSED
            async for event in super().stream(request):
                yield event

    model = real_model("openai", TooSoon)
    app, _, _ = build(provider=model, assistants={"openai": model})

    async def exercise():
        async with app:
            return await run_pass(app, load_company(), "one")

    report = asyncio.run(exercise())
    assert model.refused == 1 and {cell["answered"] for cell in report["cells"]} == {2}
    assert report["statements"] and not report["gaps"]  # What was refused cost nothing, so the budget still counts.


def test_an_answer_cut_off_by_a_429_stops_the_asking_even_if_the_next_try_succeeds(company, monkeypatch):
    monkeypatch.setenv("AEO_MONTHLY_BUDGET_USD", "100")
    company.write_text(ONE_ASSISTANT)

    class CutOffOnce(Assistant):
        cut = 0

        async def stream(self, request):
            if not self.cut:
                self.cut += 1
                yield ModelStreamEvent.text_delta("Testco")
                raise REFUSED
            async for event in super().stream(request):
                yield event

    assistant = CutOffOnce(name="openai", response_factory=answering())
    app, _, _ = build(assistants={"openai": assistant})

    async def exercise():
        async with app:
            return await run_pass(app, load_company(), "one")

    report = asyncio.run(exercise())
    assert assistant.cut == len(assistant.requests) == 1  # The same question once more, and no other.
    assert any("can't tell what an earlier call" in gap for gap in report["gaps"])


def test_what_was_said_before_a_search_does_not_run_into_the_answer(company):
    company.write_text(ONE_ASSISTANT)

    def reply(request):
        search = {"tool_type": "web_search", "hosted_tool": "web_search", "call_id": "1", "status": "completed"}
        usage = {"input_tokens": 100, "output_tokens": 10}
        return [
            ModelStreamEvent.text_delta("I'll look for the bikes of Testco."),
            ModelStreamEvent.hosted_tool_call({**search, "action": {"type": "search", "query": "bikes"}}),
            ModelStreamEvent.text_delta("Based on the results, "),
            ModelStreamEvent.text_delta("it is good."),
            ModelStreamEvent.completed({"finish_reason": "stop", "usage": usage}),
        ]

    app, _, _ = build(reply=reply)

    async def exercise():
        async with app:
            return await run_pass(app, load_company(), "one")

    cell = asyncio.run(exercise())["cells"][0]
    assert cell["answers"][0]["text"] == "I'll look for the bikes of Testco.\nBased on the results, it is good."
    assert cell["mentioned"] == 2


def test_a_restarted_pass_keeps_the_answers_it_paid_for(company, monkeypatch):
    monkeypatch.setenv("CAYU_MODEL", "gpt-6.3-astra")
    monkeypatch.setenv("AEO_MONTHLY_BUDGET_USD", "100")
    model = real_model("openai")
    app, _, assistants = build(provider=model)
    calls = lambda: [len(each.requests) for each in (model, *assistants.values())]  # noqa: E731

    async def uncounted(self, app):
        return True

    async def exercise():
        async with app:
            whole = await run_pass(app, load_company(), "one")
            before = calls()
            # From here on no new call may be made.
            monkeypatch.setattr("policies.budgets.Budget.has_uncounted_cost", uncounted)
            again, other = [await run_pass(app, load_company(), run) for run in ("one", "two")]
            assert calls() == before
            return whole, again, other

    whole, again, other = asyncio.run(exercise())
    assert whole["statements"] and not whole["gaps"]
    assert (again["statements"], again["gaps"]) == (whole["statements"], [])
    assert [cell["answers"] for cell in again["cells"]] == [cell["answers"] for cell in whole["cells"]]
    assert other["gaps"] and not other["statements"]


def test_statements_are_not_checked_once_a_cost_is_unknown(company, monkeypatch):
    monkeypatch.setenv("AEO_MONTHLY_BUDGET_USD", "100")
    app, model, assistants = build()

    async def uncounted(self, app):  # The last answer's cost is the one nobody knows.
        return sum(len(each.requests) for each in assistants.values()) == 8

    monkeypatch.setattr("policies.budgets.Budget.has_uncounted_cost", uncounted)

    async def exercise():
        async with app:
            return await run_pass(app, load_company(), "one")

    report = asyncio.run(exercise())
    assert not model.requests and not report["statements"]
    assert any("weren't checked: Cayu can't tell" in gap for gap in report["gaps"])


def test_a_company_file_that_came_later_says_restart(company, monkeypatch):
    app, _, _ = build(assistants={})
    monkeypatch.setenv("OPENAI_API_KEY", "example")

    async def exercise():
        async with app:
            return await run_pass(app, load_company(), "one")

    gaps = asyncio.run(exercise())["gaps"]
    assert "Restart it" in gaps[0] and "no key for anthropic" in gaps[1]


def test_a_pass_waits_for_the_one_before_it():
    app, _, _ = build()
    said = []

    async def exercise():
        async with app:
            other = await app.create_task(new_pass())
            held = await app.task_store.claim_task("another-worker", TaskQuery(type=PASS), lease_seconds=60)
            asked = asyncio.create_task(run_now(app, waiting=lambda: said.append("waiting")))
            while not said:
                await asyncio.sleep(0.05)
            queued = [task.status for task in await app.task_store.list_tasks(TaskQuery(type=PASS)) if task.id != other.id]
            await complete_managed_task(app.task_store, held, "another-worker", {})
            return queued, await asked

    queued, made = asyncio.run(exercise())
    assert queued == [TaskStatus.PENDING] and made.status is TaskStatus.COMPLETED and said == ["waiting"]


def test_a_pass_whose_worker_died_is_made_by_the_next_worker(monkeypatch):
    app, _, _ = build()

    async def exercise():
        async with app:
            task = await app.create_task(new_pass())
            held = await app.task_store.claim_task("dead-worker", TaskQuery(type=PASS), lease_seconds=1)
            await app.task_store.mark_claimed_task_execution_started(
                task.id, "dead-worker", held.lease_expires_at, claim_generation=held.claim_generation
            )
            await asyncio.sleep(1.1)
            monkeypatch.setattr("operations.workers.worker_until_idle_requested", lambda: True)
            await run_worker(app, None)
            return await app.task_store.load_task(task.id)

    assert asyncio.run(exercise()).status is TaskStatus.COMPLETED


def test_an_operator_can_queue_a_pass(company):
    app, _, _ = build()
    [declared] = app.list_task_types()
    assert declared.name == PASS and declared.creation.concurrency_key == PASS


def test_made_up_answers_ask_nobody_and_put_nothing_up_for_approval(sent):
    app, model, assistants = build()

    async def exercise():
        async with app:
            task = await run_now(app)
            return task, await latest_report(app)

    task, report = asyncio.run(exercise())
    assert task.status is TaskStatus.COMPLETED and task.result == report
    assert report["sample"] and all(s["proposal"] is None and s["text"] for s in report["suggestions"])
    assert not model.requests and not any(asked.requests for asked in assistants.values())


def test_the_schedule_is_saved_once_and_moves_when_it_changes(monkeypatch):
    app, _, _ = build()

    async def exercise():
        async with app:
            await ensure_schedule(app)
            first = await app.task_store.load_task_series(PASS)
            await ensure_schedule(app)
            same = await app.task_store.load_task_series(PASS)
            monkeypatch.setattr("configuration.aeo.SCHEDULE", "0 9 * * *")
            await ensure_schedule(app)
            return first, same, await app.task_store.load_task_series(PASS)

    first, same, moved = asyncio.run(exercise())
    assert first.revision == same.revision < moved.revision
    assert moved.series.recurrence.cron == "0 9 * * *"


@pytest.mark.parametrize(
    ("name", "value"), [("AEO_MONTHLY_BUDGET_USD", "0"), ("AEO_MONTHLY_BUDGET_USD", "NaN"), ("AEO_GITHUB_REPOSITORY", "website")]
)
def test_a_setting_that_makes_no_sense_is_refused(company, monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError, match=name):
        build()


def test_an_answer_without_the_company_s_name_is_read_when_the_question_has_it(company):
    said = "Frames are covered for five years."

    def reply(request):
        warranty = "warranty" in request.messages[-1].content[0].text
        done = ModelStreamEvent.completed({"finish_reason": "stop", "usage": {"input_tokens": 100, "output_tokens": 10}})
        return [ModelStreamEvent.text_delta(said if warranty else "It depends."), done]

    def read(request):
        item = {"quote": said, "source": "Warranty page", "source_quote": "Frames have a 10-year warranty", "both_can_be_true": False, "relation": "contradicts"}
        answers = json.loads(request.messages[-1].content[0].text)["answers"]
        return scripted_structured_output({"statements": [{"answer": answer["number"], **item} for answer in answers]})

    app, _, _ = build(reply=reply, provider=ScriptedModelProvider(response_factory=read))

    async def exercise():
        async with app:
            return await run_pass(app, load_company(), "one")

    report = asyncio.run(exercise())
    assert len([item for item in report["statements"] if item["verdict"] == "wrong"]) == 4
    assert [item["kind"] for item in report["suggestions"]] == ["wrong", "missing"]  # Though no competitor was named.
    assert report["not_about_us"] == 4 and not report["gaps"]


def test_a_saved_report_of_another_shape_counts_as_none(company):
    app, _, _ = build()

    async def exercise():
        async with app:
            task = await run_now(app)
            assert await latest_report(app) == task.result
            for changed in ({"sites": 7}, {"cells": [{"question": "Which bike?"}]}, {"suggestions": None, "statements": [{}]}):
                old = await app.create_task(new_pass())
                held = await app.task_store.claim_task("w", TaskQuery(type=PASS), lease_seconds=60)
                await complete_managed_task(app.task_store, held, "w", {**task.result, **changed})
                assert await latest_report(app) is None, old
            return await run_pass(app, load_company(), "again")

    assert all(cell["before"] is None for cell in asyncio.run(exercise())["cells"])


def test_what_was_queued_on_made_up_answers_is_not_the_first_real_pass(company, monkeypatch):
    app, _, assistants = build()

    async def exercise():
        async with app:
            monkeypatch.setattr(settings, "MADE_UP_ANSWERS", True)
            asked = await app.create_task(new_pass())
            await ensure_schedule(app)
            before = (await app.task_store.load_task_series(PASS)).series
            monkeypatch.setattr(settings, "MADE_UP_ANSWERS", False)
            await ensure_schedule(app)
            after = (await app.task_store.load_task_series(PASS)).series
            monkeypatch.setattr("operations.workers.worker_until_idle_requested", lambda: True)
            await run_worker(app, None)
            return before, after, await app.task_store.load_task(asked.id)

    before, after, asked = asyncio.run(exercise())
    assert after.recurrence.start_at > before.recurrence.start_at  # So nothing is owed from before.
    assert asked.status is TaskStatus.FAILED and "Nobody was asked" in why_it_failed(asked)
    assert not any(each.requests for each in assistants.values())


def test_an_operator_s_pass_asks_real_assistants_only_when_it_says_so(company, monkeypatch):
    app, _, assistants = build()
    monkeypatch.setattr("operations.workers.worker_until_idle_requested", lambda: True)

    async def queued(input, made_up_then):
        monkeypatch.setattr(settings, "MADE_UP_ANSWERS", made_up_then)
        task = await app.create_task(task_create_for(app.list_task_types()[0], input))
        monkeypatch.setattr(settings, "MADE_UP_ANSWERS", False)
        await run_worker(app, None)
        return await app.task_store.load_task(task.id)

    async def exercise():
        async with app:
            refused = [await queued({}, True), await queued({}, False), await queued({"real_answers": False}, False)]
            assert not any(each.requests for each in assistants.values())
            return refused, await queued({"real_answers": True}, False)

    refused, made = asyncio.run(exercise())
    for task in refused:
        assert task.status is TaskStatus.FAILED and f"cayu task create {PASS} --input-file pass.json" in why_it_failed(task)
    assert made.status is TaskStatus.COMPLETED and assistants["openai"].requests
    # What the message says to run is what is accepted.
    [said] = re.findall(r"echo '(.*?)'", why_it_failed(refused[0]))
    assert json.loads(said) == {"real_answers": True}
