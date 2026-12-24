# Changes

Each version says what changed and how to bring it into a copy you have already made.

## 0.1.2

- The template uses Cayu 0.33.0. Its own code hasn't changed, except for one test.
- When you approve something, the whole text now stands in its place. A long one was split into pieces before.

### In your copy

1. Move to Cayu 0.33.0 as `AGENTS.md` says under "To follow a newer Cayu". What waits for your approval then still waits, and can be approved as before. If you had
   an approval open meanwhile, open it again before you decide.
2. If you still send suggestions to GitHub, take over `test_a_suggestion_too_long_for_github_is_cut_before_it_is_approved` in
   `tests/test_approved_suggestion.py`. The old one fails with the newer Cayu.

## 0.1.1

- **Your name was missed when an answer dressed it up.** "Testco™", "_Testco_" and a name with another kind of hyphen
  counted as "not named", and a wrong statement with such a hyphen or mark could be dropped without a word. They are now found.
- **A short rate limit no longer costs you answers when you have a budget.** A call the provider refused for coming too soon
  (429) is tried again. Any other failed call still isn't, and an answer that broke off still stops the asking for the month.
- **What an assistant said before a search ran into what it said after it,** as in "Testco.Based on". The name was then
  missed. They are on separate lines now.
- **Text reports begin with what to improve and what waits for approval.** A Slack message that was cut lost exactly that.
- **A suggestion too long for a GitHub issue is cut before you approve it,** and says so. It was cut after.
- `recipes/another-assistant.md`: an answer in an unexpected form could fail the whole pass, and fail it again on each
  try, and a very long question was never asked. Such an answer is now a gap, and every question can be asked.
- `recipes/slack.md` and `recipes/email.md` kept the reports they had missed under one name, so with both, one could
  hide what the other had missed. Each has its own now.
- `recipes/email.md` said any mail service works. It now says which sign-in and port it needs, and that Microsoft 365 is
  turning that sign-in off by default.
- The README says that an OpenAI model that declines to answer still counts as an answer that doesn't name you.

### In your copy

1. Let a pass that is running or was interrupted finish, and what you just approved be sent. Then stop the worker and the page. A pass that is taken up again
   after the change can pay a second time for answers and checks it already had.
2. Take over `domain/measure.py`, `domain/statements.py`, `domain/report.py`, `integrations/assistants.py` and
   `policies/budgets.py`. If you changed one of them, copy only this:
   - `domain/measure.py`: `_UNDERSCORES`, `plain`, `_without_emphasis`, and the line in `named` that begins with `found =`;
   - `domain/statements.py`: `_quoted` and `_stands_in`;
   - `domain/report.py`: `summary`;
   - `integrations/assistants.py`: the lines that set `answer["text"]`;
   - `policies/budgets.py`: `retries`.
3. If suggestions become GitHub issues, take over `tools/approved_suggestion.py`, or from it the import of
   `MAX_BODY_BYTES`, `CUT`, `text`, `_marker`, the line in `run` that uses `_marker`, and `behavior_version="2"`. If a tool of your
   own sends them and you make it cut or change the text, raise its `behavior_version` too. What waits for approval then
   can't be approved any more, and the next pass asks about it again with the new text. With `draft-page.md`, that
   pass writes and pays for those drafts again.
4. If you followed `another-assistant.md`, take over `integrations/example_assistant.py` from it: `import hashlib`,
   `from domain.measure import site`, the lines with `what`, and the checks in `_read`, for the fields your assistant sends.
5. If you followed `slack.md`, take over `message` in `integrations/slack.py`, and in `operations/passes.py` write `not_in_slack`
   for `unposted`, both times. If you followed `email.md`, write `not_emailed` for `unposted` in its lines there. A
   report missed just before this change isn't named in the next message.
6. Take over `tests/test_measure.py`, `tests/test_suggestions.py`, `tests/test_agent.py` and, for GitHub issues,
   `tests/test_approved_suggestion.py`, keeping the tests you added, and the new tests of the recipes you followed. Run the
   checks in the README.
7. Start the page and the worker again.

The next pass may name you more often than the one before because names are found better, not because assistants
changed.

## 0.1.0

The first version.
