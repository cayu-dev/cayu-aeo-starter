"""`run.py --cost`: what it measures, what it guesses, and that it never shows more than it knows."""

import asyncio
import re
import sys

import pytest

import configuration.aeo as settings
import run
from configuration.aeo import load_company
from helpers import COMPANY, answering, build
from operations.cost import explain_cost
from operations.workers import run_now


def _said(company, reply=None, then=None):
    """What the command says after one real pass, with `aeo.toml` changed to `then` after it."""

    app, _, assistants = build(reply=reply)

    async def exercise():
        async with app:
            await run_now(app)
            if then:
                company.write_text(then)
            return await explain_cost(app, load_company())

    return asyncio.run(exercise()), assistants


def _amount(said, line):
    return float(re.search(rf"{line}: ([\d.]+) dollars", said).group(1))


def _each(said):
    return float(re.search(r"([\d.]+) dollars on average for", said).group(1))


ONE_ASSISTANT = COMPANY.replace(COMPANY[COMPANY.index('[[assistants]]\nname = "Claude"') : COMPANY.index("[[sources]]")], "")


def test_a_measured_model_uses_its_cost_and_one_that_was_added_is_a_guess(company):
    company.write_text(ONE_ASSISTANT)
    said, _ = _said(company, answering(tokens=100_000), then=COMPANY)
    openai, claude = (line for line in said.splitlines() if line.startswith("- "))
    assert "OpenAI" in openai and "measured" in openai and "4 answers" in openai and "guess" not in openai
    assert "Claude" in claude and "a guess" in claude and "measured" not in claude
    # 2 questions, twice each, and Claude's light and heavy guess on top of what OpenAI really costs.
    light, heavy = (float(cost) for cost in re.findall(r"([\d.]+) dollars if", claude))
    low, high = (float(cost) for cost in re.search(r"A pass: ([\d.]+) dollars to ([\d.]+) dollars", said).groups())
    assert low == pytest.approx(4 * (_each(openai) + light), abs=0.02) and high == pytest.approx(4 * (_each(openai) + heavy), abs=0.02)


def test_a_model_without_a_price_leaves_the_total_unknown_after_a_real_pass_too(company):
    said, _ = _said(company, answering(tokens=100_000), then=COMPANY.replace("claude-opus-5-5", "claude-unheard-of"))
    assert "Cayu has no price for this model" in said and "isn't known" in said and "A pass:" not in said


def test_calls_the_budget_refused_do_not_make_an_answer_look_cheaper(company, monkeypatch):
    whole, _ = _said(company, answering(tokens=100_000))
    monkeypatch.setenv("AEO_MONTHLY_BUDGET_USD", "0.01")
    said, assistants = _said(company, answering(tokens=100_000))
    assert sum(len(each.requests) for each in assistants.values()) == 2  # One for each assistant, and then it is spent.
    # The call that went over it was paid for and gave no answer.
    assert said.count("1 call gave no whole answer") == 2 and said.count("No cost is known for 3 other calls") == 2
    assert _amount(said, "A pass") == pytest.approx(_amount(whole, "A pass"))
    assert "isn't enough for one question" in said


def test_a_paid_call_without_an_answer_is_said_and_is_in_the_price_of_a_pass(company):
    company.write_text(ONE_ASSISTANT)

    def reply(request):
        cut = "warranty" in request.messages[-1].content[0].text
        return answering(finish="length" if cut else "stop", tokens=300_000 if cut else 100_000)(request)

    said, _ = _said(company, reply)
    assert "for 2 answers." in said and "2 calls gave no whole answer and cost" in said
    cut_off = float(re.search(r"cost ([\d.]+) dollars in all", said).group(1))
    assert cut_off > 2 * _each(said)
    assert _amount(said, "A pass") == pytest.approx(2 * _each(said) + cut_off, abs=0.02)


