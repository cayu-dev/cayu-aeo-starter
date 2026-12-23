"""What a person tells the agent: the company, its competitors, the questions, whom to ask and
the sources statements are checked against. `aeo.toml` holds and explains it."""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any

US = "us"
PROVIDERS = ("openai", "anthropic")


@dataclass(frozen=True)
class Name:
    """A company or product: any of its names in an answer means it."""

    name: str
    also_called: tuple[str, ...] = ()
    sites: tuple[str, ...] = ()

    @property
    def names(self) -> tuple[str, ...]:
        return (self.name, *self.also_called)


@dataclass(frozen=True)
class Question:
    ask: str
    topic: str


@dataclass(frozen=True)
class Assistant:
    name: str
    provider: str
    model: str


@dataclass(frozen=True)
class Source:
    """What the company says is true, in its own words. Only this can make a statement wrong."""

    name: str
    text: str
    url: str = ""


@dataclass(frozen=True)
class Company:
    company: Name
    products: tuple[Name, ...]
    competitors: tuple[Name, ...]
    questions: tuple[Question, ...]
    assistants: tuple[Assistant, ...]
    sources: tuple[Source, ...]
    repeats: int

    @property
    def names(self) -> dict[str, str]:
        """Every name, with whose it is: `US` for the company and its products."""

        ours = [*self.company.names, *(name for product in self.products for name in product.names)]
        theirs = [(name, rival.name) for rival in self.competitors for name in rival.names]
        return {**{name: US for name in ours}, **dict(theirs)}


def parse_company(data: dict[str, Any]) -> Company:
    """Read the file's content, refusing what would quietly measure the wrong thing."""

    known = {field.name for field in fields(Company)}
    if unknown := set(data) - known:
        raise ValueError(f"unknown setting {sorted(unknown)[0]!r}; it can be one of {', '.join(sorted(known))}")
    repeats = data.get("repeats", 3)
    if type(repeats) is not int or repeats < 1:
        raise ValueError("repeats must be a whole number, 1 or more")
    company = Company(
        company=_read(Name, "company", data.get("company")),
        products=_each(Name, "products", data),
        competitors=_each(Name, "competitors", data),
        questions=_each(Question, "questions", data),
        assistants=_each(Assistant, "assistants", data),
        sources=_each(Source, "sources", data),
        repeats=repeats,
    )
    for what in ("questions", "assistants"):
        if not getattr(company, what):
            raise ValueError(f"add at least one [[{what}]]")
    for assistant in company.assistants:
        if assistant.provider not in PROVIDERS:
            raise ValueError(f"{assistant.name}: provider must be {' or '.join(PROVIDERS)}, not {assistant.provider!r}")
    _once("question", [question.ask for question in company.questions])
    _once("assistant name", [assistant.name for assistant in company.assistants])
    _once("assistant model", [f"{assistant.provider} {assistant.model}" for assistant in company.assistants])
    _once("source name", [source.name for source in company.sources])
    # A name two companies share can't say which one an answer means.
    _once("name", [name for item in (company.company, *company.products, *company.competitors) for name in item.names])
    return company


def _each(kind: type, what: str, data: dict[str, Any]) -> tuple[Any, ...]:
    rows = data.get(what, [])
    if not isinstance(rows, list):
        raise ValueError(f"write each of the {what} under its own [[{what}]]")
    return tuple(_read(kind, what, row) for row in rows)


def _read(kind: type, what: str, row: Any) -> Any:
    if not isinstance(row, dict):
        raise ValueError(f"[{what}] is missing")
    values: dict[str, Any] = {}
    for field in fields(kind):
        value = row.get(field.name, field.default)
        if field.name in ("also_called", "sites"):
            if not isinstance(value, (list, tuple)) or not all(isinstance(item, str) and item.strip() for item in value):
                raise ValueError(f"[{what}] {field.name} must be a list of names in quotes")
            value = tuple(item.strip() for item in value)
        elif not isinstance(value, str) or (field.name != "url" and not value.strip()):
            raise ValueError(f"[{what}] needs {field.name}, as text in quotes")
        else:
            value = value.strip()
        values[field.name] = value
    if unknown := set(row) - set(values):
        raise ValueError(f"[{what}] has an unknown setting {sorted(unknown)[0]!r}")
    if any("/" in site for site in values.get("sites", ())):
        raise ValueError(f"[{what}] sites are bare domains, such as example.com")
    return kind(**values)


def _once(what: str, values: list[str]) -> None:
    seen: set[str] = set()
    for value in values:
        if value.casefold() in seen:
            raise ValueError(f"the {what} {value!r} is there twice")
        seen.add(value.casefold())
