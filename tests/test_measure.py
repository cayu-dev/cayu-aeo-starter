"""Counting: who is named, what is cited, what changed, and which statements are wrong."""

import pytest

from domain.company import US, parse_company
from domain.measure import belongs, named, page
from domain.report import build_report, summary
from domain.statements import settle, to_judge

NAMES = {"Testco": US, "Testco Hauler": US, "Northwind": "Northwind", "Testco Rentals": "Testco Rentals"}


def _data(**changes):
    return {
        "company": {"name": "Testco", "sites": ["testco.example"]},
        "competitors": [{"name": "Northwind", "sites": ["northwind.example"]}],
        "questions": [{"ask": "Which bike?", "topic": "bikes"}],
        "assistants": [{"name": "OpenAI", "provider": "openai", "model": "m"}],
        "sources": [{"name": "Warranty", "text": "Frames have a 10-year warranty."}],
        **changes,
    }


def _answer(text="", cited=(), problem=None, question="Which bike?", assistant="OpenAI"):
    return {"question": question, "assistant": assistant, "session": None, "text": text,
            "citations": list(cited), "searched": True, "problem": problem}  # fmt: skip


@pytest.mark.parametrize(
    ("text", "owners"),
    [
        ("Northwind first, then TESTCO’s Hauler.", ["Northwind", US]),
        ("**Testco**, then testco again", [US]),
        ("Testcoville and Northwindy", []),
        ("Testco Rentals only", ["Testco Rentals"]),  # A longer name isn't the shorter one inside it.
        ("See https://testco.example/testco or testco.example", []),
        ("[Testco](https://northwind.example)", [US]),
        ("Testcoは良い自転車です", [US]),
        ("Buy Testco.", [US]),
        ("Visit reviews.example/testco for details", []),
        ("Good for children and/or cargo: Testco", [US]),
        ("_Testco_, __Testco__ and **_Northwind_**", [US, "Northwind"]),
        ("Testco™ or Northwind℠", [US, "Northwind"]),
        ("Test\u00adco, then North\u200bwind", [US, "Northwind"]),
        ("test_testco_file and testco_bikes", []),
        ("_Buy Testco or Northwind_, or _see https://a.example/_testco_", [US, "Northwind"]),
        ("_Testco at https://a.example/b_ is fine", [US]),
        ("a __b _Testco_ c__", [US]),
        ("これは_Testco_です", [US]),
        ("_Testco alone, and\n\nNorthwind_ alone", []),
    ],
)
def test_names_are_found_in_the_order_they_appear(text, owners):
    assert named(text, NAMES) == owners


@pytest.mark.parametrize("hyphen", ["-", "\u2010", "\u2011", "\u2012", "\u2013"])
def test_a_name_with_a_hyphen_is_found_whichever_hyphen_is_used(hyphen):
    assert named(f"Try Test{hyphen}Co.", {"Test-Co": US}) == [US]
    assert named("Try Test-Co.", {f"Test{hyphen}Co": US}) == [US]


def test_an_underscore_or_the_letters_tm_in_a_name_belong_to_it():
    names = {"my_brand": US, "_start": "Start", "TM Works": "TM Works", "Acme™": "Acme"}
    assert named("Use my_brand, _my_brand_ or TM Works.", names) == [US, "TM Works"]
    assert named("my_brand_two, mybrand, my brand and Works", names) == []
    assert named("_start, then Acme or Acme™", names) == ["Start", "Acme"]
    assert named("Buy _start and _Acme_.", names) == ["Start", "Acme"]
    assert named("Start by comparing, or start_ and _start_", names) == []


def test_one_page_has_one_address_and_belongs_to_its_site():
    assert page("http://www.Testco.example/a/?utm_source=openai&x=1#top") == "https://testco.example/a?x=1"
    assert belongs("https://docs.testco.example/a", ("testco.example",))
    assert not belongs("https://nottestco.example/a", ("testco.example",))


def test_counts_say_what_they_are_out_of_and_unread_answers_count_for_nothing():
    answers = [
        _answer("Northwind, or Testco.", ["https://testco.example/a", "https://reviews.example/1"]),
        _answer("Northwind.", ["https://reviews.example/2", "https://reviews.example/3"]),
        _answer(problem="Too many requests."),
    ]
    report = build_report(parse_company(_data()), "2026-01-08T00:00:00", answers, [], [], None)
    [cell] = report["cells"]
    assert (cell["asked"], cell["answered"], cell["mentioned"], cell["positions"], cell["cited_us"]) == (3, 2, 1, [2], 1)
    assert cell["other_sites"] == [{"name": "reviews.example", "answers": 2}]
    assert not cell["changed"]  # There is nothing to compare with yet.
    assert report["gaps"] == ["OpenAI didn't answer 1 of 3 times: Too many requests."]


