# Add another kind of finding

Use it when the report should notice something it doesn't: a competitor that is always named first, one
site behind most answers, an old product name that is still used.

**Ask:** what they would do about it. A finding nobody acts on is noise. Then ask how often it has to happen before it
counts, given that answers vary.

## Decide who finds it

- **It can be counted** from names, order and cited pages: write it in Python. No model is involved.
- **It needs reading:** the model may point at the words, and code decides what they amount to. Follow
  `domain/statements.py`: the model quotes, `settle` checks the quote is really in the answer, and code gives
  the verdict. Never take a figure, a verdict or a suggestion's wording from the model.

## Steps, for one that is counted

The example: a topic where a competitor is named before you in every answer.

1. **Count.** `measure` in `domain/measure.py` makes one dictionary for each question and assistant. `positions`,
   `competitors` and `other_sites` are there already. Add a field only if you need another count.
2. **Suggest.** In `suggest` in `domain/suggestions.py`, inside the loop over topics:

   ```python
           behind = [cell for cell in enough if cell["mentioned"] == cell["answered"] and min(cell["positions"]) > 1]
           if behind:
               found.append(_lead(company, topic, behind))
   ```

   and beside `_appear`:

   ```python
   def _lead(company: Company, topic: str, cells: list[dict[str, Any]]) -> dict[str, Any]:
       return _suggestion(
           company,
           ("behind", topic),
           title=f"Say what sets {company.company.name} apart about {topic}",
           why=f"Assistants name {company.company.name} here, but always after a competitor.",
           do="Say on your own page who your product is the better choice for, and why.",
           questions=_questions(cells, lambda cell: f"named after a competitor in {cell['answered']} of {cell['answered']}"),
       )
   ```

   The cause, `("behind", topic)`, comes from `aeo.toml`. Never build it from an answer, a page or a site: every
   pass would then make new suggestions for the same thing, and a declined one would come back.
3. **Show.** A suggestion shows on the page, in the Inbox and in what is sent without more work. For a count
   that isn't a suggestion, add it to `cell` and `Facts` in `web/src/agent/answers.tsx` and build the web app.
4. **Example.** Change an answer in `sample/report.py` so that the finding occurs.

## Test it

In `tests/test_suggestions.py`, build a report with `build_report` as `_flood` does. Check that it is found, that it
isn't found when one answer differs, and that many answers still make one suggestion. For this example:

```python
def test_always_named_after_a_competitor_is_one_suggestion_a_topic():
    company, _ = _flood()

    def kinds(*texts):
        answers = [{"question": q.ask, "assistant": a.name, "session": None, "text": text, "citations": [], "searched": True, "problem": None}
                   for q in company.questions for a in company.assistants for text in texts]  # fmt: skip
        return [item["kind"] for item in build_report(company, "2026-01-01T00:00:00", answers, [], [], None)["suggestions"]]

    assert kinds("Northwind, then Testco.", "Northwind or Testco.") == ["behind"] * TOPICS
    assert kinds("Northwind, then Testco.", "Testco or Northwind.") == []
```

`test_a_flood_of_findings_is_still_one_suggestion_a_cause` counts the causes: say there how many there can be now. If
the model reads something new, add cases to `evals/agent.py`, true ones that are worded oddly included.

## Check with the real one

Read the first real findings beside the answers they came from. If half of them lead to nothing, take it out again.
