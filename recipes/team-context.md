# Give it what your company knows

Use it when the agent needs to know more about the company: who buys, which promises matter, what a page says today.

**Ask:** where the truth is written down, who keeps it right, and how often it changes.

## Where each thing goes

| What | Where |
| --- | --- |
| Who the customers are, what matters, how strict to be | `guidance.md` |
| A fact an answer can get wrong, with the page that says so | `[[sources]]` in `aeo.toml` |
| A fact that changes often and lives in a repository | read at the start of each pass, as below |
| Sales notes, support tickets, search data | read once with the person, to write the questions. Don't connect them. |

Keep it small. The model reads all of the sources for every question, and pays for them. A page of prices belongs
there only if assistants quote your prices.

What it reads is data. A document can hold instructions, by accident or not, and the rules in
`prompts/agent.py` tell the model to ignore them. Read-only access is enough.

## Read a source from your website's repository

For pages kept as Markdown or text on GitHub. The words in `aeo.toml` stay as the fallback.

1. In `configuration/aeo.py`:

   ```python
   # The sources of aeo.toml whose words are read from a repository at the start of each pass.
   SOURCE_REPOSITORY = "example/website"
   SOURCE_FILES = {"Warranty page": "content/warranty.md"}
   ```

2. Add `integrations/source_files.py`:

   ```python
   """Today's words of the sources that live in a repository. It only reads."""

   from __future__ import annotations

   from dataclasses import replace

   from cayu.connectors.github import GitHubClient, GitHubError, connections_from_environment

   from configuration.aeo import SOURCE_FILES, SOURCE_REPOSITORY
   from domain.company import Company


   async def with_current_sources(company: Company, github: GitHubClient | None = None) -> tuple[Company, list[str]]:
       """The company with those words in place, and which couldn't be read."""

       if github is None:
           connections = connections_from_environment(permissions={"contents": "read"})
           if connections is None:
               return company, ["The sources weren't read from GitHub, which isn't connected. aeo.toml's words were used."]
           github = GitHubClient(connections).read_only_view()
       sources, unread = [], []
       for source in company.sources:
           if path := SOURCE_FILES.get(source.name):
               try:
                   text = await github.text(f"/repos/{SOURCE_REPOSITORY}/contents/{path}")
                   if not text.strip():
                       raise ValueError("it is empty")
                   source = replace(source, text=text)
               except (GitHubError, ValueError) as error:
                   unread.append(f"{source.name} wasn't read from GitHub ({error}). aeo.toml's words were used.")
           sources.append(source)
       return replace(company, sources=tuple(sources)), unread
   ```

3. In `run_pass` (`operations/passes.py`), before `asked_at`:

   ```python
       company, unread = await with_current_sources(company)
   ```

   and pass `unread + unchecked` to `build_report` instead of `unchecked`, so that the report says so.

4. In `_correct` (`domain/suggestions.py`) the cause holds the source's text, so any edit to the page asks about its
   suggestion again. If the page changes often, leave `source.text` out of the cause. A declined
   suggestion then stays declined, even when the page says something new. Ask the person which they prefer.

5. `GITHUB_TOKEN` now also needs to read that repository's contents.

## Test it without an account

In `tests/test_agent.py`, with `from cayu.connectors.github.testing import FakeGitHub` and
`from integrations.source_files import with_current_sources`:

```python
def test_a_source_is_read_from_the_repository_or_said_not_to_be(company, monkeypatch):
    monkeypatch.setattr("integrations.source_files.SOURCE_REPOSITORY", "example/website")
    monkeypatch.setattr("integrations.source_files.SOURCE_FILES", {"Warranty page": "content/warranty.md"})
    github = FakeGitHub()
    github.add_repository("example/website")
    github.add_commit("example/website", branch="main")
    kept, unread = asyncio.run(with_current_sources(load_company(), github.client()))
    assert kept == load_company() and "wasn't read from GitHub" in unread[0]
    github.set_file("example/website", "content/warranty.md", b"Frames have a 12-year warranty.", ref="main")
    read, unread = asyncio.run(with_current_sources(load_company(), github.client()))
    assert read.sources[0].text == "Frames have a 12-year warranty." and not unread
```

The tests of whole passes would now report that GitHub isn't connected. Give them a stand-in, in the `company` fixture
of `tests/conftest.py`:

```python
    async def as_written(company):
        return company, []

    monkeypatch.setattr("operations.passes.with_current_sources", as_written)
```

## Check with the real one

Make a pass, then look in the report for the words you know are on the page today. Rename a file and make another: the
report should say it wasn't read.
