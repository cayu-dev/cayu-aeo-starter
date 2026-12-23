# AEO starter

A template for an agent that asks AI assistants what your customers ask, shows whether they name you and what they get
wrong, and suggests what to fix. It comes with made-up data. You and your coding agent turn it into your own.

AEO is answer engine optimization: being found, and described correctly, in the answers assistants give. Built on
[Cayu](https://github.com/cayu-dev/cayu).

## Make it yours

Paste this into Claude Code or Codex. It reads [`AGENTS.md`](AGENTS.md), asks about you and changes the code to fit.

```text
Help me build an agent that checks what AI assistants say about us, starting from this template:
https://github.com/cayu-dev/cayu-aeo-starter

1. Clone it into a new folder and read AGENTS.md.
2. Run it on its made-up data and show me what it does.
3. Ask me about us, a few questions at a time: what we sell and to whom, our competitors, what customers ask, what is true about us and where it says so, and who acts on the results.
4. Agree a short plan with me. Then change the guidance, code, tests and evals to fit us, and take out what we don't need.
5. Show me the result, and tell me what is still missing.

Ask me before you connect a real account, spend money on a model or deploy anything. Never ask me to paste a key into this chat.
```

## See it work first

You need [uv](https://docs.astral.sh/uv/), but no accounts and no model key.

<!-- new-user-test: setup -->
```bash
uv sync
uv run python run.py
```

<!-- new-user-test: serve http://127.0.0.1:8000/answers -->
```bash
uv run cayu serve --identity-proxy --as you --role admin
```

Open <http://127.0.0.1:8000>. You are signed in as `you`, on this machine only.

## How it works, and why

1. **It asks each question several times, with web search on** and no instructions, as a customer would. One answer
   can be chance, so every figure says out of how many.
2. **Code counts.** Who is named, in which order, and whose pages are cited are found by comparing names and
   addresses. A model that counts makes mistakes nobody notices.
3. **A model reads, and code decides.** Telling a wrong statement from an oddly worded one takes judgement, so a model
   compares each one with your own words, guided by [`guidance.md`](guidance.md). Code checks that both quotes are
   real before anything is called wrong. What your words don't settle is "not checked".
4. **It makes one suggestion for each cause.** Fifty answers with the same mistake are one thing to fix.
5. **A person approves.** They see the exact issue before it is opened. A declined suggestion doesn't come back.
6. **It says what it doesn't know.** An answer that failed or was cut off is "not known", never "not named". One
   case it misses: when an OpenAI model declines to answer, that counts as an answer, usually one that doesn't
   name you. And an assistant's own app can answer differently: it adds instructions, the person's history and
   their location.

## What you'll probably change, and what to keep

**Change:** [`aeo.toml`](aeo.toml) (names, competitors, questions, what is true), [`guidance.md`](guidance.md) (what matters
and what counts as wrong), the made-up answers, the schedule in `configuration/aeo.py`, where suggestions go
(`tools/approved_suggestion.py`), and the page. [`recipes/`](recipes) has instructions for Slack, email, files, trackers and more.

**Keep:** the counting, the check of both quotes, the approval and the budget. `AGENTS.md` says why for each.

## Connect your own accounts

1. **The assistants.** Copy `.env.example` to `.env` and set `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` or both: the
   providers' own keys, because their web search isn't available through a gateway.
2. **The agent's own model.** Set `CAYU_PROVIDER` and that provider's key, and `CAYU_MODEL` if you don't want the default
   (`openrouter` has none). Without it you still get every count, but no statement is checked.
3. **GitHub.** Set `AEO_GITHUB_REPOSITORY` and a `GITHUB_TOKEN` that can write issues in that one repository. Without
   them, suggestions are only shown.
4. **Go.** With your company in `aeo.toml` and `guidance.md`, set `MADE_UP_ANSWERS = False` in
   `configuration/aeo.py`. From now on a pass costs money. Start the page and the worker with the same
   `.env`, and restart both after a change. (With `cayu serve --dev` nobody is signed in, so you can't approve.)

<!-- new-user-test: skip needs a .env file with keys -->
```bash
uv run --env-file .env cayu serve --identity-proxy --as you --role admin
```

<!-- new-user-test: skip needs a .env file with keys, and runs until it is stopped -->
```bash
uv run --env-file .env cayu worker aeo
```

The worker asks every Monday, and **Ask now** on the page asks right away.

## What it costs

A pass makes `questions x assistants x repeats` calls: 24 for the example. `uv run python run.py --cost` asks nobody and
estimates a pass, a month and how many questions your budget is enough for. Once you have a `.env`, it needs that file to
see your budget: `uv run --env-file .env python run.py --cost`. An assistant's cost is a guess until a real pass has asked it.

Set `AEO_MONTHLY_BUDGET_USD`, for example `100`, and the agent stops once a month's calls have cost that much. Unset,
there is no limit. With a budget:

- calls that are running when it is reached can go over it, at most one for each assistant;
- a model Cayu has no price for isn't asked, and once a call's cost can't be told, nothing more is asked that month.
  The page says so. A call that was running when the agent was killed isn't noticed;
- a failed call isn't tried again, as it may have cost something. Only one that was refused for coming too soon (429) is,
  up to five times, even if part of its answer had arrived. Without a budget, other failures that may pass are too.

## What it can and can't do

It sends assistants your questions and nothing else about you. It opens only the issues a person approved, and the
model can't open any. It never publishes anything or writes to your site. It can't tell which site an assistant got a
mistake from, only which pages the answer cited.

## Put it on Cayu Cloud

<!-- new-user-test: skip needs a Cayu Cloud account -->
```bash
uv run cayu cloud login
uv run cayu cloud deploy .
```

Set the budget and keys with `uv run cayu cloud env set`, secrets with `--secret --value-file PATH`. The agent's own
model needs no key there. Nor does GitHub: set `AEO_GITHUB_REPOSITORY`, and bind the `github` slot to a connection
that can write issues (`uv run cayu cloud connections bind --help`).

## Checks
<!-- new-user-test: check -->
```bash
uv run pytest -q
uv run cayu check --fail-on warning
uv run cayu eval run
```
Licensed under [Apache 2.0](LICENSE).
