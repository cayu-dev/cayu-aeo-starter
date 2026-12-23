# Post each report to Slack

Use it when people should hear about a new report without opening the page.

**Ask:** which channel, by its ID (`C...`, at the bottom of the channel's details), and who will create the Slack app.
Posting needs their yes.

Tell them when the first post comes: at the next `SCHEDULE`, not when they connect Slack. Only scheduled passes post.
A pass by **Ask now** or `run.py` is only on the page, so that is how to look at a real report first.

## Steps

1. In `configuration/aeo.py`, beside `SCHEDULE`:

   ```python
   # Where each report is announced, by the channel's ID, and the page's address for its link.
   SLACK_CHANNEL = "C0000000000"
   PAGE_URL = "http://127.0.0.1:8000"
   ```

2. Add `integrations/slack.py`:

   ```python
   """Announces a scheduled report in Slack, once however often its pass restarts."""

   from __future__ import annotations

   from typing import Any

   from cayu.connectors.slack import (
       MAX_SINGLE_MESSAGE_CHARACTERS,
       SlackClient,
       SlackDeadlineReached,
       SlackError,
       SlackLookupIncomplete,
       connections_from_environment,
       post_once,
   )
   from cayu.tasks import Task

   from configuration.aeo import PAGE_URL, SLACK_CHANNEL
   from domain.report import summary


   def message(report: dict[str, Any], missed: list[str]) -> str:
       # What may be cut off comes last.
       late = f"Not posted before: the reports of {', '.join(missed)}. What they suggested and still holds is below.\n" if missed else ""
       text = late + summary(report)
       # An assistant's words are in it. Escaped, they can't mention anyone.
       text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
       link = f"\n<{PAGE_URL}|Read the report>"
       room = MAX_SINGLE_MESSAGE_CHARACTERS - len(link)
       return (text if len(text) <= room else text[: room - 2] + " …") + link


   async def post_report(task: Task, report: dict[str, Any], missed: list[str]) -> str | None:
       """Post it, and return why it couldn't be, if so: the report is kept either way."""

       connections = connections_from_environment()
       if connections is None:
           return "This report wasn't posted to Slack, which isn't connected."
       try:
           await post_once(
               SlackClient(connections), SLACK_CHANNEL, message(report, missed),
               key=f"aeo:report:{task.id}", since=task.created_at, unfurl_links=False,
           )  # fmt: skip
       except (SlackError, SlackLookupIncomplete, SlackDeadlineReached, LookupError) as error:
           return f"This report may not have been posted to Slack: {error}"
       return None
   ```

   `post_once` looks for the message before it posts, so a pass that restarts doesn't post twice. The text needs
   no model. It says what waits for approval, so a suggestion that nobody has picked up is seen.

3. In `operations/passes.py`, import `post_report` and, in `handle_pass`, after `report = await run_pass(...)`
   and inside the same `else`, so that the example is never posted:

   ```python
           missed = (await latest_report(app) or {}).get("not_in_slack", [])
           if occurrence:  # A pass that someone asked for by hand is only on the page.
               problem = await post_report(task, report, missed)
               missed = [*missed, report["asked_at"][:10]] if problem else []
               report["notes"] += [problem] if problem else []
           report["not_in_slack"] = missed
   ```

   A post that fails shows on the page. The next one says which report is missing, for people who read only the channel.

4. In `app.py`, beside `approved_suggestion.connect(app)`, so that Cayu Cloud offers the connection:

   ```python
           app.require_connection("slack", description="Announces each report")
   ```

5. Add `SLACK_BOT_TOKEN=` to `.env.example`. The person puts the token in `.env`.

## Test it without an account

`FakeSlack` takes the place of Slack. In `tests/test_agent.py`:

```python
def test_a_scheduled_report_is_posted_once_and_a_missed_one_is_named(company, monkeypatch):
    slack = FakeSlack()
    slack.add_channel("aeo", id=SLACK_CHANNEL)
    monkeypatch.setattr("integrations.slack.connections_from_environment", lambda: slack)
    app, _, _ = build()

    async def exercise():
        async with app:
            await run_now(app)
            assert not slack.posts  # Asked for by hand.
            monkeypatch.setattr("operations.passes.task_occurrence", lambda task: (PASS, task.created_at))
            first = await run_now(app)
            await post_report(first, first.result, [])  # As a restarted pass would.
            assert len(slack.posts) == 1
            slack.fail("chat.postMessage", error="channel_not_found")
            failed = await run_now(app)
            assert any("may not have been posted" in note for note in failed.result["notes"])
            await run_now(app)

    asyncio.run(exercise())
    assert len(slack.posts) == 2 and not slack.unanswered
    assert "Not posted before" not in str(slack.posts[0]) and "Not posted before" in str(slack.posts[1])


def test_a_post_that_is_cut_keeps_what_was_missed_and_what_waits():
    wrong = {"verdict": "wrong", "assistant": "OpenAI", "quote": "Testco gives a 5-year warranty.", "source_quote": "10 years."}
    waits = {"title": "Correct the warranty", "proposal": {"status": "pending_approval"}}
    report = {"company": "Testco", "asked_at": "2026-01-05", "sample": False, "gaps": ["A question wasn't checked."] * 200,
              "assistants": [], "statements": [wrong] * 200, "suggestions": [waits], "approving": "Approve it.", "notes": []}  # fmt: skip
    text = message(report, ["2025-12-29"])
    assert len(text) <= MAX_SINGLE_MESSAGE_CHARACTERS and text.endswith("|Read the report>")
    assert "2025-12-29" in text and "Correct the warranty (waits for approval)" in text and "Approve it." in text
```

They need `from cayu.connectors.slack import MAX_SINGLE_MESSAGE_CHARACTERS`,
`from cayu.connectors.slack.testing import FakeSlack`, `from configuration.aeo import SLACK_CHANNEL`
and `from integrations.slack import message, post_report`. Add `SLACK_BOT_TOKEN` to the names that `nothing_configured` in
`tests/conftest.py` removes, so that no other test can post.

## Check with the real one

The Slack app needs `chat:write` and `channels:history` (`groups:history` for a private channel), and has to be
invited to the channel. Set `SLACK_CHANNEL` to a test channel for the first scheduled pass. On Cayu Cloud bind the agent's `slack` slot instead of
setting a token (`uv run cayu cloud connections bind --help`), and set `PAGE_URL` to the agent's address there.