def test_a_products_own_site_is_the_companys():
    company = parse_company(_data(products=[{"name": "Hauler", "sites": ["hauler.example"]}]))
    [cell] = build_report(company, "2026-01-08", [_answer("Testco", ["https://hauler.example/x"])] * 2, [], [], None)["cells"]
    assert cell["cited_us"] == 2 and not cell["other_sites"]


def test_what_one_answer_cites_is_no_evidence_about_another():
    answers = [_answer("Testco."), _answer("Northwind.", ["https://reviews.example/northwind"])]
    assert build_report(parse_company(_data()), "2026-01-08", answers, [], [], None)["suggestions"] == []
    answers.append(_answer("Testco.", ["https://forum.example/testco"]))
    [suggestion] = build_report(parse_company(_data()), "2026-01-08", answers, [], [], None)["suggestions"]
    assert suggestion["sites"] == [{"name": "forum.example", "questions": 1}]


def test_a_change_is_shown_beside_the_counts_before_and_a_silent_pass_keeps_them():
    company = parse_company(_data())
    first = build_report(company, "2026-01-01T00:00:00", [_answer("Testco")] * 2, [], [], None)
    silent = build_report(company, "2026-01-08T00:00:00", [_answer(problem="down")], [], [], first)
    third = build_report(company, "2026-01-15T00:00:00", [_answer("Testco"), _answer("Northwind")], [], [], silent)
    assert not silent["cells"][0]["changed"]
    assert third["cells"][0]["changed"]
    assert third["cells"][0]["before"] == {"asked_at": "2026-01-01T00:00:00", "answered": 2, "mentioned": 2, "cited_us": 0}
    # Another model, or another company, is not the same thing measured twice.
    other = parse_company(_data(assistants=[{"name": "OpenAI", "provider": "openai", "model": "newer"}]))
    assert build_report(other, "2026-01-15T00:00:00", [_answer("Testco")], [], [], first)["cells"][0]["before"] is None
    assert build_report(company, "2026-01-15T00:00:00", [_answer("Testco")], [], [], {**first, "company": "Northwind"})["cells"][0]["before"] is None


def test_an_answer_that_only_repeats_the_name_in_the_question_is_not_counted_as_reach():
    asks = ["Which bike?", "Is Testco good?"]
    company = parse_company(_data(questions=[{"ask": ask, "topic": "bikes"} for ask in asks]))
    answers = [_answer("Northwind."), _answer("Testco is fine.", question=asks[1])]
    [assistant] = build_report(company, "2026-01-08", answers, [], [], None)["assistants"]
    assert (assistant["answered"], assistant["unprompted"], assistant["mentioned"]) == (2, 1, 0)


def test_what_is_wrong_is_suggested_first():
    company = parse_company(_data())
    wrong = {"verdict": "wrong", "question": "Which bike?", "assistant": "OpenAI", "quote": "5 years", "source": "Warranty",
             "source_quote": "Frames have a 10-year warranty.", "source_url": "", "cited": []}  # fmt: skip
    report = build_report(company, "2026-01-08", [_answer("Northwind.")] * 2, [wrong], [], None)
    assert [item["kind"] for item in report["suggestions"]] == ["wrong", "missing"]


def _judge(quote="It has a 5-year warranty", source="Warranty", source_quote="Frames have a 10-year warranty", **changes):
    return {"answer": 1, "quote": quote, "source": source, "source_quote": source_quote,
            "both_can_be_true": False, "relation": "contradicts", **changes}  # fmt: skip


@pytest.mark.parametrize(
    ("judged", "verdict"),
    [
        (_judge(), "wrong"),
        (_judge(source=None, source_quote=None), "not checked"),
        (_judge(source="Elsewhere"), "not checked"),
        (_judge(source_quote="Frames have a 9-year warranty"), "not checked"),
        (_judge(both_can_be_true=True), "not checked"),
        (_judge(relation="agrees"), "agrees"),
    ],
)
def test_a_statement_is_wrong_only_with_both_quotes_and_no_way_to_agree(judged, verdict):
    [item] = settle(parse_company(_data()), "Which bike?", [_answer("Testco: it has a 5-year\nwarranty.")], [judged])
    assert item["verdict"] == verdict
    assert bool(item["source_quote"]) == (verdict != "not checked")


