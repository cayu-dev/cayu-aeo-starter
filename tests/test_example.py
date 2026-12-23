"""About the example alone: the company in `aeo.toml` and its answers in `sample/report.py`. Replace this
file with the example. No other test depends on it."""

import pytest

from sample import report as example
from sample.report import sample_report


def test_the_example_tells_its_story():
    report = sample_report()
    assert not report["gaps"]
    assert [s["title"] for s in report["suggestions"]] == [
        "Correct answers that contradict “Warranty page”",
        "Give assistants a page of yours to cite about cargo bikes",
        "Get Brindlewick Bikes into answers about folding bikes",
    ]
    assert {c["question"] for c in report["cells"] if c["changed"]} == {
        "What is the best cargo bike for a family with two children?", "Which cargo bikes can carry 200 kg?",
    }  # fmt: skip


def test_the_example_can_be_filled_in_question_by_question(monkeypatch):
    some = {key: answers[:2] for key, answers in example.THIS_WEEK.items() if key[0] in (example.WARRANTY, example.FOLDING)}
    monkeypatch.setattr(example, "THIS_WEEK", some)
    monkeypatch.setattr(example, "LAST_WEEK", {})
    monkeypatch.setattr(example, "JUDGED", example.JUDGED[:1])
    report = sample_report()
    assert {cell["question"] for cell in report["cells"]} == {example.WARRANTY, example.FOLDING}
    assert example.LOAD in report["notes"][-1] and [s["kind"] for s in report["suggestions"]] == ["wrong", "missing"]
    monkeypatch.setattr(example, "THIS_WEEK", {**some, ("Something else?", "OpenAI"): []})
    with pytest.raises(ValueError, match="Something else"):
        sample_report()


@pytest.mark.parametrize("cut", ["the question", "the last answer", "the words"])
def test_a_recorded_statement_without_its_answer_is_named(monkeypatch, cut):
    key = (example.WARRANTY, "OpenAI")
    answers = {
        "the question": {name: given for name, given in example.THIS_WEEK.items() if name[0] != example.WARRANTY},
        "the last answer": {**example.THIS_WEEK, key: example.THIS_WEEK[key][:2]},
        "the words": {**example.THIS_WEEK, key: [*example.THIS_WEEK[key][:2], ("Five years for Brindlewick.", [])]},
    }
    monkeypatch.setattr(example, "THIS_WEEK", answers[cut])
    number = 1 if cut == "the question" else 3
    with pytest.raises(ValueError, match=f"answer {number} of OpenAI to “How long is the warranty on a Brindlewick Hauler"):
        sample_report()
