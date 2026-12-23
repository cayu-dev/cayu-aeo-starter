# Change what a person approves

Today a person approves every suggestion. Use this to add another action that waits for a yes, or to let some
suggestions through without one.

**Ask:** who decides, how soon they look, and what happens if a wrong one goes out. For letting some through: how
many have they approved unchanged so far? Wait until there are some.

## Add an action a person approves

`tools/approved_suggestion.py` is the example to copy. An action has five places:

1. **The tool,** a file in `tools/`. Give it an `input_schema` with everything that will be written, and an
   `execution_profile_identity` with a name of its own. `ToolEffect.IDEMPOTENT` is only for a tool that finds what
   an earlier try wrote; otherwise use `ToolEffect.EXTERNAL`.
2. **`agents/registration.py`:** add it to `proposal_tools`, never to `tools`: the model must not be able to call it. Add
   its name to the names given to `build_tool_policy`, which makes every call wait.
3. **`policies/review.py`:** add its name and the arguments to show to `shown`. All of them that matter: people
   approve what they see.
4. **`operations/approvals.py`:** propose it with `app.propose_tool_call`, with a `session_id` made from the cause,
   as `propose` does. That is what keeps it from being asked twice.
5. **Tests:** nothing happens before the approval, it happens once after, a declined one isn't asked again, and the
   person sees the exact text. `tests/test_approvals.py` shows how.

## Let some through without asking

Choose by what code knows, such as the kind of suggestion. Never choose by what a model or an assistant said, or
an answer could approve itself.

1. In `configuration/aeo.py`:

   ```python
   # Kinds of suggestion that are sent without a person's approval: "wrong", "missing" or "uncited".
   SENT_WITHOUT_ASKING = ("missing",)
   ```

2. In `operations/approvals.py`, add:

   ```python
   async def send_now(app: CayuApp, suggestion: dict[str, Any], asked_at: str) -> dict[str, Any]:
       """Send it unasked, unless someone was asked before: their answer stands."""

       session_id = f"suggestion-{suggestion['id']}"
       if await app.read_tool_call_proposal(session_id) is not None:
           return await propose(app, suggestion, asked_at)
       try:
           sent = await approved_suggestion.TOOL().run(None, approved_suggestion.arguments(suggestion, asked_at))
           if sent.is_error:
               raise RuntimeError(sent.content)
       except Exception as error:  # Whatever the reason, the pass goes on and shows it.
           return {"session_id": session_id, "status": "failed", "reason": str(error), "url": None}
       return {"session_id": session_id, "status": "completed", "reason": "Sent without asking.", "url": sent.structured["url"]}
   ```

3. In `_put_up` (`operations/passes.py`), choose between the two. Import `send_now` and `SENT_WITHOUT_ASKING`:

   ```python
       put = lambda item: send_now if item["kind"] in SENT_WITHOUT_ASKING else propose  # noqa: E731
   ```

   and call `await put(item)(app, item, report["asked_at"])` instead of `propose(...)`.

**What you give up.** The issue holds assistants' words that nobody has read. `plain_text` keeps them from
mentioning anyone, but they can still be false or rude. In a public repository everyone sees them. Nobody can
decline a suggestion of that kind for good either: closing the issue is the answer, and the hidden marker
keeps it from being opened again. There are at most two suggestions a topic and one a source, so it can't flood.

## Test it without an account

In `tests/test_approvals.py`:

```python
def test_only_the_chosen_kind_is_sent_without_asking(company, sent, monkeypatch):
    monkeypatch.setattr("operations.passes.SENT_WITHOUT_ASKING", ("missing",))
    app, _, _ = build()

    async def exercise():
        async with app:
            return await run_pass(app, load_company(), "one")

    report = asyncio.run(exercise())
    stands = {item["kind"]: item["proposal"]["status"] for item in report["suggestions"]}
    assert stands == {"wrong": "pending_approval", "missing": "completed"} and len(sent) == 1
```

The older tests expect every suggestion to wait. Give them that: in the `sent` fixture of `tests/conftest.py`, set
`operations.passes.SENT_WITHOUT_ASKING` to `()` with `monkeypatch.setattr`.

## Check with the real one

Try it in a private test repository. Make two passes and see that there is one issue.