def test_a_first_pass_that_failed_leaves_the_guesses_and_one_that_was_all_cut_off_does_not(company):
    def refuse(request):
        raise ConnectionError("The provider can't be reached.")

    failed, _ = _said(company, refuse)
    assert failed.count("a guess") == 2 and "measured" not in failed
    cut, _ = _said(company, answering(finish="length", tokens=100_000))
    assert cut.count("4 calls gave no whole answer") == 2 and "on average for" not in cut and _amount(cut, "A pass") > 0


def test_a_search_fee_alone_is_not_the_price_of_a_call(company):
    """The connection broke after the search, before the provider said how much was read and written."""

    breaks_off = answering(finish="broke")
    all_broke, _ = _said(company, breaks_off)
    assert all_broke.count("a guess") == 2 and "measured" not in all_broke
    # When some calls did end, the others are named and left out of the average.
    some, _ = _said(company, lambda request: (breaks_off if "warranty" in request.messages[-1].content[0].text else answering(tokens=100_000))(request))
    whole, _ = _said(company, answering(tokens=100_000))
    assert some.count("No cost is known for 2 other calls") == 2 and "gave no whole answer" not in some
    assert _each(some) == _each(whole) and _amount(some, "A pass") == _amount(whole, "A pass")


def test_made_up_passes_say_nothing_about_the_cost(company, monkeypatch):
    app, _, _ = build()

    async def exercise():
        async with app:
            await run_now(app)
            real = await explain_cost(app, load_company())
            monkeypatch.setattr(settings, "MADE_UP_ANSWERS", True)
            await run_now(app)
            after = await explain_cost(app, load_company())
            return real, after

    real, after = asyncio.run(exercise())
    # The example that came later is passed over, and the real pass before it still counts.
    assert real.count("measured") == after.count("measured") == 2
    assert "Nothing is spent now" in after and "Nothing is spent now" not in real


@pytest.mark.parametrize(
    ("budget", "schedule", "says"),
    [
        ("", "0 7 * * MON", "No monthly budget is set here"),
        ("100", "0 7 * * MON", "enough for about"),
        ("0.01", "0 7 * * MON", "isn't enough for one question"),
        ("100", "0 7 30 2 *", "SCHEDULE"),  # A day that never comes.
    ],
)
def test_it_answers_whatever_is_set(company, monkeypatch, tmp_path, capsys, budget, schedule, says):
    monkeypatch.setenv("AEO_MONTHLY_BUDGET_USD", budget)
    monkeypatch.setattr(settings, "SCHEDULE", schedule)
    _command(monkeypatch, tmp_path)
    out = capsys.readouterr()
    assert says in out.out + out.err


def _command(monkeypatch, tmp_path):
    monkeypatch.setattr("configuration.storage.LOCAL_DATABASE_PATH", tmp_path / "data" / "cayu.db")
    monkeypatch.delenv("CAYU_DATABASE_URL", raising=False)
    monkeypatch.setattr(sys, "argv", ["run.py", "--cost"])
    return asyncio.run(run.main())


def test_new_questions_are_priced_before_the_example_and_the_guidance_are_written(company, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(settings, "MADE_UP_ANSWERS", True)
    monkeypatch.setattr(settings, "GUIDANCE", tmp_path / "not-yet.md")
    assert _command(monkeypatch, tmp_path) == 0  # `aeo.toml` is Testco's here, and `sample/report.py` is not.
    assert "2 questions, asked 2 times of 2 assistants: 8 calls a pass" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("setting", "value", "says"),
    [("company", "", "aeo.toml"), ("schedule", "every day", "SCHEDULE or TIMEZONE"), ("budget", "lots", "AEO_MONTHLY_BUDGET_USD")],
)
def test_a_mistake_is_one_line_not_a_crash(company, monkeypatch, tmp_path, capsys, setting, value, says):
    if setting == "company":
        company.write_text(value)
    elif setting == "schedule":
        monkeypatch.setattr(settings, "SCHEDULE", value)
    else:
        monkeypatch.setenv("AEO_MONTHLY_BUDGET_USD", value)
    assert _command(monkeypatch, tmp_path) == 1
    assert says in capsys.readouterr().err
