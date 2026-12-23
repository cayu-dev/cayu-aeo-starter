# Ask another assistant

Use it when customers ask an assistant that isn't in `aeo.toml`. This agent asks AI assistants that answer
people's questions. Coding agents don't belong here.

**Ask:** which one, and how they know customers use it. Do they have, or will they make, an API key for it? Every
assistant adds `questions x repeats` answers to each pass, so agree that cost first.

## Another model of OpenAI or Anthropic

Add an `[[assistants]]` entry to `aeo.toml`, and made-up answers for its name to `sample/report.py`. No code
changes. With a monthly budget, the model needs a price Cayu knows. `Budget.covers` in `policies/budgets.py`
checks that; `uv run cayu guide references#cost-control` says how to add one.

## Any other assistant

Cayu can switch on the web search of OpenAI and Anthropic only. Call any other assistant's API yourself. Read its
current documentation first: it needs an API that searches the web and says which pages it cites. Without a
search you measure what the model remembers, not what a customer sees.

The steps use the made-up provider `example`. Replace the name, the address, the request and what `_read` takes
from the answer.

1. In `domain/company.py`, add `"example"` to `PROVIDERS`.
2. In `configuration/settings.py` add `configured_example_api_key`, like the function for OpenAI's key, and in
   `configuration/providers.py` add it to `keys` in `has_key`. In `assistant_providers` there, add
   `and name != "example"` to the condition, because Cayu doesn't make its calls. Add the key's name to
   `.env.example`.
3. Add `integrations/example_assistant.py`:

   ```python
   """Asks the example assistant through its own API. Cayu doesn't see these calls."""

   from __future__ import annotations

   import hashlib
   from typing import Any

   import httpx
   from cayu import CayuApp
   from cayu.tasks import task_steps

   from configuration.settings import configured_example_api_key
   from domain.company import Assistant, Question
   from domain.measure import site
   from policies.budgets import Budget

   ADDRESS = "https://api.assistant.example/answers"


   async def ask_example(
       app: CayuApp, run: str, question: Question, assistant: Assistant, number: int, budget: Budget,
       transport: httpx.AsyncBaseTransport | None = None,
   ) -> dict[str, Any]:
       """The same dictionary as `ask` in `integrations/assistants.py`."""

       answer: dict[str, Any] = {
           "question": question.ask, "assistant": assistant.name, "session": None,
           "text": "", "citations": [], "searched": False, "problem": None,
       }
       key = configured_example_api_key()
       if not key:
           return {**answer, "problem": f"there is no key for {assistant.provider}."}
       if budget.amount is not None:
           return {**answer, "problem": "what it costs can't be counted, so it isn't asked while there is a monthly budget."}

       async def send() -> dict[str, Any]:
           async with httpx.AsyncClient(transport=transport, timeout=300) as client:
               sent = await client.post(
                   ADDRESS, headers={"authorization": f"Bearer {key}"}, json={"model": assistant.model, "question": question.ask}
               )
               sent.raise_for_status()
               return _read(sent.json())

       # A hash, because a step's name can't be as long as a question.
       what = hashlib.sha256(f"{question.ask}\n{assistant.provider}\n{assistant.model}\n{number}".encode()).hexdigest()[:24]
       try:
           # Saved, so a pass that restarts doesn't pay for this answer again.
           return {**answer, **await task_steps(app.task_step_store, f"ask-{run}").run(what, send)}
       except (httpx.HTTPError, KeyError, ValueError) as error:
           return {**answer, "problem": f"its API failed ({type(error).__name__})."}


   def _read(body: Any) -> dict[str, Any]:
       """What the rest of the agent counts on. Anything else is an error here, before it is saved."""

       form = {"finished": bool, "text": str, "pages": list}
       if not isinstance(body, dict) or not all(isinstance(body[name], kind) for name, kind in form.items()):
           raise ValueError("The answer has another form.")
       if not all(isinstance(url, str) and site(url) for url in body["pages"]):  # `site` refuses a broken address itself.
           raise ValueError("A cited page has no web address.")
       problem = None if body["finished"] and body["text"].strip() else "The answer isn't whole."
       return {"text": body["text"], "citations": body["pages"], "searched": bool(body["pages"]), "problem": problem}
   ```

   Keep the checks in `_read` when you change it: an answer that nothing can count would fail the whole pass, and a saved
   one would fail it again each time.

