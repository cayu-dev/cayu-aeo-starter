# Keep the newest report in one GitHub issue

Use it when the team lives in GitHub and wants the counts there, in one place that is updated.

**Ask:** which repository. The agent then edits that one issue without asking each time, so naming it is their
standing approval. Say so. It is updated by scheduled passes only, so **Ask now** and `run.py` change nothing there.

## Steps

1. In `configuration/aeo.py`:

   ```python
   # The repository that has one issue with the newest report, which each scheduled pass rewrites.
   REPORT_REPOSITORY = "example/website"
   ```

2. Add `integrations/github_report.py`:

   ```python
   """Keeps the newest report in one comment on one GitHub issue."""

   from __future__ import annotations

   from typing import Any

   from cayu.connectors.github import (
       GitHubClient,
       GitHubError,
       GitHubLookupIncomplete,
       Marker,
       comment_once,
       connections_from_environment,
       file_issue_once,
       plain_text,
   )

   from configuration.aeo import REPORT_REPOSITORY
   from domain.report import summary


   async def write_report(report: dict[str, Any], github: GitHubClient | None = None) -> str | None:
       """Write it, and return why it couldn't be, if so: the report is kept either way."""

       try:
           if github is None:
               connections = connections_from_environment(permissions={"issues": "write"})
               if connections is None:
                   return "The report in GitHub is an older one: GitHub isn't connected."
               github = GitHubClient(connections)
           login, marker = await github.login(), Marker("aeo:report")
           title, about = "What AI assistants say about us", "The newest report is in the comment below."
           issue = await file_issue_once(github, REPORT_REPOSITORY, title, about, marker, login=login)
           # An assistant's words are in it. As plain text, they mention nobody.
           text = plain_text(summary(report))
           await comment_once(github, REPORT_REPOSITORY, issue.number, text, marker, login=login, update=True)
       except (GitHubError, GitHubLookupIncomplete, LookupError) as error:
           return f"The report in GitHub may be an older one: {error}"
       return None
   ```

   Both calls find what they wrote before by the hidden marker, so a pass that restarts writes nothing twice.

3. In `operations/passes.py`, import `write_report` and, in `handle_pass`, after `report = await run_pass(...)` and inside
   the same `else`, so that the example is never written:

   ```python
           if occurrence and (problem := await write_report(report)):
               report["notes"].append(problem)
   ```

## Test it without an account

In `tests/test_agent.py`, with `from cayu.connectors.github.testing import FakeGitHub`,
`from configuration.aeo import REPORT_REPOSITORY` and `from integrations.github_report import write_report`:

```python
def test_the_newest_report_is_in_one_comment_on_one_issue(company):
    github = FakeGitHub()
    app, _, _ = build()

    async def exercise():
        async with app:
            report = await run_pass(app, load_company(), "one")
            refused = await write_report(report, github.client())  # The repository isn't there.
            github.add_repository(REPORT_REPOSITORY)
            for day in ("2026-01-05", "2026-01-12"):
                assert await write_report({**report, "asked_at": day}, github.client()) is None
            return refused

    assert "may be an older one" in asyncio.run(exercise())
    [issue] = github.repository(REPORT_REPOSITORY).issues.values()
    [comment] = issue.comments
    assert "2026-01-12" in comment.body and "@testco" not in comment.body
```

## Check with the real one

In a test repository, let two scheduled passes run, and see one issue with one comment that has the newer date.
