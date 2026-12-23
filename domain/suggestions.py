"""What to do about it: one suggestion for each cause, never one for each answer, page or site.

There are three causes, and each has a natural home in the configuration: a topic the company is
missing from, a topic where it is named but its pages aren't cited, and a source that answers
contradict. So there can never be more than two suggestions a topic and one a source, however many
answers and sites a pass brings. Everything about the same cause is inside its suggestion."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from typing import Any

from domain.company import Company, Source
from domain.measure import rival_of

# One answer can always be the odd one out, so what is absent must be absent more than once.
AGREEING_ANSWERS = 2


def suggest(company: Company, cells: list[dict[str, Any]], statements: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every suggestion: what assistants have wrong first, then the one that touches most questions."""

    found = []
    for source in company.sources:
        wrong = [item for item in statements if item["verdict"] == "wrong" and item["source"] == source.name]
        if wrong:
            found.append(_correct(company, source, wrong))
    corrected = {item["ask"] for each in found for item in each["questions"]}
    for topic in dict.fromkeys(question.topic for question in company.questions):
        enough = [cell for cell in cells if cell["topic"] == topic and cell["answered"] >= AGREEING_ANSWERS]
        missing = [cell for cell in enough if not cell["mentioned"] and not cell["names_us"]]
        uncited = [cell for cell in enough if (cell["mentioned"] or cell["names_us"]) and not cell["own_pages"] and cell["cited_instead"]]
        if missing:
            found.append(_appear(company, topic, missing))
        # A page that corrects what is wrong is the page to cite: one thing to do, not two.
        if not {cell["question"] for cell in uncited} <= corrected:
            found.append(_be_cited(company, topic, uncited))
    return sorted(found, key=lambda item: (item["kind"] != "wrong", -len(item["questions"])))


def _suggestion(company: Company, cause: tuple[str, ...], **content: Any) -> dict[str, Any]:
    # Named after its cause, not its evidence: an answer to it holds while the counts move.
    key = hashlib.sha256("\n".join((company.company.name, *cause)).encode()).hexdigest()[:24]
    return {"id": key, "kind": cause[0], "statements": [], "sites": [], **content}


def _correct(company: Company, source: Source, wrong: list[dict[str, Any]]) -> dict[str, Any]:
    counts: dict[str, set[str]] = defaultdict(set)
    pages: dict[str, set[str]] = defaultdict(set)
    for item in wrong:
        counts[item["question"]].add(item["assistant"])
        for address in item["cited"]:
            pages[address].add(item["question"])
    first = "Say it plainly on that page." if source.url else "Publish it first: no page of yours says it yet, so no assistant can know it."
    look = " Then look at the pages cited in these answers. If one of them has it wrong, ask its owner to correct it." if pages else ""
    return _suggestion(
        company,
        # A source that says something new is a new matter.
        ("wrong", source.name, source.text),
        title=f"Correct answers that contradict “{source.name}”",
        why=f"Assistants say things that your source “{source.name}” contradicts.",
        do=first + look,
        questions=[{"ask": ask, "detail": ", ".join(sorted(names))} for ask, names in counts.items()],
        statements=wrong,
        sites=_ranked(pages),
    )


def _appear(company: Company, topic: str, cells: list[dict[str, Any]]) -> dict[str, Any]:
    named = any(cell["competitors"] for cell in cells)
    others = "They do name competitors." if named else "They name none of your listed competitors either. Read the answers for others."
    return _suggestion(
        company,
        ("missing", topic),
        title=f"Get {company.company.name} into answers about {topic}",
        why=f"Assistants never name {company.company.name} here. {others}",
        do="Publish a page that answers these questions directly, and see which of the sites below could list you. One may belong to a competitor you haven't listed.",
        questions=_questions(cells, lambda cell: f"named in 0 of {cell['answered']}"),
        sites=_sites(cells, "other_sites", company),
    )


def _be_cited(company: Company, topic: str, cells: list[dict[str, Any]]) -> dict[str, Any]:
    return _suggestion(
        company,
        ("uncited", topic),
        title=f"Give assistants a page of yours to cite about {topic}",
        why=f"Assistants talk about {company.company.name} here but take what they say from other sites.",
        do="Publish, or make easier to read, a page of your own that answers these questions.",
        questions=_questions(cells, lambda cell: f"your pages cited in 0 of {cell['answered']}"),
        sites=_sites(cells, "cited_instead", company),
    )


def _questions(cells: list[dict[str, Any]], detail: Any) -> list[dict[str, str]]:
    asked: dict[str, list[str]] = defaultdict(list)
    for cell in cells:
        asked[cell["question"]].append(f"{cell['assistant']}: {detail(cell)}")
    return [{"ask": ask, "detail": "; ".join(details)} for ask, details in asked.items()]


def _sites(cells: list[dict[str, Any]], which: str, company: Company) -> list[dict[str, Any]]:
    """The sites these answers cite, by how many of the questions each is cited in. A competitor's
    own site is no place to be listed."""

    asked: dict[str, set[str]] = defaultdict(set)
    for cell in cells:
        for item in cell[which]:
            if not rival_of(company, item["name"]):
                asked[item["name"]].add(cell["question"])
    return _ranked(asked)


def _ranked(asked: dict[str, set[str]]) -> list[dict[str, Any]]:
    ranked = sorted(asked.items(), key=lambda item: (-len(item[1]), item[0]))
    return [{"name": name, "questions": len(questions)} for name, questions in ranked]


def suggestion_text(suggestion: dict[str, Any], asked_at: str) -> str:
    """What the approver sees and what is sent, word for word."""

    parts = [suggestion["why"], f"**Do**\n{suggestion['do']}"]
    parts.append("**Questions it would affect**\n" + "\n".join(f"- {q['ask']} ({q['detail']})" for q in suggestion["questions"]))
    for item in suggestion["statements"]:
        source = f"{item['source']} {item['source_url'] or '(on no page of yours yet)'}"
        parts.append(
            f"**{item['assistant']} said**\n{_quote(item['quote'])}\n\n**You say**, {source}\n{_quote(item['source_quote'])}"
        )
    if suggestion["sites"]:
        sites = "\n".join(f"- `{site['name']}`: in {site['questions']} of {_plural(len(suggestion['questions']), 'question')}" for site in suggestion["sites"])
        parts.append(f"**Cited in these answers**\n{sites}")
    parts.append(f"From answers asked for on {asked_at[:10]} through the providers' APIs. Answers vary from one time to the next.")
    return "\n\n".join(parts) + "\n"


def _quote(text: str) -> str:
    return "\n".join(f"> {line}" for line in text.splitlines())


def _plural(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"
