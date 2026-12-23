"""One suggestion for each cause, however much a pass finds."""

from domain.company import parse_company
from domain.report import build_report, summary
from domain.suggestions import suggestion_text

TOPICS, QUESTIONS, SITES = 3, 10, 40


def _flood(sites=SITES, repeats=2):
    company = parse_company(
        {
            "repeats": repeats,
            "company": {"name": "Testco", "sites": ["testco.example"]},
            "competitors": [{"name": "Northwind", "sites": ["northwind.example"]}],
            "questions": [{"ask": f"Question {t} {q}?", "topic": f"topic {t}"} for t in range(TOPICS) for q in range(QUESTIONS)],
            "assistants": [{"name": "OpenAI", "provider": "openai", "model": "m"}, {"name": "Claude", "provider": "anthropic", "model": "m"}],
            "sources": [{"name": "Warranty", "text": "Ten years."}, {"name": "Price", "text": "900 dollars."}],
        }
    )
    answers, statements = [], []
    for number, question in enumerate(company.questions):
        for assistant in company.assistants:
            # One assistant never names us; the other does, and gets us wrong in all but one question of a topic.
            text = "Northwind." if assistant.name == "OpenAI" else "Testco lasts one year and costs 100 dollars."
            cited = [f"https://site{number}-{s}.example/a" for s in range(sites)] + ["https://everywhere.example", "https://northwind.example/x"]
            answers += [{"question": question.ask, "assistant": assistant.name, "session": None, "text": text,
                         "citations": cited, "searched": True, "problem": None}] * repeats  # fmt: skip
        for source in company.sources if number % QUESTIONS else ():
            statements.append({"verdict": "wrong", "question": question.ask, "assistant": "Claude", "quote": "Testco lasts one year",
                               "source": source.name, "source_quote": source.text, "source_url": "", "cited": [f"https://wrong.example/{number}"]})  # fmt: skip
    return company, build_report(company, "2026-01-01T00:00:00", answers, statements, [], None)


def test_a_flood_of_findings_is_still_one_suggestion_a_cause():
    company, report = _flood()
    suggestions = report["suggestions"]
    assert len(suggestions) == 2 * TOPICS + len(company.sources)
    assert len({s["id"] for s in suggestions}) == len(suggestions)
    missing = next(s for s in suggestions if s["kind"] == "missing")
    assert len(missing["questions"]) == QUESTIONS and missing["questions"][0]["detail"] == "OpenAI: named in 0 of 2"
    assert "They do name competitors" in missing["why"]
    # Nothing is left out: every site is inside, the most useful first, and no competitor's own.
    assert missing["sites"][0] == {"name": "everywhere.example", "questions": QUESTIONS}
    assert len(missing["sites"]) == QUESTIONS * SITES + 1


def test_new_evidence_for_the_same_cause_is_the_same_suggestion():
    assert {s["id"] for s in _flood(sites=1)[1]["suggestions"]} == {s["id"] for s in _flood(sites=2)[1]["suggestions"]}


def test_nothing_is_suggested_from_one_answer_that_doesnt_name_us():
    _, report = _flood(repeats=1)
    assert {s["kind"] for s in report["suggestions"]} == {"wrong"}
    assert "asked once" in report["notes"][0]


def test_what_is_sent_shows_both_quotes_side_by_side():
    suggestion = next(s for s in _flood()[1]["suggestions"] if s["kind"] == "wrong")
    body = suggestion_text(suggestion, "2026-01-01T00:00:00")
    assert "**Claude said**\n> Testco lasts one year\n\n**You say**, Warranty (on no page of yours yet)\n> Ten years." in body
    assert "Publish it first" in body and "- `https://wrong.example/1`: in 1 of 27 questions" in body and "ask its owner" in body


def _one_question(text, ask="Which bike?", cited=(), wrong=False):
    company = parse_company(
        {
            "repeats": 2,
            "company": {"name": "Testco"},
            "questions": [{"ask": ask, "topic": "bikes"}],
            "assistants": [{"name": "OpenAI", "provider": "openai", "model": "m"}],
            "sources": [{"name": "Price", "text": "900 dollars.", "url": "https://testco.example/price"}],
        }
    )
    answer = {"question": ask, "assistant": "OpenAI", "session": None, "text": text, "citations": list(cited), "searched": True, "problem": None}
    said = {"verdict": "wrong", "question": ask, "assistant": "OpenAI", "quote": text, "source": "Price", "source_quote": "900 dollars.",
            "source_url": "https://testco.example/price", "cited": []}  # fmt: skip
    return build_report(company, "2026-01-01T00:00:00", [answer] * 2, [said] if wrong else [], [], None)


def test_being_absent_is_found_without_a_listed_competitor():
    [missing] = _one_question("Get an Initech.", cited=["https://initech.example/"])["suggestions"]
    assert missing["kind"] == "missing" and "none of your listed competitors" in missing["why"]
    # An answer about us that leaves out the name isn't an answer that leaves us out.
    assert not _one_question("About 100 dollars.", ask="What does Testco cost?")["suggestions"]


def test_a_correction_is_also_the_page_to_cite():
    cited = ["https://forum.example/a"]
    assert [s["kind"] for s in _one_question("Testco costs 100 dollars.", cited=cited)["suggestions"]] == ["uncited"]
    assert [s["kind"] for s in _one_question("Testco costs 100 dollars.", cited=cited, wrong=True)["suggestions"]] == ["wrong"]


def test_what_is_not_known_never_reads_as_nothing_found():
    report = {**_one_question("Testco is fine."), "sample": False, "approving": ""}
    assert "Nothing new." in summary(report)
    unknown = summary({**report, "gaps": ["OpenAI didn't answer."]})
    assert "Nothing new." not in unknown and "some things are not known" in unknown and "Not known: OpenAI" in unknown