@pytest.mark.parametrize(("quote", "source_quote"), [("5-year warranty", None), (None, "0-year warranty"), (None, "ames have a 10")])
def test_part_of_a_number_or_a_word_is_no_quote(quote, source_quote):
    judged = _judge(quote=quote or "15-year warranty", source_quote=source_quote or "10-year warranty")
    settled = settle(parse_company(_data()), "Which bike?", [_answer("Testco has a 15-year warranty.")], [judged])
    assert not [item for item in settled if item["verdict"] == "wrong"]


@pytest.mark.parametrize("said", ["a 5\u2011year warranty", "a _5-year_ warranty", "a 5\u2013year warranty", "a 5-year\u200b warranty", "_a 5-year warranty and more_"])
def test_a_quote_is_found_whatever_hyphen_or_mark_the_answer_has(said):
    [item] = settle(parse_company(_data()), "Which bike?", [_answer(f"Testco has {said}.")], [_judge(quote="a 5-year warranty")])
    assert item["verdict"] == "wrong"


@pytest.mark.parametrize("quote", ["_Testco has a 5-year warranty", "Testco has a 5-year warranty", "5-year warranty on frames_"])
def test_a_quote_that_holds_half_of_a_pair_of_marks_is_still_a_quote(quote):
    answer = _answer("_Testco has a 5-year warranty on frames_")
    assert settle(parse_company(_data()), "Which bike?", [answer], [_judge(quote=quote)])


@pytest.mark.parametrize("said, quote", [("SAVE_10", "SAVE10"), ("SAVE10", "SAVE_10"), ("_SAVE_10_", "SAVE10"), ("SAVE_10", "SAVE")])
def test_an_underscore_inside_a_word_counts_in_a_quote(said, quote):
    company = parse_company(_data())
    assert settle(company, "Which bike?", [_answer(f"Testco takes {said} now.")], [_judge(quote=f"Testco takes {quote}")]) == []
    assert settle(company, "Which bike?", [_answer(f"Testco takes {said} now.")], [_judge(quote=f"Testco takes {said}")])


def test_what_no_answer_says_is_dropped_and_only_answers_about_us_are_read():
    company = parse_company(_data())
    assert settle(company, "Which bike?", [_answer("Testco is fine.")], [_judge(), _judge(answer=7)]) == []
    assert to_judge(company, [_answer("Northwind"), _answer("Testco", problem="cut off")]) == []
    unnamed = _answer("About a year.", question="How long does Testco's frame last?")
    assert to_judge(company, [unnamed]) == [unnamed]


@pytest.mark.parametrize(
    ("change", "says"),
    [
        ({"repeats": 0}, "repeats"),
        ({"question": []}, "unknown setting 'question'"),
        ({"questions": []}, r"\[\[questions\]\]"),
        ({"competitors": [{"name": "testco"}]}, "twice"),
        ({"company": {"name": "Testco", "sites": ["https://testco.example"]}}, "bare domains"),
        ({"company": {"name": "Testco", "also_called": "A"}}, "list of names"),
        ({"assistants": [{"name": "G", "provider": "gemini", "model": "m"}]}, "provider"),
        ({"sources": [{"name": "Warranty"}]}, "needs text"),
    ],
)
def test_a_mistake_in_the_file_is_refused_by_name(change, says):
    with pytest.raises(ValueError, match=says):
        parse_company(_data(**change))


def test_the_summary_says_what_is_wrong_what_waits_and_what_is_not_known():
    company = parse_company(_data())
    [wrong] = settle(company, "Which bike?", [_answer("Testco has a 5-year warranty.")], [_judge(quote="Testco has a 5-year warranty")])
    answers = [_answer("Northwind.")] * 2 + [_answer(problem="down.")]
    report = build_report(company, "2026-01-08T07:00:00", answers, [wrong], [], None)
    waiting, declined = [{**item, "proposal": {"status": status}} for item, status in zip(report["suggestions"], ("pending_approval", "denied"))]
    text = summary({**report, "sample": False, "suggestions": [waiting, declined], "approving": ""})
    assert "names you in 0 of 2 answers" in text and "Testco has a 5-year warranty”. You say “Frames have a 10-year" in text
    assert f"{waiting['title']} (waits for approval)" in text and declined["title"] not in text
    assert "Not known: OpenAI didn't answer 1 of 3 times: down." in text
    # What to do is above the lists that can be long, because a message may be cut.
    assert text.index(waiting["title"]) < text.index("Not known:") < text.index("Wrong:")
