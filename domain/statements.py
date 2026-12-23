"""Which statements about the company are wrong. The model reads; this decides.

A statement is wrong only when a source the company configured contradicts it, and both are quoted
word for word. Everything the sources don't settle is "not checked"."""

from __future__ import annotations

import re
from typing import Any

from domain.company import US, Company
from domain.measure import LETTER, named, page, plain

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "statements": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "answer": {"type": "integer", "description": "The answer's number."},
                    "quote": {"type": "string", "description": "The statement, copied word for word from that answer."},
                    "source": {"type": ["string", "null"], "description": "The name of the source that speaks to it, if one does."},
                    "source_quote": {"type": ["string", "null"], "description": "That source's words, copied word for word."},
                    "both_can_be_true": {"type": "boolean", "description": "Whether the statement and the source can both be true."},
                    "relation": {"type": "string", "enum": ["contradicts", "agrees", "not covered"]},
                },
                "required": ["answer", "quote", "source", "source_quote", "both_can_be_true", "relation"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["statements"],
    "additionalProperties": False,
}


def to_judge(company: Company, answers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The answers that are about the company: they name it or a product, or the question does.
    "About a year." says something about the bike that was asked about, without its name."""

    return [
        answer
        for answer in answers
        if not answer["problem"] and (US in named(answer["question"], company.names) or US in named(answer["text"], company.names))
    ]


def request(company: Company, question: str, answers: list[dict[str, Any]]) -> dict[str, Any]:
    """What the model is given for one question."""

    return {
        "company": {"name": company.company.name, "also_called": company.company.also_called},
        "products": [{"name": item.name, "also_called": item.also_called} for item in company.products],
        "sources": [{"name": source.name, "text": source.text} for source in company.sources],
        "question": question,
        "answers": [{"number": number, "text": answer["text"]} for number, answer in enumerate(answers, 1)],
    }


def settle(company: Company, question: str, answers: list[dict[str, Any]], judged: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What the model said, held to the rule above. A statement that isn't in the answer is dropped."""

    sources = {source.name: source for source in company.sources}
    settled = []
    for item in judged:
        number, quote = item["answer"], item["quote"]
        if not 1 <= number <= len(answers) or not _quoted(quote, answers[number - 1]["text"]):
            continue
        source = sources.get(item["source"] or "")
        proven = source is not None and _quoted(item["source_quote"] or "", source.text)
        verdict = "not checked"
        if proven and item["relation"] == "contradicts" and not item["both_can_be_true"]:
            verdict = "wrong"
        elif proven and item["relation"] == "agrees":
            verdict = "agrees"
        evidence = {"source": None, "source_quote": None, "source_url": None}
        if source is not None and verdict != "not checked":
            evidence = {"source": source.name, "source_quote": item["source_quote"], "source_url": source.url}
        answer = answers[number - 1]
        # The pages the whole answer cites. Which of them the statement comes from, if any, nobody can tell.
        cited = list(dict.fromkeys(page(url) for url in answer["citations"]))
        said = {"verdict": verdict, "question": question, "assistant": answer["assistant"], "quote": quote, "cited": cited}
        settled.append({**said, **evidence})
    return settled


def _quoted(quote: str, text: str) -> bool:
    """Whether the text holds the quote in whole words and numbers: "5-year" isn't in "15-year" or "1.5-year"."""

    # A quote can begin or end inside a pair of underscores and hold only one. So it may also stand there with all of
    # them. None is ever ignored on one side alone: SAVE10 isn't SAVE_10.
    return any(_stands_in(plain(quote, emphasis=kept), plain(text, emphasis=kept)) for kept in (False, True))


def _stands_in(words: str, text: str) -> bool:
    if not words:
        return False
    before = rf"(?<!{LETTER})(?<!\d[.,])" if re.match(LETTER, words) else ""
    after = rf"(?!{LETTER})(?![.,]\d)" if re.search(rf"{LETTER}$", words) else ""
    return re.search(before + re.escape(words) + after, text) is not None
