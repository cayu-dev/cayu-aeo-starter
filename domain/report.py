"""One pass's report: what the web page shows and the next pass compares itself with."""

from __future__ import annotations

from collections import Counter
from typing import Any

from domain.company import Company
from domain.measure import last_counts, measure, rival_of
from domain.statements import to_judge
from domain.suggestions import AGREEING_ANSWERS, suggest


def build_report(
    company: Company,
    asked_at: str,
    answers: list[dict[str, Any]],
    statements: list[dict[str, Any]],
    unchecked: list[str],
    previous: dict[str, Any] | None,
) -> dict[str, Any]:
    """`unchecked` says why statements, or some of them, weren't checked."""

    # Another company's report is nothing to compare with.
    before = last_counts(previous if previous and previous["company"] == company.company.name else None)
    cells = []
    for question in company.questions:
        for assistant in company.assistants:
            given = [a for a in answers if (a["question"], a["assistant"]) == (question.ask, assistant.name)]
            earlier = before.get((question.ask, f"{assistant.provider}/{assistant.model}"))
            cells.append(measure(company, question, assistant, given, earlier))
    notes = []
    if company.repeats < AGREEING_ANSWERS:
        notes.append("Each question is asked once, and one answer can be chance: nothing is suggested from what is missing. Set repeats to 2 or more.")
    if unpublished := [source.name for source in company.sources if not source.url]:
        notes.append(f"No page of yours says this yet, so no assistant can know it from you: {', '.join(unpublished)}.")
    return {
        "company": company.company.name,
        "asked_at": asked_at,
        "repeats": company.repeats,
        "assistants": [_assistant(assistant, cells) for assistant in company.assistants],
        "cells": cells,
        "sites": _sites(company, cells),
        "statements": statements,
        # Answers that aren't about the company, so nothing in them was checked.
        "not_about_us": sum(cell["answered"] for cell in cells) - len(to_judge(company, answers)),
        "suggestions": suggest(company, cells, statements),
        "gaps": _gaps(cells) + unchecked,
        "notes": notes,
    }


def _assistant(assistant: Any, cells: list[dict[str, Any]]) -> dict[str, Any]:
    own = [cell for cell in cells if cell["assistant"] == assistant.name]
    totals = {key: sum(cell[key] for cell in own) for key in ("answered", "cited_us")}
    # Being named counts only where the question didn't name the company first.
    neutral = {key: sum(cell[count] for cell in own if not cell["names_us"]) for key, count in (("unprompted", "answered"), ("mentioned", "mentioned"))}
    return {"name": assistant.name, "model": assistant.model, **totals, **neutral}


def _sites(company: Company, cells: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The sites cited in answers to questions that don't name the company, for deciding where to get listed."""

    counts: Counter[str] = Counter()
    for cell in cells:
        if not cell["names_us"]:
            counts.update({site["name"]: site["answers"] for site in cell["other_sites"]})
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [{"name": name, "answers": count, "competitor": rival_of(company, name)} for name, count in ranked]


def _gaps(cells: list[dict[str, Any]]) -> list[str]:
    """What wasn't answered, one line for each assistant and reason."""

    reasons: dict[tuple[str, str], int] = {}
    asked: Counter[str] = Counter()
    for cell in cells:
        asked[cell["assistant"]] += cell["asked"]
        for answer in cell["answers"]:
            if answer["problem"]:
                key = (cell["assistant"], answer["problem"])
                reasons[key] = reasons.get(key, 0) + 1
    return [f"{name} didn't answer {count} of {asked[name]} times: {problem}" for (name, problem), count in reasons.items()]


def summary(report: dict[str, Any]) -> str:
    """The report in plain text, for the terminal or a message. Code writes it, so it needs no model."""

    made_up = " (an example written by hand)" if report["sample"] else ""
    lines = [f"What AI assistants say about {report['company']}{made_up}, {report['asked_at'][:10]}", ""]
    # What to do comes first: the lists below it can be long, and a message may be cut.
    lines.append("What to improve, though some things are not known (see below):" if report["gaps"] else "What to improve:")
    open_ones = [item for item in report["suggestions"] if (item["proposal"] or {}).get("status") != "denied"]
    for item in open_ones:
        status = (item["proposal"] or {}).get("status")
        lines.append(f"- {item['title']}" + (f" ({STANDS.get(status, 'not decided')})" if status else ""))
    if not open_ones:
        lines.append("Nothing in what is known. The rest is under “Not known”." if report["gaps"] else "Nothing new.")
    lines += [report["approving"], ""]
    lines += [f"Not known: {gap}" for gap in report["gaps"]]
    for item in report["assistants"]:
        if item["answered"]:
            named = f"names you in {item['mentioned']} of {item['unprompted']} answers to questions that don't name you"
            lines.append(f"{item['name']}: {named}, cites your pages in {item['cited_us']} of {item['answered']}")
    for item in report["statements"]:
        if item["verdict"] == "wrong":
            lines.append(f"Wrong: {item['assistant']} said “{item['quote']}”. You say “{item['source_quote']}”")
    return "\n".join([*lines, *report["notes"]])


STANDS = {"pending_approval": "waits for approval", "unsettled": "approved", "completed": "approved"}


def readable(saved: Any, today: Any) -> bool:
    """Whether a saved report has every part that today's code writes, each of the same kind. One that was
    saved before the code was changed may not. It then counts as none."""

    if saved is None or today is None:
        return True
    if isinstance(today, dict):
        return isinstance(saved, dict) and all(key in saved and readable(saved[key], part) for key, part in today.items())
    if isinstance(today, list):
        return isinstance(saved, list) and (not today or all(readable(item, today[0]) for item in saved))
    return type(saved) is type(today)
