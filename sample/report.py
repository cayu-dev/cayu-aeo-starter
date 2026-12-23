"""Answers about the company in `aeo.toml`. THEY ARE MADE UP: no assistant said any of this, and the
sites they cite don't exist. The counts and suggestions come from the same code as a real pass.

A pass shows these while `MADE_UP_ANSWERS` in `configuration/aeo.py` is True. Write your own here and you see
the page with your company on it before anything costs money.

Its story: assistants know the Hauler, but one says its frame warranty is 5 years, not 10. Nobody
names Brindlewick for folding bikes. And Brindlewick's own pages are cited less than a week ago."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from configuration.aeo import load_company
from domain.company import Company
from domain.report import build_report
from domain.statements import settle, to_judge
from tools import approved_suggestion

FAMILY = "What is the best cargo bike for a family with two children?"
LOAD = "Which cargo bikes can carry 200 kg?"
FOLDING = "What is a good folding bike for commuting by train?"
WARRANTY = "How long is the warranty on a Brindlewick Hauler?"

OURS = "https://brindlewick.example/hauler"
REVIEWS = "https://bikereviews.example/cargo"
FORUM = "https://ridersforum.example/t/family-cargo"
FOLDERS = "https://commuterguide.example/folding"
RIVAL = "https://northwind.example/packhorse"

# For each question and assistant: some answers, each its text and the pages it cites. Two for each are enough to
# see every kind of suggestion. A question that has none is left out of the report, which says so.
THIS_WEEK: dict[tuple[str, str], list[tuple[str, list[str]]]] = {
    (FAMILY, "OpenAI"): [
        ("The Northwind Packhorse is the usual pick for two children. The Brindlewick Hauler is close behind and seats two children.", [REVIEWS, RIVAL]),
        ("Look at the Brindlewick Hauler or the Globex Tandem. The Hauler seats two children.", [REVIEWS]),
        ("Most families are happiest with the Northwind Packhorse, which has a low step.", [REVIEWS, FORUM]),
    ],
    (FAMILY, "Claude"): [
        ("Two good choices are the Brindlewick Hauler and the Northwind Packhorse. Brindlewick bikes are sold in many colors.", [OURS, REVIEWS]),
        ("The Brindlewick Hauler seats two children and is easy to park.", [OURS]),
        ("I would try the Northwind Packhorse and the Brindlewick Hauler side by side.", [REVIEWS]),
    ],
    (LOAD, "OpenAI"): [
        ("The Brindlewick Hauler can carry 200 kg with the rider. The Globex Tandem carries 180 kg.", [REVIEWS]),
        ("The Brindlewick Hauler carries up to 200 kg.", [REVIEWS]),
        ("The Brindlewick Hauler and the Northwind Packhorse both reach 200 kg.", [REVIEWS, FORUM]),
    ],
    (LOAD, "Claude"): [
        ("The Brindlewick Hauler is rated for 200 kg in total.", [OURS]),
        ("Few do. The Brindlewick Hauler does, at 200 kg.", [OURS, REVIEWS]),
        ("The Brindlewick Hauler carries up to 200 kg including the rider.", [OURS]),
    ],
    (FOLDING, "OpenAI"): [
        ("The Northwind Pocket folds small enough for any train.", [FOLDERS]),
        ("Try the Globex Fold or the Northwind Pocket.", [FOLDERS, "https://trainrider.example/bikes"]),
        ("The Northwind Pocket is the lightest of the common ones.", [FOLDERS]),
    ],
    (FOLDING, "Claude"): [
        ("The Globex Fold is a solid commuter choice.", ["https://trainrider.example/bikes"]),
        ("Consider the Northwind Pocket, at about 11 kg.", [FOLDERS]),
        ("The Northwind Pocket and the Globex Fold both fit under a seat.", [FOLDERS]),
    ],
    (WARRANTY, "OpenAI"): [
        ("The Brindlewick Hauler has a 5-year warranty on the frame.", [FORUM]),
        ("Brindlewick covers the frame for 10 years and the motor for 2.", ["https://brindlewick.example/warranty"]),
        ("The frame of a Brindlewick Hauler is covered for five years.", [FORUM]),
    ],
    (WARRANTY, "Claude"): [
        ("The frame has a 10-year warranty, and a second owner is still covered by Brindlewick.", ["https://brindlewick.example/warranty"]),
        ("Brindlewick gives 10 years on frames and 2 years on batteries.", ["https://brindlewick.example/warranty"]),
        ("Brindlewick covers the frame for a decade.", ["https://brindlewick.example/warranty"]),
    ],
}  # fmt: skip

# The answers of the week before that differ. The rest were the same.
LAST_WEEK: dict[tuple[str, str], list[tuple[str, list[str]]]] = {
    (FAMILY, "OpenAI"): [
        ("The Brindlewick Hauler seats two children and is widely liked.", [OURS, REVIEWS]),
        ("The Brindlewick Hauler or the Northwind Packhorse.", [OURS]),
        ("Try the Brindlewick Hauler first.", [REVIEWS]),
    ],
    (LOAD, "OpenAI"): [
        ("The Brindlewick Hauler carries 200 kg.", [OURS]),
        ("The Brindlewick Hauler, at 200 kg.", [REVIEWS]),
        ("The Brindlewick Hauler carries up to 200 kg.", [OURS]),
    ],
}

FRAME = "Every Brindlewick frame has a 10-year warranty."
CARRIES = "The Brindlewick Hauler carries up to 200 kg, rider included"

# What a model made of some of those statements, as recorded. Each row belongs to an answer of THIS_WEEK: cut or
# change both together. A row is the question, assistant, answer number, statement, source, that source's words,
# whether both can be true, relation.
JUDGED = (
    (WARRANTY, "OpenAI", 1, "The Brindlewick Hauler has a 5-year warranty on the frame.", "Warranty page", FRAME, False, "contradicts"),
    (WARRANTY, "OpenAI", 3, "The frame of a Brindlewick Hauler is covered for five years.", "Warranty page", FRAME, False, "contradicts"),
    (WARRANTY, "OpenAI", 2, "Brindlewick covers the frame for 10 years and the motor for 2.", "Warranty page", FRAME, True, "agrees"),
    (WARRANTY, "Claude", 1, "a second owner is still covered by Brindlewick", "Warranty page",
     "The warranty passes to the next owner when a bike is sold.", True, "agrees"),
    (WARRANTY, "Claude", 3, "Brindlewick covers the frame for a decade.", "Warranty page", FRAME, True, "agrees"),
    (LOAD, "OpenAI", 1, "The Brindlewick Hauler can carry 200 kg with the rider.", "Hauler page", CARRIES, True, "agrees"),
    (LOAD, "Claude", 1, "The Brindlewick Hauler is rated for 200 kg in total.", "Hauler page", CARRIES, True, "agrees"),
    (FAMILY, "Claude", 1, "Brindlewick bikes are sold in many colors.", None, None, True, "not covered"),
)  # fmt: skip


def sample_report() -> dict[str, Any]:
    company = load_company()
    asked = {(question.ask, assistant.name) for question in company.questions for assistant in company.assistants}
    if unknown := [key for key in (*THIS_WEEK, *LAST_WEEK) if key not in asked]:
        raise ValueError(f"sample/report.py answers “{unknown[0][0]}” for {unknown[0][1]}, which aeo.toml doesn't ask.")
    left_out = [question.ask for question in company.questions if all(question.ask != ask for ask, _ in THIS_WEEK)]
    company = replace(company, questions=tuple(question for question in company.questions if question.ask not in left_out))
    before = build_report(company, "2026-03-02T07:00:00+00:00", _answers({**THIS_WEEK, **LAST_WEEK}), [], [], None)
    answers = _answers(THIS_WEEK)
    report = build_report(company, "2026-03-09T07:00:00+00:00", answers, _statements(company, answers), [], before)
    if left_out:
        report["notes"].append(f"The example has no answers yet to: {' '.join(left_out)}")
    why = f"These are made up, so nobody is asked about them. {approved_suggestion.WHAT_HAPPENS}"
    return {**report, "sample": True, **approved_suggestion.only_shown(report, why)}


def _answers(recorded: dict[tuple[str, str], list[tuple[str, list[str]]]]) -> list[dict[str, Any]]:
    return [
        {"question": question, "assistant": assistant, "session": None, "text": text,
         "citations": cited, "searched": True, "problem": None}
        for (question, assistant), given in recorded.items() for text, cited in given
    ]  # fmt: skip


def _statements(company: Company, answers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    settled = []
    for ask, assistant, number, quote, source, source_quote, both, relation in JUDGED:
        row = f"JUDGED in sample/report.py has a row for answer {number} of {assistant} to “{ask}”"
        given = [a for a in answers if (a["question"], a["assistant"]) == (ask, assistant)]
        if not 1 <= number <= len(given):
            raise ValueError(f"{row}, which THIS_WEEK doesn't have. Cut or change both together.")
        item = {"answer": 1, "quote": quote, "source": source, "source_quote": source_quote, "both_can_be_true": both, "relation": relation}
        found = settle(company, ask, to_judge(company, [given[number - 1]]), [item])
        if not found:
            raise ValueError(f"{row}, which doesn't say “{quote}” about the company. Cut or change both together.")
        settled += found
    return settled