4. In `operations/passes.py`, import `ask_example`, and in `_ask_all` call
   `(ask_example if assistant.provider == "example" else ask)(...)` with the same arguments.
5. In `register_assistants` (`integrations/assistants.py`) nothing changes: it skips a provider Cayu doesn't have.
6. In `aeo.toml` add the `[[assistants]]` entry, and to `sample/report.py` made-up answers for its name.

**The monthly budget.** Cayu can't count a call it doesn't make, so the code above doesn't ask this assistant while a
budget is set. Don't take that check out alone. To count the calls, reserve and settle each with
`BudgetCharges` (the same guide). That records the cost, but this agent's limit is given to each model call and
not to the app, so also compare the month's cost with `budget.amount` before you send. `has_uncounted_cost`
in `policies/budgets.py` shows how to read it.

## Test it without an account

Give `ask_example` an `httpx.MockTransport` that answers as the real API does. In `tests/test_agent.py`:

```python
def test_the_example_assistant_is_asked_once_and_never_beside_a_budget(monkeypatch, tmp_path):
    monkeypatch.setenv("EXAMPLE_API_KEY", "not-a-key")
    calls = []

    def reply(request):
        calls.append(request)
        return httpx.Response(200, json={"finished": True, "text": "Testco.", "pages": ["https://testco.example/a"]})

    # Steps are kept in the database, which the in-memory stores of the other tests don't have.
    monkeypatch.setattr("configuration.storage.LOCAL_DATABASE_PATH", tmp_path / "cayu.db")
    monkeypatch.delenv("CAYU_DATABASE_URL", raising=False)
    app, _, _ = build(session_store=None, task_store=None)
    question, assistant = Question("Which bike?", "bikes"), Assistant_("Example", "example", "example-1")
    asking = lambda amount: ask_example(  # noqa: E731
        app, "one", question, assistant, 1, Budget(amount, default_price_book()), httpx.MockTransport(reply)
    )

    async def exercise():
        async with app:
            return [await asking(None), await asking(None), await asking(Decimal(50))]

    first, again, refused = asyncio.run(exercise())
    assert first == again and first["citations"] == ["https://testco.example/a"] and len(calls) == 1
    assert "monthly budget" in refused["problem"] and not refused["text"]
```

```python
@pytest.mark.parametrize(
    "body",
    [
        [],
        {"finished": True, "text": None, "pages": []},
        {"finished": "false", "text": "Testco is", "pages": []},
        {"finished": True, "text": "Testco.", "pages": None},
        {"finished": True, "text": "Testco.", "pages": [{"url": "https://testco.example/a"}]},
        {"finished": True, "text": "Testco.", "pages": ["https://[broken"]},
        {"finished": True, "text": "Testco.", "pages": ["no address"]},
    ],
)
def test_an_answer_of_another_form_is_a_gap_and_is_not_saved(monkeypatch, tmp_path, body):
    monkeypatch.setenv("EXAMPLE_API_KEY", "not-a-key")
    monkeypatch.setattr("configuration.storage.LOCAL_DATABASE_PATH", tmp_path / "cayu.db")
    monkeypatch.delenv("CAYU_DATABASE_URL", raising=False)
    app, _, _ = build(session_store=None, task_store=None)
    question = Question("Which bike? " * 100, "bikes")  # Longer than a step's name can be.
    replies = [body, {"finished": True, "text": "Testco.", "pages": []}]
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=replies.pop(0)))

    async def exercise():
        async with app:
            assistant, budget = Assistant_("Example", "example", "example-1"), Budget(None, default_price_book())
            return [await ask_example(app, "one", question, assistant, 1, budget, transport) for _ in range(2)]

    broken, again = asyncio.run(exercise())
    assert "its API failed (ValueError)" in broken["problem"] and not broken["text"]
    assert again["text"] == "Testco." and again["problem"] is None
```

They need `import httpx`, `from decimal import Decimal`, `from cayu.budgets import default_price_book`,
`from domain.company import Assistant as Assistant_, Question` (the tests have an `Assistant` of their own),
`from integrations.example_assistant import ask_example` and `from policies.budgets import Budget`.

## Check with the real one

With the person's yes, ask one question once. Compare its answer and cited pages with what `_read` returns, and with
what the assistant's own app says. Look at what the call cost.
