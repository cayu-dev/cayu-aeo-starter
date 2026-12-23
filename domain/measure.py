"""What can be counted in the answers: who is named, in which order, and which pages are cited."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from domain.company import US, Assistant, Company, Question

# Web addresses, with or without the "https://" in front.
_URL = re.compile(r"(?:https?://|(?:[\w-]+\.)+[a-z]{2,}/)[^\s)\]>\"]*", re.IGNORECASE)
# A letter or digit beside a name makes it another word ("Northwindy" isn't Northwind). Chinese,
# Japanese, Korean and Thai write words without spaces, so their letters don't.
LETTER = r"[^\W\u0e00-\u0e7f\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]"
# A run of underscores, or the end of a paragraph, which Markdown's emphasis can't cross.
_UNDERSCORES = re.compile(r"_+|\n\s*\n")


def plain(text: str, *, emphasis: bool = False) -> str:
    """Text as it is compared: one kind of letter case, space, hyphen and quote mark, no Markdown marks.
    With `emphasis`, the underscores that make up such marks stay."""

    # Trademark signs and characters nobody sees are no part of a word. They go first: NFKC would make the letters "TM" of ™.
    text = text.translate(str.maketrans("", "", "™℠\u00ad\u200b\u2060\ufeff"))
    marks = str.maketrans("‘’“”\u2010\u2011\u2012\u2013", "''\"\"----", "*`")
    text = unicodedata.normalize("NFKC", text).translate(marks)
    return " ".join((text if emphasis else _without_emphasis(text)).split()).casefold()


def _without_emphasis(text: str) -> str:
    """Without the underscores that stand in pairs around words: `_Testco_`, `__two words__`. Any other one belongs
    to its word, as in `my_brand` or `_start`."""

    opened: dict[str, re.Match[str]] = {}
    marks: set[int] = set()
    for run in _UNDERSCORES.finditer(text):
        before, after = text[max(run.start() - 1, 0) : run.start()], text[run.end() : run.end() + 1]
        if "_" not in run.group():
            opened.clear()
        elif before.strip() and not re.match(LETTER, after) and (first := opened.pop(run.group(), None)):
            marks |= {*range(*first.span()), *range(*run.span())}
        elif after.strip() and not re.match(LETTER, before):
            opened[run.group()] = run
    return "".join(letter for place, letter in enumerate(text) if place not in marks) if marks else text


def named(text: str, names: dict[str, str]) -> list[str]:
    """Whose names the text holds, in the order they first appear. A longer name wins over a
    shorter one inside it, and a name inside a web address doesn't count."""

    owners = {plain(name): owner for name, owner in names.items()}
    longest = sorted(owners, key=len, reverse=True)
    pattern = rf"(?<!{LETTER})(?:{'|'.join(map(re.escape, longest))})(?!{LETTER})(?!\.{LETTER})"
    found = re.finditer(pattern, _URL.sub(" ", plain(text)))
    return list(dict.fromkeys(owners[match.group()] for match in found))


def page(url: str) -> str:
    """One address for one page: without tracking tags, fragment, `www.` or a last slash."""

    parts = urlsplit(url)
    query = [(key, value) for key, value in parse_qsl(parts.query) if not key.lower().startswith("utm_")]
    return urlunsplit(("https", site(url), parts.path.rstrip("/"), urlencode(query), ""))


def site(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


def belongs(url: str, sites: tuple[str, ...]) -> bool:
    """Whether an address is on one of the sites or below it (docs.example.com is example.com's)."""

    host = site(url)
    return any(host == own or host.endswith(f".{own}") for own in (item.lower().removeprefix("www.") for item in sites))


def rival_of(company: Company, host: str) -> str | None:
    """The competitor whose own site it is. That is no place to be listed."""

    return next((rival.name for rival in company.competitors if belongs(f"https://{host}", rival.sites)), None)


def measure(
    company: Company, question: Question, assistant: Assistant, answers: list[dict[str, Any]], before: dict[str, Any] | None
) -> dict[str, Any]:
    """One question to one assistant: every count, with how many answers it is out of."""

    names = company.names
    names_us = US in named(question.ask, names)
    own_sites = tuple(address for name in (company.company, *company.products) for address in name.sites)
    read = [answer for answer in answers if not answer["problem"]]
    positions: list[int] = []
    rivals: Counter[str] = Counter()
    ours: Counter[str] = Counter()
    others: Counter[str] = Counter()
    instead: Counter[str] = Counter()
    cited_us = 0
    for answer in read:
        order = named(answer["text"], names)
        if US in order:
            positions.append(order.index(US) + 1)
        rivals.update(owner for owner in order if owner != US)
        pages = {page(citation) for citation in answer["citations"]}
        own = {address for address in pages if belongs(address, own_sites)}
        cited_us += bool(own)
        ours.update(own)
        elsewhere = {site(address) for address in pages - own}
        others.update(elsewhere)
        if (names_us or US in order) and not own:
            instead.update(elsewhere)
    return {
        "question": question.ask,
        "topic": question.topic,
        "assistant": assistant.name,
        "model": f"{assistant.provider}/{assistant.model}",
        # Whether the question names the company itself: then an answer that does says nothing about its reach.
        "names_us": names_us,
        "asked": len(answers),
        "answered": len(read),
        "mentioned": len(positions),
        "positions": positions,
        "cited_us": cited_us,
        "searched": sum(bool(answer["searched"]) for answer in read),
        "competitors": _counted(rivals),
        "own_pages": _counted(ours),
        "other_sites": _counted(others),
        # The sites cited by the answers that are about the company and cite none of its pages.
        "cited_instead": _counted(instead),
        "before": before,
        "changed": bool(before and read) and _shares(before) != (len(positions) / len(read), cited_us / len(read)),
        "answers": answers,
    }


def _shares(counts: dict[str, Any]) -> tuple[float, float]:
    return counts["mentioned"] / counts["answered"], counts["cited_us"] / counts["answered"]


def _counted(counter: Counter[str]) -> list[dict[str, Any]]:
    return [{"name": name, "answers": count} for name, count in sorted(counter.items(), key=lambda item: (-item[1], item[0]))]


def last_counts(previous: dict[str, Any] | None) -> dict[tuple[str, str], dict[str, Any]]:
    """The newest counts for each question and model. The same words asked of the same model can
    be compared; anything else starts afresh. A cell nobody answered hands on the counts before it."""

    counts = {}
    for cell in (previous or {}).get("cells", []):
        kept = (
            {"asked_at": previous["asked_at"], **{key: cell[key] for key in ("answered", "mentioned", "cited_us")}}
            if cell["answered"]
            else cell["before"]
        )
        if kept:
            counts[cell["question"], cell["model"]] = kept
    return counts
